"""
Tests for PortfolioMetrics class.

Validates metrics computation logic separation from data models and state tracking.
"""

import pytest
from tools.portfolio import PortfolioManager
from tools.metrics.portfolio import PortfolioMetrics
from tools.core.models import PortfolioStats, PositionStats


class TestPortfolioMetricsBasic:
    """Test basic PortfolioMetrics functionality."""

    def test_compute_stats_returns_pydantic_model(self):
        """PortfolioMetrics should return PortfolioStats Pydantic model."""
        portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        stats = PortfolioMetrics.compute_stats(portfolio)

        assert isinstance(stats, PortfolioStats)

    def test_compute_stats_initial_state(self):
        """Stats should reflect initial portfolio state (no trades)."""
        portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        stats = PortfolioMetrics.compute_stats(portfolio)

        assert stats.initial_balance == 10000
        assert stats.cash_balance == 10000
        assert stats.position_value == 0
        assert stats.total_value == 10000
        assert stats.realized_pnl == 0
        assert stats.unrealized_pnl == 0
        assert stats.total_pnl == 0
        assert stats.returns == 0
        assert stats.drawdown == 0
        assert stats.total_commission == 0
        assert stats.total_trades == 0
        assert stats.active_positions == 0
        assert len(stats.positions) == 0

    def test_stats_model_is_frozen(self):
        """PortfolioStats should be immutable (frozen)."""
        portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        stats = PortfolioMetrics.compute_stats(portfolio)

        with pytest.raises(Exception):  # Pydantic raises ValidationError
            stats.total_value = 20000


class TestPortfolioMetricsAfterTrade:
    """Test metrics after recording trades."""

    def test_compute_stats_after_buy(self):
        """Stats should reflect buy trade."""
        portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        portfolio.record_trade("BTCUSDT", "BUY", 0.1, 50000, commission=5.0)
        portfolio.update_prices({"BTCUSDT": 50000})

        stats = PortfolioMetrics.compute_stats(portfolio)

        assert stats.cash_balance == 10000 - 5000 - 5  # Paid for position + commission
        assert stats.position_value == 5000  # 0.1 * 50000
        assert stats.total_value == 10000 - 5  # Initial - commission
        assert stats.total_commission == 5
        assert stats.total_trades == 1
        assert stats.active_positions == 1
        assert "BTCUSDT" in stats.positions

    def test_compute_stats_after_price_increase(self):
        """Stats should show unrealized PnL after price increase."""
        portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        portfolio.record_trade("BTCUSDT", "BUY", 0.1, 50000, commission=5.0)
        portfolio.update_prices({"BTCUSDT": 55000})

        stats = PortfolioMetrics.compute_stats(portfolio)

        expected_unrealized_pnl = (55000 - 50000) * 0.1  # Price gain * quantity
        assert stats.unrealized_pnl == expected_unrealized_pnl
        assert stats.realized_pnl == 0  # Haven't sold yet
        assert stats.total_pnl == expected_unrealized_pnl
        assert stats.position_value == 5500  # 0.1 * 55000
        assert stats.total_value == stats.cash_balance + stats.position_value

    def test_compute_stats_returns_calculation(self):
        """Returns should be calculated correctly."""
        portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        portfolio.record_trade("BTCUSDT", "BUY", 0.1, 50000, commission=5.0)
        portfolio.update_prices({"BTCUSDT": 55000})

        stats = PortfolioMetrics.compute_stats(portfolio)

        # Total value = 4995 (cash) + 5500 (position) = 10495
        # Returns = (10495 - 10000) / 10000 = 0.0495 (4.95%)
        expected_returns = (stats.total_value - 10000) / 10000
        assert stats.returns == pytest.approx(expected_returns)
        assert stats.total_return_pct == pytest.approx(expected_returns * 100)

    def test_compute_stats_drawdown_calculation(self):
        """Drawdown should be calculated from initial balance."""
        portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        portfolio.record_trade("BTCUSDT", "BUY", 0.1, 50000, commission=5.0)
        portfolio.update_prices({"BTCUSDT": 40000})  # Price drops

        stats = PortfolioMetrics.compute_stats(portfolio)

        # Loss from price drop and commission
        expected_drawdown = (10000 - stats.total_value) / 10000
        assert stats.drawdown == pytest.approx(expected_drawdown)
        assert stats.drawdown > 0  # Should be positive (loss)


class TestPortfolioMetricsPositionStats:
    """Test PositionStats nested model."""

    def test_position_stats_structure(self):
        """Position stats should be PositionStats Pydantic models."""
        portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        portfolio.record_trade("BTCUSDT", "BUY", 0.1, 50000, commission=5.0)
        portfolio.update_prices({"BTCUSDT": 55000})

        stats = PortfolioMetrics.compute_stats(portfolio)

        assert "BTCUSDT" in stats.positions
        pos_stats = stats.positions["BTCUSDT"]
        assert isinstance(pos_stats, PositionStats)

    def test_position_stats_fields(self):
        """Position stats should contain all required fields."""
        portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        portfolio.record_trade("BTCUSDT", "BUY", 0.1, 50000, commission=5.0)
        portfolio.update_prices({"BTCUSDT": 55000})

        stats = PortfolioMetrics.compute_stats(portfolio)
        pos_stats = stats.positions["BTCUSDT"]

        assert pos_stats.quantity == 0.1
        assert pos_stats.entry_price == 50000
        assert pos_stats.current_price == 55000
        assert pos_stats.value == 5500
        assert pos_stats.unrealized_pnl == 500  # (55000 - 50000) * 0.1
        assert pos_stats.unrealized_pnl_pct == pytest.approx(0.1)  # 10% gain

    def test_position_stats_is_frozen(self):
        """PositionStats should be immutable."""
        portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        portfolio.record_trade("BTCUSDT", "BUY", 0.1, 50000, commission=5.0)

        stats = PortfolioMetrics.compute_stats(portfolio)
        pos_stats = stats.positions["BTCUSDT"]

        with pytest.raises(Exception):
            pos_stats.quantity = 0.2


class TestPortfolioMetricsMultipleSymbols:
    """Test metrics with multiple symbols."""

    def test_compute_stats_multiple_positions(self):
        """Stats should aggregate across multiple symbols."""
        portfolio = PortfolioManager(
            initial_balance=10000,
            symbols=["BTCUSDT", "ETHUSDT"]
        )

        portfolio.record_trade("BTCUSDT", "BUY", 0.1, 50000, commission=5.0)
        portfolio.record_trade("ETHUSDT", "BUY", 1.0, 3000, commission=3.0)
        portfolio.update_prices({"BTCUSDT": 55000, "ETHUSDT": 3200})

        stats = PortfolioMetrics.compute_stats(portfolio)

        assert stats.active_positions == 2
        assert len(stats.positions) == 2
        assert stats.position_value == 5500 + 3200  # BTC + ETH
        assert stats.unrealized_pnl == 500 + 200  # BTC gain + ETH gain

    def test_compute_stats_partial_positions(self):
        """Stats should only include active positions."""
        portfolio = PortfolioManager(
            initial_balance=10000,
            symbols=["BTCUSDT", "ETHUSDT"]
        )

        portfolio.record_trade("BTCUSDT", "BUY", 0.1, 50000, commission=5.0)
        # ETHUSDT has no position

        stats = PortfolioMetrics.compute_stats(portfolio)

        assert stats.active_positions == 1
        assert "BTCUSDT" in stats.positions
        assert "ETHUSDT" not in stats.positions


class TestPortfolioMetricsDelegation:
    """Test that PortfolioManager delegates to PortfolioMetrics."""

    def test_portfolio_get_stats_uses_metrics(self):
        """PortfolioManager.get_stats() should delegate to PortfolioMetrics."""
        portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        portfolio.record_trade("BTCUSDT", "BUY", 0.1, 50000, commission=5.0)

        stats = portfolio.get_stats()

        # Should return PortfolioStats model
        assert isinstance(stats, PortfolioStats)

        # Should have correct values
        assert stats.initial_balance == 10000
        assert stats.total_trades == 1
