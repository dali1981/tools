"""
Live market data provider interface.

Provides recent/live OHLCV data by bar count (limit parameter).

Used for:
- Live trading (fetch recent bars for indicator computation)
- Real-time strategy execution
- Rolling window analysis

All implementations return data sorted by timestamp (ascending).
"""

from abc import ABC, abstractmethod
import polars as pl


class LiveMarketDataProvider(ABC):
    """
    Abstract base class for live market data providers.

    Fetches recent OHLCV bars using a limit parameter (e.g., "last 100 bars").
    This is appropriate for live trading where you always want the most recent data.

    For historical backtesting with specific date ranges, use HistoricalMarketDataProvider instead.

    Example:
        >>> from tools.execution import BinanceExchange
        >>> from tools.market_data import BinanceMarketDataProvider
        >>>
        >>> exchange = BinanceExchange(api_key=key, api_secret=secret)
        >>> provider = BinanceMarketDataProvider(exchange)
        >>>
        >>> # Fetch last 100 hourly bars
        >>> df = provider.get_ohlcv("BTCUSDT", interval="1h", limit=100)
    """

    @abstractmethod
    def get_ohlcv(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 100,
    ) -> pl.DataFrame:
        """
        Fetch N most recent OHLCV bars for a single symbol.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            interval: Timeframe (e.g., "1h", "4h", "1d", "5m")
            limit: Number of most recent bars to fetch

        Returns:
            Polars DataFrame with columns:
                - symbol: str
                - timestamp: datetime (timezone-aware or naive UTC)
                - open: float
                - high: float
                - low: float
                - close: float
                - volume: float

            Data is sorted by timestamp in ascending order.

        Raises:
            Exception: If data fetch fails or symbol not found
        """
        pass

    def get_ohlcv_multi(
        self,
        symbols: list[str],
        interval: str = "1h",
        limit: int = 100,
    ) -> pl.DataFrame:
        """
        Fetch N most recent bars for multiple symbols.

        Default implementation concatenates individual get_ohlcv() calls.
        Subclasses can override for batch optimization (e.g., parallel requests).

        Args:
            symbols: List of trading symbols
            interval: Timeframe
            limit: Number of bars per symbol

        Returns:
            Long-format DataFrame with all symbols stacked vertically,
            sorted by timestamp ascending.

        Raises:
            Exception: If any symbol fetch fails
        """
        dfs = []
        for symbol in symbols:
            df = self.get_ohlcv(symbol, interval=interval, limit=limit)
            dfs.append(df)

        if not dfs:
            return pl.DataFrame(schema={
                "symbol": pl.Utf8,
                "timestamp": pl.Datetime,
                "open": pl.Float64,
                "high": pl.Float64,
                "low": pl.Float64,
                "close": pl.Float64,
                "volume": pl.Float64,
            })

        return pl.concat(dfs, how="vertical")
