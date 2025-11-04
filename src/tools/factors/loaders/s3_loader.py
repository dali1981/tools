"""
S3/MinIO data loader using Delta Lake.
"""
import os
from typing import Any, Dict, List, Optional
import polars as pl
from deltalake import DeltaTable
import pyarrow.compute as pc

from ..core.base import DataLoader, DataLoaderSpec
from ..exceptions import DataLoadError, FactorValidationError


class S3Loader(DataLoader):
    """
    Load multi-asset data from S3/MinIO Delta Lake.

    This loader connects to a Delta Lake table stored in S3-compatible storage
    (MinIO) and loads data for specified symbols and date ranges.

    Args:
        table_path: S3 path to Delta Lake table (e.g., 's3://bucket/warehouse/table')
        symbols: List of symbols to load (e.g., ['BTCUSDT', 'ETHUSDT'])
        start_date: Start date filter (ISO format: 'YYYY-MM-DD')
        end_date: End date filter (ISO format: 'YYYY-MM-DD')
        access_key: AWS/MinIO access key (defaults to env AWS_ACCESS_KEY_ID)
        secret_key: AWS/MinIO secret key (defaults to env AWS_SECRET_ACCESS_KEY)
        endpoint_url: S3 endpoint URL (defaults to env AWS_ENDPOINT_URL)
        region: AWS region (defaults to 'us-east-1')

    Example:
        # Load data from MinIO
        loader = S3Loader(
            table_path='s3://binance-data/warehouse/liquid_100_5m',
            symbols=['BTCUSDT', 'ETHUSDT'],
            start_date='2025-10-01',
            end_date='2025-10-31',
            endpoint_url='http://localhost:9000',
        )
        data = loader.load()
    """

    def __init__(
        self,
        table_path: str,
        symbols: List[str],
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        access_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        endpoint_url: Optional[str] = None,
        region: str = "us-east-1",
    ):
        self.table_path = table_path
        self.symbols = symbols
        self.start_date = start_date
        self.end_date = end_date
        self.access_key = access_key or os.environ.get("AWS_ACCESS_KEY_ID")
        self.secret_key = secret_key or os.environ.get("AWS_SECRET_ACCESS_KEY")
        self.endpoint_url = endpoint_url or os.environ.get("AWS_ENDPOINT_URL")
        self.region = region

        # Validate configuration
        errors = self.validate()
        if errors:
            raise FactorValidationError(
                f"Invalid S3Loader configuration: {'; '.join(errors)}"
            )

    @property
    def spec(self) -> DataLoaderSpec:
        """Return the specification for this loader."""
        return DataLoaderSpec(
            name=f"S3Loader_{len(self.symbols)}_symbols",
            symbols=self.symbols,
            start_date=self.start_date,
            end_date=self.end_date,
            frequency=None,  # Delta Lake doesn't enforce frequency
        )

    def validate(self) -> List[str]:
        """Validate loader configuration."""
        errors = []

        if not self.table_path:
            errors.append("table_path cannot be empty")

        if not self.symbols:
            errors.append("symbols list cannot be empty")

        if not self.access_key:
            errors.append("access_key must be provided or set in AWS_ACCESS_KEY_ID")

        if not self.secret_key:
            errors.append("secret_key must be provided or set in AWS_SECRET_ACCESS_KEY")

        # Validate date format if provided
        if self.start_date:
            try:
                pl.Series([self.start_date]).str.to_date()
            except Exception:
                errors.append(f"Invalid start_date format: {self.start_date}")

        if self.end_date:
            try:
                pl.Series([self.end_date]).str.to_date()
            except Exception:
                errors.append(f"Invalid end_date format: {self.end_date}")

        return errors

    def _configure_s3_env(self):
        """Configure S3 environment variables for Delta Lake."""
        os.environ["AWS_ACCESS_KEY_ID"] = self.access_key
        os.environ["AWS_SECRET_ACCESS_KEY"] = self.secret_key
        os.environ["AWS_REGION"] = self.region

        if self.endpoint_url:
            os.environ["AWS_ENDPOINT_URL"] = self.endpoint_url
            os.environ["AWS_ALLOW_HTTP"] = "true"
            os.environ["AWS_S3_ALLOW_UNSAFE_RENAME"] = "true"

    def _has_symbol_column(self, dt: DeltaTable) -> bool:
        """Check if table has a symbol column (unified table structure)."""
        try:
            schema = dt.schema()
            return any(field.name == "symbol" for field in schema)
        except Exception:
            return False

    def _load_per_symbol_tables(self) -> dict:
        """
        Load data from per-symbol tables.

        Assumes tables are organized as: {table_path}/{symbol}_5m/
        e.g., s3://bucket/warehouse/liquid_100_5m/btcusdt_5m/

        Returns:
            Dict mapping symbol to its DataFrame
        """
        symbol_data = {}

        for symbol in self.symbols:
            # Construct per-symbol table path
            symbol_table_path = f"{self.table_path}/{symbol.lower()}_5m"

            try:
                dt = DeltaTable(symbol_table_path)

                # Build filter for date range
                filters = []
                if self.start_date:
                    filters.append(pc.field("date") >= self.start_date)
                if self.end_date:
                    filters.append(pc.field("date") <= self.end_date)

                # Combine filters
                combined_filter = None
                if filters:
                    combined_filter = filters[0]
                    for f in filters[1:]:
                        combined_filter = combined_filter & f

                # Load data
                if combined_filter is not None:
                    arrow_table = dt.to_pyarrow_dataset().to_table(filter=combined_filter)
                else:
                    arrow_table = dt.to_pyarrow_table()

                # Convert to Polars
                data = pl.from_arrow(arrow_table)

                # Log if symbol has no data in date range
                if len(data) == 0:
                    print(f"WARNING: {symbol} has 0 rows after filtering (date range: {self.start_date} to {self.end_date})")

                symbol_data[symbol] = data

            except Exception as e:
                raise DataLoadError(
                    f"Failed to load symbol {symbol} from {symbol_table_path}: {str(e)}"
                )

        # Validate we got data
        if not symbol_data:
            raise DataLoadError(f"No data loaded for any symbols: {self.symbols}")

        return symbol_data

    def load(self) -> Dict[str, pl.DataFrame]:
        """
        Load data from S3/MinIO Delta Lake.

        Automatically detects table structure:
        - Unified table with 'symbol' column: Filters by symbol, returns dict
        - Per-symbol tables: Loads from {table_path}/{symbol}_5m/, returns dict

        Returns:
            Dictionary mapping symbol to its DataFrame with columns:
            [timestamp, open, high, low, close, volume, ...]

        Raises:
            DataLoadError: If data loading fails
        """
        try:
            # Configure S3 environment
            self._configure_s3_env()

            # Try to load as unified table first
            try:
                dt = DeltaTable(self.table_path)
                has_symbol_col = self._has_symbol_column(dt)

                if has_symbol_col:
                    # Unified table structure - load and split by symbol
                    unified_data = self._load_unified_table(dt)
                    data = {}
                    for symbol in self.symbols:
                        symbol_df = unified_data.filter(pl.col("symbol") == symbol)
                        if len(symbol_df) > 0:
                            # Drop symbol column since it's redundant in dict structure
                            data[symbol] = symbol_df.drop("symbol")
                else:
                    # No symbol column, likely per-symbol tables
                    data = self._load_per_symbol_tables()
            except Exception as e:
                # If unified table fails, try per-symbol tables
                if "No files in log segment" in str(e) or "not found" in str(e).lower():
                    data = self._load_per_symbol_tables()
                else:
                    raise

            # Validate we got data
            if not data:
                raise DataLoadError(
                    f"No data loaded from {self.table_path} for symbols {self.symbols}"
                )

            # Normalize each symbol's data
            normalized_data = {}
            for symbol, df in data.items():
                # Normalize column names
                if "open_time" in df.columns and "timestamp" not in df.columns:
                    df = df.rename({"open_time": "timestamp"})
                elif "close_time" in df.columns and "timestamp" not in df.columns:
                    df = df.rename({"close_time": "timestamp"})

                # Convert timestamp
                if "timestamp" in df.columns:
                    if df["timestamp"].dtype != pl.Datetime:
                        max_ts = df["timestamp"].max()
                        if max_ts is not None and max_ts > 1e12:  # Likely milliseconds
                            df = df.with_columns(
                                pl.col("timestamp")
                                .cast(pl.Datetime("ms"))
                                .alias("timestamp")
                            )
                        else:  # Likely seconds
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
                    df = df.with_columns(
                        pl.col("quantity").cast(pl.Float64).alias("volume")
                    )
                elif "volume" in df.columns:
                    df = df.with_columns(pl.col("volume").cast(pl.Float64))

                # Sort by timestamp
                df = df.sort("timestamp")

                normalized_data[symbol] = df

            return normalized_data

        except DataLoadError:
            raise
        except Exception as e:
            raise DataLoadError(
                f"Failed to load data from {self.table_path}: {str(e)}"
            ) from e

    def _load_unified_table(self, dt: DeltaTable) -> pl.DataFrame:
        """Load data from a unified table with symbol column."""
        # Build filter condition
        filters = []

        # Filter by symbols
        if self.symbols:
            symbol_filter = pc.field("symbol").isin(self.symbols)
            filters.append(symbol_filter)

        # Filter by date range
        if self.start_date:
            filters.append(pc.field("date") >= self.start_date)

        if self.end_date:
            filters.append(pc.field("date") <= self.end_date)

        # Combine filters
        combined_filter = None
        if filters:
            combined_filter = filters[0]
            for f in filters[1:]:
                combined_filter = combined_filter & f

        # Load data
        if combined_filter is not None:
            arrow_table = dt.to_pyarrow_dataset().to_table(filter=combined_filter)
        else:
            arrow_table = dt.to_pyarrow_table()

        # Convert to Polars
        return pl.from_arrow(arrow_table)
