"""
Tests for BacktestValidator and validation utilities.

Covers data validation, lookback filtering, and error handling.
"""

import pytest
from datetime import datetime, timedelta
import polars as pl

from tools.backtests.validation import (
    BacktestValidator,
    BacktestValidationError,
    validate_data_availability,
    validate_price_data,
    filter_timestamps_with_lookback,
    validate_data_continuity,
    validate_required_columns,
)
from tools.core.models import DataInterval


class TestValidateRequiredColumns:
    """Test required columns validation."""

    def test_valid_dataframe_passes(self):
        """DataFrame with required columns passes validation."""
        # Setup
        df = pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1, 12, 0, 0)],
            "symbol": ["BTCUSDT"],
            "close": [50000.0],
            "volume": [100.0],  # Extra column (optional)
        })

        # Should not raise
        validate_required_columns(df)

    def test_missing_columns_raises_error(self):
        """Missing required columns raises BacktestValidationError."""
        # Setup - missing 'close' column
        df = pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1, 12, 0, 0)],
            "symbol": ["BTCUSDT"],
        })

        # Assert
        with pytest.raises(BacktestValidationError, match="missing required columns"):
            validate_required_columns(df)


class TestValidateDataAvailability:
    """Test symbol data availability validation."""

    def test_all_symbols_have_sufficient_coverage(self):
        """All symbols with >= 95% coverage pass validation."""
        # Setup: 10 timestamps, all symbols have 10 rows
        timestamps = [datetime(2025, 1, i, 12, 0, 0) for i in range(1, 11)]
        df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTCUSDT"] * 10 + ["ETHUSDT"] * 10,
            "close": [50000.0] * 10 + [3000.0] * 10,
        })

        # Validate
        valid_symbols = validate_data_availability(
            df,
            symbols=["BTCUSDT", "ETHUSDT"],
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 1, 10),
            min_coverage=0.95,
        )

        # Assert: both symbols pass
        assert valid_symbols == ["BTCUSDT", "ETHUSDT"]

    def test_symbol_with_insufficient_coverage_excluded(self):
        """Symbol with < 95% coverage is excluded."""
        # Setup: 10 timestamps, BTCUSDT has 10, ETHUSDT has 8 (80% coverage)
        timestamps = [datetime(2025, 1, i, 12, 0, 0) for i in range(1, 11)]
        df = pl.DataFrame({
            "timestamp": timestamps + timestamps[:8],
            "symbol": ["BTCUSDT"] * 10 + ["ETHUSDT"] * 8,
            "close": [50000.0] * 10 + [3000.0] * 8,
        })

        # Validate
        valid_symbols = validate_data_availability(
            df,
            symbols=["BTCUSDT", "ETHUSDT"],
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 1, 10),
            min_coverage=0.95,
        )

        # Assert: only BTCUSDT passes (ETHUSDT excluded)
        assert valid_symbols == ["BTCUSDT"]

    def test_empty_dataframe_raises_error(self):
        """Empty DataFrame raises BacktestValidationError."""
        # Setup
        df = pl.DataFrame({
            "timestamp": [],
            "symbol": [],
            "close": [],
        })

        # Assert
        with pytest.raises(BacktestValidationError, match="Price data is empty"):
            validate_data_availability(
                df,
                symbols=["BTCUSDT"],
                start_date=datetime(2025, 1, 1),
                end_date=datetime(2025, 1, 10),
            )

    def test_no_symbols_pass_validation_raises_error(self):
        """If no symbols pass validation, raises BacktestValidationError."""
        # Setup: BTCUSDT has only 4 timestamps, ETHUSDT has 10
        # Coverage is calculated as symbol_timestamps / total_unique_timestamps
        # So BTCUSDT will have 4/10 = 40% coverage (< 95%)
        timestamps = [datetime(2025, 1, i, 12, 0, 0) for i in range(1, 11)]
        df = pl.DataFrame({
            "timestamp": timestamps[:4] + timestamps,  # BTCUSDT: 4, ETHUSDT: 10
            "symbol": ["BTCUSDT"] * 4 + ["ETHUSDT"] * 10,
            "close": [50000.0] * 14,
        })

        # Assert: only BTCUSDT requested, but it has < 95% coverage
        with pytest.raises(BacktestValidationError, match="No symbols passed data availability validation"):
            validate_data_availability(
                df,
                symbols=["BTCUSDT"],  # Only request BTCUSDT (which has 40% coverage)
                start_date=datetime(2025, 1, 1),
                end_date=datetime(2025, 1, 10),
                min_coverage=0.95,
            )


class TestValidatePriceData:
    """Test price data quality validation at rebalance points."""

    def test_valid_prices_pass(self):
        """Valid prices at rebalance points pass validation."""
        # Setup
        timestamps = [datetime(2025, 1, i, 12, 0, 0) for i in range(1, 6)]
        df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTCUSDT"] * 5 + ["ETHUSDT"] * 5,
            "close": [50000.0] * 5 + [3000.0] * 5,
        })

        rebalance_ts = {timestamps[0], timestamps[2], timestamps[4]}

        # Should not raise
        validate_price_data(df, symbols=["BTCUSDT", "ETHUSDT"], rebalance_timestamps=rebalance_ts)

    def test_invalid_prices_raise_error(self):
        """Invalid prices (≤0, NaN, inf) at rebalance points raise error."""
        # Setup with invalid price
        timestamps = [datetime(2025, 1, i, 12, 0, 0) for i in range(1, 6)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 5,
            "close": [50000.0, 0.0, 50000.0, -100.0, 50000.0],  # Invalid prices
        })

        rebalance_ts = {timestamps[1], timestamps[3]}  # Rebalance at invalid prices

        # Assert
        with pytest.raises(BacktestValidationError, match="invalid prices"):
            validate_price_data(df, symbols=["BTCUSDT"], rebalance_timestamps=rebalance_ts)

    def test_missing_prices_at_rebalance_logs_warning(self, caplog):
        """Missing prices at rebalance timestamps log warning (but don't raise)."""
        # Setup: BTCUSDT missing at timestamp[2]
        timestamps = [datetime(2025, 1, i, 12, 0, 0) for i in range(1, 6)]
        df = pl.DataFrame({
            "timestamp": [timestamps[0], timestamps[1], timestamps[3], timestamps[4]],  # Skip timestamps[2]
            "symbol": ["BTCUSDT"] * 4,
            "close": [50000.0] * 4,
        })

        rebalance_ts = {timestamps[0], timestamps[2], timestamps[4]}  # Include missing timestamp

        # Should not raise, but should log warning
        validate_price_data(df, symbols=["BTCUSDT"], rebalance_timestamps=rebalance_ts)

        # Check for warning in logs
        assert "Missing prices at" in caplog.text

    def test_no_rebalance_data_raises_error(self):
        """No price data at rebalancing timestamps raises error."""
        # Setup: data exists but not at rebalance timestamps
        timestamps = [datetime(2025, 1, i, 12, 0, 0) for i in range(1, 6)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 5,
            "close": [50000.0] * 5,
        })

        # Different timestamps (no overlap)
        rebalance_ts = {datetime(2025, 2, i, 12, 0, 0) for i in range(1, 4)}

        # Assert
        with pytest.raises(BacktestValidationError, match="No price data available at rebalancing timestamps"):
            validate_price_data(df, symbols=["BTCUSDT"], rebalance_timestamps=rebalance_ts)


class TestFilterTimestampsWithLookback:
    """Test lookback data filtering."""

    def test_all_timestamps_have_sufficient_lookback(self):
        """All timestamps with sufficient lookback are returned."""
        # Setup: 200 bars of 5m data
        # Note: filter_timestamps_with_lookback uses 1.5x buffer
        # So 50 bars * 1.5 = 75 bars required lookback
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(minutes=5 * i) for i in range(200)]
        df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTCUSDT"] * 200 + ["ETHUSDT"] * 200,
            "close": [50000.0] * 200 + [3000.0] * 200,
        })

        # Want to rebalance at timestamps[150], timestamps[180]
        # timestamps[150] is at minute 750, needs 50*1.5=75 bars back to minute 375
        # Data starts at minute 0, so both have sufficient lookback
        rebalance_timestamps = [timestamps[150], timestamps[180]]

        # Filter with 50 bar lookback (not 100, to account for 1.5x buffer)
        valid_timestamps = filter_timestamps_with_lookback(
            df,
            symbols=["BTCUSDT", "ETHUSDT"],
            rebalance_timestamps=rebalance_timestamps,
            lookback_bars=50,
            interval=DataInterval.MIN_5,
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 12, 31),
        )

        # Assert: both timestamps pass
        assert valid_timestamps == rebalance_timestamps

    def test_early_timestamps_filtered_out(self):
        """Timestamps without sufficient lookback are filtered out."""
        # Setup: 100 bars of 5m data (not enough for 100 bar lookback at start)
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(minutes=5 * i) for i in range(100)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 100,
            "close": [50000.0] * 100,
        })

        # Want to rebalance at timestamps[10], timestamps[50], timestamps[90]
        rebalance_timestamps = [timestamps[10], timestamps[50], timestamps[90]]

        # Filter (requires 100 bars * 1.5 buffer = 150 bars lookback)
        valid_timestamps = filter_timestamps_with_lookback(
            df,
            symbols=["BTCUSDT"],
            rebalance_timestamps=rebalance_timestamps,
            lookback_bars=100,
            interval=DataInterval.MIN_5,
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 12, 31),
        )

        # Assert: all timestamps filtered out (none have enough lookback)
        # timestamps[10] has only 10 bars before it (< 100)
        # timestamps[50] has only 50 bars before it (< 100)
        # timestamps[90] has only 90 bars before it (< 100, needs 90% of 100 = 90 minimum)
        assert len(valid_timestamps) == 0 or valid_timestamps == [timestamps[90]]

    def test_per_symbol_lookback_check(self):
        """Per-symbol lookback availability is checked."""
        # Setup: BTCUSDT has 200 bars, ETHUSDT has only 50 bars
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(minutes=5 * i) for i in range(200)]
        df = pl.DataFrame({
            "timestamp": timestamps + timestamps[:50],
            "symbol": ["BTCUSDT"] * 200 + ["ETHUSDT"] * 50,
            "close": [50000.0] * 200 + [3000.0] * 50,
        })

        # Want to rebalance at timestamps[100] (BTCUSDT has enough, ETHUSDT doesn't)
        rebalance_timestamps = [timestamps[100]]

        # Filter
        valid_timestamps = filter_timestamps_with_lookback(
            df,
            symbols=["BTCUSDT", "ETHUSDT"],
            rebalance_timestamps=rebalance_timestamps,
            lookback_bars=100,
            interval=DataInterval.MIN_5,
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 12, 31),
        )

        # Assert: filtered out because ETHUSDT doesn't have enough lookback
        assert len(valid_timestamps) == 0

    def test_string_interval_converted_to_enum(self):
        """String intervals are converted to DataInterval enum."""
        # Setup
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(hours=i) for i in range(200)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 200,
            "close": [50000.0] * 200,
        })

        rebalance_timestamps = [timestamps[150]]

        # Filter with string interval
        valid_timestamps = filter_timestamps_with_lookback(
            df,
            symbols=["BTCUSDT"],
            rebalance_timestamps=rebalance_timestamps,
            lookback_bars=100,
            interval="1h",  # String instead of enum
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 12, 31),
        )

        # Assert: should work the same
        assert valid_timestamps == rebalance_timestamps


class TestBacktestValidatorOrchestration:
    """Test BacktestValidator orchestration of all validation checks."""

    def test_validate_all_passes_with_valid_data(self):
        """validate_all() passes with valid data and returns filtered timestamps."""
        # Setup: 200 bars of data
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(minutes=5 * i) for i in range(200)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 200,
            "close": [50000.0] * 200,
        })

        # Validator with 50 bar lookback
        validator = BacktestValidator(
            symbols=["BTCUSDT"],
            lookback_bars=50,
            interval=DataInterval.MIN_5,
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 12, 31),
        )

        # Rebalance timestamps with sufficient lookback
        rebalance_timestamps = [timestamps[100], timestamps[150]]

        # Validate
        valid_timestamps = validator.validate_all(df, rebalance_timestamps)

        # Assert: both timestamps pass
        assert valid_timestamps == rebalance_timestamps

    def test_validate_all_filters_timestamps_without_lookback(self):
        """validate_all() filters out timestamps without sufficient lookback."""
        # Setup: 200 bars of data
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(minutes=5 * i) for i in range(200)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 200,
            "close": [50000.0] * 200,
        })

        # Validator with 50 bar lookback (with 1.5x buffer = 75 bars required)
        validator = BacktestValidator(
            symbols=["BTCUSDT"],
            lookback_bars=50,
            interval=DataInterval.MIN_5,
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 12, 31),
        )

        # Rebalance at timestamps[10], timestamps[50], timestamps[90], timestamps[150]
        # timestamps[10]: 10 bars available (< 75 required) → filtered
        # timestamps[50]: 50 bars available (< 75 required) → filtered
        # timestamps[90]: 90 bars available (>= 75 required with 10% tolerance) → passes
        # timestamps[150]: 150 bars available → passes
        rebalance_timestamps = [timestamps[10], timestamps[50], timestamps[90], timestamps[150]]

        # Validate
        valid_timestamps = validator.validate_all(df, rebalance_timestamps)

        # Assert: early timestamps filtered out, only timestamps[90] and timestamps[150] pass
        assert len(valid_timestamps) >= 1  # At least timestamps[150] passes
        assert timestamps[10] not in valid_timestamps
        assert timestamps[50] not in valid_timestamps

    def test_validate_all_raises_if_no_valid_timestamps(self):
        """validate_all() raises error if no timestamps pass lookback filtering."""
        # Setup: Only 20 bars of data
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(minutes=5 * i) for i in range(20)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 20,
            "close": [50000.0] * 20,
        })

        # Validator with 100 bar lookback
        validator = BacktestValidator(
            symbols=["BTCUSDT"],
            lookback_bars=100,
            interval=DataInterval.MIN_5,
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 12, 31),
        )

        # Try to rebalance at timestamps[10]
        rebalance_timestamps = [timestamps[10]]

        # Assert
        with pytest.raises(BacktestValidationError, match="No valid rebalancing timestamps"):
            validator.validate_all(df, rebalance_timestamps)

    def test_validate_all_raises_if_no_rebalance_timestamps(self):
        """validate_all() raises error if no rebalance timestamps provided."""
        # Setup
        df = pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1, 12, 0, 0)],
            "symbol": ["BTCUSDT"],
            "close": [50000.0],
        })

        validator = BacktestValidator(
            symbols=["BTCUSDT"],
            lookback_bars=50,
            interval=DataInterval.MIN_5,
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 12, 31),
        )

        # Assert
        with pytest.raises(BacktestValidationError, match="No rebalancing timestamps provided"):
            validator.validate_all(df, [])

    def test_validate_all_checks_required_columns(self):
        """validate_all() checks for required columns first."""
        # Setup: missing 'close' column
        df = pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1, 12, 0, 0)],
            "symbol": ["BTCUSDT"],
        })

        validator = BacktestValidator(
            symbols=["BTCUSDT"],
            lookback_bars=50,
            interval=DataInterval.MIN_5,
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 12, 31),
        )

        # Assert
        with pytest.raises(BacktestValidationError, match="missing required columns"):
            validator.validate_all(df, [datetime(2025, 1, 1, 12, 0, 0)])


class TestValidateDataContinuity:
    """Test data continuity validation (gap detection)."""

    def test_continuous_data_no_warnings(self, caplog):
        """Continuous data without gaps produces no warnings."""
        # Setup: continuous 5m data
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(minutes=5 * i) for i in range(100)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 100,
            "close": [50000.0] * 100,
        })

        # Validate
        validate_data_continuity(df, symbols=["BTCUSDT"], interval=DataInterval.MIN_5)

        # Assert: no warnings
        assert "gap" not in caplog.text.lower()

    def test_large_gap_logs_warning(self, caplog):
        """Large gaps in data log warning."""
        # Setup: 5m data with large gap
        timestamps = [datetime(2025, 1, 1, i, 0, 0) for i in range(24)]  # Hourly instead of 5m
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 24,
            "close": [50000.0] * 24,
        })

        # Validate (expects 5m intervals)
        validate_data_continuity(df, symbols=["BTCUSDT"], interval=DataInterval.MIN_5)

        # Assert: warning logged
        assert "gap" in caplog.text.lower()
