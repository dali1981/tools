"""
Validation utilities for backtesting.

Provides comprehensive validation checks to ensure data quality and
prevent silent failures during backtest execution.
"""

import logging
from datetime import datetime, timedelta
from typing import List, Set
import polars as pl

from tools.backtests.utils import convert_datetimes_to_polars_series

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
        ...     interval='1h'
        ... )
        >>> validator.validate_all(prices_df, rebalance_timestamps)
    """

    def __init__(
        self,
        symbols: List[str],
        lookback_bars: int,
        interval: str,
    ):
        """
        Initialize backtest validator.

        Args:
            symbols: List of symbols to validate
            lookback_bars: Strategy lookback requirement
            interval: Data interval ('1h', '4h', '1d', etc.)
        """
        self.symbols = symbols
        self.lookback_bars = lookback_bars
        self.interval = interval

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

    # Get total number of unique timestamps
    total_timestamps = prices_df["timestamp"].n_unique()

    if total_timestamps == 0:
        raise BacktestValidationError(
            "Price data has no valid timestamps. Cannot run backtest."
        )

    valid_symbols = []
    excluded_symbols = []

    for symbol in symbols:
        symbol_df = prices_df.filter(pl.col("symbol") == symbol)
        symbol_timestamps = len(symbol_df)

        coverage = symbol_timestamps / total_timestamps if total_timestamps > 0 else 0.0

        if coverage >= min_coverage:
            valid_symbols.append(symbol)
        else:
            excluded_symbols.append((symbol, coverage))
            logger.warning(
                f"Excluding {symbol}: {coverage:.1%} data coverage "
                f"({symbol_timestamps}/{total_timestamps} timestamps)"
            )

    if not valid_symbols:
        raise BacktestValidationError(
            f"No symbols passed data availability validation (min coverage: {min_coverage:.0%}). "
            f"All {len(symbols)} symbols have insufficient data."
        )

    if excluded_symbols:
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

    # Check that all symbols have prices at each rebalance timestamp
    for symbol in symbols:
        symbol_rebalances = rebalance_df.filter(pl.col("symbol") == symbol)
        missing_count = len(rebalance_timestamps) - len(symbol_rebalances)

        if missing_count > 0:
            logger.warning(
                f"{symbol}: Missing prices at {missing_count}/{len(rebalance_timestamps)} "
                f"rebalancing timestamps. Portfolio rebalancing may be affected."
            )


def filter_timestamps_with_lookback(
    prices_df: pl.DataFrame,
    symbols: List[str],
    rebalance_timestamps: List[datetime],
    lookback_bars: int,
    interval: str,
) -> List[datetime]:
    """
    Filter rebalance timestamps to only those with sufficient lookback data.

    Args:
        prices_df: Historical price data
        symbols: List of symbols
        rebalance_timestamps: List of candidate rebalancing timestamps
        lookback_bars: Number of lookback bars required by strategy
        interval: Data interval ('1h', '4h', '1d', etc.)

    Returns:
        Filtered list of timestamps with sufficient lookback data
    """
    # Map intervals to timedeltas
    interval_map = {
        "1m": timedelta(minutes=1),
        "5m": timedelta(minutes=5),
        "15m": timedelta(minutes=15),
        "1h": timedelta(hours=1),
        "4h": timedelta(hours=4),
        "1d": timedelta(days=1),
    }

    interval_delta = interval_map.get(interval.lower())
    if interval_delta is None:
        logger.warning(
            f"Unknown interval '{interval}'. Cannot validate lookback data. "
            f"Returning all timestamps."
        )
        return rebalance_timestamps

    valid_timestamps = []
    earliest_data = prices_df["timestamp"].min()

    for rebalance_ts in sorted(rebalance_timestamps):
        # Calculate required lookback start (with 50% buffer for safety)
        required_start = rebalance_ts - (lookback_bars * interval_delta * 1.5)

        # Check if data starts early enough
        if earliest_data > required_start:
            logger.debug(
                f"Skipping rebalance at {rebalance_ts}: insufficient lookback "
                f"(data starts {earliest_data}, need {required_start})"
            )
            continue

        # Check per-symbol availability
        has_sufficient_data = True
        for symbol in symbols:
            symbol_df = prices_df.filter(
                (pl.col("symbol") == symbol) &
                (pl.col("timestamp") < rebalance_ts)
            )

            available_bars = len(symbol_df)

            if available_bars < lookback_bars * 0.9:  # 10% tolerance
                logger.debug(
                    f"Skipping rebalance at {rebalance_ts}: {symbol} has only "
                    f"{available_bars}/{lookback_bars} lookback bars"
                )
                has_sufficient_data = False
                break

        if has_sufficient_data:
            valid_timestamps.append(rebalance_ts)

    return valid_timestamps


def validate_data_continuity(
    prices_df: pl.DataFrame,
    symbols: List[str],
    interval: str,
) -> None:
    """
    Validate data continuity (detect gaps in time series).

    Args:
        prices_df: Historical price data
        symbols: List of symbols
        interval: Data interval

    Note: Logs warnings for large gaps but doesn't raise errors
    """
    interval_map = {
        "1m": timedelta(minutes=1),
        "5m": timedelta(minutes=5),
        "15m": timedelta(minutes=15),
        "1h": timedelta(hours=1),
        "4h": timedelta(hours=4),
        "1d": timedelta(days=1),
    }

    interval_delta = interval_map.get(interval.lower())
    if interval_delta is None:
        return  # Cannot validate without known interval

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
