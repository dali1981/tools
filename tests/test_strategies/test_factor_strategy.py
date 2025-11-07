"""
Unit tests for FactorStrategy.

Tests the strategy's responsibility:
- Generate factor signals from indicator values
- NOT compute indicators (that's IndicatorProvider)
- NOT generate weights (that's factors module)
- NOT apply risk constraints (that's risk module)

Refactored to use IndicatorProvider pattern (Nov 2025).
"""
import pytest
import pandas as pd
import polars as pl
from datetime import datetime
from unittest.mock import Mock, MagicMock

from tools.strategies import FactorStrategy
from tools.core.models import StrategySignal, StrategyResult
from tools.indicators import RSI, ScalarMultiply
from tools.indicators.provider import SingleIndicatorProvider, MockIndicatorProvider
from tools.market_data import MockMarketDataProvider


class TestFactorStrategyInit:
    """Test FactorStrategy initialization."""

    def test_init_basic(self):
        """Test basic initialization with indicator provider."""
        indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
        provider = SingleIndicatorProvider(indicator)
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT"],
            indicator_provider=provider
        )

        assert strategy.symbols == ["BTCUSDT", "ETHUSDT"]
        assert strategy.indicator_provider is provider

    def test_init_with_mock_provider(self):
        """Test initialization with mock provider."""
        provider = MockIndicatorProvider({"BTCUSDT": 65.4})
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator_provider=provider
        )

        assert strategy.indicator_provider is provider

    def test_init_single_symbol(self):
        """Test initialization with single symbol."""
        provider = MockIndicatorProvider({"BTCUSDT": 50.0})
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator_provider=provider
        )

        assert len(strategy.symbols) == 1

    def test_init_multiple_symbols(self):
        """Test initialization with multiple symbols."""
        symbols = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]
        provider = MockIndicatorProvider({s: 50.0 for s in symbols})
        strategy = FactorStrategy(
            symbols=symbols,
            indicator_provider=provider
        )

        assert len(strategy.symbols) == 4


class TestFactorStrategyGenerateSignals:
    """Test generate_signals method (public API)."""

    def _create_mock_data(self, symbols, num_bars=6):
        """Helper to create mock OHLCV data."""
        data = []
        base_time = datetime(2024, 1, 1)

        for symbol in symbols:
            for i in range(num_bars):
                timestamp = pd.Timestamp(base_time) + pd.Timedelta(hours=i)
                price = 29000 + i * 200  # Uptrend
                data.append({
                    "symbol": symbol,
                    "timestamp": timestamp,
                    "open": float(price),
                    "high": float(price + 500),
                    "low": float(price - 200),
                    "close": float(price + 200),
                    "volume": float(100 + i * 10),
                })

        return pl.DataFrame(data)

    def test_generate_signals_success(self):
        """Test successful signal generation with SingleIndicatorProvider."""
        indicator = ScalarMultiply(RSI(period=5, field='close'), -1.0)
        indicator_provider = SingleIndicatorProvider(indicator)
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT"],
            indicator_provider=indicator_provider
        )

        # Create mock data provider with combined data for both symbols
        mock_data = self._create_mock_data(["BTCUSDT", "ETHUSDT"], num_bars=6)
        data_provider = MockMarketDataProvider({
            "BTCUSDT": mock_data.filter(pl.col("symbol") == "BTCUSDT"),
            "ETHUSDT": mock_data.filter(pl.col("symbol") == "ETHUSDT")
        })

        result = strategy.generate_signals(data_provider, lookback_bars=6)

        assert isinstance(result, StrategyResult)
        assert isinstance(result.timestamp, datetime)
        assert len(result.signals) == 2
        assert "BTCUSDT" in result.signals
        assert "ETHUSDT" in result.signals

        # Check signal structure
        btc_signal = result.signals["BTCUSDT"]
        assert isinstance(btc_signal, StrategySignal)
        assert btc_signal.symbol == "BTCUSDT"
        assert isinstance(btc_signal.factor_value, float)
        assert isinstance(btc_signal.timestamp, datetime)
        assert "indicator_value" in btc_signal.metadata

    def test_generate_signals_metadata(self):
        """Test signal metadata is correct."""
        indicator = ScalarMultiply(RSI(period=20, field='close'), -1.0)
        indicator_provider = SingleIndicatorProvider(indicator)
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator_provider=indicator_provider
        )

        # Create mock data provider with enough bars
        mock_data = self._create_mock_data(["BTCUSDT"], num_bars=25)
        data_provider = MockMarketDataProvider({"BTCUSDT": mock_data})

        result = strategy.generate_signals(data_provider, lookback_bars=25)

        assert result.metadata["strategy"] == "FactorStrategy"
        assert result.metadata["num_symbols"] == 1

        signal = result.signals["BTCUSDT"]
        assert "indicator_value" in signal.metadata

    def test_generate_signals_with_mock_provider(self):
        """Test signal generation with MockIndicatorProvider (no computation)."""
        # Use MockIndicatorProvider for testing factor logic without computation
        indicator_provider = MockIndicatorProvider({
            "BTCUSDT": -65.4,  # Negative (inverted RSI - overbought)
            "ETHUSDT": -32.1,  # Negative (inverted RSI - oversold)
        })
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT"],
            indicator_provider=indicator_provider
        )

        # Data provider not actually used (mock provider ignores it)
        data_provider = None

        result = strategy.generate_signals(data_provider, lookback_bars=100)

        assert len(result.signals) == 2
        assert result.signals["BTCUSDT"].factor_value == -65.4
        assert result.signals["ETHUSDT"].factor_value == -32.1

    def test_generate_signals_immutability(self):
        """Test that StrategyResult is immutable (frozen)."""
        indicator_provider = MockIndicatorProvider({"BTCUSDT": 50.0})
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator_provider=indicator_provider
        )

        result = strategy.generate_signals(None, lookback_bars=25)

        # Try to modify (should fail - frozen model)
        from pydantic import ValidationError
        with pytest.raises((ValidationError, AttributeError)):
            result.signals["BTCUSDT"].factor_value = 999.0


class TestFactorStrategyWithMockProvider:
    """Test strategy behavior with MockIndicatorProvider."""

    def test_positive_factors(self):
        """Test strategy with positive indicator values."""
        indicator_provider = MockIndicatorProvider({
            "BTCUSDT": -30.0,  # Negative inverted RSI (low RSI, oversold)
            "ETHUSDT": -20.0,
        })
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT"],
            indicator_provider=indicator_provider
        )

        result = strategy.generate_signals(None)

        assert result.signals["BTCUSDT"].factor_value == -30.0
        assert result.signals["ETHUSDT"].factor_value == -20.0

    def test_negative_factors(self):
        """Test strategy with negative indicator values."""
        indicator_provider = MockIndicatorProvider({
            "BTCUSDT": -70.0,  # Negative inverted RSI (high RSI, overbought)
            "ETHUSDT": -80.0,
        })
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT"],
            indicator_provider=indicator_provider
        )

        result = strategy.generate_signals(None)

        assert result.signals["BTCUSDT"].factor_value == -70.0
        assert result.signals["ETHUSDT"].factor_value == -80.0

    def test_mixed_factors(self):
        """Test strategy with mixed positive/negative values."""
        indicator_provider = MockIndicatorProvider({
            "BTCUSDT": -65.0,  # Overbought
            "ETHUSDT": -32.0,  # Oversold
            "BNBUSDT": -50.0,  # Neutral
        })
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT", "BNBUSDT"],
            indicator_provider=indicator_provider
        )

        result = strategy.generate_signals(None)

        # Check all signals are present with correct values
        assert len(result.signals) == 3
        assert result.signals["BTCUSDT"].factor_value == -65.0
        assert result.signals["ETHUSDT"].factor_value == -32.0
        assert result.signals["BNBUSDT"].factor_value == -50.0


class TestFactorStrategyRegressions:
    """Regression tests for previous bugs."""

    def test_no_weight_generation(self):
        """Regression: Strategy should NOT generate weights."""
        indicator_provider = MockIndicatorProvider({"BTCUSDT": 50.0})
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT"],
            indicator_provider=indicator_provider
        )

        # Strategy should not have these methods/attributes
        assert not hasattr(strategy, "max_leverage")
        assert not hasattr(strategy, "allow_short")
        assert not hasattr(strategy, "rank_and_weight")

    def test_no_indicator_computation(self):
        """Regression: Strategy should NOT compute indicators (uses provider)."""
        indicator_provider = MockIndicatorProvider({"BTCUSDT": 50.0})
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator_provider=indicator_provider
        )

        # Strategy should not have indicator computation methods
        assert not hasattr(strategy, "indicator")
        assert not hasattr(strategy, "indicator_executor")
        assert not hasattr(strategy, "_compute_factor")

    def test_only_public_generate_signals(self):
        """Regression: Only generate_signals() should be public."""
        indicator_provider = MockIndicatorProvider({"BTCUSDT": 50.0})
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator_provider=indicator_provider
        )

        # Public method
        assert hasattr(strategy, "generate_signals")

        # Strategy should delegate to provider (no internal computation)
        assert hasattr(strategy, "indicator_provider")
        # Old internal methods should be removed
        assert not hasattr(strategy, "_compute_factor")
        assert not hasattr(strategy, "_fetch_data")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
