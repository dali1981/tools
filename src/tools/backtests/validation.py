"""
Validation utilities for backtesting.

Provides comprehensive validation checks to ensure data quality and
prevent silent failures during backtest execution.
"""

import logging
from datetime import datetime, timedelta
from typing import List, Set, Union
import polars as pl

from tools.backtests.utils import convert_datetimes_to_polars_series
from tools.core.models import DataInterval

logger = logging.getLogger(__name__)


class BacktestValidationError(Exception):
    """Raised when backtest validation fails."""
    pass


class BacktestValidator:
    """
    Orchestrates all validation checks for backtest inputs.

    Single Responsibility: Validate backtest data and configuration.

    Example:
        >>> validator = BacktestValidator(
        ...     symbols=["BTCUSDT", "ETHUSDT"],
        ...     lookback_bars=100,
        ...     interval='1h',
        ...     start_date=datetime(2024, 1, 1),
        ...     end_date=datetime(2024, 12, 31)
        ... )
        >>> validator.validate_all(prices_df, rebalance_timestamps)
    """

    def __init__(
        self,
        symbols: List[str],
        lookback_bars: int,
        interval: Union[str, DataInterval],
        start_date: datetime,
        end_date: datetime,
    ):
        """
        Initialize backtest validator.

        Args:
            symbols: List of symbols to validate
            lookback_bars: Strategy lookback requirement
            interval: Data interval (DataInterval enum or string like '1h', '4h', '1d')
            start_date: Backtest start date
            end_date: Backtest end date
        """
        self.symbols = symbols
        self.lookback_bars = lookback_bars
        self.interval = interval
        self.start_date = start_date
        self.end_date = end_date

    def validate_all(
        self,
        prices_df: pl.DataFrame,
        rebalance_timestamps: List[datetime],
    ) -> List[datetime]:
        """
        Perform all validation checks and filter invalid rebalance timestamps.

        Orchestrates:
        1. Required columns validation
        2. Lookback data validation (filters timestamps with insufficient lookback)
        3. Price data validation at remaining rebalance points
        4. Filter timestamps outside date range

        Args:
            prices_df: Historical price data
            rebalance_timestamps: List of rebalancing timestamps

        Returns:
            Filtered list of rebalance timestamps with sufficient lookback data

        Raises:
            BacktestValidationError: If any validation fails
        """
        logger.debug("Validating backtest inputs...")

        # 1. Check required columns
        validate_required_columns(prices_df)

        if not rebalance_timestamps:
            raise BacktestValidationError(
                "No rebalancing timestamps provided. "
                "Check date range and rebalancing frequency."
            )

        # 2. Filter timestamps without sufficient lookback data
        valid_rebalance_timestamps = filter_timestamps_with_lookback(
            prices_df=prices_df,
            symbols=self.symbols,
            rebalance_timestamps=rebalance_timestamps,
            lookback_bars=self.lookback_bars,
            interval=self.interval,
            start_date=self.start_date,
            end_date=self.end_date,
        )

        if not valid_rebalance_timestamps:
            raise BacktestValidationError(
                f"No valid rebalancing timestamps after lookback filtering. "
                f"Strategy requires {self.lookback_bars} bars of lookback data. "
                f"Extend date range or reduce lookback_bars."
            )

        rebalance_ts_set = set(valid_rebalance_timestamps)

        # 3. Validate price data at rebalance points
        validate_price_data(
            prices_df=prices_df,
            symbols=self.symbols,
            rebalance_timestamps=rebalance_ts_set,
        )

        removed_count = len(rebalance_timestamps) - len(valid_rebalance_timestamps)
        if removed_count > 0:
            first_valid = min(valid_rebalance_timestamps)
            logger.info(
                f"Filtered {removed_count} rebalance timestamp(s) with insufficient lookback. "
                f"Backtest will start at {first_valid}"
            )

        logger.debug("✓ All validation checks passed")
        return valid_rebalance_timestamps

    def validate_symbol_coverage(
        self,
        prices_df: pl.DataFrame,
        min_coverage: float = 0.95,
    ) -> List[str]:
        """
        Validate symbol data coverage and filter insufficient symbols.

        Args:
            prices_df: Historical price data
            min_coverage: Minimum required coverage (0.0 to 1.0)

        Returns:
            List of symbols with sufficient coverage

        Raises:
            BacktestValidationError: If no symbols pass validation
        """
        return validate_data_availability(
            prices_df=prices_df,
            symbols=self.symbols,
            start_date=prices_df["timestamp"].min(),
            end_date=prices_df["timestamp"].max(),
            min_coverage=min_coverage,
        )


def validate_data_availability(
    prices_df: pl.DataFrame,
    symbols: List[str],
    start_date: datetime,
    end_date: datetime,
    min_coverage: float = 0.95,
) -> List[str]:
    """
    Validate that all symbols have sufficient data coverage.

    Args:
        prices_df: Historical price data (long format)
        symbols: List of symbols to validate
        start_date: Backtest start date
        end_date: Backtest end date
        min_coverage: Minimum required data coverage (0.0 to 1.0)

    Returns:
        List of symbols with sufficient data coverage

    Raises:
        BacktestValidationError: If no symbols pass validation
    """
    if prices_df.is_empty():
        raise BacktestValidationError(
            "Price data is empty. Cannot run backtest without data."
        )

    total_timestamps = prices_df["timestamp"].n_unique()

    if total_timestamps == 0:
        raise BacktestValidationError(
            "Price data has no valid timestamps. Cannot run backtest."
        )

    # Vectorized coverage calculation (filter to requested symbols only)
    coverage_df = (
        prices_df
        .filter(pl.col("symbol").is_in(symbols))
        .group_by("symbol")
        .agg(pl.count("timestamp").alias("count"))
        .with_columns((pl.col("count") / total_timestamps).alias("coverage"))
    )

    # Filter valid and excluded symbols
    valid_df = coverage_df.filter(pl.col("coverage") >= min_coverage)
    excluded_df = coverage_df.filter(pl.col("coverage") < min_coverage)

    valid_symbols = sorted(valid_df["symbol"].to_list())

    # Log excluded symbols
    for row in excluded_df.iter_rows(named=True):
        logger.warning(
            f"Excluding {row['symbol']}: {row['coverage']:.1%} data coverage "
            f"({row['count']}/{total_timestamps} timestamps)"
        )

    if not valid_symbols:
        raise BacktestValidationError(
            f"No symbols passed data availability validation (min coverage: {min_coverage:.0%}). "
            f"All {len(symbols)} symbols have insufficient data."
        )

    if len(excluded_df) > 0:
        logger.info(
            f"Data validation: {len(valid_symbols)}/{len(symbols)} symbols passed "
            f"(min coverage: {min_coverage:.0%})"
        )

    return valid_symbols


def validate_price_data(
    prices_df: pl.DataFrame,
    symbols: List[str],
    rebalance_timestamps: Set[datetime],
) -> None:
    """
    Validate price data quality at rebalancing timestamps.

    Checks:
    - Prices are positive
    - No NaN/infinite values at rebalance points
    - All symbols have prices at rebalance timestamps

    Args:
        prices_df: Historical price data
        symbols: List of symbols to validate
        rebalance_timestamps: Set of rebalancing timestamps

    Raises:
        BacktestValidationError: If price data validation fails
    """
    # Convert set to sorted list for consistent comparison
    rebalance_list = convert_datetimes_to_polars_series(rebalance_timestamps)

    # Filter to rebalance timestamps only
    # Cast timestamp column to microsecond precision to match Python datetime objects
    # (DataFrames from Delta Lake/Parquet have ms precision, Python datetime has us)
    rebalance_df = prices_df.filter(
        pl.col("timestamp").cast(pl.Datetime("us")).is_in(rebalance_list)
    )

    if rebalance_df.is_empty():
        raise BacktestValidationError(
            "No price data available at rebalancing timestamps. "
            "Check date range and rebalancing frequency."
        )

    # Check for invalid prices (≤ 0, NaN, infinite)
    invalid_prices = rebalance_df.filter(
        (pl.col("close") <= 0) |
        pl.col("close").is_null() |
        pl.col("close").is_infinite()
    )

    if not invalid_prices.is_empty():
        invalid_count = len(invalid_prices)
        sample = invalid_prices.head(5)
        raise BacktestValidationError(
            f"Found {invalid_count} invalid prices at rebalancing timestamps. "
            f"Prices must be positive and finite.\n"
            f"Sample of invalid data:\n{sample}"
        )

    # Vectorized check for missing prices per symbol
    coverage_df = (
        rebalance_df
        .group_by("symbol")
        .agg(pl.count("timestamp").alias("count"))
        .with_columns((pl.lit(len(rebalance_timestamps)) - pl.col("count")).alias("missing"))
        .filter(pl.col("missing") > 0)
    )

    for row in coverage_df.iter_rows(named=True):
        logger.warning(
            f"{row['symbol']}: Missing prices at {row['missing']}/{len(rebalance_timestamps)} "
            f"rebalancing timestamps. Portfolio rebalancing may be affected."
        )


def filter_timestamps_with_lookback(
    prices_df: pl.DataFrame,
    symbols: List[str],
    rebalance_timestamps: List[datetime],
    lookback_bars: int,
    interval: Union[str, DataInterval],
    start_date: datetime,
    end_date: datetime,
) -> List[datetime]:
    """
    Filter rebalance timestamps to only those with sufficient lookback data.

    Args:
        prices_df: Historical price data
        symbols: List of symbols
        rebalance_timestamps: List of candidate rebalancing timestamps
        lookback_bars: Number of lookback bars required by strategy
        interval: Data interval (DataInterval enum or string like '1h', '4h', '1d')
        start_date: Backtest start date
        end_date: Backtest end date

    Returns:
        Filtered list of timestamps with sufficient lookback data
    """
    if isinstance(interval, str):
        try:
            interval = DataInterval.from_string(interval)
        except ValueError as e:
            logger.warning(f"{e}. Cannot validate lookback data. Returning all timestamps.")
            return rebalance_timestamps

    interval_delta = interval.to_timedelta()
    lookback_window = lookback_bars * interval_delta * 1.5
    min_rebalance_date = start_date + lookback_window

    # Filter timestamps by date range
    filtered_by_date = [
        ts for ts in rebalance_timestamps
        if min_rebalance_date <= ts <= end_date
    ]

    if not filtered_by_date:
        return []

    # Get earliest timestamp per symbol (vectorized)
    earliest_per_symbol = (
        prices_df
        .filter(pl.col("symbol").is_in(symbols))
        .group_by("symbol")
        .agg(pl.col("timestamp").min().alias("earliest"))
    )

    # Check if ALL symbols have data before min_rebalance_date - lookback_window
    required_data_start = min_rebalance_date - lookback_window
    symbols_with_data = earliest_per_symbol.filter(
        pl.col("earliest") <= required_data_start
    )

    if len(symbols_with_data) < len(symbols):
        missing = set(symbols) - set(symbols_with_data["symbol"].to_list())
        logger.warning(
            f"Symbols {missing} lack sufficient lookback data "
            f"(need data before {required_data_start}). "
            f"All rebalance timestamps will be filtered."
        )
        return []

    # All symbols have sufficient data for all filtered_by_date timestamps
    removed_count = len(rebalance_timestamps) - len(filtered_by_date)
    if removed_count > 0 and filtered_by_date:
        logger.debug(
            f"Filtered {removed_count} timestamp(s) outside valid date range. "
            f"First valid rebalance: {filtered_by_date[0]}"
        )

    return sorted(filtered_by_date)


def validate_data_continuity(
    prices_df: pl.DataFrame,
    symbols: List[str],
    interval: Union[str, DataInterval],
) -> None:
    """
    Validate data continuity (detect gaps in time series).

    Args:
        prices_df: Historical price data
        symbols: List of symbols
        interval: Data interval (DataInterval enum or string)

    Note: Logs warnings for large gaps but doesn't raise errors
    """
    # Convert string to DataInterval if needed
    if isinstance(interval, str):
        try:
            interval = DataInterval.from_string(interval)
        except ValueError:
            return  # Cannot validate without known interval

    interval_delta = interval.to_timedelta()

    max_gap_threshold = interval_delta * 3  # Allow 3x normal interval

    for symbol in symbols:
        symbol_df = prices_df.filter(pl.col("symbol") == symbol).sort("timestamp")

        if len(symbol_df) < 2:
            continue

        timestamps = symbol_df["timestamp"].to_list()

        # Find gaps
        gaps = []
        for i in range(1, len(timestamps)):
            gap = timestamps[i] - timestamps[i-1]
            if gap > max_gap_threshold:
                gaps.append((timestamps[i-1], timestamps[i], gap))

        if gaps:
            largest_gap = max(gaps, key=lambda x: x[2])
            logger.warning(
                f"{symbol}: {len(gaps)} data gaps detected "
                f"(largest: {largest_gap[2]} from {largest_gap[0]} to {largest_gap[1]}). "
                f"Backtest will forward-fill prices during gaps."
            )


def validate_required_columns(prices_df: pl.DataFrame) -> None:
    """
    Validate that required columns exist in price data.

    Args:
        prices_df: Historical price data

    Raises:
        BacktestValidationError: If required columns are missing
    """
    required_columns = ["timestamp", "symbol", "close"]
    missing_columns = [col for col in required_columns if col not in prices_df.columns]

    if missing_columns:
        raise BacktestValidationError(
            f"Price data missing required columns: {missing_columns}. "
            f"Available columns: {prices_df.columns}"
        )

    logger.debug(f"Price data has {len(prices_df.columns)} columns: {prices_df.columns}")
