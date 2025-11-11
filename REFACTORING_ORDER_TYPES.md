# Order Type Mismatch: Backtest vs TransactionCostModel

## Problem

There are two different `Order` types in the codebase:

1. **Execution Orders** (`tools.orders.BaseOrder` and subclasses):
   - Used by: Backtests, OrderGenerator, ExecutionEngine
   - Properties: `symbol`, `quantity`, `side: OrderSide` (enum: BUY/SELL)
   - Types: MarketOrder, LimitOrder, StopLossOrder, StopLossLimitOrder
   - Purpose: Represent actual trading orders with full execution details

2. **Cost Estimation Orders** (`tools.trading_cost.types.Order`):
   - Used by: TransactionCostModel.estimate_cost()
   - Properties: `symbol`, `size_usd`, `side: Literal['buy', 'sell']`
   - Purpose: Simplified representation for cost calculations

## Current Issue

In `src/tools/backtests/executor.py:115`:
```python
# order is a BaseOrder (MarketOrder/LimitOrder)
cost_breakdown = self.cost_model.estimate_cost([order], market_state)
# ❌ Type mismatch! estimate_cost() expects trading_cost.Order
```

This works accidentally because both have `symbol` and `side` attributes, but:
- `order.quantity` is used instead of `size_usd`
- Type safety is compromised
- Future changes could break silently

## Solution Options

### Option 1: Change TransactionCostModel to accept BaseOrder ❌
**Rejected by user** - would break existing examples and notebooks

### Option 2: Create Adapter in Backtest Executor ✅
**Recommended** - isolate conversion logic, no breaking changes

Add converter function in `src/tools/backtests/executor.py`:
```python
from tools.trading_cost.types import Order as CostOrder

def _convert_to_cost_order(
    order: BaseOrder,
    price: float
) -> CostOrder:
    """Convert execution order to cost estimation order."""
    return CostOrder(
        symbol=order.symbol,
        size_usd=order.quantity * price,
        side='buy' if order.side == OrderSide.BUY else 'sell'
    )

# Then in _execute_order():
cost_order = _convert_to_cost_order(order, price)
cost_breakdown = self.cost_model.estimate_cost([cost_order], market_state)
```

### Option 3: Use Protocol/ABC for cost estimation ⚠️
Create abstract interface that both order types implement - over-engineering for this use case

## Recommended Implementation

**Changes required:**
1. Add `_convert_to_cost_order()` helper in `src/tools/backtests/executor.py`
2. Update `_execute_order()` to convert before calling `estimate_cost()`
3. Add type hints to clarify the conversion

**Benefits:**
- ✅ No breaking changes to TransactionCostModel
- ✅ Type-safe conversion with explicit logic
- ✅ Examples/notebooks remain unchanged
- ✅ Clear separation: execution orders vs cost estimation
- ✅ Easy to test and maintain

**Files to modify:**
- `src/tools/backtests/executor.py` (add converter, update _execute_order)

## Type System Rationale

**Why two order types?**

1. **Execution orders** need rich type hierarchy:
   - MarketOrder: No price
   - LimitOrder: Has price + time_in_force
   - StopLossOrder: Has stop_price
   - Each has different validation rules

2. **Cost estimation** needs simple, uniform interface:
   - Only cares about: symbol, size ($USD), buy/sell
   - Doesn't need order type details (market vs limit doesn't affect spread cost)
   - Simpler model = easier to use in examples/research

**Analogy:** Like having separate types for domain models vs DTOs in API design.

---

## Implementation Status

### ✅ Completed: Constant Cost Approach (2025-11-10)

Instead of converting order types, we simplified transaction cost handling in backtests:

**Changes made:**
1. `SimulatedExecutor.__init__()`: Now takes `cost_bps: float = 10.0` instead of `cost_model`
2. `SimulatedExecutor._execute_order()`: Direct calculation `cost_usd = (cost_bps / 10000) * quantity * price`
3. `Backtest.__init__()`: Extracts `cost_bps` from `TransactionCostModel` if provided, passes to executor
4. Removed dependencies on `TransactionCostModel.estimate_cost()` in backtest flow

**Benefits:**
- No type conversion needed (no mismatch between BaseOrder and CostOrder)
- Simpler, faster execution (~30 lines removed)
- Backward compatible (cost extracted from model parameter)
- TransactionCostModel unchanged (examples/notebooks unaffected)

---

## Data Quality Validation (2025-11-10)

Added automatic filtering of symbols with incomplete price data to prevent backtest errors.

**Problem:** Symbols like BALUSDT with missing data caused warnings and incorrect valuations.

**Solution:**
1. `Backtest._validate_data()`: Checks data coverage per symbol, filters out <95% coverage
2. Integration in `Backtest.run()`: Automatically validates and excludes incomplete symbols
3. Standalone utility: `validate_symbols()` for pre-backtest checks in notebooks

**Features:**
- Configurable threshold (default: 95% coverage)
- Logs excluded symbols with coverage percentages
- Updates strategy symbols to match validated set
- Standalone helper for manual validation

**Example:**
```python
from tools.backtests import validate_symbols

# Pre-validate symbols before backtest
valid, excluded = validate_symbols(
    data_provider,
    symbols=['BTCUSDT', 'ETHUSDT', 'BALUSDT'],
    start_date=datetime(2025, 10, 1),
    end_date=datetime(2025, 10, 31),
    interval='5m',
    min_coverage=0.95
)
# Valid: ['BTCUSDT', 'ETHUSDT']
# Excluded: [('BALUSDT', 0.45)]  # Only 45% coverage

# Use validated symbols
strategy = FactorStrategy(symbols=valid, ...)
```
