"""
Data provider for backtesting.

Wraps HistoricalMarketDataProvider to provide backtest-specific data operations:
- Multi-symbol OHLCV fetching
- Price matrix preparation (for vectorized execution)
- Point-in-time price extraction

Single Responsibility: Fetch and transform historical data for backtests.
"""

import logging
from typing import List, Dict, Optional
from datetime import datetime
import polars as pl

from tools.market_data import HistoricalMarketDataProvider

logger = logging.getLogger(__name__)


class BacktestDataProvider:
    """
    Provides historical OHLCV data for backtests.

    Wraps a HistoricalMarketDataProvider and adds backtest-specific operations
    like multi-symbol fetching and price matrix preparation.

    UPDATED: Now requires HistoricalMarketDataProvider (date-range based).
    This enforces type safety: backtests must use historical data sources.

    Single Responsibility: Data fetching and transformation for backtests.

    Example:
        >>> from datetime import datetime
        >>> from tools.market_data import DeltaLakeMarketDataProvider
        >>> from tools.backtests import BacktestDataProvider
        >>>
        >>> market_data = DeltaLakeMarketDataProvider(
        ...     table_path="s3://binance-data/warehouse/liquid_100_5m",
        ...     endpoint_url="http://localhost:9000",
        ...     access_key="minioadmin",
        ...     secret_key="minioadmin"
        ... )
        >>> provider = BacktestDataProvider(market_data)
        >>>
        >>> df = provider.fetch_ohlcv_multi(
        ...     symbols=["BTCUSDT", "ETHUSDT"],
        ...     start_date=datetime(2024, 1, 1),
        ...     end_date=datetime(2024, 12, 31),
        ...     interval='5m'
        ... )
    """

    def __init__(self, data_provider: HistoricalMarketDataProvider):
        """
        Initialize backtest data provider.

        Args:
            data_provider: HistoricalMarketDataProvider for fetching OHLCV with date ranges

        CHANGED: Now requires HistoricalMarketDataProvider instead of generic MarketDataProvider.
        This prevents accidentally using LiveMarketDataProvider in backtests.
        """
        self.data_provider = data_provider

    def fetch_ohlcv_multi(
        self,
        symbols: List[str],
        start_date: datetime,
        end_date: datetime,
        interval: str,
    ) -> pl.DataFrame:
        """
        Fetch OHLCV data for multiple symbols.

        Returns long-format DataFrame with all symbols combined.

        Args:
            symbols: List of symbols to fetch
            start_date: Start date for historical data
            end_date: End date for historical data
            interval: Data interval ('1h', '4h', '1d', etc.)

        Returns:
            Long-format DataFrame with columns:
                - timestamp: Time index
                - symbol: Symbol name
                - open, high, low, close, volume: OHLCV data

        Raises:
            ValueError: If no data available for any symbol
        """
        logger.info(
            f"Fetching OHLCV data for {len(symbols)} symbols: "
            f"{start_date.date()} → {end_date.date()} ({interval})"
        )

        # CHANGED: Call provider directly with date ranges (no limit calculation needed)
        # HistoricalMarketDataProvider handles date filtering internally
        try:
            prices_df = self.data_provider.get_ohlcv_multi(
                symbols=symbols,
                start_date=start_date,
                end_date=end_date,
                interval=interval,
            )

            if prices_df.is_empty():
                raise ValueError(
                    f"No data available for symbols={symbols}, "
                    f"interval={interval}, dates={start_date} to {end_date}"
                )

            logger.info(
                f"Fetched {len(prices_df)} bars across {len(symbols)} symbols "
                f"({prices_df['timestamp'].n_unique()} unique timestamps)"
            )

            return prices_df

        except Exception as e:
            logger.error(
                f"Failed to fetch data for symbols={symbols}: {e}"
            )
            raise

    def get_price_matrix(
        self,
        prices_df: pl.DataFrame,
        symbols: List[str],
    ) -> pl.DataFrame:
        """
        Prepare pivoted price matrix for fast lookups (vectorized mode).

        Converts long-format price data to wide format with forward-filling
        to handle missing data.

        Args:
            prices_df: Long-format price data
            symbols: List of symbols

        Returns:
            Wide-format DataFrame (timestamp × symbol) with forward-filled prices

        Example:
            Input (long format):
                timestamp    symbol   close
                2024-01-01   BTC      50000
                2024-01-01   ETH      3000
                2024-01-02   BTC      51000
                # ETH missing on 2024-01-02

            Output (wide format):
                timestamp    BTC     ETH
                2024-01-01   50000   3000
                2024-01-02   51000   3000  # Forward-filled
        """
        logger.debug(f"Preparing price matrix for {len(symbols)} symbols...")

        # Pivot to wide format
        price_matrix = (
            prices_df.select(["timestamp", "symbol", "close"])
            .pivot(
                index="timestamp",
                columns="symbol",
                values="close",
            )
            .sort("timestamp")
        )

        # Forward-fill missing prices
        for symbol in symbols:
            if symbol in price_matrix.columns:
                price_matrix = price_matrix.with_columns(
                    pl.col(symbol).fill_null(strategy="forward")
                )

        # Fill any remaining nulls (at start) with 0.0
        price_matrix = price_matrix.fill_null(0.0)

        logger.debug(
            f"✓ Price matrix: {len(price_matrix)} timestamps × {len(symbols)} symbols"
        )

        return price_matrix

    def get_prices_at(
        self,
        prices_df: pl.DataFrame,
        timestamp: datetime,
        symbols: List[str],
    ) -> Dict[str, float]:
        """
        Extract close prices for all symbols at a specific timestamp.

        Args:
            prices_df: Historical price data (long format)
            timestamp: Timestamp to extract
            symbols: List of symbols

        Returns:
            Dict mapping symbol → close price
        """
        df_at_ts = prices_df.filter(pl.col("timestamp") == timestamp)

        prices = {}
        for symbol in symbols:
            symbol_df = df_at_ts.filter(pl.col("symbol") == symbol)

            if not symbol_df.is_empty():
                prices[symbol] = float(symbol_df["close"][0])
            else:
                logger.warning(f"Missing price for {symbol} at {timestamp}")
                prices[symbol] = 0.0

        return prices

    def get_prices_from_matrix(
        self,
        price_matrix: pl.DataFrame,
        timestamp: datetime,
        symbols: List[str],
    ) -> Dict[str, float]:
        """
        Extract prices from pre-computed price matrix (vectorized mode).

        Fast O(1) lookup compared to filtering DataFrame repeatedly.

        Args:
            price_matrix: Wide-format price DataFrame
            timestamp: Timestamp to extract
            symbols: List of symbols

        Returns:
            Dict mapping symbol → price
        """
        # Filter to specific timestamp
        row = price_matrix.filter(pl.col("timestamp") == timestamp)

        if row.is_empty():
            logger.warning(f"No prices found for timestamp {timestamp}")
            return {symbol: 0.0 for symbol in symbols}

        # Extract prices as dict
        prices = {}
        for symbol in symbols:
            if symbol in row.columns:
                prices[symbol] = float(row[symbol][0])
            else:
                logger.warning(
                    f"Symbol {symbol} not found in price matrix at {timestamp}"
                )
                prices[symbol] = 0.0

        return prices
