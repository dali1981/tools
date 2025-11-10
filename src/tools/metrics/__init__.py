"""
Metrics computation module.

Provides classes for computing statistics and metrics across the trading system.

Key Components:
- PortfolioMetrics: Compute portfolio statistics from PortfolioManager state (current snapshot)
- LiveMetrics: Compute time-series metrics from PortfolioManager history (Sharpe, Sortino, etc.)
- CommonMetrics: Shared computation logic for live and backtest metrics

Design Pattern:
- Pydantic models (tools.core.models) = Immutable data structures
- Metrics classes (tools.metrics) = Computation logic
- Manager classes (respective modules) = State tracking

Example (current snapshot):
    >>> from tools.portfolio import PortfolioManager
    >>> from tools.metrics.portfolio import PortfolioMetrics
    >>>
    >>> portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
    >>> portfolio.record_trade("BTCUSDT", "BUY", 0.1, 67000)
    >>> portfolio.update_prices({"BTCUSDT": 68000})
    >>>
    >>> # Compute current snapshot metrics
    >>> stats = PortfolioMetrics.compute_stats(portfolio)
    >>> print(stats.total_value)
    >>> print(stats.returns)

Example (time-series metrics):
    >>> from tools.metrics.live import LiveMetrics
    >>>
    >>> # After recording snapshots during trading
    >>> metrics = LiveMetrics.compute_time_series_metrics(
    ...     portfolio=portfolio,
    ...     lookback_periods=100,
    ...     frequency="5min"
    ... )
    >>> print(f"Sharpe Ratio: {metrics.risk.sharpe_ratio:.2f}")
    >>> print(f"Max Drawdown: {metrics.drawdown.max_drawdown_pct:.2f}%")
"""

from tools.metrics.portfolio import PortfolioMetrics
from tools.metrics.live import LiveMetrics
from tools.metrics.common import CommonMetrics, AnnualizationFactors
from tools.metrics.pnl import PnLCalculator

__all__ = [
    "PortfolioMetrics",
    "LiveMetrics",
    "CommonMetrics",
    "AnnualizationFactors",
    "PnLCalculator",
]

__version__ = "0.2.0"
