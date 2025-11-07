"""
Portfolio Management Module

Tracks position state, PnL, and portfolio statistics.

Key Components:
- PortfolioManager: Multi-symbol position and PnL tracking

Example:
    >>> from tools.portfolio import PortfolioManager
    >>>
    >>> portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT", "ETHUSDT"])
    >>> portfolio.record_trade("BTCUSDT", "BUY", 0.1, 67000, commission=6.7)
    >>> portfolio.update_prices({"BTCUSDT": 68000})
    >>> stats = portfolio.get_stats()
"""

from tools.portfolio.manager import PortfolioManager

__all__ = ["PortfolioManager"]
