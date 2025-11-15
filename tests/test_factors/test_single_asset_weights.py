"""
Unit tests for SingleAssetWeightsCalculator.

Tests the single-asset weights calculator's responsibilities:
- Convert single-asset strategy signals to portfolio weights
- Apply signal mapper transformation
- Clip weights to [-1, 1] range
- Validate single-symbol constraint
- NOT apply risk constraints (that's PositionSizer)
"""

import pytest
import numpy as np
from datetime import datetime

from tools.factors.portfolio.single_asset_weights import (
    SingleAssetWeightsCalculator,
    identity_mapper,
    inverse_mapper,
    rsi_contrarian_mapper,
    zscore_mapper,
    sigmoid_mapper,
    threshold_mapper
)
from tools.core.models import StrategyResult, StrategySignal, PortfolioWeights


class TestSingleAssetWeightsCalculatorInit:
    """Test SingleAssetWeightsCalculator initialization."""

    def test_init_without_mapper(self):
        """Test initialization without custom mapper (uses identity)."""
        calculator = SingleAssetWeightsCalculator()
        assert calculator._signal_mapper is not None
        # Test identity mapping
        assert calculator._signal_mapper(0.5) == 0.5

    def test_init_with_mapper(self):
        """Test initialization with custom mapper."""
        def custom_mapper(x):
            return x * 2.0

        calculator = SingleAssetWeightsCalculator(signal_mapper=custom_mapper)
        assert calculator._signal_mapper is custom_mapper
        assert calculator._signal_mapper(0.5) == 1.0

    def test_init_with_lambda_mapper(self):
        """Test initialization with lambda mapper."""
        calculator = SingleAssetWeightsCalculator(signal_mapper=lambda x: -x)
        assert calculator._signal_mapper(0.5) == -0.5


class TestSingleAssetWeightsCalculatorConstructPortfolio:
    """Test construct_portfolio method."""

    def test_construct_basic(self):
        """Test basic weight construction without mapper."""
        calculator = SingleAssetWeightsCalculator()

        signal = StrategySignal(
            symbol="BTCUSDT",
            factor_value=0.65,
            timestamp=datetime.now()
        )
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

        weights = calculator.construct_portfolio(strategy_result)

        assert isinstance(weights, PortfolioWeights)
        assert len(weights.weights) == 1
        assert weights.weights["BTCUSDT"] == 0.65
        assert weights.metadata["signal_value"] == 0.65
        assert weights.metadata["raw_weight"] == 0.65
        assert weights.metadata["clipped_weight"] == 0.65

    def test_construct_with_mapper(self):
        """Test weight construction with custom mapper."""
        def double_mapper(x):
            return x * 2.0

        calculator = SingleAssetWeightsCalculator(signal_mapper=double_mapper)

        signal = StrategySignal(
            symbol="ETHUSDT",
            factor_value=0.3,
            timestamp=datetime.now()
        )
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

        weights = calculator.construct_portfolio(strategy_result)

        assert weights.weights["ETHUSDT"] == 0.6  # 0.3 * 2.0
        assert weights.metadata["signal_value"] == 0.3
        assert weights.metadata["raw_weight"] == 0.6

    def test_construct_with_clipping(self):
        """Test that weights are clipped to [-1, 1]."""
        calculator = SingleAssetWeightsCalculator(signal_mapper=lambda x: x * 10)

        signal = StrategySignal(
            symbol="SOLUSDT",
            factor_value=0.5,
            timestamp=datetime.now()
        )
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

        weights = calculator.construct_portfolio(strategy_result)

        assert weights.weights["SOLUSDT"] == 1.0  # Clipped from 5.0
        assert weights.metadata["raw_weight"] == 5.0
        assert weights.metadata["clipped_weight"] == 1.0

    def test_construct_negative_weight(self):
        """Test negative weight (short position)."""
        calculator = SingleAssetWeightsCalculator()

        signal = StrategySignal(
            symbol="BTCUSDT",
            factor_value=-0.4,
            timestamp=datetime.now()
        )
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

        weights = calculator.construct_portfolio(strategy_result)

        assert weights.weights["BTCUSDT"] == -0.4

    def test_construct_zero_weight(self):
        """Test zero weight (all cash)."""
        calculator = SingleAssetWeightsCalculator()

        signal = StrategySignal(
            symbol="BTCUSDT",
            factor_value=0.0,
            timestamp=datetime.now()
        )
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

        weights = calculator.construct_portfolio(strategy_result)

        assert weights.weights["BTCUSDT"] == 0.0

    def test_construct_clipping_negative(self):
        """Test clipping of large negative weights."""
        calculator = SingleAssetWeightsCalculator(signal_mapper=lambda x: x * 10)

        signal = StrategySignal(
            symbol="ETHUSDT",
            factor_value=-0.5,
            timestamp=datetime.now()
        )
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

        weights = calculator.construct_portfolio(strategy_result)

        assert weights.weights["ETHUSDT"] == -1.0  # Clipped from -5.0
        assert weights.metadata["raw_weight"] == -5.0
        assert weights.metadata["clipped_weight"] == -1.0


class TestSingleAssetWeightsCalculatorValidation:
    """Test validation and error handling."""

    def test_empty_signals(self):
        """Test error when no signals provided."""
        calculator = SingleAssetWeightsCalculator()
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={}
        )

        with pytest.raises(ValueError, match="contains no signals"):
            calculator.construct_portfolio(strategy_result)

    def test_multiple_symbols(self):
        """Test error when multiple symbols provided."""
        calculator = SingleAssetWeightsCalculator()

        signals = {
            "BTCUSDT": StrategySignal(symbol="BTCUSDT", factor_value=0.5, timestamp=datetime.now()),
            "ETHUSDT": StrategySignal(symbol="ETHUSDT", factor_value=0.3, timestamp=datetime.now())
        }
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals=signals
        )

        with pytest.raises(ValueError, match="expects exactly 1 symbol"):
            calculator.construct_portfolio(strategy_result)

    def test_mapper_error(self):
        """Test error when signal mapper fails."""
        def failing_mapper(x):
            raise ValueError("Mapper failed")

        calculator = SingleAssetWeightsCalculator(signal_mapper=failing_mapper)

        signal = StrategySignal(
            symbol="BTCUSDT",
            factor_value=0.5,
            timestamp=datetime.now()
        )
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

        with pytest.raises(RuntimeError, match="Signal mapper failed"):
            calculator.construct_portfolio(strategy_result)


class TestBuiltinSignalMappers:
    """Test built-in signal mapper functions."""

    def test_identity_mapper(self):
        """Test identity mapper."""
        assert identity_mapper(0.5) == 0.5
        assert identity_mapper(-0.3) == -0.3
        assert identity_mapper(0.0) == 0.0

    def test_inverse_mapper(self):
        """Test inverse mapper."""
        assert inverse_mapper(2.0) == 0.5
        assert inverse_mapper(0.5) == 2.0
        assert inverse_mapper(-2.0) == -0.5
        assert inverse_mapper(0.005) == 0.0  # Below threshold

    def test_inverse_mapper_threshold(self):
        """Test inverse mapper with custom threshold."""
        assert inverse_mapper(0.05, min_threshold=0.1) == 0.0
        assert inverse_mapper(0.15, min_threshold=0.1) != 0.0

    def test_rsi_contrarian_mapper(self):
        """Test RSI contrarian mapper."""
        test_cases = [
            (30.0, 0.4),    # Oversold → long
            (70.0, -0.4),   # Overbought → short
            (50.0, 0.0),    # Neutral → cash
            (90.0, -0.8),   # Very overbought → strong short
            (10.0, 0.8),    # Very oversold → strong long
        ]

        for rsi_value, expected_weight in test_cases:
            actual_weight = rsi_contrarian_mapper(rsi_value)
            assert abs(actual_weight - expected_weight) < 1e-6, \
                f"RSI {rsi_value} should map to {expected_weight}, got {actual_weight}"

    def test_zscore_mapper_default(self):
        """Test z-score mapper with default parameters."""
        # Default: mean=0, std=1, scale=3
        assert abs(zscore_mapper(0.0) - 0.0) < 1e-6  # At mean
        assert abs(zscore_mapper(3.0) - 1.0) < 1e-6  # +3 std
        assert abs(zscore_mapper(-3.0) - (-1.0)) < 1e-6  # -3 std
        assert abs(zscore_mapper(1.5) - 0.5) < 1e-6  # +1.5 std

    def test_zscore_mapper_custom(self):
        """Test z-score mapper with custom parameters."""
        # mean=50, std=10, scale=2
        weight = zscore_mapper(60.0, mean=50.0, std=10.0, scale=2.0)
        # z-score = (60-50)/10 = 1.0
        # weight = 1.0 / 2.0 = 0.5
        assert abs(weight - 0.5) < 1e-6

    def test_zscore_mapper_zero_std(self):
        """Test z-score mapper with zero std."""
        assert zscore_mapper(5.0, mean=0.0, std=0.0) == 0.0

    def test_sigmoid_mapper_default(self):
        """Test sigmoid mapper with default scale."""
        assert abs(sigmoid_mapper(0.0) - 0.0) < 1e-6  # At zero
        assert sigmoid_mapper(5.0) > 0.9  # Large positive
        assert sigmoid_mapper(-5.0) < -0.9  # Large negative

    def test_sigmoid_mapper_custom_scale(self):
        """Test sigmoid mapper with custom scale."""
        # Higher scale = steeper curve
        steep = sigmoid_mapper(1.0, scale=5.0)
        gentle = sigmoid_mapper(1.0, scale=0.5)
        assert steep > gentle  # Steeper curve reaches 1.0 faster

    def test_threshold_mapper_default(self):
        """Test threshold mapper with default thresholds."""
        assert threshold_mapper(0.5) == 1.0    # Above 0.3
        assert threshold_mapper(-0.5) == -1.0  # Below -0.3
        assert threshold_mapper(0.2) == 0.0    # In neutral zone
        assert threshold_mapper(-0.2) == 0.0   # In neutral zone

    def test_threshold_mapper_custom(self):
        """Test threshold mapper with custom thresholds and weights."""
        mapper = lambda x: threshold_mapper(
            x,
            long_threshold=0.5,
            short_threshold=-0.5,
            long_weight=0.75,
            short_weight=-0.5
        )

        assert mapper(0.6) == 0.75   # Custom long weight
        assert mapper(-0.6) == -0.5  # Custom short weight
        assert mapper(0.3) == 0.0    # Neutral zone


class TestSingleAssetWeightsCalculatorIntegration:
    """Integration tests with different mapper scenarios."""

    def test_rsi_strategy_integration(self):
        """Test full pipeline with RSI contrarian strategy."""
        calculator = SingleAssetWeightsCalculator(signal_mapper=rsi_contrarian_mapper)

        # RSI 75 (overbought) → should generate short signal
        signal = StrategySignal(
            symbol="BTCUSDT",
            factor_value=75.0,
            timestamp=datetime.now()
        )
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

        weights = calculator.construct_portfolio(strategy_result)

        expected_weight = (50 - 75) / 50  # -0.5
        assert abs(weights.weights["BTCUSDT"] - expected_weight) < 1e-6

    def test_momentum_strategy_integration(self):
        """Test full pipeline with momentum strategy (sigmoid)."""
        calculator = SingleAssetWeightsCalculator(
            signal_mapper=lambda x: sigmoid_mapper(x, scale=2.0)
        )

        # Strong positive momentum
        signal = StrategySignal(
            symbol="ETHUSDT",
            factor_value=2.0,
            timestamp=datetime.now()
        )
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

        weights = calculator.construct_portfolio(strategy_result)

        # Sigmoid should map to positive weight close to 1.0
        assert 0.8 < weights.weights["ETHUSDT"] < 1.0

    def test_threshold_strategy_integration(self):
        """Test full pipeline with threshold-based strategy."""
        calculator = SingleAssetWeightsCalculator(
            signal_mapper=lambda x: threshold_mapper(x, long_threshold=0.3, short_threshold=-0.3)
        )

        test_cases = [
            (0.5, 1.0),   # Strong signal → full long
            (0.2, 0.0),   # Weak signal → cash
            (-0.5, -1.0)  # Strong negative → full short
        ]

        for signal_value, expected_weight in test_cases:
            signal = StrategySignal(
                symbol="SOLUSDT",
                factor_value=signal_value,
                timestamp=datetime.now()
            )
            strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

            weights = calculator.construct_portfolio(strategy_result)
            assert weights.weights["SOLUSDT"] == expected_weight

    def test_extreme_values_clipping(self):
        """Test that extreme mapped values are properly clipped."""
        # Mapper that produces extreme values
        calculator = SingleAssetWeightsCalculator(signal_mapper=lambda x: x * 100)

        test_cases = [
            (0.1, 1.0),    # 10.0 → clipped to 1.0
            (-0.1, -1.0),  # -10.0 → clipped to -1.0
            (0.005, 0.5),  # 0.5 → no clipping
        ]

        for signal_value, expected_weight in test_cases:
            signal = StrategySignal(
                symbol="BTCUSDT",
                factor_value=signal_value,
                timestamp=datetime.now()
            )
            strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

            weights = calculator.construct_portfolio(strategy_result)
            assert weights.weights["BTCUSDT"] == expected_weight

    def test_metadata_preservation(self):
        """Test that signal metadata is preserved in weights metadata."""
        calculator = SingleAssetWeightsCalculator()

        signal = StrategySignal(
            symbol="BTCUSDT",
            factor_value=0.7,
            timestamp=datetime.now(),
            metadata={"lookback": 100, "interval": "1h"}
        )
        strategy_result = StrategyResult(
            timestamp=datetime.now(),
            signals={signal.symbol: signal}
        )

        weights = calculator.construct_portfolio(strategy_result)

        assert "signal_metadata" in weights.metadata
        assert weights.metadata["signal_metadata"]["lookback"] == 100
        assert weights.metadata["signal_metadata"]["interval"] == "1h"
