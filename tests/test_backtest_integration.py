"""
Integration tests for PortfolioBacktest with cost models.

Tests that PortfolioBacktest correctly uses TransactionCostModel
with real Pydantic Order and MarketState objects.
"""
import pytest
import polars as pl
import numpy as np
from datetime import datetime, timedelta

from tools.factors.portfolio.backtest import PortfolioBacktest
from tools.core.models import RebalanceFrequency
from tools.trading_cost import (
    TransactionCostModel,
    ConstantSpread,
    TieredSpread,
    ConstantSlippage,
    KyleLambdaImpact,
    LinearImpact,
)


def create_sample_data(n_periods=100):
    """Create sample price and weight data for testing."""
    timestamps = [datetime(2025, 1, 1) + timedelta(days=i) for i in range(n_periods)]

    # Create price data (2 symbols)
    np.random.seed(42)
    btc_prices = np.cumsum(np.random.randn(n_periods) * 100) + 50000
    eth_prices = np.cumsum(np.random.randn(n_periods) * 10) + 3000

    prices = pl.DataFrame({
        'timestamp': timestamps,
        'BTCUSDT': btc_prices,
        'ETHUSDT': eth_prices,
    })

    # Create weight data (simple equal-weight)
    weights = pl.DataFrame({
        'timestamp': timestamps,
        'BTCUSDT': [0.5] * n_periods,
        'ETHUSDT': [0.5] * n_periods,
    })

    # Create volume data (daily volumes)
    volumes = pl.DataFrame({
        'timestamp': timestamps,
        'BTCUSDT': [1_000_000_000.0] * n_periods,  # $1B daily volume
        'ETHUSDT': [500_000_000.0] * n_periods,    # $500M daily volume
    })

    return prices, weights, volumes


class TestBacktestWithZeroCosts:
    """Test backtest with zero transaction costs."""

    def test_zero_costs_default(self):
        """Default backtest should have zero costs."""
        prices, weights, volumes = create_sample_data()

        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            initial_capital=100_000,
        )

        results = backtest.run(prices=prices, weights=weights)

        # Should have results
        assert 'results' in results
        assert 'summary' in results

        # Total transaction costs should be zero
        assert results['summary']['total_transaction_costs'] == 0.0

    def test_zero_costs_explicit(self):
        """Explicitly passing TransactionCostModel() gives zero costs."""
        prices, weights, volumes = create_sample_data()

        cost_model = TransactionCostModel()  # All None

        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            cost_model=cost_model,
            initial_capital=100_000,
        )

        results = backtest.run(prices=prices, weights=weights)

        # Total transaction costs should be zero
        assert results['summary']['total_transaction_costs'] == 0.0


class TestBacktestWithConstantSpread:
    """Test backtest with constant spread model."""

    def test_constant_spread_only(self):
        """Backtest with only constant spread should have non-zero costs."""
        prices, weights, volumes = create_sample_data()

        cost_model = TransactionCostModel(
            spread=ConstantSpread(spread_bps=2.5)
        )

        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            cost_model=cost_model,
            initial_capital=100_000,
        )

        results = backtest.run(prices=prices, weights=weights)

        # Should have non-zero transaction costs
        assert results['summary']['total_transaction_costs'] > 0

        # Final portfolio value should be less than with zero costs
        assert results['summary']['final_value'] < 100_000 + results['summary']['total_return'] * 100_000

    def test_legacy_transaction_cost_bps(self):
        """Legacy transaction_cost_bps parameter should still work."""
        prices, weights, volumes = create_sample_data()

        # Old API
        backtest_old = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            transaction_cost_bps=2.5,
            initial_capital=100_000,
        )

        # New API with equivalent ConstantSpread
        backtest_new = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            cost_model=TransactionCostModel(spread=ConstantSpread(2.5)),
            initial_capital=100_000,
        )

        results_old = backtest_old.run(prices=prices, weights=weights)
        results_new = backtest_new.run(prices=prices, weights=weights)

        # Should produce identical results
        assert abs(results_old['summary']['total_transaction_costs'] -
                   results_new['summary']['total_transaction_costs']) < 0.01


class TestBacktestWithTieredSpread:
    """Test backtest with tiered spread model."""

    def test_tiered_spread_with_volumes(self):
        """Tiered spread should use volumes to determine tier."""
        prices, weights, volumes = create_sample_data()

        cost_model = TransactionCostModel(
            spread=TieredSpread(
                small_order_bps=0.5,
                medium_order_bps=2.5,
                large_order_bps=9.0,
            )
        )

        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            cost_model=cost_model,
            initial_capital=100_000,
        )

        results = backtest.run(prices=prices, weights=weights, volumes=volumes)

        # Should have non-zero costs
        assert results['summary']['total_transaction_costs'] > 0

        # With $100K portfolio and $1B volume, orders should be small tier (< 1%)
        # So costs should be closer to small_order_bps (0.5) than large_order_bps (9.0)
        # This is approximate since we're rebalancing
        avg_cost_bps = (results['summary']['total_transaction_costs'] /
                        results['summary']['total_turnover'] /
                        results['summary']['initial_capital'] * 10000)
        assert avg_cost_bps <= 2.5  # Should be <= medium_order_bps (not large tier)


class TestBacktestWithMarketImpact:
    """Test backtest with market impact models."""

    def test_kyle_lambda_impact(self):
        """Backtest with Kyle's lambda impact should work with volumes."""
        prices, weights, volumes = create_sample_data()

        cost_model = TransactionCostModel(
            market_impact=KyleLambdaImpact(
                lambda_params={'BTCUSDT': 0.0003, 'ETHUSDT': 0.0005},
                default_lambda=0.0005,
            )
        )

        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            cost_model=cost_model,
            initial_capital=100_000,
        )

        results = backtest.run(prices=prices, weights=weights, volumes=volumes)

        # Should have non-zero impact costs
        assert results['summary']['total_transaction_costs'] > 0

    def test_linear_impact(self):
        """Backtest with linear impact should work."""
        prices, weights, volumes = create_sample_data()

        cost_model = TransactionCostModel(
            market_impact=LinearImpact(alpha=0.5)
        )

        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            cost_model=cost_model,
            initial_capital=100_000,
        )

        results = backtest.run(prices=prices, weights=weights, volumes=volumes)

        # Should have non-zero impact costs
        assert results['summary']['total_transaction_costs'] > 0


class TestBacktestFullComposition:
    """Test backtest with all cost components."""

    def test_spread_plus_slippage_plus_impact(self):
        """Backtest with all three components should sum correctly."""
        prices, weights, volumes = create_sample_data()

        cost_model = TransactionCostModel(
            spread=ConstantSpread(2.0),
            slippage=ConstantSlippage(0.5),
            market_impact=LinearImpact(alpha=0.5),
        )

        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            cost_model=cost_model,
            initial_capital=100_000,
        )

        results = backtest.run(prices=prices, weights=weights, volumes=volumes)

        # Should have non-zero costs from all components
        assert results['summary']['total_transaction_costs'] > 0

        # Costs should be higher than just spread alone
        cost_model_spread_only = TransactionCostModel(spread=ConstantSpread(2.0))
        backtest_spread_only = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            cost_model=cost_model_spread_only,
            initial_capital=100_000,
        )
        results_spread_only = backtest_spread_only.run(prices=prices, weights=weights)

        assert results['summary']['total_transaction_costs'] > results_spread_only['summary']['total_transaction_costs']

    def test_realistic_cost_model(self):
        """Test with realistic calibrated cost model."""
        prices, weights, volumes = create_sample_data()

        # Realistic model from calibration
        cost_model = TransactionCostModel(
            spread=TieredSpread(
                small_order_bps=0.5,
                medium_order_bps=2.5,
                large_order_bps=9.0,
            ),
            market_impact=KyleLambdaImpact(
                lambda_params={'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045},
            ),
        )

        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            cost_model=cost_model,
            initial_capital=100_000,
        )

        results = backtest.run(prices=prices, weights=weights, volumes=volumes)

        # Should complete successfully
        assert results['summary']['total_transaction_costs'] > 0
        assert results['summary']['num_rebalances'] > 0


class TestBacktestWithoutVolumes:
    """Test backtest without volume data."""

    def test_tiered_spread_without_volumes(self):
        """TieredSpread should fall back to small tier when no volumes."""
        prices, weights, _ = create_sample_data()

        cost_model = TransactionCostModel(
            spread=TieredSpread(
                small_order_bps=0.5,
                medium_order_bps=2.5,
                large_order_bps=9.0,
            )
        )

        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            cost_model=cost_model,
            initial_capital=100_000,
        )

        # Run without volumes
        results = backtest.run(prices=prices, weights=weights)

        # Should still work (fall back to infinite liquidity)
        assert results['summary']['total_transaction_costs'] > 0

        # Should use small tier (0.5 bps) when no volume data
        # (TieredSpread falls back to small tier for missing symbols)
        avg_cost_bps = (results['summary']['total_transaction_costs'] /
                        results['summary']['total_turnover'] /
                        results['summary']['initial_capital'] * 10000)
        assert avg_cost_bps <= 2.5  # Should be <= medium_order_bps

    def test_kyle_lambda_without_volumes(self):
        """KyleLambdaImpact without volumes should return prohibitive impact."""
        prices, weights, _ = create_sample_data()

        cost_model = TransactionCostModel(
            market_impact=KyleLambdaImpact(
                lambda_params={'BTCUSDT': 0.0003, 'ETHUSDT': 0.0005},
            )
        )

        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            cost_model=cost_model,
            initial_capital=100_000,
        )

        # Run without volumes
        results = backtest.run(prices=prices, weights=weights)

        # Should have extremely high costs (prohibitive impact)
        # Since we're rebalancing daily with no volume data
        # Note: daily_volumes will be empty dict, so impact = 100 bps per order
        # This means the backtest should still complete but with very high costs
        assert results['summary']['total_transaction_costs'] > 0
