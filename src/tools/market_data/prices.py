"""
Live Market Price Service

Provides real-time ticker prices from exchanges.
Separate from historical OHLCV data providers.

Example:
    >>> from tools.market_data import BinanceMarketPriceService
    >>> from tools.execution import BinanceExchange
    >>>
    >>> exchange = BinanceExchange(api_key=key, api_secret=secret, testnet=True)
    >>> price_service = BinanceMarketPriceService(exchange)
    >>> prices = price_service.get_current_prices(["BTCUSDT", "ETHUSDT"])
    >>> # {"BTCUSDT": 67000.0, "ETHUSDT": 3500.0}
"""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Union
import logging

if TYPE_CHECKING:
    from tools.execution.exchange.binance import BinanceExchange
    from tools.execution.executors.binance_clean import BinanceExecutor

logger = logging.getLogger(__name__)


class MarketPriceService(ABC):
    """
    Abstract base class for live market price services.

    Provides current ticker prices for symbols.
    Separate from historical OHLCV data providers.
    """

    @abstractmethod
    def get_current_prices(self, symbols: list[str]) -> dict[str, float]:
        """
        Fetch current market prices for symbols.

        Args:
            symbols: List of trading symbols (e.g., ["BTCUSDT", "ETHUSDT"])

        Returns:
            Dictionary mapping symbol to current price

        Raises:
            RuntimeError: If price fetching fails
        """
        pass

    @abstractmethod
    def get_current_price(self, symbol: str) -> float:
        """
        Fetch current market price for a single symbol.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")

        Returns:
            Current price as float

        Raises:
            RuntimeError: If price fetching fails
        """
        pass


class BinanceMarketPriceService(MarketPriceService):
    """
    Live market price service backed by Binance API.

    Fetches real-time ticker prices using the exchange's API client.

    Example:
        >>> from tools.execution import BinanceExchange
        >>> exchange = BinanceExchange(api_key=key, api_secret=secret, testnet=True)
        >>> price_service = BinanceMarketPriceService(exchange)
        >>> prices = price_service.get_current_prices(["BTCUSDT"])
        >>> # {"BTCUSDT": 67000.0}

        Backward compatible with BinanceExecutor:
        >>> from tools.execution import BinanceExecutor
        >>> executor = BinanceExecutor(api_key=key, api_secret=secret)
        >>> price_service = BinanceMarketPriceService(executor)  # Uses executor.exchange internally
    """

    def __init__(self, exchange: Union["BinanceExchange", "BinanceExecutor"]):
        """
        Initialize price service with Binance exchange.

        Args:
            exchange: BinanceExchange instance for API access.
                     Also accepts BinanceExecutor for backward compatibility
                     (will use executor.exchange internally).
        """
        # Handle backward compatibility: BinanceExecutor has .exchange attribute
        if hasattr(exchange, 'exchange'):
            # BinanceExecutor passed - extract the exchange
            self.exchange = exchange.exchange
        else:
            # BinanceExchange passed directly
            self.exchange = exchange

    def get_current_price(self, symbol: str) -> float:
        """
        Fetch current market price for a single symbol.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")

        Returns:
            Current price as float

        Raises:
            RuntimeError: If price fetching fails
        """
        try:
            ticker = self.exchange.client.get_symbol_ticker(symbol=symbol)
            return float(ticker["price"])
        except Exception as e:
            logger.error(f"Failed to fetch price for {symbol}: {e}")
            raise RuntimeError(f"Failed to fetch price for {symbol}: {e}")

    def get_current_prices(self, symbols: list[str]) -> dict[str, float]:
        """
        Fetch current market prices for multiple symbols.

        Args:
            symbols: List of trading symbols

        Returns:
            Dictionary mapping symbol to current price

        Raises:
            RuntimeError: If any price fetching fails
        """
        prices = {}
        for symbol in symbols:
            try:
                prices[symbol] = self.get_current_price(symbol)
            except Exception as e:
                logger.error(f"Failed to fetch price for {symbol}: {e}")
                # Continue fetching other prices, set to 0.0 for failed symbols
                prices[symbol] = 0.0

        return prices


class MockMarketPriceService(MarketPriceService):
    """
    Mock market price service for testing.

    Returns pre-configured prices without making any external calls.

    Example:
        >>> price_service = MockMarketPriceService({"BTCUSDT": 67000.0, "ETHUSDT": 3500.0})
        >>> prices = price_service.get_current_prices(["BTCUSDT"])
        >>> # {"BTCUSDT": 67000.0}
    """

    def __init__(self, prices: dict[str, float]):
        """
        Initialize with pre-configured prices.

        Args:
            prices: Dictionary mapping symbol -> price
        """
        self.prices = prices

    def get_current_price(self, symbol: str) -> float:
        """
        Return pre-configured mock price.

        Args:
            symbol: Trading symbol

        Returns:
            Mock price

        Raises:
            KeyError: If symbol not found in mock prices
        """
        if symbol not in self.prices:
            raise KeyError(f"Mock price not configured for symbol: {symbol}")
        return self.prices[symbol]

    def get_current_prices(self, symbols: list[str]) -> dict[str, float]:
        """
        Return pre-configured mock prices for multiple symbols.

        Args:
            symbols: List of trading symbols

        Returns:
            Dictionary mapping symbol to mock price

        Raises:
            KeyError: If any symbol not found in mock prices
        """
        return {symbol: self.get_current_price(symbol) for symbol in symbols}
