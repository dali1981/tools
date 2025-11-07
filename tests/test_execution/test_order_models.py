"""
Tests for Order type hierarchy.

Validates order creation, validation, and discriminated union pattern.
"""

import pytest
from pydantic import ValidationError
from tools.orders import MarketOrder, LimitOrder, StopLossOrder, StopLossLimitOrder, OrderSide, OrderType
from tools.orders.models import BaseOrder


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
        with pytest.raises((ValidationError, TypeError)):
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
        with pytest.raises((ValidationError, TypeError)):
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
