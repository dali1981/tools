"""
Tests for time-based backtest analysis.

Tests all analyzer classes (TimeOfDayAnalyzer, CalendarAnalyzer,
CustomWindowAnalyzer) and visualization utilities.
"""

import pytest
import polars as pl
import numpy as np
from datetime import datetime, timedelta

from tools.backtests.analysis import (
    TimeOfDayAnalyzer,
    CalendarAnalyzer,
    CustomWindowAnalyzer,
    AnalysisVisualizer,
)
from tools.backtests.models import BacktestPerformanceMetrics


# ============================================================================
# Test Fixtures
# ============================================================================


@pytest.fixture
def sample_backtest_results():
    """
    Create sample backtest results DataFrame with multiple hours and days.

    Simulates a week of hourly data with realistic returns.
    """
    # Generate timestamps: 1 week, hourly
    start_time = datetime(2024, 1, 1, 0, 0, 0)
    timestamps = [start_time + timedelta(hours=i) for i in range(168)]  # 7 days * 24 hours

    # Generate returns: vary by hour (to test hour-based analysis)
    # Hours 14-16 have higher returns (simulating good trading hours)
    returns = []
    for ts in timestamps:
        hour = ts.hour
        if 14 <= hour <= 16:
            base_return = 0.001  # 0.1% return
        elif 2 <= hour <= 4:
            base_return = -0.0005  # -0.05% return
        else:
            base_return = 0.0002  # 0.02% return

        # Add some noise
        returns.append(base_return + np.random.normal(0, 0.0001))

    # Generate cumulative portfolio values
    initial_value = 100000
    portfolio_values = [initial_value]
    for ret in returns:
        portfolio_values.append(portfolio_values[-1] * (1 + ret))

    # Remove last value to match returns length
    portfolio_values = portfolio_values[:-1]

    # Generate cumulative returns
    cumulative_returns = [(pv / initial_value - 1) for pv in portfolio_values]

    # Generate turnover and costs
    turnover = [0.1 if i % 24 == 0 else 0.02 for i in range(len(timestamps))]
    transaction_costs = [t * 0.001 * pv for t, pv in zip(turnover, portfolio_values)]

    # Create DataFrame with explicit schema
    df = pl.DataFrame({
        'timestamp': pl.Series(timestamps, dtype=pl.Datetime('ms')),
        'portfolio_value': pl.Series(portfolio_values, dtype=pl.Float64),
        'period_return': pl.Series(returns, dtype=pl.Float64),
        'cumulative_return': pl.Series(cumulative_returns, dtype=pl.Float64),
        'turnover': pl.Series(turnover, dtype=pl.Float64),
        'transaction_costs': pl.Series(transaction_costs, dtype=pl.Float64),
        'volume_traded': pl.Series([t * pv for t, pv in zip(turnover, portfolio_values)], dtype=pl.Float64),
    })

    return df


@pytest.fixture
def empty_backtest_results():
    """Create empty backtest results DataFrame with proper schema."""
    return pl.DataFrame(
        schema={
            'timestamp': pl.Datetime('ms'),
            'portfolio_value': pl.Float64,
            'period_return': pl.Float64,
            'cumulative_return': pl.Float64,
            'turnover': pl.Float64,
            'transaction_costs': pl.Float64,
            'volume_traded': pl.Float64,
        }
    )


# ============================================================================
# TimeOfDayAnalyzer Tests
# ============================================================================


class TestTimeOfDayAnalyzer:
    """Test TimeOfDayAnalyzer class."""

    def test_analyze_by_hour_basic(self, sample_backtest_results):
        """Test basic hourly analysis."""
        analyzer = TimeOfDayAnalyzer(asset_class='crypto', frequency='1H')
        hourly_metrics = analyzer.analyze_by_hour(sample_backtest_results)

        # Should have metrics for all 24 hours
        assert len(hourly_metrics) == 24

        # Some hours should have data (rebalances occur every 6 hours)
        hours_with_data = [h for h, m in hourly_metrics.items() if m is not None]
        assert len(hours_with_data) > 0

        # Check that metrics are BacktestPerformanceMetrics
        for hour, metrics in hourly_metrics.items():
            if metrics is not None:
                assert isinstance(metrics, BacktestPerformanceMetrics)
                assert hasattr(metrics, 'returns')
                assert hasattr(metrics, 'risk')
                assert hasattr(metrics, 'drawdown')

    def test_analyze_by_hour_with_no_rebalances(self, empty_backtest_results):
        """Test hourly analysis with empty data."""
        analyzer = TimeOfDayAnalyzer()
        hourly_metrics = analyzer.analyze_by_hour(empty_backtest_results)

        # Should have 24 hours, all None
        assert len(hourly_metrics) == 24
        assert all(m is None for m in hourly_metrics.values())

    def test_hourly_summary(self, sample_backtest_results):
        """Test hourly summary DataFrame creation."""
        analyzer = TimeOfDayAnalyzer()
        summary_df = analyzer.hourly_summary(sample_backtest_results)

        # Should have 24 rows (one per hour)
        assert len(summary_df) == 24

        # Check columns exist
        expected_cols = [
            'hour', 'num_rebalances', 'total_return', 'annualized_return',
            'sharpe_ratio', 'sortino_ratio', 'max_drawdown', 'volatility',
            'total_transaction_costs'
        ]
        for col in expected_cols:
            assert col in summary_df.columns

        # Hours with data should have non-null metrics
        hours_with_data = summary_df.filter(pl.col('num_rebalances') > 0)
        assert len(hours_with_data) > 0

    def test_plot_hourly_metrics_runs(self, sample_backtest_results):
        """Test that plotting function runs without errors."""
        analyzer = TimeOfDayAnalyzer()

        # Should not raise exception
        try:
            fig = analyzer.plot_hourly_metrics(
                sample_backtest_results,
                metrics=['sharpe_ratio', 'total_return']
            )
            assert fig is not None
        except Exception as e:
            pytest.fail(f"Plotting failed: {e}")


# ============================================================================
# CalendarAnalyzer Tests
# ============================================================================


class TestCalendarAnalyzer:
    """Test CalendarAnalyzer class."""

    def test_analyze_by_day_of_week(self, sample_backtest_results):
        """Test day of week analysis."""
        analyzer = CalendarAnalyzer()
        dow_metrics = analyzer.analyze_by_day_of_week(sample_backtest_results)

        # Should have 7 days
        assert len(dow_metrics) == 7

        # Some days should have data
        days_with_data = [d for d, m in dow_metrics.items() if m is not None]
        assert len(days_with_data) > 0

        # Check metrics structure
        for day, metrics in dow_metrics.items():
            if metrics is not None:
                assert isinstance(metrics, BacktestPerformanceMetrics)

    def test_analyze_by_month(self, sample_backtest_results):
        """Test monthly analysis."""
        analyzer = CalendarAnalyzer()
        monthly_metrics = analyzer.analyze_by_month(sample_backtest_results)

        # Should have 12 months
        assert len(monthly_metrics) == 12

        # January (month 1) should have data since sample data is from January
        assert monthly_metrics[1] is not None

        # Other months should be None
        for month in range(2, 13):
            assert monthly_metrics[month] is None

    def test_day_of_week_summary(self, sample_backtest_results):
        """Test day of week summary DataFrame."""
        analyzer = CalendarAnalyzer()
        summary_df = analyzer.day_of_week_summary(sample_backtest_results)

        # Should have 7 rows
        assert len(summary_df) == 7

        # Check columns
        assert 'day_of_week' in summary_df.columns
        assert 'day_name' in summary_df.columns
        assert 'num_rebalances' in summary_df.columns
        assert 'sharpe_ratio' in summary_df.columns

        # Day names should be correct
        day_names = summary_df['day_name'].to_list()
        expected_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        assert day_names == expected_names

    def test_monthly_summary(self, sample_backtest_results):
        """Test monthly summary DataFrame."""
        analyzer = CalendarAnalyzer()
        summary_df = analyzer.monthly_summary(sample_backtest_results)

        # Should have 12 rows
        assert len(summary_df) == 12

        # Check columns
        assert 'month' in summary_df.columns
        assert 'month_name' in summary_df.columns

        # Month names should be correct
        month_names = summary_df['month_name'].to_list()
        assert month_names[0] == 'January'
        assert month_names[11] == 'December'

    def test_plot_day_of_week_comparison_runs(self, sample_backtest_results):
        """Test day of week plotting function."""
        analyzer = CalendarAnalyzer()

        try:
            fig = analyzer.plot_day_of_week_comparison(
                sample_backtest_results,
                metrics=['sharpe_ratio']
            )
            assert fig is not None
        except Exception as e:
            pytest.fail(f"Plotting failed: {e}")

    def test_plot_monthly_comparison_runs(self, sample_backtest_results):
        """Test monthly plotting function."""
        analyzer = CalendarAnalyzer()

        try:
            fig = analyzer.plot_monthly_comparison(
                sample_backtest_results,
                metrics=['total_return']
            )
            assert fig is not None
        except Exception as e:
            pytest.fail(f"Plotting failed: {e}")


# ============================================================================
# CustomWindowAnalyzer Tests
# ============================================================================


class TestCustomWindowAnalyzer:
    """Test CustomWindowAnalyzer class."""

    def test_analyze_custom_windows_basic(self, sample_backtest_results):
        """Test custom window analysis."""
        analyzer = CustomWindowAnalyzer()

        windows = {
            "morning": (6, 0, 12, 0),     # 6:00-12:00
            "afternoon": (12, 0, 18, 0),  # 12:00-18:00
            "night": (0, 0, 6, 0),        # 0:00-6:00
        }

        window_metrics = analyzer.analyze_custom_windows(
            sample_backtest_results, windows
        )

        # Should have metrics for all windows
        assert len(window_metrics) == 3
        assert "morning" in window_metrics
        assert "afternoon" in window_metrics
        assert "night" in window_metrics

        # Check that some windows have data
        windows_with_data = [w for w, m in window_metrics.items() if m is not None]
        assert len(windows_with_data) > 0

    def test_analyze_custom_windows_no_overlap(self, sample_backtest_results):
        """Test custom windows with no overlapping periods."""
        analyzer = CustomWindowAnalyzer()

        # Define very narrow windows that may not catch any rebalances
        windows = {
            "narrow1": (1, 0, 1, 30),  # 1:00-1:30
            "narrow2": (2, 0, 2, 30),  # 2:00-2:30
        }

        window_metrics = analyzer.analyze_custom_windows(
            sample_backtest_results, windows
        )

        # Should have entries for both windows
        assert len(window_metrics) == 2

        # May or may not have data depending on rebalance timing
        # Just check that it doesn't crash

    def test_custom_windows_summary(self, sample_backtest_results):
        """Test custom windows summary DataFrame."""
        analyzer = CustomWindowAnalyzer()

        windows = {
            "session1": (9, 0, 15, 0),   # 9:00-15:00
            "session2": (15, 0, 21, 0),  # 15:00-21:00
        }

        summary_df = analyzer.custom_windows_summary(
            sample_backtest_results, windows
        )

        # Should have 2 rows
        assert len(summary_df) == 2

        # Check columns
        assert 'window_name' in summary_df.columns
        assert 'num_rebalances' in summary_df.columns
        assert 'sharpe_ratio' in summary_df.columns

        # Window names should match
        window_names = summary_df['window_name'].to_list()
        assert set(window_names) == {'session1', 'session2'}


# ============================================================================
# AnalysisVisualizer Tests
# ============================================================================


class TestAnalysisVisualizer:
    """Test AnalysisVisualizer class."""

    def test_plot_comparison_heatmap(self, sample_backtest_results):
        """Test comparison heatmap plotting."""
        # First get hourly metrics
        analyzer = TimeOfDayAnalyzer()
        hourly_metrics = analyzer.analyze_by_hour(sample_backtest_results)

        # Filter to hours with data
        hourly_metrics_filtered = {
            h: m for h, m in hourly_metrics.items() if m is not None
        }

        if len(hourly_metrics_filtered) == 0:
            pytest.skip("No hourly data available")

        visualizer = AnalysisVisualizer()

        try:
            fig = visualizer.plot_comparison_heatmap(
                hourly_metrics_filtered,
                metric_name='sharpe_ratio',
                title='Test Heatmap'
            )
            assert fig is not None
        except Exception as e:
            pytest.fail(f"Heatmap plotting failed: {e}")

    def test_plot_heatmap_hour_by_day(self, sample_backtest_results):
        """Test 2D heatmap (hour x day) plotting."""
        visualizer = AnalysisVisualizer()

        try:
            fig = visualizer.plot_heatmap_hour_by_day(
                sample_backtest_results,
                metric='sharpe_ratio'
            )
            assert fig is not None
        except Exception as e:
            pytest.fail(f"Hour-by-day heatmap plotting failed: {e}")


# ============================================================================
# Edge Cases and Error Handling
# ============================================================================


class TestEdgeCases:
    """Test edge cases and error handling."""

    def test_missing_timestamp_column(self):
        """Test error when timestamp column is missing."""
        df = pl.DataFrame({
            'portfolio_value': [100000],
            'period_return': [0.01],
        })

        analyzer = TimeOfDayAnalyzer()

        with pytest.raises(Exception):  # Will raise when trying to access timestamp
            analyzer.analyze_by_hour(df)

    def test_single_data_point_per_hour(self, sample_backtest_results):
        """Test handling of hours with single data point (insufficient for metrics)."""
        analyzer = TimeOfDayAnalyzer()

        # Use only one data point
        single_point = sample_backtest_results.head(1)

        # Should return None for hours with < 2 data points
        metrics = analyzer._compute_metrics_for_subset(single_point)
        assert metrics is None

    def test_all_data_in_one_hour(self):
        """Test scenario where all data points occur in same hour."""
        # Create data with all points at hour 14
        timestamps = [datetime(2024, 1, 1, 14, i) for i in range(60)]  # 60 minutes
        returns = [0.001] * 60
        portfolio_values = [100000 * (1.001 ** i) for i in range(60)]

        df = pl.DataFrame({
            'timestamp': pl.Series(timestamps, dtype=pl.Datetime('ms')),
            'portfolio_value': pl.Series(portfolio_values, dtype=pl.Float64),
            'period_return': pl.Series(returns, dtype=pl.Float64),
            'cumulative_return': pl.Series([(pv / 100000 - 1) for pv in portfolio_values], dtype=pl.Float64),
            'turnover': pl.Series([0.1] * 60, dtype=pl.Float64),
            'transaction_costs': pl.Series([10.0] * 60, dtype=pl.Float64),
            'volume_traded': pl.Series([1000.0] * 60, dtype=pl.Float64),
        })

        analyzer = TimeOfDayAnalyzer()
        hourly_metrics = analyzer.analyze_by_hour(df)

        # Hour 14 should have metrics
        assert hourly_metrics[14] is not None

        # All other hours should be None
        for hour in range(24):
            if hour != 14:
                assert hourly_metrics[hour] is None
