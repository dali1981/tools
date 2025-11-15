"""
Historical market data provider interface.

Provides historical OHLCV data by date range.

Used for:
- Backtesting (specific date ranges)
- Research and analysis
- Bulk data loading from data warehouses

All implementations return data sorted by timestamp (ascending).
"""

from abc import ABC, abstractmethod
from datetime import datetime
import polars as pl


class HistoricalMarketDataProvider(ABC):
    """
    Abstract base class for historical market data providers.

    Fetches OHLCV data for specific date ranges (start_date to end_date).
    This is appropriate for backtesting where you need data for a specific period.

    For live trading with recent bars, use LiveMarketDataProvider instead.

    Example:
        >>> from datetime import datetime
        >>> from tools.market_data import DeltaLakeMarketDataProvider
        >>>
        >>> provider = DeltaLakeMarketDataProvider(
        ...     table_path="s3://binance-data/warehouse/liquid_100_5m",
        ...     endpoint_url="http://localhost:9000",
        ...     access_key="minioadmin",
        ...     secret_key="minioadmin",
        ... )
        >>>
        >>> # Fetch data for Jan 2024
        >>> df = provider.get_ohlcv(
        ...     "BTCUSDT",
        ...     interval="5m",
        ...     start_date=datetime(2024, 1, 1),
        ...     end_date=datetime(2024, 1, 31),
        ... )
    """

    @abstractmethod
    def get_ohlcv(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        interval: str,
    ) -> pl.DataFrame:
        """
        Fetch OHLCV data for a date range.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            interval: Timeframe (e.g., "1h", "4h", "1d", "5m")
            start_date: Start of date range (inclusive)
            end_date: End of date range (inclusive)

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
            Only includes bars where start_date <= timestamp <= end_date.

        Raises:
            ValueError: If start_date > end_date
            Exception: If data fetch fails or symbol not found
        """
        pass

    def get_ohlcv_multi(
        self,
        symbols: list[str],
        start_date: datetime,
        end_date: datetime,
        interval: str,
    ) -> pl.DataFrame:
        """
        Fetch date range data for multiple symbols.

        Default implementation concatenates individual get_ohlcv() calls.
        Subclasses can override for batch optimization (e.g., single Delta Lake query).

        Args:
            symbols: List of trading symbols
            interval: Timeframe
            start_date: Start of date range (inclusive)
            end_date: End of date range (inclusive)

        Returns:
            Long-format DataFrame with all symbols stacked vertically,
            sorted by timestamp ascending.

        Raises:
            ValueError: If start_date > end_date
            Exception: If any symbol fetch fails
        """
        if start_date > end_date:
            raise ValueError(
                f"start_date ({start_date}) must be <= end_date ({end_date})"
            )

        dfs = []
        for symbol in symbols:
            df = self.get_ohlcv(
                symbol,
                start_date=start_date,
                end_date=end_date,
                interval=interval,
            )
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

    @abstractmethod
    def list_available_symbols(self, interval: str) -> list[str]:
        """
        List all symbols available in the data source.

        Args:
            interval: Timeframe (e.g., "1h", "5m", "1d")

        Returns:
            List of symbol names (e.g., ["BTCUSDT", "ETHUSDT", ...])
            Empty list if no symbols found.

        Example:
            >>> provider = DeltaLakeMarketDataProvider(...)
            >>> symbols = provider.list_available_symbols("5m")
            >>> print(f"Available: {symbols}")
            Available: ['BTCUSDT', 'ETHUSDT', 'BNBUSDT', ...]
        """
        pass

    @abstractmethod
    def get_date_range(
        self,
        symbol: str,
        interval: str,
    ) -> tuple[datetime, datetime] | None:
        """
        Get available date range for a symbol.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            interval: Timeframe (e.g., "1h", "5m", "1d")

        Returns:
            Tuple of (min_timestamp, max_timestamp) if data exists.
            None if symbol/interval combination not found.

        Example:
            >>> provider = DeltaLakeMarketDataProvider(...)
            >>> date_range = provider.get_date_range("BTCUSDT", "5m")
            >>> if date_range:
            ...     print(f"Data available: {date_range[0]} to {date_range[1]}")
            Data available: 2024-01-01 00:00:00 to 2024-12-31 23:55:00
        """
        pass

    @abstractmethod
    def has_symbol(self, symbol: str, interval: str) -> bool:
        """
        Check if symbol data exists.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            interval: Timeframe (e.g., "1h", "5m", "1d")

        Returns:
            True if data exists for symbol/interval, False otherwise.

        Example:
            >>> provider = DeltaLakeMarketDataProvider(...)
            >>> if provider.has_symbol("BTCUSDT", "5m"):
            ...     df = provider.get_ohlcv("BTCUSDT", start_date, end_date, "5m")
        """
        pass

    def validate_request(
        self,
        symbols: list[str],
        start_date: datetime,
        end_date: datetime,
        interval: str,
    ) -> dict[str, str]:
        """
        Validate data request before fetching.

        Checks for common issues:
        - Symbol not available
        - Requested dates outside available range
        - Invalid date range (start > end)

        Args:
            symbols: List of trading symbols
            start_date: Start of date range
            end_date: End of date range
            interval: Timeframe

        Returns:
            Dictionary mapping symbol to error message.
            Empty dict means all symbols/dates are valid.

        Example:
            >>> provider = DeltaLakeMarketDataProvider(...)
            >>> errors = provider.validate_request(
            ...     symbols=["BTCUSDT", "FAKECOIN"],
            ...     start_date=datetime(2020, 1, 1),
            ...     end_date=datetime(2024, 12, 31),
            ...     interval="5m"
            ... )
            >>> if errors:
            ...     for symbol, error in errors.items():
            ...         print(f"{symbol}: {error}")
            FAKECOIN: Symbol not found
            BTCUSDT: Data only available from 2024-01-01, requested 2020-01-01
        """
        errors = {}

        # Check date range validity
        if start_date > end_date:
            errors["_date_range"] = (
                f"start_date ({start_date}) must be <= end_date ({end_date})"
            )
            return errors

        # Check each symbol
        for symbol in symbols:
            if not self.has_symbol(symbol, interval):
                errors[symbol] = f"Symbol not found for interval {interval}"
                continue

            # Check date availability
            date_range = self.get_date_range(symbol, interval)
            if date_range is None:
                errors[symbol] = f"Could not determine date range for {symbol}"
                continue

            min_date, max_date = date_range
            if start_date < min_date:
                errors[symbol] = (
                    f"Data only available from {min_date}, requested {start_date}"
                )
            elif end_date > max_date:
                errors[symbol] = (
                    f"Data only available until {max_date}, requested {end_date}"
                )

        return errors
