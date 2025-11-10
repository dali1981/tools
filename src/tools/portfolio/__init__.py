"""
Portfolio Management Module

Pure state tracking: positions + cash.

Key Components:
- Portfolio (ABC): Abstract base class defining portfolio interface
- PortfolioManager: Multi-symbol position tracking (pure state, no recording/metrics)
- TradeRecorder: Optional SQLite trade persistence

Example:
    >>> from tools.portfolio import PortfolioManager
    >>>
    >>> portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT", "ETHUSDT"])
    >>>
    >>> # Update position (called by executor)
    >>> portfolio.update_position("BTCUSDT", 0.1, 67000)
    >>> portfolio.cash -= (0.1 * 67000 + commission)
    >>>
    >>> # Get value
    >>> prices = {"BTCUSDT": 68000, "ETHUSDT": 3500}
    >>> total_value = portfolio.value(prices)
    >>> position_value = portfolio.position_value(prices)
"""

from tools.portfolio.base import Portfolio
from tools.portfolio.manager import PortfolioManager
from tools.portfolio.recorder import TradeRecorder

__all__ = ["Portfolio", "PortfolioManager", "TradeRecorder"]
