"""
Unit tests for portfolio performance metrics.

Tests the new PM-specific metrics:
- Cost efficiency metrics
- Gross vs net performance attribution
- Configurable annualization
- Fixed annualized return calculation
"""
import pytest
import polars as pl
import numpy as np

from tools.factors.portfolio import PerformanceMetrics


def create_sample_backtest_results(n_periods=100):
    """Create sample backtest results for testing."""
    np.random.seed(42)

    # Generate sample data
    returns = np.random.normal(0.001, 0.02, n_periods)  # Mean 0.1%, std 2%
    portfolio_values = np.cumprod(1 + returns) * 100000

    # Simulate turnover (higher at rebalances)
    turnover = np.where(
        np.random.rand(n_periods) > 0.7,  # 30% rebalance probability
        np.random.uniform(0.1, 0.5, n_periods),  # 10-50% turnover
        np.zeros(n_periods)  # No turnover
    )

    # Transaction costs = turnover * portfolio_value * bps / 10000
    transaction_costs = turnover * portfolio_values * 10 / 10000

    # Create DataFrame
    from datetime import datetime, timedelta

    timestamps = [datetime(2025, 1, 1) + timedelta(days=i) for i in range(n_periods)]

    return pl.DataFrame({
        'timestamp': timestamps,
        'period_return': returns,
        'portfolio_value': portfolio_values,
        'turnover': turnover,
        'transaction_costs': transaction_costs,
    })


class TestPerformanceMetrics:
    """Test suite for PerformanceMetrics class."""

    def test_initialization_default(self):
        """Test default initialization (crypto)."""
        metrics = PerformanceMetrics()
        assert metrics.asset_class == 'crypto'
        assert metrics.annualization_factors['1D'] == 365

    def test_initialization_equity(self):
        """Test equity asset class initialization."""
        metrics = PerformanceMetrics(asset_class='equity')
        assert metrics.asset_class == 'equity'
        assert metrics.annualization_factors['1D'] == 252

    def test_initialization_forex(self):
        """Test forex asset class initialization."""
        metrics = PerformanceMetrics(asset_class='forex')
        assert metrics.asset_class == 'forex'
        assert metrics.annualization_factors['1D'] == 260

    def test_compute_all_structure(self):
        """Test that compute_all returns correct structure."""
        metrics = PerformanceMetrics()
        results = create_sample_backtest_results()

        all_metrics = metrics.compute_all(results, frequency='1D')

        # Check main categories exist
        assert 'returns' in all_metrics
        assert 'risk' in all_metrics
        assert 'drawdown' in all_metrics
        assert 'transaction_costs' in all_metrics
        assert 'cost_efficiency' in all_metrics  # NEW
        assert 'gross_vs_net' in all_metrics  # NEW

    def test_cost_efficiency_metrics(self):
        """Test cost efficiency metrics calculation."""
        metrics = PerformanceMetrics()
        results = create_sample_backtest_results()

        all_metrics = metrics.compute_all(results, frequency='1D')
        cost_eff = all_metrics['cost_efficiency']

        # Check all expected metrics exist
        assert 'turnover_efficiency' in cost_eff
        assert 'gross_turnover_efficiency' in cost_eff
        assert 'cost_per_turnover_bps' in cost_eff
        assert 'avg_cost_per_rebalance' in cost_eff
        assert 'required_return_to_breakeven' in cost_eff
        assert 'cost_drag_pct' in cost_eff
        assert 'cost_drag_bps' in cost_eff
        assert 'annualized_cost_drag' in cost_eff

        # Basic sanity checks
        assert isinstance(cost_eff['turnover_efficiency'], (int, float))
        assert cost_eff['cost_per_turnover_bps'] >= 0  # Costs are non-negative

    def test_gross_vs_net_metrics(self):
        """Test gross vs net performance attribution."""
        metrics = PerformanceMetrics()
        results = create_sample_backtest_results()

        all_metrics = metrics.compute_all(results, frequency='1D')
        gvn = all_metrics['gross_vs_net']

        # Check all expected metrics exist
        assert 'gross_total_return' in gvn
        assert 'net_total_return' in gvn
        assert 'gross_annualized_return' in gvn
        assert 'net_annualized_return' in gvn
        assert 'gross_sharpe' in gvn
        assert 'net_sharpe' in gvn
        assert 'sharpe_cost_drag' in gvn
        assert 'gross_calmar' in gvn
        assert 'net_calmar' in gvn
        assert 'calmar_cost_drag' in gvn

        # Gross should be >= net (costs reduce returns)
        assert gvn['gross_total_return'] >= gvn['net_total_return']
        assert gvn['gross_annualized_return'] >= gvn['net_annualized_return']

    def test_annualized_return_calculation(self):
        """Test that annualized return uses geometric mean, not arithmetic."""
        from datetime import datetime
        metrics = PerformanceMetrics()

        # Create controlled data: +10% then -10% (net: -1%)
        returns = np.array([0.10, -0.10])
        # Portfolio values for the returns (same length)
        portfolio_values = np.array([110000, 99000])

        results = pl.DataFrame({
            'timestamp': [datetime(2025, 1, 1), datetime(2025, 1, 2)],
            'period_return': returns,
            'portfolio_value': portfolio_values,
            'turnover': [0.0, 0.0],
            'transaction_costs': [0.0, 0.0],
        })

        all_metrics = metrics.compute_all(results, frequency='1D')

        # Total return should be -1%
        total_return = all_metrics['returns']['total_return']
        assert abs(total_return - (-0.01)) < 1e-6  # -1%

        # Annualized return should use geometric mean, not arithmetic
        # With 2 periods and 365 day annualization: (1 - 0.01)^(365/2) - 1
        expected_annual = (1 + total_return) ** (365 / 2) - 1
        actual_annual = all_metrics['returns']['annualized_return']
        assert abs(actual_annual - expected_annual) < 1e-6

    def test_empty_data(self):
        """Test handling of empty data."""
        metrics = PerformanceMetrics()

        # Empty DataFrame
        results = pl.DataFrame({
            'timestamp': [],
            'period_return': [],
            'portfolio_value': [],
            'turnover': [],
            'transaction_costs': [],
        })

        # Should not raise, should return zeros
        all_metrics = metrics.compute_all(results, frequency='1D')

        assert all_metrics['returns']['total_return'] == 0.0
        assert all_metrics['cost_efficiency']['turnover_efficiency'] == 0.0

    def test_zero_transaction_costs(self):
        """Test behavior with zero transaction costs."""
        from datetime import datetime, timedelta
        metrics = PerformanceMetrics()

        # Create data with no costs
        n_periods = 50
        returns = np.random.normal(0.001, 0.01, n_periods)
        portfolio_values = np.cumprod(1 + returns) * 100000

        timestamps = [datetime(2025, 1, 1) + timedelta(days=i) for i in range(n_periods)]

        results = pl.DataFrame({
            'timestamp': timestamps,
            'period_return': returns,
            'portfolio_value': portfolio_values,
            'turnover': np.zeros(n_periods),
            'transaction_costs': np.zeros(n_periods),
        })

        all_metrics = metrics.compute_all(results, frequency='1D')

        # Gross and net should be identical
        gvn = all_metrics['gross_vs_net']
        assert abs(gvn['gross_total_return'] - gvn['net_total_return']) < 1e-10
        assert abs(gvn['sharpe_cost_drag']) < 1e-10

        # Cost drag should be zero
        cost_eff = all_metrics['cost_efficiency']
        assert cost_eff['cost_drag_pct'] == 0.0

    def test_different_frequencies(self):
        """Test that annualization works correctly for different frequencies."""
        results = create_sample_backtest_results()

        # Test each frequency
        for freq in ['1D', '1H', '5min', '1W']:
            metrics = PerformanceMetrics(asset_class='crypto')
            all_metrics = metrics.compute_all(results, frequency=freq)

            # Should not raise and should produce valid metrics
            assert 'annualized_return' in all_metrics['returns']
            assert 'annualized_volatility' in all_metrics['risk']
            assert not np.isnan(all_metrics['returns']['annualized_return'])


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v"])
