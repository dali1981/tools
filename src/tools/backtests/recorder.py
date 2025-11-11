"""
Backtest recorder for snapshot recording.

Records portfolio snapshots during backtests for later analysis.
"""

import logging
from typing import List, Dict
from datetime import datetime
import polars as pl

from tools.portfolio import PortfolioManager
from tools.backtests.models import BacktestResult
from tools.backtests.metrics import PerformanceMetrics

logger = logging.getLogger(__name__)


class BacktestRecorder:
    """
    Records backtest results (portfolio snapshots).

    Stores snapshots in memory and computes performance metrics at the end.
    """

    def __init__(self, initial_capital: float):
        """
        Initialize backtest recorder.

        Args:
            initial_capital: Initial portfolio capital
        """
        self.initial_capital = initial_capital
        self.snapshots: List[Dict] = []

    def record_snapshot(
        self,
        timestamp: datetime,
        portfolio: PortfolioManager,
        prices: Dict[str, float],
        is_rebalance: bool = False,
        transaction_costs: float = 0.0,
        turnover: float = 0.0,
        volume_traded: float = 0.0,
        realized_pnl: float = 0.0,
    ):
        """
        Record portfolio snapshot at a point in time.

        Args:
            timestamp: Snapshot timestamp
            portfolio: Current portfolio state
            prices: Current market prices
            is_rebalance: Whether this was a rebalancing point
            transaction_costs: Transaction costs for this period
            turnover: Portfolio turnover
            volume_traded: Volume traded
            realized_pnl: Realized PnL to date
        """
        portfolio_value = portfolio.value(prices)
        position_value = portfolio.position_value(prices)

        # Compute period return (if not first snapshot)
        if len(self.snapshots) > 0:
            prev_value = self.snapshots[-1]["portfolio_value"]
            period_return = (portfolio_value - prev_value) / prev_value
        else:
            period_return = 0.0

        # Compute unrealized PnL for rebalanced portfolio
        # (total value - initial capital, not per-position entry prices)
        unrealized_pnl = portfolio_value - self.initial_capital

        self.snapshots.append({
            "timestamp": timestamp,
            "portfolio_value": portfolio_value,
            "cash_balance": portfolio.cash,
            "position_value": position_value,
            "period_return": period_return,
            "cumulative_return": (portfolio_value / self.initial_capital) - 1.0,
            "is_rebalance": is_rebalance,
            "transaction_costs": transaction_costs,
            "turnover": turnover,
            "volume_traded": volume_traded,
            "realized_pnl": realized_pnl,
            "unrealized_pnl": unrealized_pnl,
            "total_pnl": realized_pnl + unrealized_pnl,
        })

        logger.debug(
            f"Recorded snapshot: {timestamp} | value=${portfolio_value:,.2f} | "
            f"return={period_return:.4f}"
        )

    def get_results(self) -> BacktestResult:
        """
        Get backtest results with performance metrics.

        Returns:
            BacktestResult with full data and metrics
        """
        if not self.snapshots:
            raise ValueError("No snapshots recorded")

        # Convert to DataFrame
        results_df = pl.DataFrame(self.snapshots)

        # Compute performance metrics
        metrics_calculator = PerformanceMetrics(asset_class='crypto')
        summary = metrics_calculator.compute_all(
            results=results_df,
            frequency='1D',  # Default rebalancing frequency
            initial_capital=self.initial_capital,
        )

        return BacktestResult(
            data=results_df,
            summary=summary,
        )
