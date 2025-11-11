"""
Live trading time-series metrics from PortfolioManager history.

Extracts returns time series from portfolio_snapshots database and computes
comprehensive risk-adjusted performance metrics using shared CommonMetrics logic.

This allows live trading to compute the same metrics (Sharpe, Sortino, Calmar)
as backtesting for apples-to-apples performance comparison.
"""
from typing import TYPE_CHECKING
import numpy as np
import pandas as pd
from datetime import datetime

from tools.metrics.common import CommonMetrics
from tools.core.models import (
    LivePerformanceMetrics,
    LiveTransactionMetrics,
    ReturnMetrics,
    RiskMetrics,
    DrawdownMetrics,
)

if TYPE_CHECKING:
    from tools.portfolio import PortfolioManager


class LiveMetrics:
    """
    Compute time-series performance metrics from live PortfolioManager state.

    Extracts data from portfolio_snapshots database and computes risk-adjusted
    metrics over time. Provides same metrics as backtesting for comparison.

    Example:
        >>> from tools.portfolio import PortfolioManager
        >>> from tools.metrics.live import LiveMetrics
        >>>
        >>> portfolio = PortfolioManager(initial_balance=1000, symbols=["BTCUSDT"])
        >>> # ... run trading iterations with portfolio.record_snapshot() ...
        >>>
        >>> # After N iterations, compute time-series metrics
        >>> metrics = LiveMetrics.compute_time_series_metrics(
        ...     portfolio=portfolio,
        ...     lookback_periods=100,
        ...     frequency="5min"
        ... )
        >>>
        >>> print(f"Sharpe Ratio: {metrics.risk.sharpe_ratio:.2f}")
        >>> print(f"Max Drawdown: {metrics.drawdown.max_drawdown_pct:.2f}%")
        >>> print(f"Annualized Return: {metrics.returns.annualized_return_pct:.2f}%")
    """

    @staticmethod
    def compute_time_series_metrics(
        portfolio: 'PortfolioManager',
        lookback_periods: int = 100,
        frequency: str = "5min",
        risk_free_rate: float = 0.0,
        asset_class: str = 'crypto'
    ) -> LivePerformanceMetrics:
        """
        Compute comprehensive time-series metrics from live trading history.

        Extracts portfolio_snapshots from database and computes:
        - Return metrics (total, annualized, mean)
        - Risk metrics (Sharpe, Sortino, Calmar)
        - Drawdown analysis (max, avg, duration)
        - Transaction metrics (costs, commissions)

        Args:
            portfolio: PortfolioManager instance with snapshot history
            lookback_periods: Number of snapshots to analyze (default: 100)
            frequency: Rebalancing frequency for annualization ('5min', '1H', '1D', etc.)
            risk_free_rate: Annual risk-free rate (decimal, e.g., 0.05 = 5%)
            asset_class: Asset class for annualization ('crypto', 'equity', 'forex')

        Returns:
            LivePerformanceMetrics with comprehensive risk-adjusted metrics

        Raises:
            ValueError: If insufficient snapshot history (need at least 2 snapshots)
        """
        # 1. Extract time series from database
        snapshots = portfolio.get_snapshot_history(limit=lookback_periods)

        if snapshots.empty or len(snapshots) < 2:
            raise ValueError(
                f"Insufficient snapshot history: need at least 2 snapshots, "
                f"found {len(snapshots)}. Call portfolio.record_snapshot() "
                f"regularly during trading iterations."
            )

        # Reverse to chronological order (oldest first)
        snapshots = snapshots.sort_values('timestamp').reset_index(drop=True)

        # 2. Extract arrays
        portfolio_values = snapshots['total_value'].to_numpy()
        timestamps = pd.to_datetime(snapshots['timestamp'])

        # 3. Compute period returns from portfolio values
        # Note: Don't use snapshots['returns'] column because it's cumulative from start
        # We need period returns for Sharpe/Sortino calculation
        returns = np.diff(portfolio_values) / portfolio_values[:-1]

        # 4. Use CommonMetrics for shared computation logic
        return_metrics = CommonMetrics.compute_return_metrics(
            returns=returns,
            frequency=frequency,
            asset_class=asset_class
        )

        risk_metrics = CommonMetrics.compute_risk_metrics(
            returns=returns,
            portfolio_values=portfolio_values[1:],  # Align with returns (n-1 values)
            frequency=frequency,
            risk_free_rate=risk_free_rate,
            asset_class=asset_class
        )

        drawdown_metrics = CommonMetrics.compute_drawdown_metrics(
            portfolio_values=portfolio_values
        )

        # 5. Compute live-specific transaction metrics
        transaction_metrics = LiveMetrics._compute_transaction_metrics(
            portfolio=portfolio,
            lookback_periods=lookback_periods
        )

        # 6. Build result model
        return LivePerformanceMetrics(
            returns=return_metrics,
            risk=risk_metrics,
            drawdown=drawdown_metrics,
            transaction=transaction_metrics,
            num_periods=len(snapshots),
            start_date=timestamps.iloc[0].to_pydatetime(),
            end_date=timestamps.iloc[-1].to_pydatetime(),
            frequency=frequency,
        )

    @staticmethod
    def _compute_transaction_metrics(
        portfolio: 'PortfolioManager',
        lookback_periods: int
    ) -> LiveTransactionMetrics:
        """
        Compute transaction metrics from trade history.

        Extracts trade data from database and computes commission statistics.

        Args:
            portfolio: PortfolioManager instance
            lookback_periods: Number of trades to analyze

        Returns:
            LiveTransactionMetrics with commission statistics
        """
        # Get trade history from database
        trades = portfolio.get_trade_history(limit=lookback_periods)

        if trades.empty:
            return LiveTransactionMetrics(
                total_transaction_costs=0.0,
                total_trades=0,
                avg_commission_per_trade=0.0,
                commission_pct_of_capital=0.0,
            )

        # Compute metrics
        total_costs = float(trades['commission'].sum()) if 'commission' in trades.columns else 0.0
        total_trades = len(trades)
        avg_commission = total_costs / total_trades if total_trades > 0 else 0.0
        commission_pct = (total_costs / portfolio.initial_balance * 100) if portfolio.initial_balance > 0 else 0.0

        return LiveTransactionMetrics(
            total_transaction_costs=total_costs,
            total_trades=total_trades,
            avg_commission_per_trade=avg_commission,
            commission_pct_of_capital=commission_pct,
        )

    @staticmethod
    def compute_returns_from_snapshots(
        portfolio: 'PortfolioManager',
        lookback_periods: int = 100
    ) -> np.ndarray:
        """
        Extract period returns from snapshot history (utility method).

        Useful for custom metrics computation.

        Args:
            portfolio: PortfolioManager instance
            lookback_periods: Number of snapshots to analyze

        Returns:
            Numpy array of period returns

        Raises:
            ValueError: If insufficient snapshot history
        """
        snapshots = portfolio.get_snapshot_history(limit=lookback_periods)

        if snapshots.empty or len(snapshots) < 2:
            raise ValueError(f"Need at least 2 snapshots, found {len(snapshots)}")

        # Sort chronologically
        snapshots = snapshots.sort_values('timestamp')

        # Compute period returns
        portfolio_values = snapshots['total_value'].to_numpy()
        returns = np.diff(portfolio_values) / portfolio_values[:-1]

        return returns

    @staticmethod
    def compute_portfolio_values_from_snapshots(
        portfolio: 'PortfolioManager',
        lookback_periods: int = 100
    ) -> np.ndarray:
        """
        Extract portfolio values from snapshot history (utility method).

        Args:
            portfolio: PortfolioManager instance
            lookback_periods: Number of snapshots to analyze

        Returns:
            Numpy array of portfolio values

        Raises:
            ValueError: If insufficient snapshot history
        """
        snapshots = portfolio.get_snapshot_history(limit=lookback_periods)

        if snapshots.empty:
            raise ValueError("No snapshot history found")

        # Sort chronologically
        snapshots = snapshots.sort_values('timestamp')

        return snapshots['total_value'].to_numpy()
