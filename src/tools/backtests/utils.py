"""
Utility functions for backtesting.

Helpers for data validation, symbol filtering, pre-backtest checks, and datetime conversion.
"""

import logging
from typing import List, Tuple, Union, Set
from datetime import datetime, timedelta
import polars as pl

from tools.market_data import MarketDataProvider

logger = logging.getLogger(__name__)


def convert_datetimes_to_polars_series(
    timestamps: Union[List[datetime], Set[datetime]],
) -> List[datetime]:
    """
    Convert Python datetime set/list to sorted list for Polars operations.

    This utility normalizes datetime collections (especially sets) to sorted lists
    for consistent comparison with Polars DataFrames using `is_in()`.

    When comparing with Polars columns, cast the column to match Python datetime
    precision (microseconds): `pl.col("timestamp").cast(pl.Datetime("us")).is_in(list)`

    Args:
        timestamps: List or set of Python datetime objects

    Returns:
        Sorted list of datetime objects (for use with pl.col().is_in())

    Example:
        >>> from datetime import datetime
        >>> timestamps = {datetime(2025, 1, 2), datetime(2025, 1, 1)}  # Set (unordered)
        >>> ts_list = convert_datetimes_to_polars_series(timestamps)
        >>> # Returns: [datetime(2025, 1, 1), datetime(2025, 1, 2)] (sorted)
        >>>
        >>> # For DataFrame comparison with different precision:
        >>> df.filter(pl.col("timestamp").cast(pl.Datetime("us")).is_in(ts_list))

    Note:
        DataFrames from Delta Lake/Parquet typically have millisecond precision,
        while Python datetime has microsecond precision. Cast the DataFrame column
        to "us" precision for comparison to avoid precision mismatch errors.
    """
    # Convert set to sorted list
    if isinstance(timestamps, set):
        return sorted(list(timestamps))

    # Already a list, return sorted
    return sorted(timestamps)


def validate_symbols(
    data_provider: MarketDataProvider,
    symbols: List[str],
    start_date: datetime,
    end_date: datetime,
    interval: str,
    min_coverage: float = 0.95,
) -> Tuple[List[str], List[Tuple[str, float]]]:
    """
    Validate symbols have sufficient data coverage for backtest period.

    Args:
        data_provider: Market data provider
        symbols: List of symbols to validate
        start_date: Backtest start date
        end_date: Backtest end date
        interval: Data interval ('1h', '4h', '1d', etc.)
        min_coverage: Minimum data coverage required (0.0 to 1.0)

    Returns:
        Tuple of (valid_symbols, excluded_symbols_with_coverage)

    Example:
        >>> from tools.market_data import BinanceMarketDataProvider
        >>> from tools.execution import BinanceExchange
        >>> from datetime import datetime
        >>>
        >>> exchange = BinanceExchange(testnet=True, ...)
        >>> provider = BinanceMarketDataProvider(exchange)
        >>>
        >>> symbols = ["BTCUSDT", "ETHUSDT", "BALUSDT"]
        >>> valid, excluded = validate_symbols(
        ...     provider,
        ...     symbols,
        ...     start_date=datetime(2025, 10, 1),
        ...     end_date=datetime(2025, 10, 31),
        ...     interval='5m',
        ...     min_coverage=0.95
        ... )
        >>>
        >>> print(f"Valid: {valid}")
        >>> print(f"Excluded: {excluded}")
    """
    logger.info(
        f"Validating {len(symbols)} symbols for {start_date.date()} → {end_date.date()}"
    )

    # Fetch data for all symbols
    days = (end_date - start_date).days + 1
    interval_bars_per_day = {
        "1m": 1440,
        "5m": 288,
        "15m": 96,
        "1h": 24,
        "4h": 6,
        "1d": 1,
    }
    bars_per_day = interval_bars_per_day.get(interval.lower(), 24)
    limit = max(days * bars_per_day, 1000)

    dfs = []
    for symbol in symbols:
        try:
            df = data_provider.get_ohlcv(
                symbol=symbol,
                interval=interval,
                limit=limit,
            )

            if df is not None and not df.is_empty():
                # Filter by date range
                df = df.filter(
                    (pl.col("timestamp") >= start_date) &
                    (pl.col("timestamp") <= end_date)
                )

                if "symbol" not in df.columns:
                    df = df.with_columns(pl.lit(symbol).alias("symbol"))

                if not df.is_empty():
                    dfs.append(df)

        except Exception as e:
            logger.warning(f"Failed to fetch data for {symbol}: {e}")

    if not dfs:
        logger.error("No data fetched for any symbol")
        return [], [(s, 0.0) for s in symbols]

    # Combine all data
    prices_df = pl.concat(dfs, how="vertical")

    # Calculate coverage per symbol
    total_timestamps = prices_df["timestamp"].n_unique()

    valid_symbols = []
    excluded_symbols = []

    for symbol in symbols:
        symbol_df = prices_df.filter(pl.col("symbol") == symbol)
        symbol_timestamps = len(symbol_df)

        coverage = symbol_timestamps / total_timestamps if total_timestamps > 0 else 0.0

        if coverage >= min_coverage:
            valid_symbols.append(symbol)
            logger.info(f"✓ {symbol}: {coverage:.1%} coverage ({symbol_timestamps}/{total_timestamps} bars)")
        else:
            excluded_symbols.append((symbol, coverage))
            logger.warning(
                f"✗ {symbol}: {coverage:.1%} coverage ({symbol_timestamps}/{total_timestamps} bars) - "
                f"below {min_coverage:.0%} threshold"
            )

    logger.info(
        f"Validation complete: {len(valid_symbols)}/{len(symbols)} symbols passed "
        f"(min coverage: {min_coverage:.0%})"
    )

    return valid_symbols, excluded_symbols


class BacktestDateCalculator:
    """
    Calculate data fetch dates for backtest execution.

    Encapsulates the logic for determining how far back to fetch data
    based on lookback requirements for indicators/strategies.

    Single Responsibility: Date calculations for backtest data fetching.
    """

    INTERVAL_MINUTES = {
        '1m': 1,
        '5m': 5,
        '15m': 15,
        '30m': 30,
        '1h': 60,
        '4h': 240,
        '12h': 720,
        '1d': 1440,
        '1D': 1440,  # Alias for daily
    }

    @classmethod
    def calculate_data_fetch_start(
        cls,
        backtest_start: datetime,
        lookback_bars: int,
        interval: str,
        buffer_multiplier: float = 1.5,
    ) -> datetime:
        """
        Calculate when to start fetching data (earlier than backtest start).

        The backtest start date is when the first rebalance occurs. However,
        to compute indicators for that first rebalance, we need historical data
        going back `lookback_bars`. This method calculates how far back to fetch.

        Args:
            backtest_start: When the backtest period begins (first rebalance)
            lookback_bars: Number of bars needed for indicator computation
            interval: Data interval ('5m', '1h', '1d', etc.)
            buffer_multiplier: Safety buffer multiplier (default 1.5x)
                             Provides cushion for weekends, gaps, etc.

        Returns:
            Earlier datetime to start data fetch (backtest_start - lookback window)

        Raises:
            ValueError: If interval is not recognized

        Example:
            >>> from datetime import datetime
            >>> calc = BacktestDateCalculator
            >>>
            >>> # Backtest starts Oct 25, needs 100 bars of 5m data
            >>> data_start = calc.calculate_data_fetch_start(
            ...     backtest_start=datetime(2025, 10, 25),
            ...     lookback_bars=100,
            ...     interval='5m',
            ... )
            >>> # Returns Oct 24 ~11:30 (100 bars * 5min * 1.5 buffer = 750min earlier)
        """
        minutes = cls.INTERVAL_MINUTES.get(interval)
        if minutes is None:
            raise ValueError(
                f"Unknown interval: '{interval}'. "
                f"Supported intervals: {list(cls.INTERVAL_MINUTES.keys())}"
            )

        # Calculate lookback window in minutes with buffer
        lookback_minutes = int(lookback_bars * minutes * buffer_multiplier)

        # Calculate data fetch start (earlier than backtest start)
        data_fetch_start = backtest_start - timedelta(minutes=lookback_minutes)

        logger.debug(
            f"Calculated data fetch start: {data_fetch_start} "
            f"(backtest_start={backtest_start}, lookback={lookback_bars} bars, "
            f"interval={interval}, window={lookback_minutes}min, buffer={buffer_multiplier}x)"
        )

        return data_fetch_start
