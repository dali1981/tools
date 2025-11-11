"""
Unit tests for PositionSizer with vectorized methods.

Tests both regular apply_constraints() and vectorized apply_constraints_vectorized()
to ensure they produce identical results.
"""
import polars as pl
import pytest
from datetime import datetime

from tools.risk import PositionSizer
from tools.core.models import RiskConstraints, PortfolioWeights


class TestPositionSizerVectorized:
    """Test PositionSizer vectorized implementation."""

    @pytest.fixture
    def base_constraints(self):
        """Default risk constraints for testing."""
        return RiskConstraints(
            max_leverage=1.0,
            allow_short=True,
            max_position_pct=0.95,
            min_position_value=10.0,
        )

    @pytest.fixture
    def sample_prices(self):
        """Sample prices for testing."""
        return {
            "BTCUSDT": 67000.0,
            "ETHUSDT": 3500.0,
            "BNBUSDT": 600.0,
            "SOLUSDT": 100.0,
        }

    @pytest.fixture
    def sample_prices_df(self):
        """Sample prices as DataFrame for vectorized tests."""
        return pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1)] * 4,
            "symbol": ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"],
            "close": [67000.0, 3500.0, 600.0, 100.0],
        })

    @pytest.fixture
    def sample_weights(self):
        """Sample portfolio weights."""
        return PortfolioWeights(
            weights={
                "BTCUSDT": 0.5,
                "ETHUSDT": -0.5,
                "BNBUSDT": 0.3,
                "SOLUSDT": -0.3,
            },
            timestamp=datetime(2025, 1, 1),
            method="test",
            metadata={},
        )

    @pytest.fixture
    def sample_weights_df(self):
        """Sample weights as DataFrame for vectorized tests."""
        return pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1)] * 4,
            "symbol": ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"],
            "weight": [0.5, -0.5, 0.3, -0.3],
        })

    def test_filter_shorts_vectorized(self, base_constraints, sample_weights_df, sample_prices_df):
        """Test short filtering in vectorized mode."""
        # Modify constraints to disallow shorts
        constraints = RiskConstraints(
            max_leverage=1.0,
            allow_short=False,
            max_position_pct=0.95,
            min_position_value=10.0,
        )
        sizer = PositionSizer(constraints)

        # Apply vectorized constraints
        result_df = sizer.apply_constraints_vectorized(
            weights_df=sample_weights_df,
            prices_df=sample_prices_df,
            total_capital=10000.0,
        )

        # Check shorts are filtered
        result_dict = {
            row["symbol"]: row["weight"]
            for row in result_df.iter_rows(named=True)
        }

        assert result_dict["BTCUSDT"] > 0, "Long position should remain"
        assert result_dict["BNBUSDT"] > 0, "Long position should remain"
        assert result_dict["ETHUSDT"] == 0, "Short should be filtered"
        assert result_dict["SOLUSDT"] == 0, "Short should be filtered"

        # Check longs are scaled up to max_leverage
        gross_leverage = sum(abs(w) for w in result_dict.values())
        assert abs(gross_leverage - constraints.max_leverage) < 0.01, "Should scale to max_leverage"

    def test_cap_positions_vectorized(self, base_constraints, sample_prices_df):
        """Test position capping in vectorized mode.

        Note: Capping happens first, then scaling to max_leverage. This means
        positions can exceed max_position_pct after scaling if gross_leverage < max_leverage.
        This matches the regular method's behavior.
        """
        # Create weights with one oversized position
        weights_df = pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1)] * 2,
            "symbol": ["BTCUSDT", "ETHUSDT"],
            "weight": [0.98, 0.02],  # BTC exceeds 0.95 cap, total = 1.0
        })

        sizer = PositionSizer(base_constraints)
        result_df = sizer.apply_constraints_vectorized(
            weights_df=weights_df,
            prices_df=sample_prices_df,
            total_capital=10000.0,
        )

        result_dict = {
            row["symbol"]: row["weight"]
            for row in result_df.iter_rows(named=True)
        }

        # After capping BTC to 0.95, gross leverage = 0.97
        # Scaling to max_leverage (1.0) gives BTC = 0.95 * (1.0/0.97) = 0.979
        # This is expected behavior (matches regular method)
        assert result_dict["BTCUSDT"] < 0.98, "Should be less than original (was capped)"
        assert result_dict["BTCUSDT"] > 0.95, "Can exceed cap after scaling (by design)"

        # Verify gross leverage equals max_leverage
        gross_leverage = sum(abs(w) for w in result_dict.values())
        assert abs(gross_leverage - base_constraints.max_leverage) < 0.01, "Should scale to max_leverage"

    def test_leverage_scaling_vectorized(self, base_constraints, sample_prices_df):
        """Test leverage scaling in vectorized mode."""
        # Create weights with gross leverage > 1.0
        weights_df = pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1)] * 4,
            "symbol": ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"],
            "weight": [0.6, 0.6, 0.4, 0.4],  # Sum = 2.0
        })

        sizer = PositionSizer(base_constraints)
        result_df = sizer.apply_constraints_vectorized(
            weights_df=weights_df,
            prices_df=sample_prices_df,
            total_capital=10000.0,
        )

        result_dict = {
            row["symbol"]: row["weight"]
            for row in result_df.iter_rows(named=True)
        }

        # Check scaled to max_leverage
        gross_leverage = sum(abs(w) for w in result_dict.values())
        assert abs(gross_leverage - base_constraints.max_leverage) < 0.01, "Should scale to max_leverage"

    def test_min_value_filter_vectorized(self, base_constraints, sample_prices_df):
        """Test minimum position value filtering in vectorized mode."""
        # Create weights where SOLUSDT position is too small ($5)
        weights_df = pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1)] * 2,
            "symbol": ["BTCUSDT", "SOLUSDT"],
            "weight": [0.95, 0.05],  # SOLUSDT: 0.05 * 10000 = $500 (> $10, should pass)
        })

        sizer = PositionSizer(base_constraints)
        result_df = sizer.apply_constraints_vectorized(
            weights_df=weights_df,
            prices_df=sample_prices_df,
            total_capital=100.0,  # Small capital: SOLUSDT = 0.05 * 100 = $5 (< $10)
        )

        result_dict = {
            row["symbol"]: row["weight"]
            for row in result_df.iter_rows(named=True)
        }

        # SOLUSDT should be filtered (position value < $10)
        assert result_dict["SOLUSDT"] == 0.0, "Position below min_value should be filtered"

    def test_equivalence_regular_vs_vectorized(
        self, base_constraints, sample_weights, sample_weights_df, sample_prices, sample_prices_df
    ):
        """Verify vectorized produces same results as regular method."""
        sizer = PositionSizer(base_constraints)

        # Apply regular constraints
        regular_result = sizer.apply_constraints(
            weights=sample_weights,
            prices=sample_prices,
            total_capital=10000.0,
        )

        # Apply vectorized constraints
        vectorized_result_df = sizer.apply_constraints_vectorized(
            weights_df=sample_weights_df,
            prices_df=sample_prices_df,
            total_capital=10000.0,
        )

        # Convert vectorized to dict
        vectorized_result = {
            row["symbol"]: row["weight"]
            for row in vectorized_result_df.iter_rows(named=True)
        }

        # Compare results
        for symbol in sample_weights.weights.keys():
            regular_weight = regular_result.weights.get(symbol, 0.0)
            vectorized_weight = vectorized_result.get(symbol, 0.0)

            assert abs(regular_weight - vectorized_weight) < 1e-6, (
                f"{symbol}: regular={regular_weight:.6f}, vectorized={vectorized_weight:.6f}"
            )

    def test_edge_case_empty_weights(self, base_constraints, sample_prices_df):
        """Test empty weights DataFrame."""
        weights_df = pl.DataFrame({
            "timestamp": [],
            "symbol": [],
            "weight": [],
        })

        sizer = PositionSizer(base_constraints)
        result_df = sizer.apply_constraints_vectorized(
            weights_df=weights_df,
            prices_df=sample_prices_df,
            total_capital=10000.0,
        )

        assert result_df.is_empty(), "Empty input should produce empty output"

    def test_edge_case_all_shorts_filtered(self, base_constraints, sample_prices_df):
        """Test all shorts with allow_short=False."""
        weights_df = pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1)] * 4,
            "symbol": ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"],
            "weight": [-0.25, -0.25, -0.25, -0.25],  # All shorts
        })

        constraints = RiskConstraints(
            max_leverage=1.0,
            allow_short=False,
            max_position_pct=0.95,
            min_position_value=10.0,
        )
        sizer = PositionSizer(constraints)

        result_df = sizer.apply_constraints_vectorized(
            weights_df=weights_df,
            prices_df=sample_prices_df,
            total_capital=10000.0,
        )

        result_dict = {
            row["symbol"]: row["weight"]
            for row in result_df.iter_rows(named=True)
        }

        # All should be filtered to 0
        for weight in result_dict.values():
            assert weight == 0.0, "All shorts should be filtered"

    def test_edge_case_single_position(self, base_constraints, sample_prices_df):
        """Test single position."""
        weights_df = pl.DataFrame({
            "timestamp": [datetime(2025, 1, 1)],
            "symbol": ["BTCUSDT"],
            "weight": [1.0],
        })

        sizer = PositionSizer(base_constraints)
        result_df = sizer.apply_constraints_vectorized(
            weights_df=weights_df,
            prices_df=sample_prices_df,
            total_capital=10000.0,
        )

        result_dict = {
            row["symbol"]: row["weight"]
            for row in result_df.iter_rows(named=True)
        }

        # Should remain at max_leverage
        assert abs(result_dict["BTCUSDT"] - base_constraints.max_leverage) < 0.01

    def test_multiple_timestamps_vectorized(self, base_constraints):
        """Test vectorized method with multiple timestamps."""
        # Create weights for 2 timestamps
        weights_df = pl.DataFrame({
            "timestamp": [
                datetime(2025, 1, 1),
                datetime(2025, 1, 1),
                datetime(2025, 1, 2),
                datetime(2025, 1, 2),
            ],
            "symbol": ["BTCUSDT", "ETHUSDT", "BTCUSDT", "ETHUSDT"],
            "weight": [0.6, 0.4, 0.3, 0.7],
        })

        prices_df = pl.DataFrame({
            "timestamp": [
                datetime(2025, 1, 1),
                datetime(2025, 1, 1),
                datetime(2025, 1, 2),
                datetime(2025, 1, 2),
            ],
            "symbol": ["BTCUSDT", "ETHUSDT", "BTCUSDT", "ETHUSDT"],
            "close": [67000.0, 3500.0, 68000.0, 3600.0],
        })

        sizer = PositionSizer(base_constraints)
        result_df = sizer.apply_constraints_vectorized(
            weights_df=weights_df,
            prices_df=prices_df,
            total_capital=10000.0,
        )

        # Group by timestamp and check leverage
        for ts in [datetime(2025, 1, 1), datetime(2025, 1, 2)]:
            ts_results = result_df.filter(pl.col("timestamp") == ts)
            gross_leverage = sum(abs(row["weight"]) for row in ts_results.iter_rows(named=True))
            assert abs(gross_leverage - base_constraints.max_leverage) < 0.01, (
                f"Timestamp {ts}: gross_leverage={gross_leverage:.4f}, expected={base_constraints.max_leverage}"
            )
