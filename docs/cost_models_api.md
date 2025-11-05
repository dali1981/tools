# Transaction Cost Models API Documentation

## Overview

The `tools.factors.portfolio.cost_models` module provides a pluggable, composable framework for modeling transaction costs in portfolio backtests. All models use Pydantic for type-safe data structures.

## Quick Start

```python
from tools.factors.portfolio.backtest import PortfolioBacktest
from tools.factors.portfolio.cost_models import (
    TransactionCostModel,
    TieredSpread,
    KyleLambdaImpact,
)

# Compose cost model
cost_model = TransactionCostModel(
    spread=TieredSpread(
        small_order_bps=0.5,   # <1% daily volume
        medium_order_bps=2.5,  # 1-10% daily volume
        large_order_bps=9.0,   # >10% daily volume
    ),
    market_impact=KyleLambdaImpact(
        lambda_params={'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045},
    ),
)

# Use in backtest
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)

results = backtest.run(prices, weights, volumes)
```

## Core Data Types

### Order

Represents a trade order (immutable Pydantic model).

```python
from tools.factors.portfolio.cost_models import Order

order = Order(
    symbol='BTCUSDT',
    size_usd=10_000.0,  # Order size in USD
    side='buy',         # 'buy' or 'sell'
)
```

**Fields:**
- `symbol` (str): Trading pair (e.g., 'BTCUSDT')
- `size_usd` (float): Order size in USD (> 0)
- `side` (Literal['buy', 'sell']): Order side

### MarketState

Market conditions at a point in time (immutable Pydantic model).

```python
from tools.factors.portfolio.cost_models import MarketState
from datetime import datetime

market_state = MarketState(
    daily_volumes={'BTCUSDT': 1_000_000_000.0, 'ETHUSDT': 500_000_000.0},
    prices={'BTCUSDT': 50000.0, 'ETHUSDT': 3000.0},
    volatility={},  # Optional
    timestamp=datetime.now(),
)
```

**Fields:**
- `daily_volumes` (Dict[str, float]): Daily USD volume per symbol
- `prices` (Dict[str, float]): Current prices per symbol
- `volatility` (Dict[str, float]): Optional volatility metrics
- `timestamp` (datetime): Market data timestamp

### CostBreakdown

Cost estimation results (immutable Pydantic model).

```python
from tools.factors.portfolio.cost_models import CostBreakdown

breakdown = CostBreakdown(
    total_cost_bps=5.5,      # Total cost in basis points
    spread_cost_bps=2.5,     # Spread component
    slippage_cost_bps=1.0,   # Slippage component
    impact_cost_bps=2.0,     # Market impact component
    per_order_costs={'BTCUSDT': 3.0, 'ETHUSDT': 2.5},  # Per-symbol costs
)
```

**Fields:**
- `total_cost_bps` (float): Total cost in basis points (>= 0)
- `spread_cost_bps` (float): Spread cost component (>= 0)
- `slippage_cost_bps` (float): Slippage cost component (>= 0)
- `impact_cost_bps` (float): Market impact cost component (>= 0)
- `per_order_costs` (Dict[str, float]): Cost per symbol

## Spread Models

### ConstantSpread

Fixed spread for all orders.

```python
from tools.factors.portfolio.cost_models import ConstantSpread

model = ConstantSpread(spread_bps=2.5)
```

**Parameters:**
- `spread_bps` (float): Fixed spread in basis points

**Use case:** Quick analysis, abundant liquidity, conservative estimates

### TieredSpread

Size-dependent spread based on VPR thresholds.

```python
from tools.factors.portfolio.cost_models import TieredSpread

model = TieredSpread(
    small_order_bps=0.5,      # Default: 0.5 bps
    medium_order_bps=2.5,     # Default: 2.5 bps
    large_order_bps=9.0,      # Default: 9.0 bps
    small_threshold=0.01,     # Default: 1% of daily volume
    medium_threshold=0.10,    # Default: 10% of daily volume
)
```

**Parameters:**
- `small_order_bps` (float): Spread for VPR < small_threshold
- `medium_order_bps` (float): Spread for small_threshold <= VPR < medium_threshold
- `large_order_bps` (float): Spread for VPR >= medium_threshold
- `small_threshold` (float): VPR threshold for small orders (default: 0.01 = 1%)
- `medium_threshold` (float): VPR threshold for medium orders (default: 0.10 = 10%)

**Use case:** Realistic modeling, accounts for order book depth, calibrated from empirical data

**Calibration:** Based on 500K Binance trades (see `examples/14_trade_level_impact_and_spread.ipynb`)

### EffectiveSpread

Calibrated from historical trade executions.

```python
from tools.factors.portfolio.cost_models import EffectiveSpread

model = EffectiveSpread(
    spreads={'BTCUSDT': 2.22, 'ETHUSDT': 5.04},
    default_spread_bps=5.0,  # Fallback for unknown symbols
)
```

**Parameters:**
- `spreads` (Dict[str, float]): Per-symbol calibrated spreads in bps
- `default_spread_bps` (float): Fallback for unknown symbols (default: 5.0)

**Use case:** Most accurate for backtesting with historical data, per-asset calibration

**Calibration:** Median effective spread from trade data (see notebook 14)

### PiecewiseSpread

Custom piecewise function based on VPR ranges.

```python
from tools.factors.portfolio.cost_models import PiecewiseSpread

breakpoints = {
    (0.0, 0.001): 0.3,       # <0.1%: 0.3 bps
    (0.001, 0.01): 0.5,      # 0.1-1%: 0.5 bps
    (0.01, 0.05): 2.0,       # 1-5%: 2 bps
    (0.05, 0.10): 5.0,       # 5-10%: 5 bps
    (0.10, float('inf')): 15.0,  # >10%: 15 bps
}

model = PiecewiseSpread(
    breakpoints=breakpoints,
    default_spread_bps=10.0,  # If no range matches
)
```

**Parameters:**
- `breakpoints` (Dict[tuple[float, float], float]): Mapping of (vpr_min, vpr_max) to spread_bps
- `default_spread_bps` (float): Fallback if no range matches (default: 10.0)

**Use case:** Research flexibility, custom spread functions, testing hypotheses

## Slippage Models

### ConstantSlippage

Fixed slippage for all orders.

```python
from tools.factors.portfolio.cost_models import ConstantSlippage

model = ConstantSlippage(slippage_bps=1.0)
```

**Parameters:**
- `slippage_bps` (float): Fixed slippage in basis points

**Use case:** Simple modeling, conservative estimates

### VolumeBasedSlippage

Slippage scales linearly with order size relative to volume.

```python
from tools.factors.portfolio.cost_models import VolumeBasedSlippage

model = VolumeBasedSlippage(
    base_slippage_bps=0.5,  # Default: 0.5 bps
    alpha=10.0,             # Default: 10.0 bps per % of daily volume
)
```

**Parameters:**
- `base_slippage_bps` (float): Minimum slippage for small orders (default: 0.5)
- `alpha` (float): Linear scaling coefficient, bps per % of daily volume (default: 10.0)

**Formula:** `slippage = base + (alpha × VPR × 100)`

**Use case:** More realistic than constant slippage, accounts for liquidity constraints

## Market Impact Models

### KyleLambdaImpact

Square-root market impact model.

```python
from tools.factors.portfolio.cost_models import KyleLambdaImpact

model = KyleLambdaImpact(
    lambda_params={'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045},
    default_lambda=0.0005,  # Fallback for unknown symbols
)
```

**Parameters:**
- `lambda_params` (Dict[str, float]): Per-symbol lambda coefficients
- `default_lambda` (float): Fallback for unknown symbols (default: 0.0005)

**Formula:** `impact = λ × √(size / volume) × 10000`

**Characteristics:**
- Square-root relationship: 4x order → 2x impact
- Volume-normalized: accounts for liquidity differences
- Empirically validated on 500K Binance trades (R² ~0.15)

**Calibration:** From `examples/14_trade_level_impact_and_spread.ipynb`
- BTCUSDT: λ = 0.000320 (R² = 0.15)
- ETHUSDT: λ = 0.000450 (R² = 0.12)

**Reference:** Kyle, A. S. (1985). "Continuous Auctions and Insider Trading"

### LinearImpact

Simple linear impact model.

```python
from tools.factors.portfolio.cost_models import LinearImpact

model = LinearImpact(alpha=0.5)
```

**Parameters:**
- `alpha` (float): Linear coefficient, impact per % of daily volume (default: 0.5)

**Formula:** `impact = α × (size / volume) × 10000`

**Use case:** Simpler than Kyle's lambda, useful for comparison or when square-root doesn't fit

### AlmgrenChrissImpact

Separates permanent and temporary market impact.

```python
from tools.factors.portfolio.cost_models import AlmgrenChrissImpact

model = AlmgrenChrissImpact(
    eta=0.1,     # Permanent impact coefficient
    gamma=0.5,   # Temporary impact coefficient
    default_execution_time_hours=1.0,  # Execution window
)
```

**Parameters:**
- `eta` (float): Permanent impact coefficient (default: 0.1)
- `gamma` (float): Temporary impact coefficient (default: 0.5)
- `default_execution_time_hours` (float): Assumed execution window in hours (default: 1.0)

**Formula:**
- Permanent: `η × (size / volume) × 10000`
- Temporary: `γ × (execution_rate / volume_rate) × 10000`
- Total: permanent + temporary

**Characteristics:**
- Separates lasting price discovery from execution urgency
- Faster execution → higher temporary impact
- More sophisticated than Kyle's lambda

**Reference:** Almgren, R., & Chriss, N. (2001). "Optimal Execution of Portfolio Transactions"

## Composition

### TransactionCostModel

Composes spread, slippage, and market impact models.

```python
from tools.factors.portfolio.cost_models import TransactionCostModel

# All components optional (None = zero cost)
cost_model = TransactionCostModel(
    spread=TieredSpread(),      # Optional
    slippage=ConstantSlippage(1.0),  # Optional
    market_impact=KyleLambdaImpact(...),  # Optional
)

# Estimate costs
orders = [Order(symbol='BTCUSDT', size_usd=10_000, side='buy')]
market_state = MarketState(
    daily_volumes={'BTCUSDT': 1_000_000_000},
    prices={'BTCUSDT': 50000},
    timestamp=datetime.now(),
)

result = cost_model.estimate_cost(orders, market_state)
# Returns: CostBreakdown(total_cost_bps=..., spread_cost_bps=..., ...)
```

**Parameters:**
- `spread` (Optional[SpreadModel]): Spread model (None = zero spread)
- `slippage` (Optional[SlippageModel]): Slippage model (None = zero slippage)
- `market_impact` (Optional[MarketImpactModel]): Impact model (None = zero impact)

**Methods:**
- `estimate_cost(orders: List[Order], market_state: MarketState) -> CostBreakdown`

## Backtest Integration

```python
from tools.factors.portfolio.backtest import PortfolioBacktest
from tools.factors.portfolio.cost_models import TransactionCostModel, TieredSpread

# Create cost model
cost_model = TransactionCostModel(spread=TieredSpread())

# Use in backtest
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,      # New API
    initial_capital=100_000,
)

# Run backtest with volumes (required for VPR-based models)
results = backtest.run(
    prices=price_data,
    weights=weight_data,
    volumes=volume_data,  # Optional but recommended
)

# Results include cost breakdown
print(f"Total costs: ${results['summary']['total_transaction_costs']:.2f}")
print(f"Cost drag: {results['summary']['transaction_costs_pct']:.2f}%")
```

**Legacy API (backward compatible):**
```python
# Still works: old transaction_cost_bps parameter
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    transaction_cost_bps=2.5,  # Internally creates ConstantSpread(2.5)
    initial_capital=100_000,
)
```

## Examples

See `examples/15_complete_cost_model_showcase.py` for comprehensive demonstrations of:
- Individual model behavior
- Cost composition
- Backtest integration
- Cost breakdown analysis

## Best Practices

### Model Selection

1. **Quick Analysis / No Cost Sensitivity**
   - Use `TransactionCostModel()` (zero costs)

2. **Simple Conservative Estimate**
   - Use `ConstantSpread(2.5)` or `TieredSpread()`

3. **Realistic Backtesting**
   - Use `EffectiveSpread()` with calibrated values + `KyleLambdaImpact()`
   - Requires volume data

4. **Research / Hypothesis Testing**
   - Use `PiecewiseSpread()` with custom breakpoints
   - Or compose any combination of models

### Calibration

1. **Spread Calibration**
   - Use effective spread from trade data: `2 × |execution_price - midpoint| / midpoint × 10000`
   - See notebook 14 for calibration code

2. **Market Impact Calibration**
   - Regress realized impact on √(size/volume)
   - Use R² to assess fit quality
   - Consider per-asset calibration

3. **Validation**
   - Compare backtest costs to live execution costs
   - Should be within ±10% for realistic models

### Performance

- All models are O(1) per order
- Batch cost calculation in backtest is efficient
- No significant backtest slowdown (<10%)

## Extending the Framework

### Creating Custom Models

Implement the appropriate abstract base class:

```python
from tools.factors.portfolio.cost_models.base import SpreadModel
from tools.factors.portfolio.cost_models.types import MarketState

class MyCustomSpread(SpreadModel):
    def __init__(self, my_param: float):
        self.my_param = my_param

    def estimate_spread(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: MarketState,
    ) -> float:
        # Your custom logic here
        return self.my_param * order_size_usd / market_state.daily_volumes.get(symbol, 1e9)
```

Then use it in composition:

```python
cost_model = TransactionCostModel(spread=MyCustomSpread(my_param=0.5))
```

## References

1. Kyle, A. S. (1985). "Continuous Auctions and Insider Trading", Econometrica, 53(6), 1315-1335.

2. Almgren, R., & Chriss, N. (2001). "Optimal Execution of Portfolio Transactions", Journal of Risk, 3(2), 5-40.

3. `examples/14_trade_level_impact_and_spread.ipynb` - Empirical calibration from 500K Binance trades

4. `specs/cost_model_integration.md` - Complete technical specification
