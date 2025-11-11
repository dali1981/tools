"""
Tests for RebalanceScheduler.

Covers timestamp generation for various rebalancing frequencies.
"""

import pytest
from datetime import datetime, timedelta
import polars as pl

from tools.backtests.scheduler import RebalanceScheduler
from tools.core.models import RebalanceFrequency


class TestRebalanceSchedulerTimestampGeneration:
    """Test rebalancing timestamp generation."""

    def test_daily_rebalance_with_hourly_data(self):
        """Daily rebalancing with hourly data creates rebalance every 24 hours."""
        # Setup: 72 hours of hourly data (3 days)
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(hours=i) for i in range(72)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 72,
            "close": [50000.0] * 72,
        })

        # Create scheduler
        scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)

        # Generate timestamps
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: first timestamp + every 24 hours
        # Expected: timestamps[0], timestamps[24], timestamps[48]
        assert len(rebalance_ts) == 3
        assert rebalance_ts[0] == timestamps[0]
        assert rebalance_ts[1] == timestamps[24]
        assert rebalance_ts[2] == timestamps[48]

    def test_hourly_rebalance_with_5min_data(self):
        """Hourly rebalancing with 5min data creates rebalance every 60 minutes."""
        # Setup: 5 hours of 5min data (60 bars)
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(minutes=5 * i) for i in range(60)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 60,
            "close": [50000.0] * 60,
        })

        # Create scheduler
        scheduler = RebalanceScheduler(RebalanceFrequency.HOUR_1)

        # Generate timestamps
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: first timestamp + every 12 bars (12 * 5min = 60min)
        # Expected: timestamps[0], timestamps[12], timestamps[24], timestamps[36], timestamps[48]
        assert len(rebalance_ts) == 5
        assert rebalance_ts[0] == timestamps[0]
        assert rebalance_ts[1] == timestamps[12]
        assert rebalance_ts[2] == timestamps[24]
        assert rebalance_ts[3] == timestamps[36]
        assert rebalance_ts[4] == timestamps[48]

    def test_15min_rebalance_with_5min_data(self):
        """15-minute rebalancing with 5min data."""
        # Setup: 2 hours of 5min data (24 bars)
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(minutes=5 * i) for i in range(24)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 24,
            "close": [50000.0] * 24,
        })

        # Create scheduler
        scheduler = RebalanceScheduler(RebalanceFrequency.MIN_15)

        # Generate timestamps
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: first timestamp + every 3 bars (3 * 5min = 15min)
        # Expected: timestamps[0], timestamps[3], timestamps[6], ..., timestamps[21]
        assert len(rebalance_ts) == 8  # 0, 3, 6, 9, 12, 15, 18, 21
        assert rebalance_ts[0] == timestamps[0]
        assert rebalance_ts[1] == timestamps[3]
        assert rebalance_ts[-1] == timestamps[21]

    def test_first_timestamp_always_included(self):
        """First timestamp is always included as rebalance point."""
        # Setup
        timestamps = [datetime(2025, 1, 1, i, 0, 0) for i in range(10)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 10,
            "close": [50000.0] * 10,
        })

        # Create scheduler
        scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)

        # Generate timestamps
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: first timestamp always included
        assert rebalance_ts[0] == timestamps[0]

    def test_weekly_rebalance(self):
        """Weekly rebalancing creates one rebalance per week."""
        # Setup: 21 days of daily data
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(days=i) for i in range(21)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 21,
            "close": [50000.0] * 21,
        })

        # Create scheduler
        scheduler = RebalanceScheduler(RebalanceFrequency.WEEKLY)

        # Generate timestamps
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: first timestamp + every 7 days
        # Expected: timestamps[0], timestamps[7], timestamps[14]
        assert len(rebalance_ts) == 3
        assert rebalance_ts[0] == timestamps[0]
        assert rebalance_ts[1] == timestamps[7]
        assert rebalance_ts[2] == timestamps[14]


class TestRebalanceSchedulerEdgeCases:
    """Test edge cases and special scenarios."""

    def test_empty_dataframe_returns_empty_list(self):
        """Empty DataFrame returns empty rebalance list."""
        # Setup
        df = pl.DataFrame({
            "timestamp": [],
            "symbol": [],
            "close": [],
        })

        # Create scheduler
        scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)

        # Generate timestamps
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: empty list
        assert rebalance_ts == []

    def test_single_timestamp_returns_single_rebalance(self):
        """Single timestamp returns single rebalance."""
        # Setup
        df = pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1, 0, 0, 0)],
            "symbol": ["BTCUSDT"],
            "close": [50000.0],
        })

        # Create scheduler
        scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)

        # Generate timestamps
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: single rebalance
        assert len(rebalance_ts) == 1
        assert rebalance_ts[0] == datetime(2025, 1, 1, 0, 0, 0)

    def test_data_shorter_than_frequency_returns_first_only(self):
        """Data shorter than rebalancing frequency returns only first timestamp."""
        # Setup: 12 hours of hourly data (less than 1 day)
        timestamps = [datetime(2025, 1, 1, i, 0, 0) for i in range(12)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 12,
            "close": [50000.0] * 12,
        })

        # Create scheduler (daily rebalance, but data < 24 hours)
        scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)

        # Generate timestamps
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: only first timestamp (not enough time for second rebalance)
        assert len(rebalance_ts) == 1
        assert rebalance_ts[0] == timestamps[0]

    def test_irregular_timestamps_handled_correctly(self):
        """Irregular timestamps (gaps) handled correctly."""
        # Setup: timestamps with gaps
        timestamps = [
            datetime(2025, 1, 1, 0, 0, 0),
            datetime(2025, 1, 1, 1, 0, 0),
            datetime(2025, 1, 1, 5, 0, 0),  # 4-hour gap
            datetime(2025, 1, 1, 6, 0, 0),
            datetime(2025, 1, 1, 12, 0, 0),  # 6-hour gap
        ]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 5,
            "close": [50000.0] * 5,
        })

        # Create scheduler (4-hour rebalance)
        scheduler = RebalanceScheduler(RebalanceFrequency.HOUR_4)

        # Generate timestamps
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: timestamps[0], timestamps[2] (5h from start >= 4h), timestamps[4] (12h from 0 >= 4h from 5)
        # Actually: timestamps[0] at 0h, next >= 4h is timestamps[2] at 5h, next >= 4h from 5h is timestamps[3] at 6h (no), timestamps[4] at 12h (yes, 7h from 5h)
        assert timestamps[0] in rebalance_ts
        assert timestamps[2] in rebalance_ts  # 5h from start (>= 4h)
        assert timestamps[4] in rebalance_ts  # 7h from previous rebalance


class TestRebalanceSchedulerIsRebalancePoint:
    """Test is_rebalance_point() method."""

    def test_is_rebalance_point_returns_true_for_rebalance_ts(self):
        """is_rebalance_point() returns True for rebalance timestamps."""
        # Setup: 48 hours of hourly data
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(hours=i) for i in range(48)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 48,
            "close": [50000.0] * 48,
        })

        scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: is_rebalance_point returns True for rebalance timestamps
        for ts in rebalance_ts:
            assert scheduler.is_rebalance_point(ts, rebalance_ts) is True

    def test_is_rebalance_point_returns_false_for_non_rebalance_ts(self):
        """is_rebalance_point() returns False for non-rebalance timestamps."""
        # Setup: 48 hours of hourly data
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(hours=i) for i in range(48)]
        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 48,
            "close": [50000.0] * 48,
        })

        scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: is_rebalance_point returns False for non-rebalance timestamps
        # timestamps[1] through timestamps[23] are not rebalance points (daily rebalance)
        for i in range(1, 24):
            assert scheduler.is_rebalance_point(timestamps[i], rebalance_ts) is False


class TestRebalanceSchedulerMultipleSymbols:
    """Test scheduler with multi-symbol data."""

    def test_scheduler_uses_unique_timestamps_only(self):
        """Scheduler uses unique timestamps (ignores symbol dimension)."""
        # Setup: 2 symbols with same 48 hours of timestamps
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(hours=i) for i in range(48)]
        df = pl.DataFrame({
            "timestamp": timestamps * 2,  # Duplicate timestamps for 2 symbols
            "symbol": ["BTCUSDT"] * 48 + ["ETHUSDT"] * 48,
            "close": [50000.0] * 48 + [3000.0] * 48,
        })

        # Create scheduler
        scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)

        # Generate timestamps
        rebalance_ts = scheduler.generate_timestamps(df)

        # Assert: unique timestamps used (not doubled)
        # Expected: timestamps[0], timestamps[24]
        assert len(rebalance_ts) == 2
        assert rebalance_ts[0] == timestamps[0]
        assert rebalance_ts[1] == timestamps[24]
