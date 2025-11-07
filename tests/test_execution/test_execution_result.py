"""Tests for ExecutionResult model."""

import pytest
from datetime import datetime
from tools.orders import ExecutionResult, OrderSide, OrderType, OrderStatus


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

    def test_fill_percentage_with_zero_total(self):
        """fill_percentage handles zero total quantity."""
        result = ExecutionResult(
            order_id="12345",
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            status=OrderStatus.REJECTED,
            filled_quantity=0.0,
            average_price=0.0,
            commission=0.0,
            timestamp=datetime.now(),
            total_quantity=0.0,
            remaining_quantity=0.0
        )

        assert result.fill_percentage == 0.0
