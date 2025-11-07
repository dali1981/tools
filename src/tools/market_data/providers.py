"""
Market Data Provider Interface

This module provides abstractions for fetching historical OHLCV data from various sources.
The MarketDataProvider interface decouples strategies from specific data sources, enabling:
- Testing with mock data
- Support for multiple backends (Binance, Delta Lake, CSV, etc.)
- Clear separation between data fetching and signal generation

Example:
    >>> from tools.market_data import BinanceMarketDataProvider
    >>> from tools.execution import BinanceExchange
    >>>
    >>> exchange = BinanceExchange(api_key=key, api_secret=secret, testnet=True)
    >>> provider = BinanceMarketDataProvider(exchange)
    >>> df = provider.get_ohlcv("BTCUSDT", interval="1h", limit=100)
"""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Union

import pandas as pd
import polars as pl

if TYPE_CHECKING:
    from tools.execution.exchange.binance import BinanceExchange
    from tools.execution.executors.binance_clean import BinanceExecutor


class MarketDataProvider(ABC):
    """
    Abstract base class for market data providers.

    All implementations must return standardized OHLCV data with columns:
    - symbol: str
    - timestamp: datetime
    - open: float
    - high: float
    - low: float
    - close: float
    - volume: float
    """

    @abstractmethod
    def get_ohlcv(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 100,
    ) -> pl.DataFrame:
        """
        Fetch OHLCV data for a single symbol.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            interval: Timeframe (e.g., "1h", "4h", "1d")
            limit: Number of bars to fetch

        Returns:
            Polars DataFrame with standardized OHLCV columns
        """
        pass

    def get_ohlcv_multi(
        self,
        symbols: list[str],
        interval: str = "1h",
        limit: int = 100,
    ) -> pl.DataFrame:
        """
        Fetch OHLCV data for multiple symbols.

        Default implementation concatenates individual get_ohlcv() calls.
        Subclasses can override for more efficient batch fetching.

        Args:
            symbols: List of trading symbols
            interval: Timeframe (e.g., "1h", "4h", "1d")
            limit: Number of bars to fetch per symbol

        Returns:
            Polars DataFrame with all symbols stacked
        """
        dfs = []
        for symbol in symbols:
            df = self.get_ohlcv(symbol, interval=interval, limit=limit)
            dfs.append(df)

        if not dfs:
            # Return empty DataFrame with correct schema
            return pl.DataFrame(
                schema={
                    "symbol": pl.Utf8,
                    "timestamp": pl.Datetime,
                    "open": pl.Float64,
                    "high": pl.Float64,
                    "low": pl.Float64,
                    "close": pl.Float64,
                    "volume": pl.Float64,
                }
            )

        return pl.concat(dfs, how="vertical")


class BinanceMarketDataProvider(MarketDataProvider):
    """
    Market data provider backed by Binance API.

    Uses BinanceExchange to fetch historical kline data and converts
    it to the standardized OHLCV format.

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
        Fetch OHLCV data from Binance API.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            interval: Binance interval (e.g., "1h", "4h", "1d")
            limit: Number of bars to fetch (max 1000)

        Returns:
            Polars DataFrame with standardized OHLCV columns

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


class DeltaLakeMarketDataProvider(MarketDataProvider):
    """
    Market data provider backed by Delta Lake on S3/MinIO.

    This provider loads OHLCV data directly from Delta Lake tables stored
    in S3-compatible storage (MinIO, AWS S3, etc.).

    Example:
        >>> provider = DeltaLakeMarketDataProvider(
        ...     table_path="s3://binance-data/warehouse/liquid_100_5m",
        ...     endpoint_url="http://localhost:9000",
        ...     access_key="minioadmin",
        ...     secret_key="minioadmin"
        ... )
        >>> df = provider.get_ohlcv("BTCUSDT", interval="5m", limit=100)
    """

    def __init__(
        self,
        table_path: str,
        endpoint_url: str = None,
        access_key: str = None,
        secret_key: str = None,
        region: str = "us-east-1",
    ):
        """
        Initialize provider with Delta Lake connection details.

        Args:
            table_path: Base S3 path to Delta Lake tables
                       (e.g., "s3://bucket/warehouse/liquid_100_5m")
            endpoint_url: S3 endpoint URL (e.g., "http://localhost:9000" for MinIO)
            access_key: AWS/MinIO access key (defaults to env AWS_ACCESS_KEY_ID)
            secret_key: AWS/MinIO secret key (defaults to env AWS_SECRET_ACCESS_KEY)
            region: AWS region (default: "us-east-1")
        """
        import os

        self.table_path = table_path
        self.endpoint_url = endpoint_url or os.environ.get("AWS_ENDPOINT_URL")
        self.access_key = access_key or os.environ.get("AWS_ACCESS_KEY_ID")
        self.secret_key = secret_key or os.environ.get("AWS_SECRET_ACCESS_KEY")
        self.region = region

        # Configure S3 environment for Delta Lake
        self._configure_s3_env()

    def _configure_s3_env(self):
        """Configure S3 environment variables for Delta Lake."""
        import os

        if self.access_key:
            os.environ["AWS_ACCESS_KEY_ID"] = self.access_key
        if self.secret_key:
            os.environ["AWS_SECRET_ACCESS_KEY"] = self.secret_key
        if self.region:
            os.environ["AWS_REGION"] = self.region

        if self.endpoint_url:
            os.environ["AWS_ENDPOINT_URL"] = self.endpoint_url
            os.environ["AWS_ALLOW_HTTP"] = "true"
            os.environ["AWS_S3_ALLOW_UNSAFE_RENAME"] = "true"

    def get_ohlcv(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 100,
    ) -> pl.DataFrame:
        """
        Fetch OHLCV data from Delta Lake.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            interval: Timeframe (e.g., "1h", "4h", "1d", "5m")
            limit: Number of most recent bars to return

        Returns:
            Polars DataFrame with standardized OHLCV columns

        Raises:
            Exception: If Delta Lake table cannot be loaded
        """
        from deltalake import DeltaTable

        # Construct table path: {base_path}/{symbol}_{interval}/
        # e.g., s3://bucket/warehouse/liquid_100_5m/btcusdt_5m/
        table_name = f"{symbol.lower()}_{interval.lower()}"
        full_table_path = f"{self.table_path}/{table_name}"

        # Load Delta table
        dt = DeltaTable(full_table_path)
        arrow_table = dt.to_pyarrow_table()
        df = pl.from_arrow(arrow_table)

        # Normalize column names
        if "open_time" in df.columns and "timestamp" not in df.columns:
            df = df.rename({"open_time": "timestamp"})
        elif "close_time" in df.columns and "timestamp" not in df.columns:
            df = df.rename({"close_time": "timestamp"})

        # Convert timestamp to datetime
        if "timestamp" in df.columns:
            if df["timestamp"].dtype != pl.Datetime:
                max_ts = df["timestamp"].max()
                if max_ts is not None and max_ts > 1e12:  # Milliseconds
                    df = df.with_columns(
                        pl.col("timestamp").cast(pl.Datetime("ms")).alias("timestamp")
                    )
                else:  # Seconds
                    df = df.with_columns(
                        (pl.col("timestamp") * 1000)
                        .cast(pl.Datetime("ms"))
                        .alias("timestamp")
                    )

        # Convert price fields to float
        for col in ["open", "high", "low", "close", "price"]:
            if col in df.columns:
                df = df.with_columns(pl.col(col).cast(pl.Float64))

        # Handle volume/quantity columns
        if "quantity" in df.columns and "volume" not in df.columns:
            df = df.with_columns(pl.col("quantity").cast(pl.Float64).alias("volume"))
        elif "volume" in df.columns:
            df = df.with_columns(pl.col("volume").cast(pl.Float64))

        # Add symbol column if not present
        if "symbol" not in df.columns:
            df = df.with_columns(pl.lit(symbol).alias("symbol"))

        # Sort by timestamp and take most recent `limit` rows
        df = df.sort("timestamp", descending=True).head(limit)

        # Sort back to ascending order
        df = df.sort("timestamp", descending=False)

        # Select and order columns to match standard schema
        return df.select(["symbol", "timestamp", "open", "high", "low", "close", "volume"])


class MockMarketDataProvider(MarketDataProvider):
    """
    Mock market data provider for testing.

    Returns pre-configured DataFrames without making any external calls.

    Example:
        >>> import polars as pl
        >>> mock_data = pl.DataFrame({
        ...     "symbol": ["BTCUSDT"] * 100,
        ...     "timestamp": pl.datetime_range(...),
        ...     "open": [50000.0] * 100,
        ...     "high": [51000.0] * 100,
        ...     "low": [49000.0] * 100,
        ...     "close": [50500.0] * 100,
        ...     "volume": [1000.0] * 100,
        ... })
        >>> provider = MockMarketDataProvider({"BTCUSDT": mock_data})
        >>> df = provider.get_ohlcv("BTCUSDT")
    """

    def __init__(self, data: dict[str, pl.DataFrame]):
        """
        Initialize with pre-configured data.

        Args:
            data: Dictionary mapping symbol -> OHLCV DataFrame
        """
        self.data = data

    def get_ohlcv(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 100,
    ) -> pl.DataFrame:
        """
        Return pre-configured mock data.

        Args:
            symbol: Trading symbol
            interval: Ignored (mock data is pre-configured)
            limit: Number of most recent bars to return

        Returns:
            Polars DataFrame with mock OHLCV data

        Raises:
            KeyError: If symbol not found in mock data
        """
        if symbol not in self.data:
            raise KeyError(f"Mock data not configured for symbol: {symbol}")

        df = self.data[symbol]

        # Return most recent `limit` rows
        return df.tail(limit)
