"""
Metrics computation module.

Provides classes for computing statistics and metrics across the trading system.

Key Components:
- PortfolioMetrics: Compute portfolio statistics from PortfolioManager state

Design Pattern:
- Pydantic models (tools.core.models) = Immutable data structures
- Metrics classes (tools.metrics) = Computation logic
- Manager classes (respective modules) = State tracking

Example:
    >>> from tools.portfolio import PortfolioManager
    >>> from tools.metrics.portfolio import PortfolioMetrics
    >>>
    >>> portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
    >>> portfolio.record_trade("BTCUSDT", "BUY", 0.1, 67000)
    >>> portfolio.update_prices({"BTCUSDT": 68000})
    >>>
    >>> # Compute metrics
    >>> stats = PortfolioMetrics.compute_stats(portfolio)
    >>> print(stats.total_value)
    >>> print(stats.returns)
"""

from tools.metrics.portfolio import PortfolioMetrics

__all__ = [
    "PortfolioMetrics",
]

__version__ = "0.1.0"
