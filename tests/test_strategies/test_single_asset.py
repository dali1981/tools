"""
Unit tests for SingleAssetStrategy.

Tests the single-asset strategy's responsibilities:
- Generate factor signals for a single symbol
- Apply optional signal mapper transformation
- Work with IndicatorProvider pattern
- NOT generate weights (that's SingleAssetWeightsCalculator)
- NOT apply risk constraints (that's PositionSizer)
"""

import pytest
import polars as pl
from datetime import datetime
from unittest.mock import Mock

from tools.strategies.single_asset import SingleAssetStrategy
from tools.core.models import StrategyResult
from tools.indicators.provider import MockIndicatorProvider
from tools.market_data import MockLiveMarketDataProvider


def create_mock_data_provider(symbol="BTCUSDT", num_bars=1000):
    """Helper to create a mock data provider with minimal data."""
    mock_data = pl.DataFrame({
        "symbol": [symbol] * num_bars,
        "timestamp": pl.datetime_range(
            datetime(2024, 1, 1),
            datetime(2024, 12, 31),
            "1h",
            eager=True
        )[:num_bars],
        "open": [50000.0] * num_bars,
        "high": [51000.0] * num_bars,
        "low": [49000.0] * num_bars,
        "close": [50500.0] * num_bars,
        "volume": [1000.0] * num_bars,
    })
    return MockLiveMarketDataProvider({symbol: mock_data})


class TestSingleAssetStrategyInit:
    """Test SingleAssetStrategy initialization."""

    def test_init_basic(self):
        """Test basic initialization without signal mapper."""
        provider = MockIndicatorProvider({"BTCUSDT": 65.4})
        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider
        )

        assert strategy.symbols == ["BTCUSDT"]
        assert strategy._indicator_provider is provider
        assert strategy._signal_mapper is not None  # Uses identity mapper

    def test_init_with_signal_mapper(self):
        """Test initialization with custom signal mapper."""
        provider = MockIndicatorProvider({"ETHUSDT": 32.1})

        def custom_mapper(x):
            return x * 2.0

        strategy = SingleAssetStrategy(
            symbol="ETHUSDT",
            indicator_provider=provider,
            signal_mapper=custom_mapper
        )

        assert strategy.symbols == ["ETHUSDT"]
        assert strategy._signal_mapper is custom_mapper

    def test_init_with_lambda_mapper(self):
        """Test initialization with lambda signal mapper."""
        provider = MockIndicatorProvider({"SOLUSDT": 15.0})
        strategy = SingleAssetStrategy(
            symbol="SOLUSDT",
            indicator_provider=provider,
            signal_mapper=lambda x: -x  # Invert signal
        )

        assert strategy.symbols == ["SOLUSDT"]
        assert callable(strategy._signal_mapper)


class TestSingleAssetStrategyGenerateSignals:
    """Test generate_signals method."""

    def test_generate_signals_basic(self):
        """Test basic signal generation without mapper."""
        provider = MockIndicatorProvider({"BTCUSDT": 65.4})
        data_provider = create_mock_data_provider("BTCUSDT")

        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider
        )

        result = strategy.generate_signals(data_provider, lookback_bars=100)

        assert isinstance(result, StrategyResult)
        assert len(result.signals) == 1
        assert "BTCUSDT" in result.signals
        assert result.signals["BTCUSDT"].symbol == "BTCUSDT"
        assert result.signals["BTCUSDT"].factor_value == 65.4  # Identity mapping

    def test_generate_signals_with_mapper(self):
        """Test signal generation with custom mapper."""
        provider = MockIndicatorProvider({"ETHUSDT": 70.0})
        data_provider = create_mock_data_provider("ETHUSDT")

        # RSI contrarian mapper
        def rsi_contrarian(rsi_value):
            return (50 - rsi_value) / 50

        strategy = SingleAssetStrategy(
            symbol="ETHUSDT",
            indicator_provider=provider,
            signal_mapper=rsi_contrarian
        )

        result = strategy.generate_signals(data_provider, lookback_bars=100)

        assert len(result.signals) == 1
        assert "ETHUSDT" in result.signals
        assert result.signals["ETHUSDT"].symbol == "ETHUSDT"
        # RSI 70 → (50-70)/50 = -0.4
        assert abs(result.signals["ETHUSDT"].factor_value - (-0.4)) < 1e-6

    def test_generate_signals_metadata(self):
        """Test that metadata is preserved."""
        provider = MockIndicatorProvider({"BTCUSDT": 32.5})
        data_provider = create_mock_data_provider("BTCUSDT")

        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider
        )

        result = strategy.generate_signals(
            data_provider,
            lookback_bars=200,
            interval="4h"
        )

        signal = result.signals["BTCUSDT"]
        assert signal.metadata["indicator_value"] == 32.5
        assert signal.metadata["lookback_bars"] == 200
        assert signal.metadata["interval"] == "4h"

    def test_generate_signals_missing_lookback(self):
        """Test error when lookback_bars not provided."""
        provider = MockIndicatorProvider({"BTCUSDT": 50.0})
        data_provider = create_mock_data_provider("BTCUSDT")

        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider
        )

        with pytest.raises(ValueError, match="lookback_bars is required"):
            strategy.generate_signals(data_provider)

    def test_generate_signals_provider_error(self):
        """Test error handling when indicator computation fails."""
        provider = Mock()
        provider.compute_latest.side_effect = RuntimeError("Computation failed")

        data_provider = create_mock_data_provider("BTCUSDT")

        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider
        )

        with pytest.raises(RuntimeError, match="Failed to generate signal"):
            strategy.generate_signals(data_provider, lookback_bars=100)

    def test_generate_signals_mapper_error(self):
        """Test error handling when signal mapper fails."""
        provider = MockIndicatorProvider({"BTCUSDT": 65.0})
        data_provider = create_mock_data_provider("BTCUSDT")

        def failing_mapper(x):
            raise ValueError("Mapper error")

        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider,
            signal_mapper=failing_mapper
        )

        with pytest.raises(RuntimeError, match="Failed to generate signal"):
            strategy.generate_signals(data_provider, lookback_bars=100)


class TestSingleAssetStrategySignalMappers:
    """Test various signal mapper patterns."""

    def test_inverse_mapper(self):
        """Test inverse relationship mapper."""
        provider = MockIndicatorProvider({"BTCUSDT": 2.0})
        data_provider = create_mock_data_provider("BTCUSDT")

        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider,
            signal_mapper=lambda x: 1.0 / x if abs(x) > 0.01 else 0.0
        )

        result = strategy.generate_signals(data_provider, lookback_bars=100)
        assert abs(result.signals["BTCUSDT"].factor_value - 0.5) < 1e-6

    def test_rsi_mean_reversion_mapper(self):
        """Test RSI mean-reversion mapper."""
        test_cases = [
            (30.0, 0.4),   # Oversold → long (0.4)
            (70.0, -0.4),  # Overbought → short (-0.4)
            (50.0, 0.0),   # Neutral → cash (0.0)
            (90.0, -0.8),  # Very overbought → strong short (-0.8)
        ]

        for rsi_value, expected_signal in test_cases:
            provider = MockIndicatorProvider({"BTCUSDT": rsi_value})
            data_provider = create_mock_data_provider("BTCUSDT")

            strategy = SingleAssetStrategy(
                symbol="BTCUSDT",
                indicator_provider=provider,
                signal_mapper=lambda x: (50 - x) / 50
            )

            result = strategy.generate_signals(data_provider, lookback_bars=100)
            actual_signal = result.signals["BTCUSDT"].factor_value
            assert abs(actual_signal - expected_signal) < 1e-6, \
                f"RSI {rsi_value} should map to {expected_signal}, got {actual_signal}"

    def test_threshold_mapper(self):
        """Test binary threshold mapper."""
        def threshold_mapper(signal):
            if signal > 0.3:
                return 1.0
            elif signal < -0.3:
                return -1.0
            else:
                return 0.0

        test_cases = [
            (0.5, 1.0),    # Above long threshold → fully long
            (-0.5, -1.0),  # Below short threshold → fully short
            (0.2, 0.0),    # Neutral zone → cash
        ]

        for signal_value, expected_weight in test_cases:
            provider = MockIndicatorProvider({"BTCUSDT": signal_value})
            data_provider = create_mock_data_provider("BTCUSDT")

            strategy = SingleAssetStrategy(
                symbol="BTCUSDT",
                indicator_provider=provider,
                signal_mapper=threshold_mapper
            )

            result = strategy.generate_signals(data_provider, lookback_bars=100)
            assert result.signals["BTCUSDT"].factor_value == expected_weight


class TestSingleAssetStrategyProperties:
    """Test strategy properties and methods."""

    def test_symbols_property(self):
        """Test symbols property returns single symbol list."""
        provider = MockIndicatorProvider({"ETHUSDT": 50.0})
        strategy = SingleAssetStrategy(
            symbol="ETHUSDT",
            indicator_provider=provider
        )

        assert strategy.symbols == ["ETHUSDT"]
        assert len(strategy.symbols) == 1

    def test_get_required_lookback(self):
        """Test get_required_lookback delegates to provider."""
        provider = Mock()
        provider.get_required_lookback.return_value = 100

        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider
        )

        assert strategy.get_required_lookback() == 100
        provider.get_required_lookback.assert_called_once()


class TestSingleAssetStrategyEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_zero_indicator_value(self):
        """Test handling of zero indicator value."""
        provider = MockIndicatorProvider({"BTCUSDT": 0.0})
        data_provider = create_mock_data_provider("BTCUSDT")

        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider
        )

        result = strategy.generate_signals(data_provider, lookback_bars=100)
        assert result.signals["BTCUSDT"].factor_value == 0.0

    def test_negative_indicator_value(self):
        """Test handling of negative indicator value."""
        provider = MockIndicatorProvider({"BTCUSDT": -42.5})
        data_provider = create_mock_data_provider("BTCUSDT")

        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider
        )

        result = strategy.generate_signals(data_provider, lookback_bars=100)
        assert result.signals["BTCUSDT"].factor_value == -42.5

    def test_very_large_indicator_value(self):
        """Test handling of very large indicator value."""
        provider = MockIndicatorProvider({"BTCUSDT": 1e6})
        data_provider = create_mock_data_provider("BTCUSDT")

        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider
        )

        result = strategy.generate_signals(data_provider, lookback_bars=100)
        assert result.signals["BTCUSDT"].factor_value == 1e6

    def test_mapper_with_extreme_values(self):
        """Test signal mapper with extreme values."""
        provider = MockIndicatorProvider({"BTCUSDT": 1000.0})
        data_provider = create_mock_data_provider("BTCUSDT")

        # Mapper that clamps output
        def clamping_mapper(x):
            return max(-1.0, min(1.0, x / 100))

        strategy = SingleAssetStrategy(
            symbol="BTCUSDT",
            indicator_provider=provider,
            signal_mapper=clamping_mapper
        )

        result = strategy.generate_signals(data_provider, lookback_bars=100)
        assert result.signals["BTCUSDT"].factor_value == 1.0  # Clamped

    def test_different_intervals(self):
        """Test with different time intervals."""
        intervals = ["1m", "5m", "15m", "1h", "4h", "1d"]

        for interval in intervals:
            provider = MockIndicatorProvider({"BTCUSDT": 50.0})
            data_provider = create_mock_data_provider("BTCUSDT")

            strategy = SingleAssetStrategy(
                symbol="BTCUSDT",
                indicator_provider=provider
            )

            result = strategy.generate_signals(
                data_provider,
                lookback_bars=100,
                interval=interval
            )

            assert result.signals["BTCUSDT"].metadata["interval"] == interval
