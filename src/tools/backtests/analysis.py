"""
Time-based analysis of backtest results.

This module provides tools to analyze backtest performance by time windows
(hour of day, day of week, month, custom periods) by filtering the time series
and computing full metrics on the filtered datasets.

This answers questions like:
- "What was performance during hour 14:00-15:00 UTC?"
- "Which day of the week has the best Sharpe ratio?"
- "How do returns differ between market open vs close hours?"

Usage:
    from tools.backtests import Backtest
    from tools.backtests.analysis import TimeOfDayAnalyzer, CalendarAnalyzer

    # Run backtest
    result = backtest.run()

    # Analyze by hour of day
    analyzer = TimeOfDayAnalyzer()
    hourly_metrics = analyzer.analyze_by_hour(result.data)

    # Get summary DataFrame
    summary_df = analyzer.hourly_summary(result.data)

    # Visualize
    analyzer.plot_hourly_metrics(result.data, metrics=['sharpe_ratio', 'total_return'])
"""

from typing import Dict, List, Optional, Tuple, Any
import polars as pl
import numpy as np
from datetime import time

from tools.backtests.metrics import PerformanceMetrics
from tools.backtests.models import BacktestPerformanceMetrics


# ============================================================================
# Base Analyzer with Shared Filtering Logic
# ============================================================================


class BaseAnalyzer:
    """
    Base class for time-based backtest analysis.

    Provides shared filtering logic and metric computation across all analyzer types.
    """

    def __init__(self, asset_class: str = 'crypto', frequency: str = '1D'):
        """
        Initialize base analyzer.

        Args:
            asset_class: Asset class for annualization ('crypto', 'equity', 'forex')
            frequency: Data frequency for metric calculation ('1D', '1H', '5min', etc.)
        """
        self.asset_class = asset_class
        self.frequency = frequency
        self.metrics_calculator = PerformanceMetrics(asset_class=asset_class)

    def _compute_metrics_for_subset(
        self,
        df: pl.DataFrame,
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None
    ) -> Optional[BacktestPerformanceMetrics]:
        """
        Compute full performance metrics for a subset of backtest data.

        Args:
            df: Filtered backtest results DataFrame
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital (inferred if not provided)

        Returns:
            BacktestPerformanceMetrics or None if insufficient data
        """
        # Need at least 2 data points for meaningful metrics
        if len(df) < 2:
            return None

        # Ensure required columns exist
        required_cols = ['period_return', 'portfolio_value', 'turnover', 'transaction_costs']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Missing required columns: {missing_cols}")

        # Compute metrics using existing calculator
        try:
            metrics = self.metrics_calculator.compute_all(
                results=df,
                frequency=self.frequency,
                risk_free_rate=risk_free_rate,
                initial_capital=initial_capital
            )
            return metrics
        except Exception as e:
            # If computation fails (e.g., all zeros), return None
            return None

    def _add_time_components(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Add time component columns (hour, day_of_week, month) to DataFrame.

        Args:
            df: DataFrame with 'timestamp' column

        Returns:
            DataFrame with added time component columns
        """
        if "timestamp" not in df.columns:
            raise ValueError("DataFrame must contain 'timestamp' column")

        return df.with_columns([
            pl.col("timestamp").dt.hour().alias("hour"),
            pl.col("timestamp").dt.weekday().alias("day_of_week"),  # 0=Monday, 6=Sunday
            pl.col("timestamp").dt.month().alias("month"),  # 1=January, 12=December
        ])


# ============================================================================
# Time of Day Analyzer (Hour: 0-23)
# ============================================================================


class TimeOfDayAnalyzer(BaseAnalyzer):
    """
    Analyze backtest performance by hour of day.

    Filters backtest time series to only include data points during each hour
    (0-23) and computes full performance metrics for each hour.

    This shows performance during specific hours of the day.

    Example:
        analyzer = TimeOfDayAnalyzer()
        hourly_metrics = analyzer.analyze_by_hour(result.data)

        # Best hour by Sharpe ratio
        best_hour = max(
            hourly_metrics.items(),
            key=lambda x: x[1].risk.sharpe_ratio if x[1] else -np.inf
        )
        print(f"Best hour: {best_hour[0]:02d}:00, Sharpe: {best_hour[1].risk.sharpe_ratio:.2f}")
    """

    def analyze_by_hour(
        self,
        results_df: pl.DataFrame,
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None
    ) -> Dict[int, Optional[BacktestPerformanceMetrics]]:
        """
        Compute metrics for each hour of day (0-23).

        Args:
            results_df: Backtest results DataFrame with 'timestamp' column
            risk_free_rate: Annual risk-free rate for Sharpe calculation
            initial_capital: Initial capital (inferred if not provided)

        Returns:
            Dict mapping hour (0-23) to BacktestPerformanceMetrics (None if no data)
        """
        # Add time components
        df = self._add_time_components(results_df)

        # Compute metrics for each hour
        hourly_metrics = {}
        for hour in range(24):
            hour_df = df.filter(pl.col("hour") == hour)
            metrics = self._compute_metrics_for_subset(
                hour_df,
                risk_free_rate=risk_free_rate,
                initial_capital=initial_capital
            )
            hourly_metrics[hour] = metrics

        return hourly_metrics

    def hourly_summary(
        self,
        results_df: pl.DataFrame,
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None
    ) -> pl.DataFrame:
        """
        Create summary DataFrame with key metrics for each hour.

        Args:
            results_df: Backtest results DataFrame
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital

        Returns:
            Polars DataFrame with columns:
            - hour: Hour of day (0-23)
            - num_rebalances: Number of trading events in this hour (from metrics)
            - total_return: Total return (percentage)
            - annualized_return: Annualized return (percentage)
            - sharpe_ratio: Sharpe ratio
            - sortino_ratio: Sortino ratio
            - max_drawdown: Maximum drawdown (percentage)
            - volatility: Annualized volatility
            - total_transaction_costs: Total transaction costs (USD)
        """
        hourly_metrics = self.analyze_by_hour(results_df, risk_free_rate, initial_capital)

        # Extract key metrics into flat structure
        summary_rows = []
        for hour, metrics in hourly_metrics.items():
            if metrics is None:
                # No data for this hour
                summary_rows.append({
                    "hour": hour,
                    "num_rebalances": 0,
                    "total_return": None,
                    "annualized_return": None,
                    "sharpe_ratio": None,
                    "sortino_ratio": None,
                    "max_drawdown": None,
                    "volatility": None,
                    "total_transaction_costs": None,
                })
            else:
                summary_rows.append({
                    "hour": hour,
                    "num_rebalances": metrics.transaction_costs.num_rebalances,
                    "total_return": metrics.returns.total_return_pct,
                    "annualized_return": metrics.returns.annualized_return_pct,
                    "sharpe_ratio": metrics.risk.sharpe_ratio,
                    "sortino_ratio": metrics.risk.sortino_ratio,
                    "max_drawdown": metrics.drawdown.max_drawdown_pct,
                    "volatility": metrics.risk.annualized_volatility,
                    "total_transaction_costs": metrics.transaction_costs.total_transaction_costs,
                })

        return pl.DataFrame(summary_rows)

    def plot_hourly_metrics(
        self,
        results_df: pl.DataFrame,
        metrics: List[str] = ['sharpe_ratio', 'total_return'],
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None,
        figsize: Tuple[int, int] = (14, 6)
    ) -> Any:
        """
        Plot key metrics by hour of day.

        Args:
            results_df: Backtest results DataFrame
            metrics: List of metrics to plot (e.g., ['sharpe_ratio', 'total_return'])
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital
            figsize: Figure size (width, height)

        Returns:
            Matplotlib figure object
        """
        import matplotlib.pyplot as plt

        summary_df = self.hourly_summary(results_df, risk_free_rate, initial_capital)

        # Filter out hours with no data
        summary_df = summary_df.filter(pl.col("num_rebalances") > 0)

        if len(summary_df) == 0:
            raise ValueError("No rebalances found in data")

        # Create subplots
        n_metrics = len(metrics)
        fig, axes = plt.subplots(n_metrics, 1, figsize=figsize, squeeze=False)

        for idx, metric in enumerate(metrics):
            ax = axes[idx, 0]

            # Map metric name to column name
            metric_col_map = {
                'sharpe_ratio': 'sharpe_ratio',
                'total_return': 'total_return',
                'annualized_return': 'annualized_return',
                'sortino_ratio': 'sortino_ratio',
                'max_drawdown': 'max_drawdown',
                'volatility': 'volatility',
            }

            col_name = metric_col_map.get(metric, metric)

            if col_name not in summary_df.columns:
                raise ValueError(f"Metric '{metric}' not found in summary")

            # Plot bar chart
            hours = summary_df['hour'].to_numpy()
            values = summary_df[col_name].to_numpy()

            ax.bar(hours, values, alpha=0.7, edgecolor='black')
            ax.set_xlabel('Hour of Day (UTC)')
            ax.set_ylabel(metric.replace('_', ' ').title())
            ax.set_title(f'{metric.replace("_", " ").title()} by Hour of Day')
            ax.grid(True, alpha=0.3)
            ax.set_xticks(range(24))

        plt.tight_layout()
        return fig


# ============================================================================
# Calendar Analyzer (Day of Week, Month)
# ============================================================================


class CalendarAnalyzer(BaseAnalyzer):
    """
    Analyze backtest performance by calendar periods (day of week, month).

    Filters backtest time series to only include data points during specific calendar
    periods and computes full performance metrics for each period.

    Example:
        analyzer = CalendarAnalyzer()

        # Day of week analysis
        dow_metrics = analyzer.analyze_by_day_of_week(result.data)
        print(f"Monday Sharpe: {dow_metrics[0].risk.sharpe_ratio:.2f}")

        # Monthly analysis
        monthly_metrics = analyzer.analyze_by_month(result.data)
        print(f"January return: {monthly_metrics[1].returns.total_return_pct:.2f}%")
    """

    def analyze_by_day_of_week(
        self,
        results_df: pl.DataFrame,
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None
    ) -> Dict[int, Optional[BacktestPerformanceMetrics]]:
        """
        Compute metrics for each day of week.

        Args:
            results_df: Backtest results DataFrame
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital

        Returns:
            Dict mapping day of week (0=Monday, 6=Sunday) to metrics
        """
        # Add time components
        df = self._add_time_components(results_df)

        # Compute metrics for each day of week
        dow_metrics = {}
        for day in range(7):  # 0=Monday, 6=Sunday
            day_df = df.filter(pl.col("day_of_week") == day)
            metrics = self._compute_metrics_for_subset(
                day_df,
                risk_free_rate=risk_free_rate,
                initial_capital=initial_capital
            )
            dow_metrics[day] = metrics

        return dow_metrics

    def analyze_by_month(
        self,
        results_df: pl.DataFrame,
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None
    ) -> Dict[int, Optional[BacktestPerformanceMetrics]]:
        """
        Compute metrics for each month of year.

        Args:
            results_df: Backtest results DataFrame
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital

        Returns:
            Dict mapping month (1=January, 12=December) to metrics
        """
        # Add time components
        df = self._add_time_components(results_df)

        # Compute metrics for each month
        monthly_metrics = {}
        for month in range(1, 13):  # 1=January, 12=December
            month_df = df.filter(pl.col("month") == month)
            metrics = self._compute_metrics_for_subset(
                month_df,
                risk_free_rate=risk_free_rate,
                initial_capital=initial_capital
            )
            monthly_metrics[month] = metrics

        return monthly_metrics

    def day_of_week_summary(
        self,
        results_df: pl.DataFrame,
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None
    ) -> pl.DataFrame:
        """
        Create summary DataFrame for day of week analysis.

        Args:
            results_df: Backtest results DataFrame
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital

        Returns:
            Polars DataFrame with day of week metrics
        """
        dow_metrics = self.analyze_by_day_of_week(results_df, risk_free_rate, initial_capital)

        day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

        summary_rows = []
        for day, metrics in dow_metrics.items():
            if metrics is None:
                summary_rows.append({
                    "day_of_week": day,
                    "day_name": day_names[day],
                    "num_rebalances": 0,
                    "total_return": None,
                    "annualized_return": None,
                    "sharpe_ratio": None,
                    "sortino_ratio": None,
                    "max_drawdown": None,
                })
            else:
                summary_rows.append({
                    "day_of_week": day,
                    "day_name": day_names[day],
                    "num_rebalances": metrics.transaction_costs.num_rebalances,
                    "total_return": metrics.returns.total_return_pct,
                    "annualized_return": metrics.returns.annualized_return_pct,
                    "sharpe_ratio": metrics.risk.sharpe_ratio,
                    "sortino_ratio": metrics.risk.sortino_ratio,
                    "max_drawdown": metrics.drawdown.max_drawdown_pct,
                })

        return pl.DataFrame(summary_rows)

    def monthly_summary(
        self,
        results_df: pl.DataFrame,
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None
    ) -> pl.DataFrame:
        """
        Create summary DataFrame for monthly analysis.

        Args:
            results_df: Backtest results DataFrame
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital

        Returns:
            Polars DataFrame with monthly metrics
        """
        monthly_metrics = self.analyze_by_month(results_df, risk_free_rate, initial_capital)

        month_names = [
            'January', 'February', 'March', 'April', 'May', 'June',
            'July', 'August', 'September', 'October', 'November', 'December'
        ]

        summary_rows = []
        for month, metrics in monthly_metrics.items():
            if metrics is None:
                summary_rows.append({
                    "month": month,
                    "month_name": month_names[month - 1],
                    "num_rebalances": 0,
                    "total_return": None,
                    "annualized_return": None,
                    "sharpe_ratio": None,
                    "sortino_ratio": None,
                    "max_drawdown": None,
                })
            else:
                summary_rows.append({
                    "month": month,
                    "month_name": month_names[month - 1],
                    "num_rebalances": metrics.transaction_costs.num_rebalances,
                    "total_return": metrics.returns.total_return_pct,
                    "annualized_return": metrics.returns.annualized_return_pct,
                    "sharpe_ratio": metrics.risk.sharpe_ratio,
                    "sortino_ratio": metrics.risk.sortino_ratio,
                    "max_drawdown": metrics.drawdown.max_drawdown_pct,
                })

        return pl.DataFrame(summary_rows)

    def plot_day_of_week_comparison(
        self,
        results_df: pl.DataFrame,
        metrics: List[str] = ['sharpe_ratio', 'total_return'],
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None,
        figsize: Tuple[int, int] = (12, 6)
    ) -> Any:
        """
        Plot key metrics by day of week.

        Args:
            results_df: Backtest results DataFrame
            metrics: List of metrics to plot
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital
            figsize: Figure size

        Returns:
            Matplotlib figure object
        """
        import matplotlib.pyplot as plt

        summary_df = self.day_of_week_summary(results_df, risk_free_rate, initial_capital)

        # Filter out days with no data
        summary_df = summary_df.filter(pl.col("num_rebalances") > 0)

        if len(summary_df) == 0:
            raise ValueError("No rebalances found in data")

        # Create subplots
        n_metrics = len(metrics)
        fig, axes = plt.subplots(n_metrics, 1, figsize=figsize, squeeze=False)

        for idx, metric in enumerate(metrics):
            ax = axes[idx, 0]

            # Map metric name
            metric_col_map = {
                'sharpe_ratio': 'sharpe_ratio',
                'total_return': 'total_return',
                'annualized_return': 'annualized_return',
                'sortino_ratio': 'sortino_ratio',
                'max_drawdown': 'max_drawdown',
            }

            col_name = metric_col_map.get(metric, metric)

            day_names = summary_df['day_name'].to_list()
            values = summary_df[col_name].to_numpy()

            ax.bar(day_names, values, alpha=0.7, edgecolor='black')
            ax.set_xlabel('Day of Week')
            ax.set_ylabel(metric.replace('_', ' ').title())
            ax.set_title(f'{metric.replace("_", " ").title()} by Day of Week')
            ax.grid(True, alpha=0.3)
            plt.setp(ax.xaxis.get_majorticklabels(), rotation=45, ha='right')

        plt.tight_layout()
        return fig

    def plot_monthly_comparison(
        self,
        results_df: pl.DataFrame,
        metrics: List[str] = ['sharpe_ratio', 'total_return'],
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None,
        figsize: Tuple[int, int] = (14, 6)
    ) -> Any:
        """
        Plot key metrics by month.

        Args:
            results_df: Backtest results DataFrame
            metrics: List of metrics to plot
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital
            figsize: Figure size

        Returns:
            Matplotlib figure object
        """
        import matplotlib.pyplot as plt

        summary_df = self.monthly_summary(results_df, risk_free_rate, initial_capital)

        # Filter out months with no data
        summary_df = summary_df.filter(pl.col("num_rebalances") > 0)

        if len(summary_df) == 0:
            raise ValueError("No rebalances found in data")

        # Create subplots
        n_metrics = len(metrics)
        fig, axes = plt.subplots(n_metrics, 1, figsize=figsize, squeeze=False)

        for idx, metric in enumerate(metrics):
            ax = axes[idx, 0]

            metric_col_map = {
                'sharpe_ratio': 'sharpe_ratio',
                'total_return': 'total_return',
                'annualized_return': 'annualized_return',
                'sortino_ratio': 'sortino_ratio',
                'max_drawdown': 'max_drawdown',
            }

            col_name = metric_col_map.get(metric, metric)

            month_names = summary_df['month_name'].to_list()
            values = summary_df[col_name].to_numpy()

            ax.bar(month_names, values, alpha=0.7, edgecolor='black')
            ax.set_xlabel('Month')
            ax.set_ylabel(metric.replace('_', ' ').title())
            ax.set_title(f'{metric.replace("_", " ").title()} by Month')
            ax.grid(True, alpha=0.3)
            plt.setp(ax.xaxis.get_majorticklabels(), rotation=45, ha='right')

        plt.tight_layout()
        return fig


# ============================================================================
# Custom Window Analyzer (Flexible Time Ranges)
# ============================================================================


class CustomWindowAnalyzer(BaseAnalyzer):
    """
    Analyze backtest performance by custom time windows.

    Allows defining flexible time ranges (e.g., "market open", "lunch hour")
    and computing metrics for data points that occurred during those windows.

    Example:
        analyzer = CustomWindowAnalyzer()

        # Define custom windows (hour, minute, hour, minute)
        windows = {
            "market_open": (9, 30, 10, 30),   # 9:30-10:30
            "lunch": (12, 0, 13, 0),          # 12:00-13:00
            "close": (15, 0, 16, 0),          # 15:00-16:00
        }

        metrics = analyzer.analyze_custom_windows(result.data, windows)
        print(f"Market open Sharpe: {metrics['market_open'].risk.sharpe_ratio:.2f}")
    """

    def analyze_custom_windows(
        self,
        results_df: pl.DataFrame,
        windows: Dict[str, Tuple[int, int, int, int]],
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None
    ) -> Dict[str, Optional[BacktestPerformanceMetrics]]:
        """
        Compute metrics for custom time windows.

        Args:
            results_df: Backtest results DataFrame
            windows: Dict mapping window name to (start_hour, start_min, end_hour, end_min)
                     Example: {"market_open": (9, 30, 10, 30)}
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital

        Returns:
            Dict mapping window name to BacktestPerformanceMetrics
        """
        # Add time column (time of day)
        df = results_df.with_columns([
            pl.col("timestamp").dt.time().alias("time_of_day")
        ])

        # Compute metrics for each window
        window_metrics = {}
        for window_name, (start_h, start_m, end_h, end_m) in windows.items():
            start_time = time(start_h, start_m)
            end_time = time(end_h, end_m)

            # Filter by time range
            window_df = df.filter(
                (pl.col("time_of_day") >= start_time) &
                (pl.col("time_of_day") < end_time)
            )

            metrics = self._compute_metrics_for_subset(
                window_df,
                risk_free_rate=risk_free_rate,
                initial_capital=initial_capital
            )
            window_metrics[window_name] = metrics

        return window_metrics

    def custom_windows_summary(
        self,
        results_df: pl.DataFrame,
        windows: Dict[str, Tuple[int, int, int, int]],
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None
    ) -> pl.DataFrame:
        """
        Create summary DataFrame for custom windows.

        Args:
            results_df: Backtest results DataFrame
            windows: Dict mapping window name to time range
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital

        Returns:
            Polars DataFrame with custom window metrics
        """
        window_metrics = self.analyze_custom_windows(
            results_df, windows, risk_free_rate, initial_capital
        )

        summary_rows = []
        for window_name, metrics in window_metrics.items():
            if metrics is None:
                summary_rows.append({
                    "window_name": window_name,
                    "num_rebalances": 0,
                    "total_return": None,
                    "annualized_return": None,
                    "sharpe_ratio": None,
                    "sortino_ratio": None,
                    "max_drawdown": None,
                })
            else:
                summary_rows.append({
                    "window_name": window_name,
                    "num_rebalances": metrics.transaction_costs.num_rebalances,
                    "total_return": metrics.returns.total_return_pct,
                    "annualized_return": metrics.returns.annualized_return_pct,
                    "sharpe_ratio": metrics.risk.sharpe_ratio,
                    "sortino_ratio": metrics.risk.sortino_ratio,
                    "max_drawdown": metrics.drawdown.max_drawdown_pct,
                })

        return pl.DataFrame(summary_rows)


# ============================================================================
# Visualization Utilities
# ============================================================================


class AnalysisVisualizer:
    """
    Visualization utilities for time-based analysis.

    Provides reusable plotting functions for comparing metrics across different
    time periods (hours, days, months, custom windows).

    Example:
        visualizer = AnalysisVisualizer()

        # Heatmap of Sharpe ratios by hour and day of week
        fig = visualizer.plot_heatmap_hour_by_day(result.data, metric='sharpe_ratio')

        # Compare multiple time groupings
        fig = visualizer.plot_multi_panel_analysis(result.data)
    """

    @staticmethod
    def plot_comparison_heatmap(
        metrics_dict: Dict[Any, Optional[BacktestPerformanceMetrics]],
        metric_name: str = 'sharpe_ratio',
        title: Optional[str] = None,
        figsize: Tuple[int, int] = (10, 6)
    ) -> Any:
        """
        Plot heatmap of a specific metric across time periods.

        Args:
            metrics_dict: Dict mapping time key to BacktestPerformanceMetrics
            metric_name: Metric to visualize ('sharpe_ratio', 'total_return', etc.)
            title: Plot title (auto-generated if None)
            figsize: Figure size

        Returns:
            Matplotlib figure object
        """
        import matplotlib.pyplot as plt
        import numpy as np

        # Extract metric values
        keys = sorted(metrics_dict.keys())
        values = []

        metric_map = {
            'sharpe_ratio': lambda m: m.risk.sharpe_ratio,
            'total_return': lambda m: m.returns.total_return_pct,
            'annualized_return': lambda m: m.returns.annualized_return_pct,
            'sortino_ratio': lambda m: m.risk.sortino_ratio,
            'max_drawdown': lambda m: m.drawdown.max_drawdown_pct,
        }

        if metric_name not in metric_map:
            raise ValueError(f"Unsupported metric: {metric_name}")

        for key in keys:
            metrics = metrics_dict[key]
            if metrics is None:
                values.append(np.nan)
            else:
                values.append(metric_map[metric_name](metrics))

        # Create bar chart (heatmap would require 2D structure)
        fig, ax = plt.subplots(figsize=figsize)

        # Filter out NaN values
        valid_keys = [k for k, v in zip(keys, values) if not np.isnan(v)]
        valid_values = [v for v in values if not np.isnan(v)]

        if len(valid_values) == 0:
            raise ValueError("No valid data to plot")

        # Color bars based on value (positive=green, negative=red)
        colors = ['green' if v >= 0 else 'red' for v in valid_values]

        ax.bar(valid_keys, valid_values, alpha=0.7, color=colors, edgecolor='black')
        ax.set_xlabel('Time Period')
        ax.set_ylabel(metric_name.replace('_', ' ').title())
        ax.set_title(title or f'{metric_name.replace("_", " ").title()} by Time Period')
        ax.grid(True, alpha=0.3, axis='y')

        plt.tight_layout()
        return fig

    @staticmethod
    def plot_heatmap_hour_by_day(
        results_df: pl.DataFrame,
        metric: str = 'sharpe_ratio',
        risk_free_rate: float = 0.0,
        initial_capital: Optional[float] = None,
        figsize: Tuple[int, int] = (16, 8)
    ) -> Any:
        """
        Plot 2D heatmap: hour of day (x-axis) vs day of week (y-axis).

        Shows how a metric varies across both hour and day dimensions.

        Args:
            results_df: Backtest results DataFrame
            metric: Metric to visualize
            risk_free_rate: Annual risk-free rate
            initial_capital: Initial capital
            figsize: Figure size

        Returns:
            Matplotlib figure object
        """
        import matplotlib.pyplot as plt
        import numpy as np

        # Add time components
        df = results_df.with_columns([
            pl.col("timestamp").dt.hour().alias("hour"),
            pl.col("timestamp").dt.weekday().alias("day_of_week"),
        ])

        # Filter to rebalance events only
        if "is_rebalance" in df.columns:
            df = df.filter(pl.col("is_rebalance") == True)

        # Initialize matrix (7 days x 24 hours)
        heatmap_data = np.full((7, 24), np.nan)

        # Compute metrics for each hour-day combination
        metrics_calculator = PerformanceMetrics(asset_class='crypto')

        metric_map = {
            'sharpe_ratio': lambda m: m.risk.sharpe_ratio,
            'total_return': lambda m: m.returns.total_return_pct,
            'annualized_return': lambda m: m.returns.annualized_return_pct,
            'sortino_ratio': lambda m: m.risk.sortino_ratio,
            'max_drawdown': lambda m: m.drawdown.max_drawdown_pct,
        }

        if metric not in metric_map:
            raise ValueError(f"Unsupported metric: {metric}")

        for day in range(7):
            for hour in range(24):
                subset = df.filter(
                    (pl.col("day_of_week") == day) & (pl.col("hour") == hour)
                )

                if len(subset) >= 2:
                    try:
                        metrics = metrics_calculator.compute_all(
                            results=subset,
                            frequency='1D',
                            risk_free_rate=risk_free_rate,
                            initial_capital=initial_capital
                        )
                        heatmap_data[day, hour] = metric_map[metric](metrics)
                    except Exception:
                        pass

        # Plot heatmap
        fig, ax = plt.subplots(figsize=figsize)

        im = ax.imshow(heatmap_data, aspect='auto', cmap='RdYlGn', interpolation='nearest')

        # Set ticks and labels
        ax.set_xticks(range(24))
        ax.set_xticklabels([f'{h:02d}' for h in range(24)])
        ax.set_xlabel('Hour of Day (UTC)')

        day_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
        ax.set_yticks(range(7))
        ax.set_yticklabels(day_names)
        ax.set_ylabel('Day of Week')

        ax.set_title(f'{metric.replace("_", " ").title()} Heatmap: Hour vs Day of Week')

        # Add colorbar
        cbar = plt.colorbar(im, ax=ax)
        cbar.set_label(metric.replace('_', ' ').title())

        plt.tight_layout()
        return fig
