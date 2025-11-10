"""
Portfolio abstract base class.

Defines the interface that all portfolio implementations must follow.
"""

from abc import ABC, abstractmethod
from typing import Dict


class Portfolio(ABC):
    """
    Abstract base class for portfolio management.

    Portfolio = pure state (positions + cash).
    No recording, no metrics, no persistence. Just state.
    """

    @abstractmethod
    def value(self, prices: Dict[str, float]) -> float:
        """
        Get total portfolio value at given prices.

        Args:
            prices: Market prices for all symbols

        Returns:
            Total portfolio value (cash + positions)
        """
        pass

    @abstractmethod
    def position_value(self, prices: Dict[str, float]) -> float:
        """
        Get total position value at given prices (excluding cash).

        Args:
            prices: Market prices for all symbols

        Returns:
            Total position value
        """
        pass

    @abstractmethod
    def update_position(self, symbol: str, quantity: float, entry_price: float):
        """
        Update position directly (called by executor).

        Args:
            symbol: Trading symbol
            quantity: New position quantity (0 to close)
            entry_price: Entry price for this position
        """
        pass
