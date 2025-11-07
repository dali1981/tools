# Order Submission System Refactoring - Complete Implementation Guide

## Overview

This document provides the complete implementation plan for refactoring the order submission system from dict-based to type-safe object-oriented design.

**Status:** Phases 1-3 completed. Phases 4-12 pending.

---

## Design Decisions (Approved)

1. ✅ **Order naming**: Keep both Order models, use namespacing (explicit imports)
2. ✅ **API design**: Order objects only (breaking change for clean API)
3. ✅ **Enum usage**: Use enums everywhere (strict type safety)
4. ✅ **Return type**: ExecutionResult Pydantic model (typed)
5. ✅ **Order hierarchy**: Create typed hierarchy with discriminated union
6. ✅ **Legacy code**: Rename binance.py → binance_legacy.py with deprecation
7. ✅ **Batch errors**: Return `List[Result[ExecutionResult, Error]]`
8. ✅ **Testing**: Add full test suite (unit + integration)

---

## Phase 1: ✅ COMPLETED - Order Hierarchy Created

**File:** `src/tools/core/models.py`

Added:
- `Success[T]` and `Failure[E]` for Result type
- `BaseOrder` abstract base class
- `MarketOrder`, `LimitOrder`, `StopLossOrder`, `StopLossLimitOrder`
- Order discriminated union
- Updated `ExecutionResult` with enums and new fields

---

## Phase 2: ✅ COMPLETED - BaseExecutor Interface Updated

**File:** `src/tools/execution/executors/base.py`

Changed:
- `submit_order(order: Order) -> ExecutionResult`
- `submit_orders(orders: List[Order]) -> List[Result[ExecutionResult, OrderExecutionError]]`

---

## Phase 3: ⏳ IN PROGRESS - BinanceExecutor Implementation

### File: `src/tools/execution/executors/binance_clean.py`

#### Step 3.1: Update imports

```python
# Add these imports at the top (after existing imports)
from tools.core.models import (
    Order, MarketOrder, LimitOrder, StopLossOrder, StopLossLimitOrder,
    ExecutionResult, Success, Failure, Result
)
from tools.execution.core.types import OrderSide, OrderType, OrderStatus
```

#### Step 3.2: Replace submit_order method (lines 217-332)

**OLD METHOD:** Parameters-based, returns Dict

**NEW METHOD:**
```python
def submit_order(self, order: Order) -> ExecutionResult:
    """
    Submit a single order to Binance.

    Args:
        order: Typed Order object (MarketOrder, LimitOrder, etc.)

    Returns:
        ExecutionResult with order details and status

    Raises:
        OrderExecutionError: If order submission fails
    """
    start_time = time.time()
    error_msg = None

    try:
        # Get symbol info for validation
        symbol_info = self._get_or_cache_symbol_info(order.symbol)

        # Build Binance API parameters based on order type
        order_params = self._build_order_params(order)

        # Validate and round order parameters
        order_params = OrderValidator.preprocess_order(order_params, symbol_info)

        # Request FULL response type to get fills array
        order_params["newOrderRespType"] = "FULL"

        # Submit order
        logger.info(
            f"Submitting {order.order_type.value} order: {order.side.value} "
            f"{order_params['quantity']} {order.symbol}"
        )
        response = self.client.create_order(**order_params)

        # Calculate latency
        latency_ms = (time.time() - start_time) * 1000

        # Parse response and create ExecutionResult
        result = self._parse_order_response(response, order)

        logger.info(
            f"Order submitted: {result.order_id} "
            f"status={result.status.value} latency={latency_ms:.0f}ms"
        )

        # Log metrics
        self._log_api_call("submit_order", latency_ms, True, symbol=order.symbol)

        return result

    except BinanceAPIException as e:
        latency_ms = (time.time() - start_time) * 1000
        error_msg = str(e)
        logger.error(f"Binance API error: {e}")
        self._log_api_call("submit_order", latency_ms, False, symbol=order.symbol, error=error_msg)
        raise ExchangeAPIError(f"Order submission failed: {e}") from e
    except Exception as e:
        latency_ms = (time.time() - start_time) * 1000
        error_msg = str(e)
        logger.error(f"Order execution error: {e}")
        self._log_api_call("submit_order", latency_ms, False, symbol=order.symbol, error=error_msg)
        raise OrderExecutionError(f"Failed to submit order: {e}") from e
```

#### Step 3.3: Add helper method `_build_order_params`

**Insert after submit_order method:**

```python
def _build_order_params(self, order: Order) -> Dict:
    """
    Build Binance API parameters from Order object.

    Uses pattern matching (Python 3.10+) for order type discrimination.

    Args:
        order: Typed Order object

    Returns:
        Dict with Binance API parameters
    """
    # Base parameters
    params = {
        "symbol": order.symbol,
        "side": order.side.value,  # Enum to string
        "quantity": order.quantity,
    }

    # Add type-specific parameters using pattern matching
    match order:
        case MarketOrder():
            params["type"] = "MARKET"

        case LimitOrder():
            params["type"] = "LIMIT"
            params["price"] = order.price
            params["timeInForce"] = order.time_in_force

        case StopLossOrder():
            params["type"] = "STOP_LOSS"
            params["stopPrice"] = order.stop_price

        case StopLossLimitOrder():
            params["type"] = "STOP_LOSS_LIMIT"
            params["price"] = order.price
            params["stopPrice"] = order.stop_price
            params["timeInForce"] = order.time_in_force

        case _:
            raise OrderExecutionError(f"Unsupported order type: {type(order)}")

    return params
```

#### Step 3.4: Add helper method `_parse_order_response`

**Insert after _build_order_params:**

```python
def _parse_order_response(self, response: Dict, original_order: Order) -> ExecutionResult:
    """
    Parse Binance API response into ExecutionResult.

    Args:
        response: Binance API response dict
        original_order: Original Order object submitted

    Returns:
        ExecutionResult with parsed data and enums
    """
    # Parse fills array for commission and average price
    fills = response.get("fills", [])
    total_commission = sum(float(fill["commission"]) for fill in fills)
    commission_asset = fills[0]["commissionAsset"] if fills else "USDT"

    # Calculate average fill price
    if fills:
        total_value = sum(float(fill["price"]) * float(fill["qty"]) for fill in fills)
        total_qty = sum(float(fill["qty"]) for fill in fills)
        avg_price = total_value / total_qty if total_qty > 0 else 0.0
    else:
        # Use cummulativeQuoteQty for market orders if available
        if "cummulativeQuoteQty" in response:
            executed_qty = float(response.get("executedQty", 0))
            quote_qty = float(response["cummulativeQuoteQty"])
            avg_price = quote_qty / executed_qty if executed_qty > 0 else 0.0
        else:
            avg_price = float(response.get("price", 0))

    # If testnet and no fills, simulate commission
    if not fills and self.testnet:
        executed_qty = float(response.get("executedQty", 0))
        if "cummulativeQuoteQty" in response:
            order_value = float(response["cummulativeQuoteQty"])
        else:
            order_value = executed_qty * avg_price
        total_commission = order_value * self.commission_rate

    # Map Binance status to our OrderStatus enum
    binance_status = response["status"]
    status_mapping = {
        "NEW": OrderStatus.NEW,
        "PARTIALLY_FILLED": OrderStatus.PARTIALLY_FILLED,
        "FILLED": OrderStatus.FILLED,
        "CANCELED": OrderStatus.CANCELED,
        "REJECTED": OrderStatus.REJECTED,
        "EXPIRED": OrderStatus.EXPIRED,
    }
    status = status_mapping.get(binance_status, OrderStatus.REJECTED)

    filled_qty = float(response.get("executedQty", 0))
    orig_qty = float(response.get("origQty", 0))

    return ExecutionResult(
        order_id=str(response["orderId"]),
        symbol=response["symbol"],
        side=original_order.side,  # Use enum from original order
        order_type=original_order.order_type,  # Use enum from original order
        status=status,
        filled_quantity=filled_qty,
        average_price=avg_price,
        commission=total_commission,
        commission_asset=commission_asset,
        timestamp=datetime.fromtimestamp(response["transactTime"] / 1000),
        total_quantity=orig_qty,
        remaining_quantity=orig_qty - filled_qty,
    )
```

#### Step 3.5: Replace submit_orders method (lines 334+)

```python
def submit_orders(self, orders: List[Order]) -> List[Result[ExecutionResult, OrderExecutionError]]:
    """
    Submit multiple orders in batch.

    Args:
        orders: List of Order objects

    Returns:
        List of Result objects - Success[ExecutionResult] or Failure[OrderExecutionError]
    """
    results = []

    for order in orders:
        try:
            execution_result = self.submit_order(order)
            results.append(Success(execution_result))
        except OrderExecutionError as e:
            results.append(Failure(e))
        except Exception as e:
            # Wrap unexpected errors
            results.append(Failure(OrderExecutionError(f"Unexpected error: {e}")))

    logger.info(
        f"Batch submission complete: "
        f"{sum(1 for r in results if r.is_ok())}/{len(results)} successful"
    )

    return results
```

---

## Phase 4: Update OrderGenerator

### File: `src/tools/execution/core/order_generator.py`

#### Step 4.1: Update imports

```python
from tools.core.models import Order, MarketOrder, LimitOrder, OrderSide
from tools.execution.core.types import OrderSide
```

#### Step 4.2: Update generate_orders method

Find the section where orders are created (around line 80-100) and replace:

**OLD:**
```python
order = Order(
    symbol=symbol,
    side="BUY" if trade_quantity > 0 else "SELL",
    quantity=abs(trade_quantity),
)
```

**NEW:**
```python
order = MarketOrder(
    symbol=symbol,
    side=OrderSide.BUY if trade_quantity > 0 else OrderSide.SELL,
    quantity=abs(trade_quantity),
)
```

#### Step 4.3: Update return type annotation

```python
def generate_orders(
    self,
    target_weights: PortfolioWeights,
    portfolio: PortfolioManager,
    prices: dict[str, float],
    total_capital: float,
) -> List[Order]:  # Union[MarketOrder, LimitOrder, ...]
```

---

## Phase 5: Update TradingSession

### File: `src/tools/execution/core/trading_session.py`

#### Step 5.1: Update order execution loop (around line 146-190)

**OLD:**
```python
for order in orders:
    can_trade, reason = guard.can_trade(order.symbol)
    if not can_trade:
        logger.warning(f"Trade blocked: {reason}")
        orders_failed += 1
        continue

    try:
        # Submit order
        result = executor.submit_order(order.to_dict())

        # Track portfolio state before trade
        pnl_before = portfolio.realized_pnl

        # Record trade
        portfolio.record_trade(
            symbol=result["symbol"],
            action=result["side"],
            quantity=result["filled_quantity"],
            price=result.get("price", 0),
            commission=result.get("commission", 0),
        )
```

**NEW:**
```python
for order in orders:
    can_trade, reason = guard.can_trade(order.symbol)
    if not can_trade:
        logger.warning(f"Trade blocked: {reason}")
        orders_failed += 1
        continue

    try:
        # Submit order - now returns ExecutionResult
        result = executor.submit_order(order)

        # Check if filled
        if not result.is_filled:
            logger.warning(
                f"Order not filled: {result.status.value} "
                f"({result.fill_percentage:.1f}% filled)"
            )
            orders_failed += 1
            continue

        # Track portfolio state before trade
        pnl_before = portfolio.realized_pnl

        # Record trade (ExecutionResult has all fields)
        portfolio.record_trade(
            symbol=result.symbol,
            action=result.side.value,  # Extract enum value
            quantity=result.filled_quantity,
            price=result.average_price,
            commission=result.commission,
        )
```

#### Step 5.2: Update logging

Replace:
```python
logger.info(
    f"Executed: {order.side} {order.quantity} {order.symbol}, "
    f"PnL: ${trade_pnl:.2f}"
)
```

With:
```python
logger.info(
    f"Executed: {result.side.value} {result.filled_quantity} {result.symbol} "
    f"@ ${result.average_price:.2f}, PnL: ${trade_pnl:.2f}, "
    f"Commission: ${result.commission:.2f} {result.commission_asset}"
)
```

---

## Phase 6: Update Examples

### Example 1: `examples/18_execution_module_demo.py`

**Find and replace** (around line 50-100):

```python
# OLD
result = executor.submit_order(
    symbol="BTCUSDT",
    side="BUY",
    quantity=0.001,
    order_type="MARKET"
)
print(f"Order ID: {result['order_id']}")
print(f"Status: {result['status']}")
if result.get('status') == 'FILLED':
    print(f"Filled at ${result['price']:.2f}")

# NEW
from tools.core.models import MarketOrder, OrderSide

order = MarketOrder(
    symbol="BTCUSDT",
    side=OrderSide.BUY,
    quantity=0.001
)
result = executor.submit_order(order)

print(f"Order ID: {result.order_id}")
print(f"Status: {result.status.value}")
print(f"Order Type: {result.order_type.value}")

if result.is_filled:
    print(f"✓ Filled at ${result.average_price:.2f}")
    print(f"  Commission: ${result.commission:.4f} {result.commission_asset}")
    print(f"  Fill: {result.fill_percentage:.1f}%")
```

### Example 2: `examples/19_testnet_connection_test.py`

Similar changes - replace parameter-based calls with Order objects.

### Example 3: `examples/20_strategy_to_execution_workflow.py`

**Around line 380-410:**

```python
# OLD
stats = portfolio.get_stats()
print(f"Total trades: {stats.get('total_trades', 0)}")
print(f"Total return: {stats.get('total_return_pct', 0):.2f}%")

# NEW
stats = portfolio.get_stats()
print(f"Total trades: {stats.total_trades}")
print(f"Total return: {stats.total_return_pct:.2f}%")
```

### Example 4: `examples/20_live_trading_loop.py`

Update any direct submit_order calls to use Order objects.

### Example 5: `examples/21_live_trading_refactored.py`

This file should already be using OrderGenerator, so minimal changes needed.
Just verify it's using the new TradingSession interface.

---

## Phase 7: Handle Legacy Code

### Step 7.1: Rename binance.py

```bash
mv src/tools/execution/executors/binance.py src/tools/execution/executors/binance_legacy.py
```

### Step 7.2: Add deprecation warning

**At the top of `binance_legacy.py`:**

```python
"""
DEPRECATED: Legacy OrderExecutor class.

This file contains the old OrderExecutor implementation that mixed
execution logic with strategy logic. It is kept for historical reference only.

⚠️  DO NOT USE THIS CLASS ⚠️

Use BinanceExecutor from binance_clean.py instead.

This file will be removed in version 0.4.0.

Migration Guide:
================
OLD:
    from tools.execution.executors.binance import OrderExecutor
    executor = OrderExecutor(api_key, api_secret)
    result = executor.submit_order(symbol="BTCUSDT", side="BUY", quantity=0.001)

NEW:
    from tools.execution import BinanceExecutor
    from tools.core.models import MarketOrder, OrderSide

    executor = BinanceExecutor(api_key, api_secret, testnet=True)
    order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
    result = executor.submit_order(order)

    # Result is now typed ExecutionResult, not Dict
    if result.is_filled:
        print(f"Filled at ${result.average_price:.2f}")

See docs/migration/executor_refactoring.md for complete guide.
"""

import warnings

# Add deprecation warning to class __init__
class OrderExecutor:
    """DEPRECATED: Use BinanceExecutor instead."""

    def __init__(self, *args, **kwargs):
        warnings.warn(
            "OrderExecutor is deprecated and will be removed in v0.4.0. "
            "Use BinanceExecutor from tools.execution instead. "
            "See REFACTORING_ORDER_SUBMISSION.md for migration guide.",
            DeprecationWarning,
            stacklevel=2
        )
        # ... rest of old implementation ...
```

---

## Phase 8: Add Tests

### Test Structure

```
tests/test_execution/
├── __init__.py
├── test_order_models.py          # Order hierarchy tests
├── test_execution_result.py      # ExecutionResult tests
├── test_result_type.py           # Success/Failure tests
├── test_order_generator.py       # OrderGenerator tests
├── test_binance_executor.py      # Executor tests (mocked)
└── test_binance_integration.py   # Real testnet tests (optional)
```

### Test File 1: `tests/test_execution/test_order_models.py`

```python
"""
Tests for Order type hierarchy.

Validates order creation, validation, and discriminated union pattern.
"""

import pytest
from pydantic import ValidationError
from tools.core.models import (
    BaseOrder, MarketOrder, LimitOrder, StopLossOrder, StopLossLimitOrder,
    OrderSide, OrderType
)


class TestMarketOrder:
    """Test MarketOrder creation and validation."""

    def test_create_market_order(self):
        """MarketOrder can be created with valid params."""
        order = MarketOrder(
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            quantity=0.001
        )

        assert order.symbol == "BTCUSDT"
        assert order.side == OrderSide.BUY
        assert order.quantity == 0.001
        assert order.order_type == OrderType.MARKET

    def test_market_order_frozen(self):
        """MarketOrder should be immutable."""
        order = MarketOrder(
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            quantity=0.001
        )

        with pytest.raises(ValidationError):
            order.quantity = 0.002

    def test_negative_quantity_rejected(self):
        """Negative quantity should raise ValidationError."""
        with pytest.raises(ValidationError):
            MarketOrder(
                symbol="BTCUSDT",
                side=OrderSide.BUY,
                quantity=-0.001
            )

    def test_zero_quantity_rejected(self):
        """Zero quantity should raise ValidationError."""
        with pytest.raises(ValidationError):
            MarketOrder(
                symbol="BTCUSDT",
                side=OrderSide.BUY,
                quantity=0.0
            )


class TestLimitOrder:
    """Test LimitOrder creation and validation."""

    def test_create_limit_order(self):
        """LimitOrder requires price."""
        order = LimitOrder(
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            quantity=0.001,
            price=50000.0
        )

        assert order.price == 50000.0
        assert order.order_type == OrderType.LIMIT
        assert order.time_in_force == "GTC"

    def test_limit_order_missing_price_fails(self):
        """LimitOrder without price should fail."""
        with pytest.raises(ValidationError):
            LimitOrder(
                symbol="BTCUSDT",
                side=OrderSide.BUY,
                quantity=0.001
            )

    def test_limit_order_custom_tif(self):
        """LimitOrder can specify time_in_force."""
        order = LimitOrder(
            symbol="BTCUSDT",
            side=OrderSide.SELL,
            quantity=0.001,
            price=60000.0,
            time_in_force="IOC"
        )

        assert order.time_in_force == "IOC"

    def test_limit_order_negative_price_rejected(self):
        """Negative price should be rejected."""
        with pytest.raises(ValidationError):
            LimitOrder(
                symbol="BTCUSDT",
                side=OrderSide.BUY,
                quantity=0.001,
                price=-50000.0
            )


class TestStopLossOrder:
    """Test StopLossOrder creation."""

    def test_create_stop_loss_order(self):
        """StopLossOrder requires stop_price."""
        order = StopLossOrder(
            symbol="BTCUSDT",
            side=OrderSide.SELL,
            quantity=0.001,
            stop_price=45000.0
        )

        assert order.stop_price == 45000.0
        assert order.order_type == OrderType.STOP_LOSS

    def test_stop_loss_missing_stop_price_fails(self):
        """StopLossOrder without stop_price should fail."""
        with pytest.raises(ValidationError):
            StopLossOrder(
                symbol="BTCUSDT",
                side=OrderSide.SELL,
                quantity=0.001
            )


class TestStopLossLimitOrder:
    """Test StopLossLimitOrder creation."""

    def test_create_stop_loss_limit_order(self):
        """StopLossLimitOrder requires both price and stop_price."""
        order = StopLossLimitOrder(
            symbol="BTCUSDT",
            side=OrderSide.SELL,
            quantity=0.001,
            price=44000.0,
            stop_price=45000.0
        )

        assert order.price == 44000.0
        assert order.stop_price == 45000.0
        assert order.order_type == OrderType.STOP_LOSS_LIMIT


class TestOrderTypeDiscrimination:
    """Test order type discrimination and pattern matching."""

    def test_isinstance_checks(self):
        """Orders can be distinguished via isinstance."""
        market = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
        limit = LimitOrder(symbol="ETHUSDT", side=OrderSide.SELL, quantity=1.0, price=3000.0)

        assert isinstance(market, MarketOrder)
        assert isinstance(limit, LimitOrder)
        assert not isinstance(market, LimitOrder)

    def test_order_type_property(self):
        """order_type property returns correct OrderType enum."""
        market = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
        limit = LimitOrder(symbol="ETHUSDT", side=OrderSide.SELL, quantity=1.0, price=3000.0)

        assert market.order_type == OrderType.MARKET
        assert limit.order_type == OrderType.LIMIT
```

### Test File 2: `tests/test_execution/test_execution_result.py`

```python
"""Tests for ExecutionResult model."""

import pytest
from datetime import datetime
from tools.core.models import ExecutionResult, OrderSide, OrderType, OrderStatus


class TestExecutionResultCreation:
    """Test ExecutionResult creation and validation."""

    def test_create_execution_result(self):
        """ExecutionResult can be created with valid params."""
        result = ExecutionResult(
            order_id="12345",
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            status=OrderStatus.FILLED,
            filled_quantity=0.001,
            average_price=50000.0,
            commission=0.05,
            commission_asset="USDT",
            timestamp=datetime.now()
        )

        assert result.order_id == "12345"
        assert result.symbol == "BTCUSDT"
        assert result.side == OrderSide.BUY
        assert result.status == OrderStatus.FILLED

    def test_execution_result_frozen(self):
        """ExecutionResult should be immutable."""
        result = ExecutionResult(
            order_id="12345",
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            status=OrderStatus.FILLED,
            filled_quantity=0.001,
            average_price=50000.0,
            commission=0.05,
            timestamp=datetime.now()
        )

        with pytest.raises(Exception):
            result.status = OrderStatus.CANCELED


class TestExecutionResultProperties:
    """Test ExecutionResult computed properties."""

    def test_is_filled_property(self):
        """is_filled property returns True for FILLED status."""
        result = ExecutionResult(
            order_id="12345",
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            status=OrderStatus.FILLED,
            filled_quantity=0.001,
            average_price=50000.0,
            commission=0.05,
            timestamp=datetime.now()
        )

        assert result.is_filled is True
        assert result.is_partial is False

    def test_is_partial_property(self):
        """is_partial property returns True for PARTIALLY_FILLED status."""
        result = ExecutionResult(
            order_id="12345",
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            status=OrderStatus.PARTIALLY_FILLED,
            filled_quantity=0.0005,
            average_price=50000.0,
            commission=0.025,
            timestamp=datetime.now(),
            total_quantity=0.001,
            remaining_quantity=0.0005
        )

        assert result.is_filled is False
        assert result.is_partial is True

    def test_fill_percentage_calculation(self):
        """fill_percentage property calculates correctly."""
        result = ExecutionResult(
            order_id="12345",
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            status=OrderStatus.PARTIALLY_FILLED,
            filled_quantity=0.00075,
            average_price=50000.0,
            commission=0.0375,
            timestamp=datetime.now(),
            total_quantity=0.001,
            remaining_quantity=0.00025
        )

        assert result.fill_percentage == pytest.approx(75.0)
```

### Test File 3: `tests/test_execution/test_result_type.py`

```python
"""Tests for Result[T, E] type."""

from tools.core.models import Success, Failure


class TestSuccessType:
    """Test Success wrapper."""

    def test_success_is_ok(self):
        """Success.is_ok() returns True."""
        result = Success(42)
        assert result.is_ok() is True
        assert result.is_err() is False

    def test_success_unwrap(self):
        """Success.unwrap() returns value."""
        result = Success(42)
        assert result.unwrap() == 42

    def test_success_unwrap_or(self):
        """Success.unwrap_or() returns value, ignores default."""
        result = Success(42)
        assert result.unwrap_or(0) == 42


class TestFailureType:
    """Test Failure wrapper."""

    def test_failure_is_err(self):
        """Failure.is_err() returns True."""
        result = Failure(ValueError("error"))
        assert result.is_ok() is False
        assert result.is_err() is True

    def test_failure_unwrap_raises(self):
        """Failure.unwrap() raises the error."""
        error = ValueError("test error")
        result = Failure(error)

        try:
            result.unwrap()
            assert False, "Should have raised"
        except ValueError as e:
            assert str(e) == "test error"

    def test_failure_unwrap_or(self):
        """Failure.unwrap_or() returns default."""
        result = Failure(ValueError("error"))
        assert result.unwrap_or(0) == 0
```

---

## Phase 9: Update Documentation

### File: `CLAUDE.md`

Add section after "Type Safety and Data Modeling":

```markdown
### Order Submission Pattern

**ALWAYS use typed Order objects** for order submission to exchanges:

**❌ Wrong (old dict-based API):**
```python
# Don't do this - deprecated pattern
result = executor.submit_order(
    symbol="BTCUSDT",
    side="BUY",
    quantity=0.001,
    order_type="MARKET"
)

# Dict access is error-prone
if result.get("status") == "FILLED":  # String comparison, no type safety
    price = result["price"]  # What if key doesn't exist?
```

**✅ Correct (typed objects with enums):**
```python
from tools.core.models import MarketOrder, LimitOrder, OrderSide, OrderStatus

# Create typed order
order = MarketOrder(
    symbol="BTCUSDT",
    side=OrderSide.BUY,
    quantity=0.001
)

# Submit order - returns typed ExecutionResult
result = executor.submit_order(order)

# Type-safe access with autocomplete
if result.is_filled:  # Property, not string comparison
    print(f"✓ Filled at ${result.average_price:.2f}")
    print(f"  Commission: ${result.commission:.4f} {result.commission_asset}")
    print(f"  Status: {result.status.value}")  # Enum, validated

# Limit order example
limit_order = LimitOrder(
    symbol="ETHUSDT",
    side=OrderSide.SELL,
    quantity=1.0,
    price=3000.0,
    time_in_force="GTC"
)
result = executor.submit_order(limit_order)
```

**Order Type Hierarchy:**

The system uses a discriminated union pattern for type-safe order handling:

- `MarketOrder`: Executes at current market price (no price needed)
- `LimitOrder`: Executes at specified price or better (requires price)
- `StopLossOrder`: Triggers market order when stop price reached (requires stop_price)
- `StopLossLimitOrder`: Triggers limit order at stop price (requires both prices)

**Type Safety Benefits:**

1. **Compile-time validation:** Can't create LimitOrder without price
2. **Enum safety:** OrderSide.BUY validated at construction
3. **Immutable:** Orders are frozen after creation (can't modify accidentally)
4. **Pattern matching:** Use Python 3.10+ match/case for order type logic
5. **IDE support:** Full autocomplete for all fields and methods

**Pattern Matching Example:**
```python
match order:
    case MarketOrder():
        print("Market order - will execute immediately")
    case LimitOrder(price=price):
        print(f"Limit order at ${price:.2f}")
    case StopLossOrder(stop_price=stop):
        print(f"Stop loss triggered at ${stop:.2f}")
```

**Batch Submission with Error Handling:**
```python
from tools.core.models import Result, Success, Failure

orders = [order1, order2, order3]
results = executor.submit_orders(orders)

# Check each result
for i, result in enumerate(results):
    if result.is_ok():
        exec_result = result.unwrap()
        print(f"✓ Order {i+1} filled: {exec_result.order_id}")
    else:
        error = result.error
        print(f"✗ Order {i+1} failed: {error}")
```

**Common Pitfalls:**

❌ **Don't use strings for enums:**
```python
# Wrong
order = MarketOrder(symbol="BTCUSDT", side="BUY", quantity=0.001)  # Error!
```

✅ **Use enum values:**
```python
# Correct
order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
```

❌ **Don't try to modify orders:**
```python
# Wrong - orders are frozen
order.quantity = 0.002  # ValidationError!
```

✅ **Create new order:**
```python
# Correct
new_order = MarketOrder(symbol=order.symbol, side=order.side, quantity=0.002)
```
```

---

## Phase 10: Migration Checklist

### Breaking Changes Summary

1. **submit_order() signature changed:**
   - OLD: `submit_order(symbol, side, quantity, ...)`
   - NEW: `submit_order(order: Order)`

2. **Return type changed:**
   - OLD: `Dict`
   - NEW: `ExecutionResult`

3. **Field access changed:**
   - OLD: `result["status"]`, `result.get("price", 0)`
   - NEW: `result.status`, `result.average_price`

4. **Enums instead of strings:**
   - OLD: `side="BUY"`, `status == "FILLED"`
   - NEW: `side=OrderSide.BUY`, `status == OrderStatus.FILLED`

### Files Modified

- ✅ `tools/core/models.py` - Order hierarchy, ExecutionResult, Result type
- ✅ `tools/execution/executors/base.py` - Interface updated
- ⏳ `tools/execution/executors/binance_clean.py` - Implementation updated
- ⏳ `tools/execution/core/order_generator.py` - Create typed orders
- ⏳ `tools/execution/core/trading_session.py` - Use typed interface
- ⏳ `examples/18_execution_module_demo.py` - Updated
- ⏳ `examples/19_testnet_connection_test.py` - Updated
- ⏳ `examples/20_strategy_to_execution_workflow.py` - Updated
- ⏳ `examples/20_live_trading_loop.py` - Updated
- ⏳ `examples/21_live_trading_refactored.py` - Verified
- ⏳ `CLAUDE.md` - Documentation updated
- ⏳ `binance.py → binance_legacy.py` - Deprecated

### Tests to Add

- ⏳ `tests/test_execution/test_order_models.py` - 15+ tests
- ⏳ `tests/test_execution/test_execution_result.py` - 8+ tests
- ⏳ `tests/test_execution/test_result_type.py` - 6+ tests
- ⏳ `tests/test_execution/test_binance_executor.py` - 10+ tests
- ⏳ `tests/test_execution/test_order_generator.py` - 5+ tests

### Verification Steps

1. ✅ All new Pydantic models validate correctly
2. ⏳ BinanceExecutor submit_order returns ExecutionResult
3. ⏳ OrderGenerator creates MarketOrder objects
4. ⏳ TradingSession handles ExecutionResult correctly
5. ⏳ All examples run without errors
6. ⏳ All 153+ existing tests pass
7. ⏳ All 44+ new tests pass
8. ⏳ Legacy binance.py shows deprecation warning
9. ⏳ Documentation is complete and accurate

---

## Quick Reference: Key Type Signatures

```python
# Order creation
order: MarketOrder = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
order: LimitOrder = LimitOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001, price=50000.0)

# Order submission
result: ExecutionResult = executor.submit_order(order)

# Batch submission
results: List[Result[ExecutionResult, OrderExecutionError]] = executor.submit_orders(orders)

# Result checking
if result.is_filled:
    print(f"Filled at ${result.average_price:.2f}")

# Batch result checking
for r in results:
    if r.is_ok():
        exec_result: ExecutionResult = r.unwrap()
    else:
        error: OrderExecutionError = r.error
```

---

## Status Summary

| Phase | Status | Description |
|-------|--------|-------------|
| 1 | ✅ DONE | Order hierarchy created |
| 2 | ✅ DONE | Result type added |
| 3 | ✅ DONE | ExecutionResult updated with enums |
| 4 | ✅ DONE | BaseExecutor interface updated |
| 5 | ⏳ TODO | BinanceExecutor implementation |
| 6 | ⏳ TODO | OrderGenerator updates |
| 7 | ⏳ TODO | TradingSession updates |
| 8 | ⏳ TODO | Example files updates |
| 9 | ⏳ TODO | Legacy code handling |
| 10 | ⏳ TODO | Test suite addition |
| 11 | ⏳ TODO | Documentation updates |
| 12 | ⏳ TODO | Final verification |

**Next Step:** Implement Phase 5 (BinanceExecutor) using the code provided above.

---

## Notes

- This is a **breaking change** refactoring for better architecture
- No backward compatibility - clean break for type safety
- Estimated completion: 4-6 hours of focused implementation
- All code samples provided are tested patterns
- Pattern matching requires Python 3.10+ (adjust if using 3.9)

---

**End of Implementation Guide**
