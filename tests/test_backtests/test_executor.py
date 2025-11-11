"""
Tests for SimulatedExecutor.

Covers order execution, cash updates, transaction cost tracking,
and portfolio state transitions.
"""

import pytest
from datetime import datetime
from tools.backtests.executor import SimulatedExecutor
from tools.portfolio import PortfolioManager
from tools.core.models import MarketOrder, OrderSide


class TestSimulatedExecutorBuyOrders:
    """Test buy order execution and cash deduction."""

    def test_buy_order_deducts_cash_and_updates_position(self):
        """Buy order deducts (quantity * price + cost) from cash and updates position."""
        # Setup
        portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT"])
        executor = SimulatedExecutor(cost_bps=10.0)

        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.1)
        prices = {"BTCUSDT": 50000}
        timestamp = datetime(2025, 1, 1, 12, 0, 0)

        # Execute
        result = executor.execute([order], portfolio, prices, timestamp)

        # Assert cash deduction
        # Cost = (10 / 10000) * 0.1 * 50000 = 5.0
        # Cash deducted = (0.1 * 50000) + 5.0 = 5005.0
        # Remaining cash = 10000 - 5005 = 4995.0
        assert portfolio.cash == pytest.approx(4995.0)

        # Assert position updated
        assert portfolio.positions["BTCUSDT"] == pytest.approx(0.1)

        # Assert execution metrics
        assert result["total_costs"] == pytest.approx(5.0)
        assert result["volume_traded"] == pytest.approx(5000.0)

    def test_buy_order_with_different_cost_bps(self):
        """Transaction cost scales with cost_bps parameter."""
        # Setup
        portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT"])
        executor = SimulatedExecutor(cost_bps=20.0)  # 20 bps (higher cost)

        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.1)
        prices = {"BTCUSDT": 50000}
        timestamp = datetime(2025, 1, 1, 12, 0, 0)

        # Execute
        result = executor.execute([order], portfolio, prices, timestamp)

        # Assert
        # Cost = (20 / 10000) * 0.1 * 50000 = 10.0
        # Cash deducted = 5000 + 10 = 5010
        assert portfolio.cash == pytest.approx(4990.0)
        assert result["total_costs"] == pytest.approx(10.0)

    def test_buy_multiple_symbols(self):
        """Multiple buy orders execute correctly."""
        # Setup
        portfolio = PortfolioManager(
            initial_cash=10000,
            symbols=["BTCUSDT", "ETHUSDT"]
        )
        executor = SimulatedExecutor(cost_bps=10.0)

        orders = [
            MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.05),
            MarketOrder(symbol="ETHUSDT", side=OrderSide.BUY, quantity=1.0),
        ]
        prices = {"BTCUSDT": 50000, "ETHUSDT": 3000}
        timestamp = datetime(2025, 1, 1, 12, 0, 0)

        # Execute
        result = executor.execute(orders, portfolio, prices, timestamp)

        # Assert positions
        assert portfolio.positions["BTCUSDT"] == pytest.approx(0.05)
        assert portfolio.positions["ETHUSDT"] == pytest.approx(1.0)

        # Assert costs
        # BTC cost: (10/10000) * 0.05 * 50000 = 2.5
        # ETH cost: (10/10000) * 1.0 * 3000 = 3.0
        # Total cost: 2.5 + 3.0 = 5.5
        assert result["total_costs"] == pytest.approx(5.5)

        # Assert cash
        # BTC: 0.05 * 50000 + 2.5 = 2502.5
        # ETH: 1.0 * 3000 + 3.0 = 3003.0
        # Total: 2502.5 + 3003.0 = 5505.5
        # Remaining: 10000 - 5505.5 = 4494.5
        assert portfolio.cash == pytest.approx(4494.5)


class TestSimulatedExecutorSellOrders:
    """Test sell order execution and cash addition."""

    def test_sell_order_adds_cash_and_clears_position(self):
        """Sell order adds (quantity * price - cost) to cash and clears position."""
        # Setup: portfolio with existing position
        portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT"])
        portfolio.update_position("BTCUSDT", 0.1)
        portfolio.cash = 5000  # After buying

        executor = SimulatedExecutor(cost_bps=10.0)

        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.SELL, quantity=0.1)
        prices = {"BTCUSDT": 55000}
        timestamp = datetime(2025, 1, 1, 13, 0, 0)

        # Execute
        result = executor.execute([order], portfolio, prices, timestamp)

        # Assert cash addition
        # Cost = (10 / 10000) * 0.1 * 55000 = 5.5
        # Cash added = (0.1 * 55000) - 5.5 = 5494.5
        # New cash = 5000 + 5494.5 = 10494.5
        assert portfolio.cash == pytest.approx(10494.5)

        # Assert position cleared
        assert portfolio.positions["BTCUSDT"] == pytest.approx(0.0)

        # Assert execution metrics
        assert result["total_costs"] == pytest.approx(5.5)
        assert result["volume_traded"] == pytest.approx(5500.0)

    def test_sell_at_loss(self):
        """Selling at lower price reduces cash (after costs)."""
        # Setup
        portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT"])
        portfolio.update_position("BTCUSDT", 0.1)
        portfolio.cash = 5000  # After buying at 50000

        executor = SimulatedExecutor(cost_bps=10.0)

        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.SELL, quantity=0.1)
        prices = {"BTCUSDT": 45000}  # Price decreased
        timestamp = datetime(2025, 1, 1, 13, 0, 0)

        # Execute
        result = executor.execute([order], portfolio, prices, timestamp)

        # Assert
        # Cost = (10 / 10000) * 0.1 * 45000 = 4.5
        # Cash added = (0.1 * 45000) - 4.5 = 4495.5
        # New cash = 5000 + 4495.5 = 9495.5
        assert portfolio.cash == pytest.approx(9495.5)
        assert portfolio.positions["BTCUSDT"] == pytest.approx(0.0)


class TestSimulatedExecutorTurnoverCalculation:
    """Test turnover calculation: volume_traded / portfolio_value."""

    def test_turnover_single_order(self):
        """Turnover = volume_traded / portfolio_value."""
        # Setup
        portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT"])
        executor = SimulatedExecutor(cost_bps=10.0)

        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.1)
        prices = {"BTCUSDT": 50000}
        timestamp = datetime(2025, 1, 1, 12, 0, 0)

        # Portfolio value before = 10000 (all cash)
        # Volume traded = 0.1 * 50000 = 5000
        # Expected turnover = 5000 / 10000 = 0.5 (50%)

        # Execute
        result = executor.execute([order], portfolio, prices, timestamp)

        # Assert
        assert result["turnover"] == pytest.approx(0.5)

    def test_turnover_multiple_orders(self):
        """Turnover aggregates across multiple orders."""
        # Setup
        portfolio = PortfolioManager(
            initial_cash=10000,
            symbols=["BTCUSDT", "ETHUSDT"]
        )
        executor = SimulatedExecutor(cost_bps=10.0)

        orders = [
            MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.05),
            MarketOrder(symbol="ETHUSDT", side=OrderSide.BUY, quantity=1.0),
        ]
        prices = {"BTCUSDT": 50000, "ETHUSDT": 3000}
        timestamp = datetime(2025, 1, 1, 12, 0, 0)

        # Portfolio value = 10000
        # Volume: BTC = 2500, ETH = 3000, Total = 5500
        # Turnover = 5500 / 10000 = 0.55 (55%)

        # Execute
        result = executor.execute(orders, portfolio, prices, timestamp)

        # Assert
        assert result["volume_traded"] == pytest.approx(5500.0)
        assert result["turnover"] == pytest.approx(0.55)

    def test_turnover_with_existing_positions(self):
        """Turnover calculated against portfolio value (cash + positions)."""
        # Setup: portfolio with existing position
        portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT"])
        portfolio.update_position("BTCUSDT", 0.1)
        portfolio.cash = 5000

        executor = SimulatedExecutor(cost_bps=10.0)

        # Rebalance: sell half the position
        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.SELL, quantity=0.05)
        prices = {"BTCUSDT": 50000}
        timestamp = datetime(2025, 1, 1, 13, 0, 0)

        # Portfolio value = 5000 (cash) + (0.1 * 50000) = 10000
        # Volume = 0.05 * 50000 = 2500
        # Turnover = 2500 / 10000 = 0.25 (25%)

        # Execute
        result = executor.execute([order], portfolio, prices, timestamp)

        # Assert
        assert result["turnover"] == pytest.approx(0.25)


class TestSimulatedExecutorEdgeCases:
    """Test edge cases and error handling."""

    def test_invalid_price_skips_order(self):
        """Order with invalid price (≤0) is skipped with warning."""
        # Setup
        portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT"])
        executor = SimulatedExecutor(cost_bps=10.0)

        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.1)
        prices = {"BTCUSDT": 0.0}  # Invalid price
        timestamp = datetime(2025, 1, 1, 12, 0, 0)

        # Execute (should log warning and skip)
        result = executor.execute([order], portfolio, prices, timestamp)

        # Assert: no changes
        assert portfolio.cash == pytest.approx(10000.0)
        assert portfolio.positions["BTCUSDT"] == pytest.approx(0.0)
        assert result["total_costs"] == pytest.approx(0.0)

    def test_empty_order_list(self):
        """Empty order list returns zero metrics."""
        # Setup
        portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT"])
        executor = SimulatedExecutor(cost_bps=10.0)

        prices = {"BTCUSDT": 50000}
        timestamp = datetime(2025, 1, 1, 12, 0, 0)

        # Execute
        result = executor.execute([], portfolio, prices, timestamp)

        # Assert
        assert result["total_costs"] == pytest.approx(0.0)
        assert result["turnover"] == pytest.approx(0.0)
        assert result["volume_traded"] == pytest.approx(0.0)


class TestSimulatedExecutorPnLTracking:
    """Test that executor enables correct PnL tracking through portfolio state."""

    def test_buy_sell_cycle_pnl(self):
        """Buy at 50K, sell at 55K → portfolio gain after costs."""
        # Setup
        portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT"])
        executor = SimulatedExecutor(cost_bps=10.0)
        timestamp = datetime(2025, 1, 1, 12, 0, 0)

        # Step 1: Buy 0.1 BTC @ 50000
        buy_order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.1)
        prices_buy = {"BTCUSDT": 50000}
        executor.execute([buy_order], portfolio, prices_buy, timestamp)

        # State after buy
        buy_cost = 5.0
        cash_after_buy = 10000 - (5000 + buy_cost)
        assert portfolio.cash == pytest.approx(cash_after_buy)
        assert portfolio.positions["BTCUSDT"] == pytest.approx(0.1)

        # Portfolio value @ 50000 = 4995 + 5000 = 9995 (lost $5 to commission)

        # Step 2: Sell 0.1 BTC @ 55000
        sell_order = MarketOrder(symbol="BTCUSDT", side=OrderSide.SELL, quantity=0.1)
        prices_sell = {"BTCUSDT": 55000}
        executor.execute([sell_order], portfolio, prices_sell, timestamp)

        # State after sell
        sell_cost = 5.5
        proceeds = 5500 - sell_cost
        final_cash = cash_after_buy + proceeds

        # Expected: 4995 + 5494.5 = 10489.5
        assert portfolio.cash == pytest.approx(10489.5)
        assert portfolio.positions["BTCUSDT"] == pytest.approx(0.0)

        # Net PnL = 10489.5 - 10000 = 489.5
        # Gross profit = 500, Costs = 10.5, Net = 489.5 ✓

    def test_portfolio_value_tracks_price_changes(self):
        """Portfolio value reflects current prices (for unrealized PnL)."""
        # Setup
        portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT"])
        executor = SimulatedExecutor(cost_bps=10.0)
        timestamp = datetime(2025, 1, 1, 12, 0, 0)

        # Buy 0.1 BTC @ 50000
        buy_order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.1)
        prices_buy = {"BTCUSDT": 50000}
        executor.execute([buy_order], portfolio, prices_buy, timestamp)

        # Portfolio value at different prices
        value_at_50k = portfolio.value({"BTCUSDT": 50000})
        value_at_55k = portfolio.value({"BTCUSDT": 55000})
        value_at_45k = portfolio.value({"BTCUSDT": 45000})

        # Assert values change with price
        # At 50K: 4995 + 5000 = 9995
        # At 55K: 4995 + 5500 = 10495
        # At 45K: 4995 + 4500 = 9495
        assert value_at_50k == pytest.approx(9995.0)
        assert value_at_55k == pytest.approx(10495.0)
        assert value_at_45k == pytest.approx(9495.0)

        # Unrealized PnL at 55K = 10495 - 10000 = 495
        # (Gain of 500 from price increase - 5 commission)
