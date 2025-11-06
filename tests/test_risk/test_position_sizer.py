"""
Unit tests for PositionSizer.

Tests the risk management responsibility:
- Apply leverage constraints
- Filter shorts if not allowed
- Cap individual positions
- Scale weights to max_leverage
- Reallocate capital when shorts filtered (key bug fix)
"""
import pytest
from datetime import datetime

from tools.risk import PositionSizer
from tools.core.models import PortfolioWeights, RiskConstraints


class TestPositionSizerInit:
    """Test PositionSizer initialization."""

    def test_init_default_constraints(self):
        """Test initialization with default constraints."""
        constraints = RiskConstraints()
        sizer = PositionSizer(constraints)

        assert sizer.constraints.max_leverage == 1.0
        assert sizer.constraints.allow_short is False
        assert sizer.constraints.max_position_pct == 0.95
        assert sizer.constraints.min_position_value == 10.0

    def test_init_custom_constraints(self):
        """Test initialization with custom constraints."""
        constraints = RiskConstraints(
            max_leverage=2.0,
            allow_short=True,
            max_position_pct=0.5,
            min_position_value=100.0,
        )
        sizer = PositionSizer(constraints)

        assert sizer.constraints.max_leverage == 2.0
        assert sizer.constraints.allow_short is True
        assert sizer.constraints.max_position_pct == 0.5
        assert sizer.constraints.min_position_value == 100.0


class TestPositionSizerShortFiltering:
    """Test short position filtering."""

    def test_filter_shorts_when_not_allowed(self):
        """Test that shorts are filtered when allow_short=False."""
        constraints = RiskConstraints(max_leverage=1.0, allow_short=False)
        sizer = PositionSizer(constraints)

        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.5, "ETHUSDT": -0.5},
            timestamp=datetime.now(),
            method="test"
        )

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Short should be filtered
        assert result.weights["ETHUSDT"] == 0.0
        # Long should be scaled up to max_leverage
        assert result.weights["BTCUSDT"] == 1.0

    def test_keep_shorts_when_allowed(self):
        """Test that shorts are kept when allow_short=True."""
        constraints = RiskConstraints(max_leverage=1.0, allow_short=True)
        sizer = PositionSizer(constraints)

        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.5, "ETHUSDT": -0.5},
            timestamp=datetime.now(),
            method="test"
        )

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Both positions kept
        assert result.weights["BTCUSDT"] == 0.5
        assert result.weights["ETHUSDT"] == -0.5

    def test_filter_multiple_shorts(self):
        """Test filtering multiple short positions."""
        constraints = RiskConstraints(max_leverage=1.0, allow_short=False)
        sizer = PositionSizer(constraints)

        weights = PortfolioWeights(
            weights={
                "BTCUSDT": 0.25,
                "ETHUSDT": -0.25,
                "BNBUSDT": 0.25,
                "SOLUSDT": -0.25,
            },
            timestamp=datetime.now(),
            method="test"
        )

        prices = {
            "BTCUSDT": 50000.0,
            "ETHUSDT": 3000.0,
            "BNBUSDT": 300.0,
            "SOLUSDT": 100.0,
        }
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Shorts filtered
        assert result.weights["ETHUSDT"] == 0.0
        assert result.weights["SOLUSDT"] == 0.0

        # Longs scaled up (0.25 + 0.25 = 0.5 → scale by 1.0/0.5 = 2.0)
        assert result.weights["BTCUSDT"] == 0.5
        assert result.weights["BNBUSDT"] == 0.5


class TestPositionSizerLeverageScaling:
    """Test leverage scaling."""

    def test_scale_down_when_exceeds_max(self):
        """Test scaling down when gross leverage exceeds max."""
        constraints = RiskConstraints(max_leverage=1.0, allow_short=True)
        sizer = PositionSizer(constraints)

        # Gross leverage = 0.8 + 0.8 = 1.6 (exceeds 1.0)
        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.8, "ETHUSDT": -0.8},
            timestamp=datetime.now(),
            method="test"
        )

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Scale by 1.0 / 1.6 = 0.625
        assert abs(result.weights["BTCUSDT"] - 0.5) < 1e-10
        assert abs(result.weights["ETHUSDT"] - (-0.5)) < 1e-10

        # Gross leverage should be 1.0
        assert abs(result.gross_leverage() - 1.0) < 1e-10

    def test_scale_up_when_below_max(self):
        """Test scaling up when gross leverage is below max."""
        constraints = RiskConstraints(max_leverage=1.0, allow_short=True)
        sizer = PositionSizer(constraints)

        # Gross leverage = 0.3 + 0.3 = 0.6 (below 1.0)
        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.3, "ETHUSDT": -0.3},
            timestamp=datetime.now(),
            method="test"
        )

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Scale by 1.0 / 0.6 = 1.667
        assert abs(result.weights["BTCUSDT"] - 0.5) < 1e-10
        assert abs(result.weights["ETHUSDT"] - (-0.5)) < 1e-10

        # Gross leverage should be 1.0
        assert abs(result.gross_leverage() - 1.0) < 1e-10

    def test_no_scaling_when_exactly_at_max(self):
        """Test no scaling when gross leverage equals max."""
        constraints = RiskConstraints(max_leverage=1.0, allow_short=True)
        sizer = PositionSizer(constraints)

        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.5, "ETHUSDT": -0.5},
            timestamp=datetime.now(),
            method="test"
        )

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # No scaling needed
        assert result.weights["BTCUSDT"] == 0.5
        assert result.weights["ETHUSDT"] == -0.5


class TestPositionSizerCapitalReallocation:
    """Test capital reallocation (bug fix)."""

    def test_reallocate_after_filtering_shorts(self):
        """
        REGRESSION: When shorts filtered, capital should be reallocated to longs.

        This was the "wtf" bug: filtering shorts left only 50% capital deployed.
        """
        constraints = RiskConstraints(max_leverage=1.0, allow_short=False)
        sizer = PositionSizer(constraints)

        # Initial: 50% long, 50% short
        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.5, "ETHUSDT": -0.5},
            timestamp=datetime.now(),
            method="test"
        )

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # After filtering short:
        # - ETHUSDT: 0.0
        # - BTCUSDT: scaled from 0.5 to 1.0 (full capital deployed)
        assert result.weights["ETHUSDT"] == 0.0
        assert result.weights["BTCUSDT"] == 1.0
        assert result.gross_leverage() == 1.0

    def test_reallocate_multiple_longs(self):
        """Test reallocation across multiple long positions."""
        constraints = RiskConstraints(max_leverage=1.0, allow_short=False)
        sizer = PositionSizer(constraints)

        # Initial: 2 longs (25% each), 2 shorts (25% each)
        weights = PortfolioWeights(
            weights={
                "BTCUSDT": 0.25,
                "ETHUSDT": 0.25,
                "BNBUSDT": -0.25,
                "SOLUSDT": -0.25,
            },
            timestamp=datetime.now(),
            method="test"
        )

        prices = {
            "BTCUSDT": 50000.0,
            "ETHUSDT": 3000.0,
            "BNBUSDT": 300.0,
            "SOLUSDT": 100.0,
        }
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Shorts filtered
        assert result.weights["BNBUSDT"] == 0.0
        assert result.weights["SOLUSDT"] == 0.0

        # Longs reallocated: 0.25 + 0.25 = 0.5 → scale by 2.0
        assert result.weights["BTCUSDT"] == 0.5
        assert result.weights["ETHUSDT"] == 0.5
        assert result.gross_leverage() == 1.0


class TestPositionSizerPositionCapping:
    """Test individual position capping."""

    def test_cap_oversized_position(self):
        """Test that positions exceeding max_position_pct are capped, then rescaled."""
        constraints = RiskConstraints(
            max_leverage=1.0,
            allow_short=True,
            max_position_pct=0.4,  # Cap at 40%
        )
        sizer = PositionSizer(constraints)

        # BTC position is 60% (exceeds 40% cap)
        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.6, "ETHUSDT": -0.4},
            timestamp=datetime.now(),
            method="test"
        )

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Process:
        # 1. Cap BTC: 0.6 → 0.4
        # 2. Gross = 0.4 + 0.4 = 0.8
        # 3. Scale to max_leverage=1.0: scale_factor = 1.0 / 0.8 = 1.25
        # 4. Final: BTC=0.4*1.25=0.5, ETH=-0.4*1.25=-0.5
        assert abs(result.weights["BTCUSDT"] - 0.5) < 1e-10
        assert abs(result.weights["ETHUSDT"] - (-0.5)) < 1e-10
        assert abs(result.gross_leverage() - 1.0) < 1e-10

    def test_cap_multiple_positions(self):
        """Test capping multiple positions."""
        constraints = RiskConstraints(
            max_leverage=1.0,
            allow_short=True,
            max_position_pct=0.3,
        )
        sizer = PositionSizer(constraints)

        weights = PortfolioWeights(
            weights={
                "BTCUSDT": 0.5,   # Exceeds 30%
                "ETHUSDT": -0.5,  # Exceeds 30%
            },
            timestamp=datetime.now(),
            method="test"
        )

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Both capped at 30%, then scaled up
        # After cap: 0.3 + 0.3 = 0.6, scale by 1.0/0.6 = 1.667
        assert abs(result.weights["BTCUSDT"] - 0.5) < 1e-10
        assert abs(result.weights["ETHUSDT"] - (-0.5)) < 1e-10


class TestPositionSizerMinimumValue:
    """Test minimum position value filtering."""

    def test_filter_small_positions(self):
        """Test that positions below min_position_value are filtered."""
        constraints = RiskConstraints(
            max_leverage=1.0,
            allow_short=True,
            min_position_value=100.0,
        )
        sizer = PositionSizer(constraints)

        # BTCUSDT: 0.5 * 10000 = $5000 (OK)
        # ETHUSDT: 0.5 * 10000 = $5000 (OK)
        # BNBUSDT: 0.0001 * 10000 = $1 (too small)
        weights = PortfolioWeights(
            weights={
                "BTCUSDT": 0.5,
                "ETHUSDT": -0.5,
                "BNBUSDT": 0.0001,
            },
            timestamp=datetime.now(),
            method="test"
        )

        prices = {
            "BTCUSDT": 50000.0,
            "ETHUSDT": 3000.0,
            "BNBUSDT": 300.0,
        }
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Small position filtered
        assert result.weights["BNBUSDT"] == 0.0

    def test_filter_missing_price(self):
        """Test that positions with missing prices are filtered."""
        constraints = RiskConstraints(max_leverage=1.0, allow_short=True)
        sizer = PositionSizer(constraints)

        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.5, "ETHUSDT": -0.5, "BNBUSDT": 0.1},
            timestamp=datetime.now(),
            method="test"
        )

        # Missing price for BNBUSDT
        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # BNBUSDT filtered (no price)
        assert "BNBUSDT" not in result.weights or result.weights["BNBUSDT"] == 0.0


class TestPositionSizerMetadata:
    """Test metadata tracking."""

    def test_metadata_includes_constraints(self):
        """Test that metadata includes risk constraints."""
        constraints = RiskConstraints(
            max_leverage=2.0,
            allow_short=True,
            max_position_pct=0.5,
            min_position_value=50.0,
        )
        sizer = PositionSizer(constraints)

        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.5, "ETHUSDT": -0.5},
            timestamp=datetime.now(),
            method="test",
            metadata={"source": "strategy"}
        )

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Constraints in metadata
        assert result.metadata["risk_constraints"]["max_leverage"] == 2.0
        assert result.metadata["risk_constraints"]["allow_short"] is True
        assert result.metadata["risk_constraints"]["max_position_pct"] == 0.5
        assert result.metadata["risk_constraints"]["min_position_value"] == 50.0

        # Original metadata preserved
        assert result.metadata["source"] == "strategy"

    def test_metadata_includes_leverage_change(self):
        """Test that metadata tracks leverage changes."""
        constraints = RiskConstraints(max_leverage=1.0, allow_short=True)
        sizer = PositionSizer(constraints)

        # Original gross leverage = 1.6
        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.8, "ETHUSDT": -0.8},
            timestamp=datetime.now(),
            method="test"
        )

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Check leverage tracking
        assert result.metadata["original_gross_leverage"] == 1.6
        assert abs(result.metadata["final_gross_leverage"] - 1.0) < 1e-10


class TestPositionSizerComplexScenarios:
    """Test complex real-world scenarios."""

    def test_spot_trading_scenario(self):
        """Test typical spot trading scenario (no shorts, max_leverage=1.0)."""
        constraints = RiskConstraints(
            max_leverage=1.0,
            allow_short=False,
            max_position_pct=0.95,
            min_position_value=10.0,
        )
        sizer = PositionSizer(constraints)

        # Market-neutral weights from portfolio constructor
        weights = PortfolioWeights(
            weights={
                "BTCUSDT": 0.25,
                "ETHUSDT": 0.25,
                "BNBUSDT": -0.25,
                "SOLUSDT": -0.25,
            },
            timestamp=datetime.now(),
            method="cross_sectional_ranking"
        )

        prices = {
            "BTCUSDT": 67000.0,
            "ETHUSDT": 3500.0,
            "BNBUSDT": 500.0,
            "SOLUSDT": 150.0,
        }
        capital = 1000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Shorts filtered
        assert result.weights["BNBUSDT"] == 0.0
        assert result.weights["SOLUSDT"] == 0.0

        # Longs scaled to full capital
        assert result.weights["BTCUSDT"] == 0.5
        assert result.weights["ETHUSDT"] == 0.5
        assert result.gross_leverage() == 1.0

    def test_futures_trading_scenario(self):
        """Test futures trading scenario (shorts allowed, leverage > 1)."""
        constraints = RiskConstraints(
            max_leverage=2.0,
            allow_short=True,
            max_position_pct=0.8,
            min_position_value=10.0,
        )
        sizer = PositionSizer(constraints)

        weights = PortfolioWeights(
            weights={"BTCUSDT": 0.5, "ETHUSDT": -0.5},
            timestamp=datetime.now(),
            method="test"
        )

        prices = {"BTCUSDT": 67000.0, "ETHUSDT": 3500.0}
        capital = 10000.0

        result = sizer.apply_constraints(weights, prices, capital)

        # Scaled to 2x leverage
        assert result.weights["BTCUSDT"] == 1.0
        assert result.weights["ETHUSDT"] == -1.0
        assert result.gross_leverage() == 2.0


class TestPositionSizerRegressions:
    """Regression tests for previous bugs."""

    def test_no_strategy_logic(self):
        """Regression: PositionSizer should NOT have strategy logic."""
        constraints = RiskConstraints()
        sizer = PositionSizer(constraints)

        # Should not have these
        assert not hasattr(sizer, "generate_signals")
        assert not hasattr(sizer, "compute_factor")

    def test_no_weight_generation(self):
        """Regression: PositionSizer should NOT generate weights."""
        constraints = RiskConstraints()
        sizer = PositionSizer(constraints)

        # Should not have these
        assert not hasattr(sizer, "rank_and_weight")
        assert not hasattr(sizer, "construct_portfolio")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
