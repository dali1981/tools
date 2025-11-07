"""Tests for OrderGenerator with asset-specific rounding."""

import pytest
from decimal import Decimal
from datetime import datetime
from tools.execution.core.order_generator import OrderGenerator
from tools.execution.core.symbol_info import SymbolInfo
from tools.core.models import PortfolioWeights
from tools.orders import OrderSide, MarketOrder


class MockPortfolio:
    """Mock PortfolioManager for testing."""

    def __init__(self, positions: dict = None):
        self.positions = positions or {}


class TestOrderGeneratorRounding:
    """Test OrderGenerator with asset-specific rounding."""

    def test_generate_orders_with_symbol_infos_buy(self):
        """BUY orders should be floored to stay under budget."""
        generator = OrderGenerator(min_notional=10.0)

        # Setup: target weight of 100% BTCUSDT
        weights = PortfolioWeights(
            weights={"BTCUSDT": 1.0},
            timestamp=datetime.now()
        )
        portfolio = MockPortfolio(positions={})
        prices = {"BTCUSDT": 67000.0}
        total_capital = 10000.0

        # SymbolInfo with 3 decimal precision
        symbol_infos = {
            "BTCUSDT": SymbolInfo(
                symbol="BTCUSDT",
                base_asset="BTC",
                quote_asset="USDT",
                step_size=Decimal("0.001"),
                min_qty=Decimal("0.001"),
                max_qty=Decimal("9000.0"),
                tick_size=Decimal("0.01"),
                min_notional=Decimal("10.0"),
                precision=3,
            )
        }

        # Generate orders
        orders = generator.generate_orders(
            target_weights=weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
            symbol_infos=symbol_infos,
        )

        # Should generate 1 BUY order
        assert len(orders) == 1
        order = orders[0]
        assert isinstance(order, MarketOrder)
        assert order.side == OrderSide.BUY
        assert order.symbol == "BTCUSDT"

        # Quantity should be floored (not rounded)
        # Target: 10000 / 67000 = 0.14925...
        # Floored to 3 decimals: 0.149
        assert order.quantity == 0.149

    def test_generate_orders_with_symbol_infos_sell(self):
        """SELL orders should be rounded normally."""
        generator = OrderGenerator(min_notional=10.0)

        # Setup: current position 0.14925 BTC, target 0%
        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.0},
            timestamp=datetime.now()
        )
        portfolio = MockPortfolio(positions={"BTCUSDT": {"quantity": 0.14925}})
        prices = {"BTCUSDT": 67000.0}
        total_capital = 10000.0

        # SymbolInfo with 3 decimal precision
        symbol_infos = {
            "BTCUSDT": SymbolInfo(
                symbol="BTCUSDT",
                base_asset="BTC",
                quote_asset="USDT",
                step_size=Decimal("0.001"),
                min_qty=Decimal("0.001"),
                max_qty=Decimal("9000.0"),
                tick_size=Decimal("0.01"),
                min_notional=Decimal("10.0"),
                precision=3,
            )
        }

        # Generate orders
        orders = generator.generate_orders(
            target_weights=weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
            symbol_infos=symbol_infos,
        )

        # Should generate 1 SELL order
        assert len(orders) == 1
        order = orders[0]
        assert isinstance(order, MarketOrder)
        assert order.side == OrderSide.SELL
        assert order.symbol == "BTCUSDT"

        # Quantity should be rounded normally (not floored)
        # Delta: 0 - 0.14925 = -0.14925
        # Rounded to 3 decimals: 0.149
        assert order.quantity == 0.149

    def test_generate_orders_without_symbol_infos_fallback(self):
        """Should use default 3 decimal precision when symbol_infos not provided."""
        generator = OrderGenerator(min_notional=10.0)

        # Setup: target weight of 100% BTCUSDT
        weights = PortfolioWeights(
            weights={"BTCUSDT": 1.0},
            timestamp=datetime.now()
        )
        portfolio = MockPortfolio(positions={})
        prices = {"BTCUSDT": 67000.0}
        total_capital = 10000.0

        # Generate orders WITHOUT symbol_infos
        orders = generator.generate_orders(
            target_weights=weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
            # symbol_infos=None (default)
        )

        # Should generate 1 BUY order with default rounding
        assert len(orders) == 1
        order = orders[0]
        assert order.side == OrderSide.BUY
        assert order.symbol == "BTCUSDT"

        # Quantity should be rounded to 3 decimals (default)
        # Target: 10000 / 67000 = 0.14925...
        # Rounded to 3 decimals: 0.149
        assert order.quantity == 0.149

    def test_generate_orders_missing_symbol_in_symbol_infos(self):
        """Should use default precision if symbol not in symbol_infos."""
        generator = OrderGenerator(min_notional=10.0)

        # Setup: target weight of 100% ETHUSDT
        weights = PortfolioWeights(
            weights={"ETHUSDT": 1.0},
            timestamp=datetime.now()
        )
        portfolio = MockPortfolio(positions={})
        prices = {"ETHUSDT": 3500.0}
        total_capital = 10000.0

        # SymbolInfo only for BTCUSDT (not ETHUSDT)
        symbol_infos = {
            "BTCUSDT": SymbolInfo(
                symbol="BTCUSDT",
                base_asset="BTC",
                quote_asset="USDT",
                step_size=Decimal("0.001"),
                min_qty=Decimal("0.001"),
                max_qty=Decimal("9000.0"),
                tick_size=Decimal("0.01"),
                min_notional=Decimal("10.0"),
                precision=3,
            )
        }

        # Generate orders
        orders = generator.generate_orders(
            target_weights=weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
            symbol_infos=symbol_infos,
        )

        # Should generate 1 BUY order with default rounding
        assert len(orders) == 1
        order = orders[0]
        assert order.side == OrderSide.BUY
        assert order.symbol == "ETHUSDT"

        # Quantity should be rounded to 3 decimals (default)
        # Target: 10000 / 3500 = 2.857142...
        # Rounded to 3 decimals: 2.857
        assert order.quantity == 2.857

    def test_generate_orders_multiple_symbols_mixed_sides(self):
        """Test multiple symbols with BUY and SELL orders."""
        generator = OrderGenerator(min_notional=10.0)

        # Setup: rebalance from 100% BTC to 50% BTC / 50% ETH
        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.5, "ETHUSDT": 0.5},
            timestamp=datetime.now()
        )
        portfolio = MockPortfolio(positions={"BTCUSDT": {"quantity": 0.149}})
        prices = {"BTCUSDT": 67000.0, "ETHUSDT": 3500.0}
        total_capital = 10000.0

        # SymbolInfo for both symbols
        symbol_infos = {
            "BTCUSDT": SymbolInfo(
                symbol="BTCUSDT",
                base_asset="BTC",
                quote_asset="USDT",
                step_size=Decimal("0.001"),
                min_qty=Decimal("0.001"),
                max_qty=Decimal("9000.0"),
                tick_size=Decimal("0.01"),
                min_notional=Decimal("10.0"),
                precision=3,
            ),
            "ETHUSDT": SymbolInfo(
                symbol="ETHUSDT",
                base_asset="ETH",
                quote_asset="USDT",
                step_size=Decimal("0.001"),
                min_qty=Decimal("0.001"),
                max_qty=Decimal("90000.0"),
                tick_size=Decimal("0.01"),
                min_notional=Decimal("10.0"),
                precision=3,
            ),
        }

        # Generate orders
        orders = generator.generate_orders(
            target_weights=weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
            symbol_infos=symbol_infos,
        )

        # Should generate 2 orders: SELL BTC, BUY ETH
        assert len(orders) == 2

        # Find each order
        btc_order = next(o for o in orders if o.symbol == "BTCUSDT")
        eth_order = next(o for o in orders if o.symbol == "ETHUSDT")

        # BTC: target 50% = $5000 / $67000 = 0.07462... BTC
        # Current: 0.149 BTC
        # Delta: -0.07438... → SELL, rounded to 0.074
        assert btc_order.side == OrderSide.SELL
        assert btc_order.quantity == 0.074

        # ETH: target 50% = $5000 / $3500 = 1.42857... ETH
        # Current: 0.0 ETH
        # Delta: +1.42857... → BUY, floored to 1.428
        assert eth_order.side == OrderSide.BUY
        assert eth_order.quantity == 1.428

    def test_generate_orders_different_precision(self):
        """Test with different precision values."""
        generator = OrderGenerator(min_notional=10.0)

        # Setup: target weight of 100% BTCUSDT
        weights = PortfolioWeights(
            weights={"BTCUSDT": 1.0},
            timestamp=datetime.now()
        )
        portfolio = MockPortfolio(positions={})
        prices = {"BTCUSDT": 67000.0}
        total_capital = 10000.0

        # SymbolInfo with 5 decimal precision
        symbol_infos = {
            "BTCUSDT": SymbolInfo(
                symbol="BTCUSDT",
                base_asset="BTC",
                quote_asset="USDT",
                step_size=Decimal("0.00001"),
                min_qty=Decimal("0.00001"),
                max_qty=Decimal("9000.0"),
                tick_size=Decimal("0.01"),
                min_notional=Decimal("10.0"),
                precision=5,
            )
        }

        # Generate orders
        orders = generator.generate_orders(
            target_weights=weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
            symbol_infos=symbol_infos,
        )

        # Should generate 1 BUY order
        assert len(orders) == 1
        order = orders[0]

        # Quantity should be floored to 5 decimals
        # Target: 10000 / 67000 = 0.149253731...
        # Floored to 5 decimals: 0.14925
        assert order.quantity == 0.14925


class TestOrderGeneratorEdgeCases:
    """Test edge cases for OrderGenerator."""

    def test_skip_order_below_min_notional(self):
        """Orders below min_notional should be skipped."""
        generator = OrderGenerator(min_notional=100.0)  # High min_notional

        # Setup: very small delta
        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.001},
            timestamp=datetime.now()
        )
        portfolio = MockPortfolio(positions={})
        prices = {"BTCUSDT": 67000.0}
        total_capital = 10000.0

        symbol_infos = {
            "BTCUSDT": SymbolInfo(
                symbol="BTCUSDT",
                base_asset="BTC",
                quote_asset="USDT",
                step_size=Decimal("0.001"),
                min_qty=Decimal("0.001"),
                max_qty=Decimal("9000.0"),
                tick_size=Decimal("0.01"),
                min_notional=Decimal("10.0"),
                precision=3,
            )
        }

        # Generate orders
        orders = generator.generate_orders(
            target_weights=weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
            symbol_infos=symbol_infos,
        )

        # Should skip order (delta value < min_notional)
        # Delta value: 0.001 * 10000 / 67000 * 67000 = $10 < $100
        assert len(orders) == 0

    def test_no_price_for_symbol(self):
        """Should skip symbols with no price."""
        generator = OrderGenerator(min_notional=10.0)

        # Setup: target weight but no price
        weights = PortfolioWeights(
            weights={"BTCUSDT": 1.0, "ETHUSDT": 0.0},
            timestamp=datetime.now()
        )
        portfolio = MockPortfolio(positions={})
        prices = {"BTCUSDT": 67000.0}  # No ETHUSDT price
        total_capital = 10000.0

        # Generate orders
        orders = generator.generate_orders(
            target_weights=weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
        )

        # Should only generate order for BTCUSDT
        assert len(orders) == 1
        assert orders[0].symbol == "BTCUSDT"

    def test_invalid_price(self):
        """Should skip symbols with invalid (zero/negative) price."""
        generator = OrderGenerator(min_notional=10.0)

        # Setup: target weight with invalid price
        weights = PortfolioWeights(
            weights={"BTCUSDT": 1.0},
            timestamp=datetime.now()
        )
        portfolio = MockPortfolio(positions={})
        prices = {"BTCUSDT": 0.0}  # Invalid price
        total_capital = 10000.0

        # Generate orders
        orders = generator.generate_orders(
            target_weights=weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
        )

        # Should skip order
        assert len(orders) == 0
