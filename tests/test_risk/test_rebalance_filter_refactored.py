"""
Tests for refactored rebalancing filters with explicit executed weight tracking.

Tests independent filter classes and composite filtering.
"""

import pytest
from datetime import datetime, timedelta
import polars as pl

from tools.risk.rebalance_filter import (
    PortfolioDeviationFilter,
    InstrumentDeviationFilter,
    MinIntervalFilter,
    CompositeFilter,
)


class TestPortfolioDeviationFilter:
    """Test portfolio-level deviation filtering."""

    def test_init_valid(self):
        """Test filter initializes with valid threshold."""
        filter = PortfolioDeviationFilter(threshold_pct=0.10)
        assert filter.threshold_pct == 0.10

    def test_init_invalid_threshold_raises(self):
        """Test invalid threshold raises ValueError."""
        with pytest.raises(ValueError, match="threshold_pct must be in"):
            PortfolioDeviationFilter(threshold_pct=0.0)

        with pytest.raises(ValueError, match="threshold_pct must be in"):
            PortfolioDeviationFilter(threshold_pct=1.5)

    def test_first_timestamp_always_included(self):
        """Test first timestamp is always executed (bootstrap)."""
        filter = PortfolioDeviationFilter(threshold_pct=0.10)

        timestamps = [datetime(2024, 1, 1, 0, 0)]

        target_weights_df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTC"],
            "weight": [0.5],
        })

        executed_weights_df = pl.DataFrame({
            "timestamp": [],
            "symbol": [],
            "weight": [],
        }).cast({"timestamp": pl.Datetime("ms"), "symbol": pl.Utf8, "weight": pl.Float64})

        result = filter.filter_rebalances_vectorized(
            target_weights_df, executed_weights_df, timestamps
        )

        assert result == timestamps

    def test_small_deviation_filtered(self):
        """Test small portfolio deviation is filtered."""
        filter = PortfolioDeviationFilter(threshold_pct=0.10)  # 10% threshold

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        # Target: BTC=0.52, ETH=0.48 (total deviation = 4% < 10%)
        target_weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2,
            "weight": [0.50, 0.52, 0.50, 0.48],
        })

        # Executed: BTC=0.50, ETH=0.50
        executed_weights_df = pl.DataFrame({
            "timestamp": [timestamps[0]] * 2,
            "symbol": ["BTC", "ETH"],
            "weight": [0.50, 0.50],
        })

        result = filter.filter_rebalances_vectorized(
            target_weights_df, executed_weights_df, timestamps
        )

        # Only first timestamp (deviation 4% < 10%)
        assert len(result) == 0  # Second timestamp filtered

    def test_large_deviation_passes(self):
        """Test large portfolio deviation passes filter."""
        filter = PortfolioDeviationFilter(threshold_pct=0.10)

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        # Target: BTC=0.70, ETH=0.30 (deviation = 40% > 10%)
        target_weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2,
            "weight": [0.50, 0.70, 0.50, 0.30],
        })

        # Executed: BTC=0.50, ETH=0.50
        executed_weights_df = pl.DataFrame({
            "timestamp": [timestamps[0]] * 2,
            "symbol": ["BTC", "ETH"],
            "weight": [0.50, 0.50],
        })

        result = filter.filter_rebalances_vectorized(
            target_weights_df, executed_weights_df, timestamps
        )

        # Second timestamp should pass
        assert timestamps[1] in result


class TestInstrumentDeviationFilter:
    """Test instrument-level deviation filtering."""

    def test_init_valid(self):
        """Test filter initializes with valid threshold."""
        filter = InstrumentDeviationFilter(threshold_pct=0.02)
        assert filter.threshold_pct == 0.02

    def test_init_invalid_threshold_raises(self):
        """Test invalid threshold raises ValueError."""
        with pytest.raises(ValueError, match="threshold_pct must be in"):
            InstrumentDeviationFilter(threshold_pct=-0.01)

    def test_first_timestamp_always_included(self):
        """Test first timestamp is always executed (bootstrap)."""
        filter = InstrumentDeviationFilter(threshold_pct=0.02)

        timestamps = [datetime(2024, 1, 1, 0, 0)]

        target_weights_df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTC"],
            "weight": [0.5],
        })

        executed_weights_df = pl.DataFrame({
            "timestamp": [],
            "symbol": [],
            "weight": [],
        }).cast({"timestamp": pl.Datetime("ms"), "symbol": pl.Utf8, "weight": pl.Float64})

        result = filter.filter_rebalances_vectorized(
            target_weights_df, executed_weights_df, timestamps
        )

        assert result == timestamps

    def test_small_instrument_deviation_filtered(self):
        """Test small max instrument deviation is filtered."""
        filter = InstrumentDeviationFilter(threshold_pct=0.03)  # 3% threshold

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        # Target: all symbols change by 0.01 (1% < 3%)
        target_weights_df = pl.DataFrame({
            "timestamp": timestamps * 4,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2 + ["SOL"] * 2 + ["ADA"] * 2,
            "weight": [
                0.25, 0.26,  # BTC: +1%
                0.25, 0.24,  # ETH: -1%
                0.25, 0.26,  # SOL: +1%
                0.25, 0.24,  # ADA: -1%
            ],
        })

        # Executed: all at 0.25
        executed_weights_df = pl.DataFrame({
            "timestamp": [timestamps[0]] * 4,
            "symbol": ["BTC", "ETH", "SOL", "ADA"],
            "weight": [0.25, 0.25, 0.25, 0.25],
        })

        result = filter.filter_rebalances_vectorized(
            target_weights_df, executed_weights_df, timestamps
        )

        # Max deviation 1% < 3%, filtered
        assert len(result) == 0

    def test_large_instrument_deviation_passes(self):
        """Test large max instrument deviation passes filter."""
        filter = InstrumentDeviationFilter(threshold_pct=0.03)

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        # Target: BTC changes by 0.10 (10% > 3%)
        target_weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2,
            "weight": [0.50, 0.60, 0.50, 0.40],
        })

        # Executed
        executed_weights_df = pl.DataFrame({
            "timestamp": [timestamps[0]] * 2,
            "symbol": ["BTC", "ETH"],
            "weight": [0.50, 0.50],
        })

        result = filter.filter_rebalances_vectorized(
            target_weights_df, executed_weights_df, timestamps
        )

        # Max deviation 10% > 3%, passes
        assert timestamps[1] in result


class TestMinIntervalFilter:
    """Test minimum interval filtering."""

    def test_init_valid(self):
        """Test filter initializes with valid interval."""
        filter = MinIntervalFilter(min_hours=1.0)
        assert filter.min_hours == 1.0

    def test_init_invalid_raises(self):
        """Test invalid interval raises ValueError."""
        with pytest.raises(ValueError, match="min_hours must be > 0"):
            MinIntervalFilter(min_hours=0.0)

    def test_first_timestamp_always_included(self):
        """Test first timestamp is always executed (bootstrap)."""
        filter = MinIntervalFilter(min_hours=1.0)

        timestamps = [datetime(2024, 1, 1, 0, 0)]

        target_weights_df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTC"],
            "weight": [0.5],
        })

        executed_weights_df = pl.DataFrame({
            "timestamp": [],
            "symbol": [],
            "weight": [],
        }).cast({"timestamp": pl.Datetime("ms"), "symbol": pl.Utf8, "weight": pl.Float64})

        result = filter.filter_rebalances_vectorized(
            target_weights_df, executed_weights_df, timestamps
        )

        assert result == timestamps

    def test_close_timestamps_filtered(self):
        """Test timestamps closer than min_interval are filtered."""
        filter = MinIntervalFilter(min_hours=1.0)

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 0, 30),  # 30min after first (< 1h)
            datetime(2024, 1, 1, 1, 0),   # 1h after first (>= 1h)
        ]

        target_weights_df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTC"] * 3,
            "weight": [0.5, 0.6, 0.7],
        })

        # First execution at t=0
        executed_weights_df = pl.DataFrame({
            "timestamp": [timestamps[0]],
            "symbol": ["BTC"],
            "weight": [0.5],
        })

        # Check remaining timestamps
        result = filter.filter_rebalances_vectorized(
            target_weights_df, executed_weights_df, timestamps[1:]
        )

        # Only t=1h should pass (30min filtered)
        assert timestamps[1] not in result
        assert timestamps[2] in result


class TestCompositeFilter:
    """Test composite filter combinations."""

    def test_init_valid(self):
        """Test composite filter initializes."""
        filter = CompositeFilter(
            filters=[
                PortfolioDeviationFilter(0.10),
                InstrumentDeviationFilter(0.02),
            ],
            mode="AND"
        )
        assert len(filter.filters) == 2
        assert filter.mode == "AND"

    def test_init_empty_filters_raises(self):
        """Test empty filters list raises ValueError."""
        with pytest.raises(ValueError, match="filters list cannot be empty"):
            CompositeFilter(filters=[], mode="AND")

    def test_init_invalid_mode_raises(self):
        """Test invalid mode raises ValueError."""
        with pytest.raises(ValueError, match="mode must be 'AND' or 'OR'"):
            CompositeFilter(
                filters=[PortfolioDeviationFilter(0.10)],
                mode="INVALID"
            )

    def test_and_mode_intersection(self):
        """Test AND mode returns intersection of filter results."""
        filter = CompositeFilter(
            filters=[
                PortfolioDeviationFilter(0.10),
                InstrumentDeviationFilter(0.02),
            ],
            mode="AND"
        )

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        # Portfolio deviation: 12% (> 10%) ✓
        # Instrument deviation: 0.06 (6% > 2%) ✓
        # Both pass → AND passes
        target_weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2,
            "weight": [0.50, 0.56, 0.50, 0.44],
        })

        executed_weights_df = pl.DataFrame({
            "timestamp": [timestamps[0]] * 2,
            "symbol": ["BTC", "ETH"],
            "weight": [0.50, 0.50],
        })

        result = filter.filter_rebalances_vectorized(
            target_weights_df, executed_weights_df, timestamps
        )

        # Both filters pass → timestamp included
        assert timestamps[1] in result

    def test_or_mode_union(self):
        """Test OR mode returns union of filter results."""
        filter = CompositeFilter(
            filters=[
                PortfolioDeviationFilter(0.10),  # Will pass (12% > 10%)
                InstrumentDeviationFilter(0.10),  # Will fail (6% < 10%)
            ],
            mode="OR"
        )

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        target_weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2,
            "weight": [0.50, 0.56, 0.50, 0.44],
        })

        executed_weights_df = pl.DataFrame({
            "timestamp": [timestamps[0]] * 2,
            "symbol": ["BTC", "ETH"],
            "weight": [0.50, 0.50],
        })

        result = filter.filter_rebalances_vectorized(
            target_weights_df, executed_weights_df, timestamps
        )

        # Portfolio filter passes → OR passes
        assert timestamps[1] in result
