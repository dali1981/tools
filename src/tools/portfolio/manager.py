"""
Portfolio manager - pure state (positions + cash).

No recording, no metrics, no persistence. Just state tracking.
"""

import logging
from typing import Dict, List

from tools.portfolio.base import Portfolio
from tools.core.models import Positions

logger = logging.getLogger(__name__)


class PortfolioManager(Portfolio):
    """
    Portfolio manager for multi-symbol trading.

    Pure state: positions + cash. That's it.
    - No trade recording (use TradeRecorder)
    - No PnL computation (use PnLCalculator)
    - No SQLite persistence (use TradeRecorder)

    Example:
        >>> portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT", "ETHUSDT"])
        >>>
        >>> # Update position (quantity only - no entry price tracking)
        >>> portfolio.update_position("BTCUSDT", 0.1)
        >>> portfolio.cash -= (0.1 * 67000 + commission)
        >>>
        >>> # Get value
        >>> prices = {"BTCUSDT": 68000, "ETHUSDT": 3500}
        >>> total_value = portfolio.value(prices)
    """

    def __init__(self, initial_cash: float, symbols: List[str]):
        """
        Initialize portfolio manager.

        Args:
            initial_cash: Starting cash balance (USD)
            symbols: List of trading symbols
        """
        self.initial_cash = initial_cash
        self.cash = initial_cash
        self.symbols = symbols

        # Positions: structured collection (symbol → quantity)
        self.positions = Positions(symbols)

        logger.info(
            f"Initialized PortfolioManager (cash=${initial_cash:,.2f}, {len(symbols)} symbols)"
        )

    def value(self, prices: Dict[str, float]) -> float:
        """
        Get total portfolio value.

        Args:
            prices: Market prices for all symbols

        Returns:
            Total value (cash + positions)
        """
        position_val = self.position_value(prices)
        return self.cash + position_val

    def position_value(self, prices: Dict[str, float]) -> float:
        """
        Get total position value (excluding cash).

        Args:
            prices: Market prices for all symbols

        Returns:
            Total position value
        """
        return sum(
            qty * prices.get(symbol, 0.0)
            for symbol, qty in self.positions.items()
            if qty > 0
        )

    def update_position(self, symbol: str, quantity: float):
        """
        Update position directly (called by executor).

        Args:
            symbol: Trading symbol
            quantity: New position quantity (0 to close)
        """
        try:
            self.positions.update(symbol, quantity)
            logger.debug(f"Updated position: {symbol} = {quantity:.8f}")
        except ValueError as e:
            logger.warning(f"Failed to update position: {e}")

    def get_position(self, symbol: str) -> float:
        """Get current position quantity for a symbol."""
        return self.positions.get(symbol)

    def reset(self):
        """Reset portfolio to initial state (for testing)."""
        self.cash = self.initial_cash
        self.positions.reset()
        logger.info("Reset portfolio to initial state")
