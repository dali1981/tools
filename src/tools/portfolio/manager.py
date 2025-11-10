"""
Portfolio manager - pure state (positions + cash).

No recording, no metrics, no persistence. Just state tracking.
"""

import logging
from typing import Dict, List

from tools.portfolio.base import Portfolio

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
        >>> # Update position
        >>> portfolio.update_position("BTCUSDT", 0.1, 67000)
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

        # Positions: symbol → quantity
        self.positions: Dict[str, float] = {symbol: 0.0 for symbol in symbols}

        # Entry prices: symbol → entry price
        self.entry_prices: Dict[str, float] = {symbol: 0.0 for symbol in symbols}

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
            self.positions[symbol] * prices.get(symbol, 0.0)
            for symbol in self.positions
            if self.positions[symbol] > 0
        )

    def update_position(self, symbol: str, quantity: float, entry_price: float):
        """
        Update position directly (called by executor).

        Args:
            symbol: Trading symbol
            quantity: New position quantity (0 to close)
            entry_price: Entry price for this position
        """
        if symbol not in self.positions:
            logger.warning(f"Unknown symbol: {symbol}")
            return

        self.positions[symbol] = quantity

        if quantity > 0:
            self.entry_prices[symbol] = entry_price
        else:
            self.entry_prices[symbol] = 0.0

        logger.debug(f"Updated position: {symbol} = {quantity:.8f} @ ${entry_price:.2f}")

    def get_position(self, symbol: str) -> float:
        """Get current position quantity for a symbol."""
        return self.positions.get(symbol, 0.0)

    def get_entry_price(self, symbol: str) -> float:
        """Get entry price for a symbol."""
        return self.entry_prices.get(symbol, 0.0)

    def reset(self):
        """Reset portfolio to initial state (for testing)."""
        self.cash = self.initial_cash

        for symbol in self.positions:
            self.positions[symbol] = 0.0
            self.entry_prices[symbol] = 0.0

        logger.info("Reset portfolio to initial state")
