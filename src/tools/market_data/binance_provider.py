"""
Binance market data provider (Live).

Provides recent OHLCV data from Binance API using limit parameter.
"""

from typing import Union, TYPE_CHECKING
import pandas as pd
import polars as pl

from tools.market_data.base_live import LiveMarketDataProvider

if TYPE_CHECKING:
    from tools.execution.exchange.binance import BinanceExchange
    from tools.execution.executors.binance_clean import BinanceExecutor


class BinanceMarketDataProvider(LiveMarketDataProvider):
    """
    Live market data provider backed by Binance API.

    Uses BinanceExchange to fetch recent kline data (last N bars) and converts
    it to the standardized OHLCV format.

    For historical date-range queries, use DeltaLakeMarketDataProvider instead.

    Example:
        >>> from tools.execution import BinanceExchange
        >>> exchange = BinanceExchange(api_key=key, api_secret=secret, testnet=True)
        >>> provider = BinanceMarketDataProvider(exchange)
        >>> df = provider.get_ohlcv("BTCUSDT", interval="1h", limit=100)

        Backward compatible with BinanceExecutor:
        >>> from tools.execution import BinanceExecutor
        >>> executor = BinanceExecutor(api_key=key, api_secret=secret)
        >>> provider = BinanceMarketDataProvider(executor)  # Uses executor.exchange internally
    """

    def __init__(self, exchange: Union["BinanceExchange", "BinanceExecutor"]):
        """
        Initialize provider with a BinanceExchange.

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

    def get_ohlcv(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 100,
    ) -> pl.DataFrame:
        """
        Fetch N most recent OHLCV bars from Binance API.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            interval: Binance interval (e.g., "1h", "4h", "1d", "5m")
            limit: Number of most recent bars to fetch (max 1000)

        Returns:
            Polars DataFrame with standardized OHLCV columns,
            sorted by timestamp in ascending order.

        Raises:
            Exception: If API request fails
        """
        # Fetch klines from Binance
        klines = self.exchange.client.get_klines(
            symbol=symbol,
            interval=interval,
            limit=limit,
        )

        # Convert to standardized format
        data = []
        for kline in klines:
            data.append(
                {
                    "symbol": symbol,
                    "timestamp": pd.to_datetime(kline[0], unit="ms"),
                    "open": float(kline[1]),
                    "high": float(kline[2]),
                    "low": float(kline[3]),
                    "close": float(kline[4]),
                    "volume": float(kline[5]),
                }
            )

        # Return as Polars DataFrame
        return pl.DataFrame(data)
