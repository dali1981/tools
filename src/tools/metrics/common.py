"""
Shared metrics computation logic for both live trading and backtesting.

This module provides common metrics calculators that operate on time-series data
(returns, portfolio values) extracted from either PortfolioManager snapshots or
backtest results. Ensures consistent calculation methods across live and backtest contexts.

Design:
- Pure functions operating on numpy arrays
- No state, no side effects
- Used by both LiveMetrics and PerformanceMetrics
"""
from typing import Dict
import numpy as np

from tools.core.models import (
    ReturnMetrics,
    RiskMetrics,
    DrawdownMetrics,
)


class AnnualizationFactors:
    """
    Annualization factors by asset class and frequency.

    Used to convert period-based metrics (volatility, returns) to annual equivalents.
    """

    # Annualization factors by asset class
    FACTORS_MAP = {
        'crypto': {
            "1min": 365 * 24 * 60,
            "5min": 365 * 24 * 12,
            "1H": 365 * 24,
            "1D": 365,
            "1W": 52,
        },
        'equity': {
            "1min": 252 * 6.5 * 60,  # 6.5 hour trading day
            "5min": 252 * 6.5 * 12,
            "1H": 252 * 6.5,
            "1D": 252,
            "1W": 52,
        },
        'forex': {
            "1min": 260 * 24 * 60,
            "5min": 260 * 24 * 12,
            "1H": 260 * 24,
            "1D": 260,
            "1W": 52,
        }
    }

    @classmethod
    def get(cls, asset_class: str, frequency: str, default: int = 365) -> int:
        """
        Get annualization factor for given asset class and frequency.

        Args:
            asset_class: Asset class ('crypto', 'equity', 'forex')
            frequency: Data frequency ('1min', '5min', '1H', '1D', '1W')
            default: Default factor if not found

        Returns:
            Annualization factor (periods per year)
        """
        return cls.FACTORS_MAP.get(asset_class, {}).get(frequency, default)


class CommonMetrics:
    """
    Shared metrics computation logic for live trading and backtesting.

    Provides static methods for computing returns, risk, and drawdown metrics
    from time-series data. Used by both LiveMetrics and PerformanceMetrics
    to ensure consistent calculations across contexts.

    Example:
        >>> returns = np.array([0.01, -0.005, 0.02, 0.015])
        >>> portfolio_values = np.array([10000, 10100, 10050, 10250, 10403])
        >>>
        >>> metrics = CommonMetrics.compute_return_metrics(returns, frequency="1D")
        >>> print(f"Total Return: {metrics.total_return_pct:.2f}%")
        >>>
        >>> risk = CommonMetrics.compute_risk_metrics(
        ...     returns, portfolio_values, frequency="1D", risk_free_rate=0.0
        ... )
        >>> print(f"Sharpe Ratio: {risk.sharpe_ratio:.2f}")
    """

    @staticmethod
    def compute_return_metrics(
        returns: np.ndarray,
        frequency: str = "1D",
        asset_class: str = 'crypto'
    ) -> ReturnMetrics:
        """
        Compute return statistics from period returns.

        Args:
            returns: Array of period returns (decimal, e.g., 0.01 = 1%)
            frequency: Data frequency for annualization ('1D', '1H', '5min', etc.)
            asset_class: Asset class for annualization ('crypto', 'equity', 'forex')

        Returns:
            ReturnMetrics with total, annualized, and statistical returns
        """
        if len(returns) == 0:
            return ReturnMetrics(
                mean_return=0.0,
                median_return=0.0,
                std_return=0.0,
                total_return=0.0,
                total_return_pct=0.0,
                annualized_return=0.0,
                annualized_return_pct=0.0,
            )

        # Basic statistics
        mean_return = float(np.mean(returns))
        median_return = float(np.median(returns))
        std_return = float(np.std(returns, ddof=1))

        # Total return (geometric)
        total_return = float(np.prod(1 + returns) - 1)

        # Annualize using geometric mean (correct compounding)
        annualization = AnnualizationFactors.get(asset_class, frequency)
        n_periods = len(returns)
        annualized_return = float((1 + total_return) ** (annualization / n_periods) - 1)

        return ReturnMetrics(
            mean_return=mean_return,
            median_return=median_return,
            std_return=std_return,
            total_return=total_return,
            total_return_pct=total_return * 100,
            annualized_return=annualized_return,
            annualized_return_pct=annualized_return * 100,
        )

    @staticmethod
    def compute_risk_metrics(
        returns: np.ndarray,
        portfolio_values: np.ndarray,
        frequency: str = "1D",
        risk_free_rate: float = 0.0,
        asset_class: str = 'crypto'
    ) -> RiskMetrics:
        """
        Compute risk-adjusted performance metrics.

        Args:
            returns: Array of period returns (decimal)
            portfolio_values: Array of portfolio values over time
            frequency: Data frequency for annualization
            risk_free_rate: Annual risk-free rate (decimal, e.g., 0.05 = 5%)
            asset_class: Asset class for annualization

        Returns:
            RiskMetrics with Sharpe, Sortino, Calmar ratios and volatility
        """
        if len(returns) == 0:
            return RiskMetrics(
                volatility=0.0,
                annualized_volatility=0.0,
                annualized_volatility_pct=0.0,
                sharpe_ratio=0.0,
                sortino_ratio=0.0,
                calmar_ratio=0.0,
            )

        # Volatility
        volatility = float(np.std(returns, ddof=1))
        annualization = AnnualizationFactors.get(asset_class, frequency)
        annualized_volatility = float(volatility * np.sqrt(annualization))

        # Sharpe ratio
        mean_return = np.mean(returns)
        excess_return = mean_return - risk_free_rate / annualization
        sharpe_ratio = (
            float((excess_return / volatility * np.sqrt(annualization)))
            if volatility > 0
            else 0.0
        )

        # Sortino ratio (downside deviation)
        downside_returns = returns[returns < 0]
        downside_std = (
            float(np.std(downside_returns, ddof=1)) if len(downside_returns) > 0 else 0.0
        )
        sortino_ratio = (
            float((excess_return / downside_std * np.sqrt(annualization)))
            if downside_std > 0
            else 0.0
        )

        # Calmar ratio (return / max drawdown)
        cumulative_values = portfolio_values
        running_max = np.maximum.accumulate(cumulative_values)
        drawdowns = (cumulative_values - running_max) / running_max
        max_drawdown = abs(float(np.min(drawdowns)))

        # Use correct annualized return calculation
        total_return = float(np.prod(1 + returns) - 1)
        n_periods = len(returns)
        annualized_return = float((1 + total_return) ** (annualization / n_periods) - 1)
        calmar_ratio = float(annualized_return / max_drawdown) if max_drawdown > 0 else 0.0

        return RiskMetrics(
            volatility=volatility,
            annualized_volatility=annualized_volatility,
            annualized_volatility_pct=annualized_volatility * 100,
            sharpe_ratio=sharpe_ratio,
            sortino_ratio=sortino_ratio,
            calmar_ratio=calmar_ratio,
        )

    @staticmethod
    def compute_drawdown_metrics(portfolio_values: np.ndarray) -> DrawdownMetrics:
        """
        Compute drawdown analysis from portfolio values.

        Args:
            portfolio_values: Array of portfolio values over time

        Returns:
            DrawdownMetrics with max/avg drawdown and duration
        """
        if len(portfolio_values) == 0:
            return DrawdownMetrics(
                max_drawdown=0.0,
                max_drawdown_pct=0.0,
                avg_drawdown=0.0,
                avg_drawdown_pct=0.0,
                max_drawdown_duration=0,
            )

        # Compute drawdowns
        running_max = np.maximum.accumulate(portfolio_values)
        drawdowns = (portfolio_values - running_max) / running_max

        max_drawdown = abs(float(np.min(drawdowns)))
        avg_drawdown = (
            abs(float(np.mean(drawdowns[drawdowns < 0]))) if np.any(drawdowns < 0) else 0.0
        )

        # Compute max drawdown duration (number of periods underwater)
        underwater = drawdowns < 0
        if not np.any(underwater):
            max_duration = 0
        else:
            # Find contiguous underwater periods
            underwater_changes = np.diff(np.concatenate([[0], underwater.astype(int), [0]]))
            starts = np.where(underwater_changes == 1)[0]
            ends = np.where(underwater_changes == -1)[0]
            durations = ends - starts
            max_duration = int(np.max(durations)) if len(durations) > 0 else 0

        return DrawdownMetrics(
            max_drawdown=max_drawdown,
            max_drawdown_pct=max_drawdown * 100,
            avg_drawdown=avg_drawdown,
            avg_drawdown_pct=avg_drawdown * 100,
            max_drawdown_duration=max_duration,
        )

    @staticmethod
    def compute_drawdown_series(portfolio_values: np.ndarray) -> np.ndarray:
        """
        Compute drawdown series for plotting.

        Args:
            portfolio_values: Array of portfolio values over time

        Returns:
            Array of drawdown values (negative or zero)
        """
        running_max = np.maximum.accumulate(portfolio_values)
        drawdowns = (portfolio_values - running_max) / running_max
        return drawdowns
