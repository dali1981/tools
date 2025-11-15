"""
Tests for vectorized rebalancing filters.

Tests threshold-based filtering to reduce turnover and trading costs.
"""

import pytest
from datetime import datetime, timedelta
import polars as pl

from tools.risk.rebalance_filter import (
    ThresholdRebalanceFilter,
    VolatilityAdjustedThresholdFilter,
)


class TestThresholdRebalanceFilterInit:
    """Test filter initialization and validation."""

    def test_default_init(self):
        """Test filter initializes with default parameters."""
        filter = ThresholdRebalanceFilter()

        assert filter.portfolio_threshold_pct == 0.10
        assert filter.instrument_threshold_pct == 0.02
        assert filter.min_interval_hours is None

    def test_custom_thresholds(self):
        """Test filter initializes with custom thresholds."""
        filter = ThresholdRebalanceFilter(
            portfolio_threshold_pct=0.15,
            instrument_threshold_pct=0.03,
            min_interval_hours=2.0,
        )

        assert filter.portfolio_threshold_pct == 0.15
        assert filter.instrument_threshold_pct == 0.03
        assert filter.min_interval_hours == 2.0

    def test_invalid_portfolio_threshold_raises(self):
        """Test invalid portfolio threshold raises ValueError."""
        with pytest.raises(ValueError, match="portfolio_threshold_pct must be in"):
            ThresholdRebalanceFilter(portfolio_threshold_pct=0.0)

        with pytest.raises(ValueError, match="portfolio_threshold_pct must be in"):
            ThresholdRebalanceFilter(portfolio_threshold_pct=1.5)

    def test_invalid_instrument_threshold_raises(self):
        """Test invalid instrument threshold raises ValueError."""
        with pytest.raises(ValueError, match="instrument_threshold_pct must be in"):
            ThresholdRebalanceFilter(instrument_threshold_pct=-0.01)

        with pytest.raises(ValueError, match="instrument_threshold_pct must be in"):
            ThresholdRebalanceFilter(instrument_threshold_pct=2.0)


class TestThresholdRebalanceFilterBasic:
    """Test basic filtering logic."""

    def test_empty_weights_returns_empty(self):
        """Test empty weights DataFrame returns empty list."""
        filter = ThresholdRebalanceFilter()
        weights_df = pl.DataFrame({
            "timestamp": [],
            "symbol": [],
            "weight": [],
        })
        rebalance_timestamps = []

        result = filter.filter_rebalances_vectorized(weights_df, rebalance_timestamps)

        assert result == []

    def test_first_timestamp_always_included(self):
        """Test first rebalance timestamp always included (bootstrap)."""
        filter = ThresholdRebalanceFilter(
            portfolio_threshold_pct=0.10,
            instrument_threshold_pct=0.02,
        )

        # Create weights with zero deviation (should be filtered)
        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2,
            "weight": [0.5, 0.5, 0.5, 0.5],  # No change
        })

        result = filter.filter_rebalances_vectorized(weights_df, timestamps)

        # First timestamp should always be included
        assert timestamps[0] in result

    def test_portfolio_threshold_filters_small_deviations(self):
        """Test portfolio deviation below threshold is filtered."""
        filter = ThresholdRebalanceFilter(
            portfolio_threshold_pct=0.10,  # 10% threshold
            instrument_threshold_pct=0.01,  # 1% threshold
        )

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        # Portfolio deviation = |0.52-0.50| + |0.48-0.50| = 0.04 (4% < 10%)
        # Instrument deviation = max(0.02, 0.02) = 0.02 (2% > 1%)
        # Should be FILTERED (portfolio threshold not met)
        weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2,
            "weight": [0.50, 0.52, 0.50, 0.48],
        })

        result = filter.filter_rebalances_vectorized(weights_df, timestamps)

        # Only first timestamp (always included)
        assert len(result) == 1
        assert result[0] == timestamps[0]

    def test_instrument_threshold_filters_tiny_changes(self):
        """Test instrument deviation below threshold is filtered."""
        filter = ThresholdRebalanceFilter(
            portfolio_threshold_pct=0.05,  # 5% threshold
            instrument_threshold_pct=0.03,  # 3% threshold
        )

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        # Portfolio deviation = |0.55-0.50| + |0.45-0.50| = 0.10 (10% > 5%)
        # Instrument deviation = max(0.05, 0.05) = 0.05 (5% > 3%)
        # Wait, this should PASS. Let me create a case that FAILS instrument check.

        # Portfolio deviation = |0.51-0.50| + |0.49-0.50| = 0.02 + 0.01 = ...
        # Actually, for 4 symbols with small changes:
        # Portfolio = 0.06 (> 5%), but max instrument = 0.015 (< 3%)
        weights_df = pl.DataFrame({
            "timestamp": timestamps * 4,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2 + ["SOL"] * 2 + ["ADA"] * 2,
            "weight": [
                0.25, 0.265,  # BTC: +0.015
                0.25, 0.235,  # ETH: -0.015
                0.25, 0.265,  # SOL: +0.015
                0.25, 0.235,  # ADA: -0.015
            ],
        })

        result = filter.filter_rebalances_vectorized(weights_df, timestamps)

        # Portfolio deviation = 0.015*4 = 0.06 (6% > 5%) ✓
        # Instrument deviation = 0.015 (1.5% < 3%) ✗
        # Should be FILTERED
        assert len(result) == 1
        assert result[0] == timestamps[0]

    def test_both_thresholds_met_passes(self):
        """Test timestamp passes when both thresholds are met."""
        filter = ThresholdRebalanceFilter(
            portfolio_threshold_pct=0.10,  # 10%
            instrument_threshold_pct=0.02,  # 2%
        )

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        # Portfolio deviation = |0.60-0.50| + |0.40-0.50| = 0.20 (20% > 10%) ✓
        # Instrument deviation = max(0.10, 0.10) = 0.10 (10% > 2%) ✓
        # Should PASS
        weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2,
            "weight": [0.50, 0.60, 0.50, 0.40],
        })

        result = filter.filter_rebalances_vectorized(weights_df, timestamps)

        # Both timestamps should be included
        assert len(result) == 2
        assert timestamps[0] in result
        assert timestamps[1] in result


class TestThresholdRebalanceFilterMultipleTimestamps:
    """Test filtering across multiple timestamps."""

    def test_filters_multiple_timestamps(self):
        """Test filtering multiple timestamps based on thresholds."""
        filter = ThresholdRebalanceFilter(
            portfolio_threshold_pct=0.10,
            instrument_threshold_pct=0.02,
        )

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
            datetime(2024, 1, 1, 2, 0),
            datetime(2024, 1, 1, 3, 0),
        ]

        # t0: Bootstrap (always included)
        # t1: Small change (filtered)
        # t2: Large change (passes)
        # t3: Small change (filtered)
        weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 4 + ["ETH"] * 4,
            "weight": [
                0.50, 0.51, 0.65, 0.66,  # BTC
                0.50, 0.49, 0.35, 0.34,  # ETH
            ],
        })

        result = filter.filter_rebalances_vectorized(weights_df, timestamps)

        # Expected: t0 (bootstrap), t2 (large change)
        assert len(result) == 2
        assert timestamps[0] in result
        assert timestamps[2] in result


class TestThresholdRebalanceFilterMinInterval:
    """Test minimum interval constraint."""

    def test_min_interval_filters_close_timestamps(self):
        """Test minimum interval prevents rebalancing too frequently."""
        filter = ThresholdRebalanceFilter(
            portfolio_threshold_pct=0.05,
            instrument_threshold_pct=0.01,
            min_interval_hours=1.0,  # At least 1 hour between rebalances
        )

        # 3 timestamps, 30 minutes apart, all with large deviations
        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 0, 30),
            datetime(2024, 1, 1, 1, 0),
        ]

        # All have large deviations (should pass threshold checks)
        weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 3 + ["ETH"] * 3,
            "weight": [
                0.50, 0.70, 0.30,  # BTC: large swings
                0.50, 0.30, 0.70,  # ETH: large swings
            ],
        })

        result = filter.filter_rebalances_vectorized(weights_df, timestamps)

        # Expected: t0 (bootstrap), t2 (1 hour after t0)
        # t1 should be filtered (only 30min after t0)
        assert len(result) == 2
        assert timestamps[0] in result
        assert timestamps[2] in result
        assert timestamps[1] not in result


class TestVolatilityAdjustedThresholdFilter:
    """Test volatility-adjusted threshold filter."""

    def test_low_volatility_reduces_threshold(self):
        """Test low volatility regime lowers thresholds (rebalance more)."""
        filter = VolatilityAdjustedThresholdFilter(
            base_portfolio_threshold_pct=0.10,  # 10% base
            base_instrument_threshold_pct=0.02,  # 2% base
            target_volatility=0.02,  # 2% target
        )

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        # Small deviation that would be filtered with base threshold
        # Portfolio deviation = 0.06 (6%)
        # Instrument deviation = 0.03 (3%)
        weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2,
            "weight": [0.50, 0.53, 0.50, 0.47],
        })

        # Low volatility = 1% (half of target 2%)
        # Adjusted portfolio threshold = 10% × (1% / 2%) = 5%
        # Adjusted instrument threshold = 2% × (1% / 2%) = 1%
        portfolio_volatility_df = pl.DataFrame({
            "timestamp": timestamps,
            "portfolio_volatility": [0.01, 0.01],
        })

        result = filter.filter_rebalances_vectorized(
            weights_df, timestamps, portfolio_volatility_df
        )

        # Portfolio 6% > 5% ✓, Instrument 3% > 1% ✓ → PASS
        assert len(result) == 2
        assert timestamps[1] in result

    def test_high_volatility_increases_threshold(self):
        """Test high volatility regime raises thresholds (rebalance less)."""
        filter = VolatilityAdjustedThresholdFilter(
            base_portfolio_threshold_pct=0.10,
            base_instrument_threshold_pct=0.02,
            target_volatility=0.02,
        )

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
        ]

        # Medium deviation
        # Portfolio deviation = 0.12 (12%)
        # Instrument deviation = 0.06 (6%)
        weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 2 + ["ETH"] * 2,
            "weight": [0.50, 0.56, 0.50, 0.44],
        })

        # High volatility = 4% (double the target 2%)
        # Adjusted portfolio threshold = 10% × (4% / 2%) = 20%
        # Adjusted instrument threshold = 2% × (4% / 2%) = 4%
        portfolio_volatility_df = pl.DataFrame({
            "timestamp": timestamps,
            "portfolio_volatility": [0.04, 0.04],
        })

        result = filter.filter_rebalances_vectorized(
            weights_df, timestamps, portfolio_volatility_df
        )

        # Portfolio 12% < 20% ✗ → FILTERED
        assert len(result) == 1
        assert result[0] == timestamps[0]  # Only bootstrap

    def test_volatility_clipping(self):
        """Test volatility is clipped to floor and cap."""
        filter = VolatilityAdjustedThresholdFilter(
            base_portfolio_threshold_pct=0.10,
            base_instrument_threshold_pct=0.02,
            target_volatility=0.02,
            volatility_floor=0.005,  # 0.5% floor
            volatility_cap=0.10,  # 10% cap
        )

        timestamps = [
            datetime(2024, 1, 1, 0, 0),
            datetime(2024, 1, 1, 1, 0),
            datetime(2024, 1, 1, 2, 0),
        ]

        # Same deviations for all timestamps
        weights_df = pl.DataFrame({
            "timestamp": timestamps * 2,
            "symbol": ["BTC"] * 3 + ["ETH"] * 3,
            "weight": [
                0.50, 0.56, 0.56,  # BTC
                0.50, 0.44, 0.44,  # ETH
            ],
        })

        # t0: Bootstrap
        # t1: Extreme low volatility (should be clipped to floor)
        # t2: Extreme high volatility (should be clipped to cap)
        portfolio_volatility_df = pl.DataFrame({
            "timestamp": timestamps,
            "portfolio_volatility": [0.02, 0.001, 0.50],  # 2%, 0.1% (extreme), 50% (extreme)
        })

        result = filter.filter_rebalances_vectorized(
            weights_df, timestamps, portfolio_volatility_df
        )

        # t1: Clipped to 0.5%, threshold = 10% × (0.5% / 2%) = 2.5% → 12% > 2.5% ✓
        # t2: Clipped to 10%, threshold = 10% × (10% / 2%) = 50% → 12% < 50% ✗
        assert len(result) == 2
        assert timestamps[0] in result
        assert timestamps[1] in result
        assert timestamps[2] not in result


class TestThresholdRebalanceFilterPerformance:
    """Test vectorized performance."""

    def test_large_scale_vectorization(self):
        """Test filter handles large datasets efficiently (vectorized)."""
        import time

        filter = ThresholdRebalanceFilter(
            portfolio_threshold_pct=0.10,
            instrument_threshold_pct=0.02,
        )

        # Create large dataset: 1000 timestamps × 100 symbols
        num_timestamps = 1000
        num_symbols = 100

        base_time = datetime(2024, 1, 1, 0, 0)
        timestamps = [base_time + timedelta(minutes=5 * i) for i in range(num_timestamps)]

        # Repeat timestamps for each symbol
        timestamp_col = []
        symbol_col = []
        weight_col = []

        for ts_idx, ts in enumerate(timestamps):
            for sym_idx in range(num_symbols):
                timestamp_col.append(ts)
                symbol_col.append(f"SYM{sym_idx}")
                # Add some variation to weights
                weight_col.append(0.01 + (sym_idx * 0.001) + (ts_idx * 0.0001) % 0.02)

        weights_df = pl.DataFrame({
            "timestamp": timestamp_col,
            "symbol": symbol_col,
            "weight": weight_col,
        })

        # Measure execution time
        start_time = time.time()
        result = filter.filter_rebalances_vectorized(weights_df, timestamps)
        elapsed_time = time.time() - start_time

        # Should complete in < 1 second (vectorized should be very fast)
        assert elapsed_time < 1.0, f"Vectorized filter too slow: {elapsed_time:.2f}s"
        assert isinstance(result, list)
        assert all(isinstance(ts, datetime) for ts in result)
