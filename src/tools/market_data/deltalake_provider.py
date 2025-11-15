"""
Delta Lake market data provider (Historical).

Provides historical OHLCV data from Delta Lake tables using date ranges.
"""

from datetime import datetime
import polars as pl

from tools.market_data.base_historical import HistoricalMarketDataProvider


class DeltaLakeMarketDataProvider(HistoricalMarketDataProvider):
    """
    Historical market data provider backed by Delta Lake on S3/MinIO.

    This provider loads OHLCV data directly from Delta Lake tables stored
    in S3-compatible storage (MinIO, AWS S3, etc.) for specific date ranges.

    For live/recent data queries, use BinanceMarketDataProvider instead.

    Example:
        >>> from datetime import datetime
        >>> provider = DeltaLakeMarketDataProvider(
        ...     table_path="s3://binance-data/warehouse/liquid_100_5m",
        ...     endpoint_url="http://localhost:9000",
        ...     access_key="minioadmin",
        ...     secret_key="minioadmin"
        ... )
        >>> df = provider.get_ohlcv(
        ...     "BTCUSDT",
        ...     interval="5m",
        ...     start_date=datetime(2024, 1, 1),
        ...     end_date=datetime(2024, 12, 31)
        ... )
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
        start_date: datetime,
        end_date: datetime,
        interval: str,
    ) -> pl.DataFrame:
        """
        Fetch OHLCV data from Delta Lake for a date range.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            interval: Timeframe (e.g., "1h", "4h", "1d", "5m")
            start_date: Start of date range (inclusive)
            end_date: End of date range (inclusive)

        Returns:
            Polars DataFrame with standardized OHLCV columns,
            filtered to the date range and sorted by timestamp (ascending).

        Raises:
            ValueError: If start_date > end_date
            Exception: If Delta Lake table cannot be loaded
        """
        if start_date > end_date:
            raise ValueError(
                f"start_date ({start_date}) must be <= end_date ({end_date})"
            )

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

        # CHANGED: Filter by date range instead of taking last N rows
        df = df.filter(
            (pl.col("timestamp") >= start_date) &
            (pl.col("timestamp") <= end_date)
        )

        # Sort by timestamp (ascending)
        df = df.sort("timestamp", descending=False)

        # Select and order columns to match standard schema
        return df.select(["symbol", "timestamp", "open", "high", "low", "close", "volume"])

    def list_available_symbols(self, interval: str) -> list[str]:
        """
        List all symbols available in the data source.

        Scans the table_path directory for subdirectories matching {symbol}_{interval}/

        Args:
            interval: Timeframe (e.g., "1h", "5m", "1d")

        Returns:
            List of symbol names (e.g., ["BTCUSDT", "ETHUSDT", ...])
            Empty list if no symbols found.
        """
        import re
        from deltalake import DeltaTable

        # Parse the S3 path
        # Format: s3://bucket/path/to/tables
        if not self.table_path.startswith("s3://"):
            raise ValueError(f"table_path must start with 's3://': {self.table_path}")

        # Use filesystem to list directories
        try:
            import pyarrow.fs as pafs

            # Create S3 filesystem
            if self.endpoint_url:
                fs = pafs.S3FileSystem(
                    access_key=self.access_key,
                    secret_key=self.secret_key,
                    endpoint_override=self.endpoint_url.replace("http://", "").replace("https://", ""),
                    scheme="http" if "http://" in self.endpoint_url else "https",
                    region=self.region,
                )
            else:
                fs = pafs.S3FileSystem(
                    access_key=self.access_key,
                    secret_key=self.secret_key,
                    region=self.region,
                )

            # Remove s3:// prefix for filesystem API
            path = self.table_path.replace("s3://", "")

            # List directories
            try:
                file_info = fs.get_file_info(pafs.FileSelector(path, recursive=False))
            except Exception:
                # Directory doesn't exist or is inaccessible
                return []

            # Filter for directories matching {symbol}_{interval}/
            pattern = re.compile(rf"^(.+)_{re.escape(interval.lower())}$")
            symbols = []

            for info in file_info:
                if info.type == pafs.FileType.Directory:
                    # Extract directory name
                    dir_name = info.path.split("/")[-1]
                    match = pattern.match(dir_name)
                    if match:
                        # Convert back to uppercase symbol
                        symbol = match.group(1).upper()
                        symbols.append(symbol)

            return sorted(symbols)

        except Exception as e:
            # If filesystem approach fails, return empty list
            # (could log warning here)
            return []

    def get_date_range(
        self,
        symbol: str,
        interval: str,
    ) -> tuple[datetime, datetime] | None:
        """
        Get available date range for a symbol.

        Queries Delta table metadata to find min/max timestamps.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            interval: Timeframe (e.g., "1h", "5m", "1d")

        Returns:
            Tuple of (min_timestamp, max_timestamp) if data exists.
            None if symbol/interval combination not found.
        """
        from deltalake import DeltaTable

        table_name = f"{symbol.lower()}_{interval.lower()}"
        full_table_path = f"{self.table_path}/{table_name}"

        try:
            # Load Delta table
            dt = DeltaTable(full_table_path)
            arrow_table = dt.to_pyarrow_table()
            df = pl.from_arrow(arrow_table)

            # Find timestamp column
            timestamp_col = None
            if "timestamp" in df.columns:
                timestamp_col = "timestamp"
            elif "open_time" in df.columns:
                timestamp_col = "open_time"
            elif "close_time" in df.columns:
                timestamp_col = "close_time"
            else:
                return None

            # Convert to datetime if needed
            if df[timestamp_col].dtype != pl.Datetime:
                max_ts = df[timestamp_col].max()
                if max_ts is not None and max_ts > 1e12:  # Milliseconds
                    df = df.with_columns(
                        pl.col(timestamp_col).cast(pl.Datetime("ms"))
                    )
                else:  # Seconds
                    df = df.with_columns(
                        (pl.col(timestamp_col) * 1000).cast(pl.Datetime("ms"))
                    )

            # Get min/max
            min_ts = df[timestamp_col].min()
            max_ts = df[timestamp_col].max()

            if min_ts is None or max_ts is None:
                return None

            # Convert to Python datetime (strip timezone if present)
            if hasattr(min_ts, 'replace'):
                min_dt = min_ts.replace(tzinfo=None) if min_ts.tzinfo else min_ts
                max_dt = max_ts.replace(tzinfo=None) if max_ts.tzinfo else max_ts
            else:
                min_dt = min_ts
                max_dt = max_ts

            return (min_dt, max_dt)

        except Exception:
            # Table doesn't exist or can't be loaded
            return None

    def has_symbol(self, symbol: str, interval: str) -> bool:
        """
        Check if symbol data exists.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            interval: Timeframe (e.g., "1h", "5m", "1d")

        Returns:
            True if data exists for symbol/interval, False otherwise.
        """
        from deltalake import DeltaTable

        table_name = f"{symbol.lower()}_{interval.lower()}"
        full_table_path = f"{self.table_path}/{table_name}"

        try:
            # Try to load Delta table
            dt = DeltaTable(full_table_path)
            return True
        except Exception:
            # Table doesn't exist or can't be loaded
            return False
