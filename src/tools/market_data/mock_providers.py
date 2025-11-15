"""
Mock market data providers for testing.

Provides both LiveMarketDataProvider and HistoricalMarketDataProvider implementations
that return pre-configured data without external calls.
"""

from datetime import datetime
import polars as pl

from tools.market_data.base_live import LiveMarketDataProvider
from tools.market_data.base_historical import HistoricalMarketDataProvider


class MockLiveMarketDataProvider(LiveMarketDataProvider):
    """
    Mock live data provider for testing.

    Returns pre-configured DataFrames, using tail(limit) to simulate
    fetching recent bars.

    Example:
        >>> import polars as pl
        >>> from datetime import datetime
        >>>
        >>> # Create mock data (1000 bars)
        >>> mock_data = pl.DataFrame({
        ...     "symbol": ["BTCUSDT"] * 1000,
        ...     "timestamp": pl.datetime_range(
        ...         datetime(2024, 1, 1),
        ...         datetime(2024, 12, 31),
        ...         "1h",
        ...         eager=True
        ...     )[:1000],
        ...     "open": [50000.0] * 1000,
        ...     "high": [51000.0] * 1000,
        ...     "low": [49000.0] * 1000,
        ...     "close": [50500.0] * 1000,
        ...     "volume": [1000.0] * 1000,
        ... })
        >>>
        >>> provider = MockLiveMarketDataProvider({"BTCUSDT": mock_data})
        >>> df = provider.get_ohlcv("BTCUSDT", limit=100)  # Returns last 100 bars
        >>> len(df)
        100
    """

    def __init__(self, data: dict[str, pl.DataFrame]):
        """
        Initialize with pre-configured data.

        Args:
            data: Dict mapping symbol → OHLCV DataFrame
                 Each DataFrame should have columns: symbol, timestamp, open, high, low, close, volume
        """
        self.data = data

    def get_ohlcv(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 100,
    ) -> pl.DataFrame:
        """
        Return last N rows from mock data to simulate fetching recent bars.

        Args:
            symbol: Trading symbol
            interval: Ignored (mock data is pre-configured)
            limit: Number of most recent bars to return

        Returns:
            Polars DataFrame with last N rows of mock OHLCV data

        Raises:
            KeyError: If symbol not found in mock data
        """
        if symbol not in self.data:
            raise KeyError(f"Mock data not configured for symbol: {symbol}")

        df = self.data[symbol]

        # Return most recent `limit` rows (simulates fetching recent data)
        return df.tail(limit)


class MockHistoricalMarketDataProvider(HistoricalMarketDataProvider):
    """
    Mock historical data provider for testing.

    Returns pre-configured DataFrames, filtering by date range.

    Example:
        >>> import polars as pl
        >>> from datetime import datetime
        >>>
        >>> # Create mock data (full history)
        >>> mock_data = pl.DataFrame({
        ...     "symbol": ["BTCUSDT"] * 365,
        ...     "timestamp": pl.datetime_range(
        ...         datetime(2024, 1, 1),
        ...         datetime(2024, 12, 31),
        ...         "1d",
        ...         eager=True
        ...     ),
        ...     "open": [50000.0] * 365,
        ...     "high": [51000.0] * 365,
        ...     "low": [49000.0] * 365,
        ...     "close": [50500.0] * 365,
        ...     "volume": [1000.0] * 365,
        ... })
        >>>
        >>> provider = MockHistoricalMarketDataProvider({"BTCUSDT": mock_data})
        >>>
        >>> # Fetch January 2024 data
        >>> df = provider.get_ohlcv(
        ...     "BTCUSDT",
        ...     start_date=datetime(2024, 1, 1),
        ...     end_date=datetime(2024, 1, 31)
        ... )
        >>> len(df)
        31
    """

    def __init__(self, data: dict[str, pl.DataFrame]):
        """
        Initialize with pre-configured data.

        Args:
            data: Dict mapping symbol → OHLCV DataFrame
                 Each DataFrame should have columns: symbol, timestamp, open, high, low, close, volume
        """
        self.data = data

    def get_ohlcv(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = "1h",
    ) -> pl.DataFrame:
        """
        Return filtered data for date range.

        Args:
            symbol: Trading symbol
            interval: Ignored (mock data is pre-configured)
            start_date: Start of date range (inclusive)
            end_date: End of date range (inclusive)

        Returns:
            Polars DataFrame filtered to date range

        Raises:
            ValueError: If start_date > end_date
            KeyError: If symbol not found in mock data
        """
        if start_date > end_date:
            raise ValueError(
                f"start_date ({start_date}) must be <= end_date ({end_date})"
            )

        if symbol not in self.data:
            raise KeyError(f"Mock data not configured for symbol: {symbol}")

        df = self.data[symbol]

        # Filter by date range
        return df.filter(
            (pl.col("timestamp") >= start_date) &
            (pl.col("timestamp") <= end_date)
        )
