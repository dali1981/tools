"""
Base abstractions for transaction cost models.

This module defines the abstract base classes for the three cost components:
- SpreadModel: Bid-ask spread costs
- SlippageModel: Execution slippage
- MarketImpactModel: Market impact from order size
"""
from abc import ABC, abstractmethod
from typing import Dict
from datetime import datetime


class SpreadModel(ABC):
    """
    Abstract base class for bid-ask spread models.

    Represents the cost of crossing the spread when executing an order.
    Can be constant, size-dependent, or calibrated from historical data.
    """

    @abstractmethod
    def estimate_spread(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: Dict,
        timestamp: datetime,
    ) -> float:
        """
        Estimate one-way spread cost in basis points.

        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            order_size_usd: Order size in USD
            market_state: Market data dict (prices, volumes, volatility, etc.)
            timestamp: Execution time (for time-of-day effects)

        Returns:
            Spread cost in basis points (bps)
        """
        pass


class SlippageModel(ABC):
    """
    Abstract base class for slippage models.

    Represents additional adverse price movement during the execution window.
    Often correlated with order size and market volatility.
    """

    @abstractmethod
    def estimate_slippage(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: Dict,
        timestamp: datetime,
    ) -> float:
        """
        Estimate slippage cost in basis points.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            market_state: Market data dict
            timestamp: Execution time

        Returns:
            Slippage cost in basis points (bps)
        """
        pass


class MarketImpactModel(ABC):
    """
    Abstract base class for market impact models.

    Represents the price impact from executing a large order.
    Typically modeled as a function of order size relative to daily volume.
    """

    @abstractmethod
    def estimate_impact(
        self,
        symbol: str,
        order_size_usd: float,
        daily_volume_usd: float,
        market_state: Dict,
        timestamp: datetime,
    ) -> float:
        """
        Estimate market impact cost in basis points.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            daily_volume_usd: 24-hour volume in USD
            market_state: Market data dict
            timestamp: Execution time

        Returns:
            Impact cost in basis points (bps)
        """
        pass
