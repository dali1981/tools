"""
Portfolio metrics computation for LIVE TRADING.

This module provides simple, fast metrics for live portfolio tracking.
For comprehensive backtesting metrics (Sharpe, Sortino, cost analysis, etc.),
use tools.factors.portfolio.PerformanceMetrics instead.

Separates computation logic from data models and state tracking.
"""

from typing import TYPE_CHECKING

from tools.core.models import PortfolioStats, PositionStats

if TYPE_CHECKING:
    from tools.portfolio import PortfolioManager


class PortfolioMetrics:
    """
    Computes portfolio statistics and metrics.

    Separates computation logic from data models (Pydantic) and
    state tracking (PortfolioManager).

    Design:
    - PortfolioManager tracks state (positions, cash, trades)
    - PortfolioMetrics computes metrics (returns, drawdown, stats)
    - PortfolioStats is immutable data (Pydantic model)

    Example:
        >>> from tools.portfolio import PortfolioManager
        >>> from tools.metrics.portfolio import PortfolioMetrics
        >>>
        >>> portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
        >>> portfolio.record_trade("BTCUSDT", "BUY", 0.1, 67000)
        >>> portfolio.update_prices({"BTCUSDT": 68000})
        >>>
        >>> stats = PortfolioMetrics.compute_stats(portfolio)
        >>> print(f"Total value: ${stats.total_value:,.2f}")
        >>> print(f"Returns: {stats.total_return_pct:.2f}%")
    """

    @staticmethod
    def compute_stats(portfolio: 'PortfolioManager') -> PortfolioStats:
        """
        Compute complete portfolio statistics.

        Args:
            portfolio: PortfolioManager instance

        Returns:
            PortfolioStats model with all computed metrics
        """
        # Compute aggregate metrics
        total_value = PortfolioMetrics._compute_total_value(portfolio)
        position_value = PortfolioMetrics._compute_position_value(portfolio)
        unrealized_pnl = PortfolioMetrics._compute_unrealized_pnl(portfolio)
        total_pnl = PortfolioMetrics._compute_total_pnl(portfolio, unrealized_pnl)
        returns = PortfolioMetrics._compute_returns(portfolio, total_value)
        drawdown = PortfolioMetrics._compute_drawdown(portfolio, total_value)
        active_positions = PortfolioMetrics._count_active_positions(portfolio)

        # Compute per-position statistics
        position_stats = {}
        for symbol, pos in portfolio.positions.items():
            if pos["quantity"] > 0:
                position_stats[symbol] = PortfolioMetrics._compute_position_stats(pos)

        return PortfolioStats(
            initial_balance=portfolio.initial_balance,
            cash_balance=portfolio.cash_balance,
            position_value=position_value,
            total_value=total_value,
            realized_pnl=portfolio.realized_pnl,
            unrealized_pnl=unrealized_pnl,
            total_pnl=total_pnl,
            returns=returns,
            drawdown=drawdown,
            total_commission=portfolio.total_commission,
            total_trades=portfolio.total_trades,
            active_positions=active_positions,
            positions=position_stats,
        )

    @staticmethod
    def _compute_total_value(portfolio: 'PortfolioManager') -> float:
        """Compute total portfolio value (cash + positions)."""
        position_value = sum(pos["value"] for pos in portfolio.positions.values())
        return portfolio.cash_balance + position_value

    @staticmethod
    def _compute_position_value(portfolio: 'PortfolioManager') -> float:
        """Compute total value of all positions."""
        return sum(pos["value"] for pos in portfolio.positions.values())

    @staticmethod
    def _compute_unrealized_pnl(portfolio: 'PortfolioManager') -> float:
        """Compute total unrealized PnL across all positions."""
        return sum(pos["unrealized_pnl"] for pos in portfolio.positions.values())

    @staticmethod
    def _compute_total_pnl(portfolio: 'PortfolioManager', unrealized_pnl: float) -> float:
        """Compute total PnL (realized + unrealized)."""
        return portfolio.realized_pnl + unrealized_pnl

    @staticmethod
    def _compute_returns(portfolio: 'PortfolioManager', total_value: float) -> float:
        """
        Compute returns since inception.

        Returns:
            Returns as decimal (0.05 = 5%)
        """
        return (total_value - portfolio.initial_balance) / portfolio.initial_balance

    @staticmethod
    def _compute_drawdown(portfolio: 'PortfolioManager', total_value: float) -> float:
        """
        Compute drawdown from initial balance.

        Returns:
            Drawdown as decimal (0.20 = 20%)
        """
        drawdown = (portfolio.initial_balance - total_value) / portfolio.initial_balance
        return max(0, drawdown)

    @staticmethod
    def _count_active_positions(portfolio: 'PortfolioManager') -> int:
        """Count number of symbols with open positions."""
        return sum(1 for pos in portfolio.positions.values() if pos["quantity"] > 0)

    @staticmethod
    def _compute_position_stats(position: dict) -> PositionStats:
        """
        Compute statistics for a single position.

        Args:
            position: Position dictionary with quantity, prices, etc.

        Returns:
            PositionStats model
        """
        entry_value = position["quantity"] * position["entry_price"]
        unrealized_pnl_pct = (
            position["unrealized_pnl"] / entry_value if entry_value > 0 else 0.0
        )

        return PositionStats(
            quantity=position["quantity"],
            entry_price=position["entry_price"],
            current_price=position["current_price"],
            value=position["value"],
            unrealized_pnl=position["unrealized_pnl"],
            unrealized_pnl_pct=unrealized_pnl_pct,
        )
