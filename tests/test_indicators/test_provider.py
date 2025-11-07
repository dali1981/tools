"""
Unit tests for IndicatorProvider abstraction.

Tests separation of indicator computation from factor logic.
"""
import pytest
import pandas as pd
import polars as pl
from datetime import datetime

from tools.indicators import RSI, ScalarMultiply, IndicatorExecutor
from tools.indicators.provider import (
    IndicatorProvider,
    SingleIndicatorProvider,
    MockIndicatorProvider,
)
from tools.market_data import MockMarketDataProvider


class TestSingleIndicatorProviderInit:
    """Test SingleIndicatorProvider initialization."""

    def test_init_basic(self):
        """Test basic initialization with indicator."""
        indicator = RSI(period=14, field='close')
        provider = SingleIndicatorProvider(indicator)

        assert provider.indicator is indicator
        assert provider.executor is not None
        assert provider.extraction == "latest"

    def test_init_with_executor(self):
        """Test initialization with custom executor."""
        indicator = RSI(period=14, field='close')
        executor = IndicatorExecutor(engine='pandas')
        provider = SingleIndicatorProvider(indicator, executor=executor)

        assert provider.executor is executor

    def test_init_with_extraction_method(self):
        """Test initialization with custom extraction method."""
        indicator = RSI(period=14, field='close')
        provider = SingleIndicatorProvider(indicator, extraction="mean")

        assert provider.extraction == "mean"

    def test_init_composite_indicator(self):
        """Test initialization with composite indicator."""
        indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
        provider = SingleIndicatorProvider(indicator)

        assert provider.indicator is indicator


class TestSingleIndicatorProviderExtraction:
    """Test value extraction methods."""

    def test_extract_latest(self):
        """Test extracting latest value from series."""
        indicator = RSI(period=5, field='close')
        provider = SingleIndicatorProvider(indicator, extraction="latest")

        series = pd.Series([30.0, 40.0, 50.0, 60.0, 70.0])
        value = provider._extract_value(series)

        assert value == 70.0

    def test_extract_mean(self):
        """Test extracting mean value from series."""
        indicator = RSI(period=5, field='close')
        provider = SingleIndicatorProvider(indicator, extraction="mean")

        series = pd.Series([30.0, 40.0, 50.0, 60.0, 70.0])
        value = provider._extract_value(series)

        assert value == 50.0

    def test_extract_max(self):
        """Test extracting max value from series."""
        indicator = RSI(period=5, field='close')
        provider = SingleIndicatorProvider(indicator, extraction="max")

        series = pd.Series([30.0, 40.0, 50.0, 60.0, 70.0])
        value = provider._extract_value(series)

        assert value == 70.0

    def test_extract_min(self):
        """Test extracting min value from series."""
        indicator = RSI(period=5, field='close')
        provider = SingleIndicatorProvider(indicator, extraction="min")

        series = pd.Series([30.0, 40.0, 50.0, 60.0, 70.0])
        value = provider._extract_value(series)

        assert value == 30.0

    def test_extract_empty_series(self):
        """Test extracting value from empty series returns 0."""
        indicator = RSI(period=5, field='close')
        provider = SingleIndicatorProvider(indicator, extraction="latest")

        series = pd.Series([])
        value = provider._extract_value(series)

        assert value == 0.0

    def test_extract_nan_value(self):
        """Test extracting NaN value returns 0."""
        indicator = RSI(period=5, field='close')
        provider = SingleIndicatorProvider(indicator, extraction="latest")

        series = pd.Series([30.0, 40.0, pd.NA])
        value = provider._extract_value(series)

        assert value == 0.0

    def test_extract_unknown_method(self):
        """Test unknown extraction method raises ValueError."""
        indicator = RSI(period=5, field='close')
        provider = SingleIndicatorProvider(indicator, extraction="unknown")

        series = pd.Series([30.0, 40.0, 50.0])

        with pytest.raises(ValueError, match="Unknown extraction method"):
            provider._extract_value(series)


class TestSingleIndicatorProviderGetValues:
    """Test get_values() method."""

    def _create_mock_data(self, symbols, num_bars=10):
        """Helper to create mock OHLCV data."""
        data = []
        base_time = datetime(2024, 1, 1)

        for symbol in symbols:
            for i in range(num_bars):
                timestamp = pd.Timestamp(base_time) + pd.Timedelta(hours=i)
                # Create uptrend for symbol-specific variation
                price = 29000 + i * 200 + (100 if symbol == "ETHUSDT" else 0)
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

    def test_get_values_single_symbol(self):
        """Test computing indicator for single symbol."""
        indicator = RSI(period=5, field='close')
        provider = SingleIndicatorProvider(indicator)

        mock_data = self._create_mock_data(["BTCUSDT"], num_bars=10)
        data_provider = MockMarketDataProvider({"BTCUSDT": mock_data})

        values = provider.get_values(
            symbols=["BTCUSDT"],
            data_provider=data_provider,
            lookback_bars=10,
            interval="1h"
        )

        assert isinstance(values, dict)
        assert "BTCUSDT" in values
        assert isinstance(values["BTCUSDT"], float)
        # RSI for uptrend should be > 50
        assert values["BTCUSDT"] > 50

    def test_get_values_multiple_symbols(self):
        """Test computing indicator for multiple symbols."""
        indicator = RSI(period=5, field='close')
        provider = SingleIndicatorProvider(indicator)

        symbols = ["BTCUSDT", "ETHUSDT"]
        mock_data = self._create_mock_data(symbols, num_bars=10)
        data_provider = MockMarketDataProvider({
            "BTCUSDT": mock_data.filter(pl.col("symbol") == "BTCUSDT"),
            "ETHUSDT": mock_data.filter(pl.col("symbol") == "ETHUSDT")
        })

        values = provider.get_values(
            symbols=symbols,
            data_provider=data_provider,
            lookback_bars=10,
            interval="1h"
        )

        assert len(values) == 2
        assert "BTCUSDT" in values
        assert "ETHUSDT" in values
        assert all(isinstance(v, float) for v in values.values())

    def test_get_values_composite_indicator(self):
        """Test computing composite indicator (inverted RSI)."""
        indicator = ScalarMultiply(RSI(period=5, field='close'), -1.0)
        provider = SingleIndicatorProvider(indicator)

        mock_data = self._create_mock_data(["BTCUSDT"], num_bars=10)
        data_provider = MockMarketDataProvider({"BTCUSDT": mock_data})

        values = provider.get_values(
            symbols=["BTCUSDT"],
            data_provider=data_provider,
            lookback_bars=10,
            interval="1h"
        )

        # Inverted RSI should be negative
        assert values["BTCUSDT"] < 0

    def test_get_values_different_extraction(self):
        """Test get_values with different extraction methods."""
        indicator = RSI(period=5, field='close')

        # Create data with varying prices (not constant uptrend)
        # This produces varying RSI values so latest != mean
        data = []
        base_time = datetime(2024, 1, 1)
        prices = [100, 102, 101, 103, 105, 104, 106, 105, 107, 106]  # Zigzag pattern

        for i, price in enumerate(prices):
            timestamp = pd.Timestamp(base_time) + pd.Timedelta(hours=i)
            data.append({
                "symbol": "BTCUSDT",
                "timestamp": timestamp,
                "open": float(price - 1),
                "high": float(price + 1),
                "low": float(price - 2),
                "close": float(price),
                "volume": float(100 + i * 10),
            })

        mock_data = pl.DataFrame(data)
        data_provider = MockMarketDataProvider({"BTCUSDT": mock_data})

        # Test latest
        provider_latest = SingleIndicatorProvider(indicator, extraction="latest")
        values_latest = provider_latest.get_values(
            symbols=["BTCUSDT"],
            data_provider=data_provider
        )

        # Test mean
        provider_mean = SingleIndicatorProvider(indicator, extraction="mean")
        values_mean = provider_mean.get_values(
            symbols=["BTCUSDT"],
            data_provider=data_provider
        )

        # Both should be valid numbers
        assert isinstance(values_latest["BTCUSDT"], float)
        assert isinstance(values_mean["BTCUSDT"], float)


class TestMockIndicatorProvider:
    """Test MockIndicatorProvider for testing."""

    def test_init(self):
        """Test initialization with pre-defined values."""
        values = {"BTCUSDT": 65.4, "ETHUSDT": 32.1}
        provider = MockIndicatorProvider(values)

        assert provider.values == values

    def test_get_values_returns_predefined(self):
        """Test that get_values returns pre-defined values."""
        values = {"BTCUSDT": 65.4, "ETHUSDT": 32.1}
        provider = MockIndicatorProvider(values)

        result = provider.get_values(
            symbols=["BTCUSDT", "ETHUSDT"],
            data_provider=None,  # Not used
            lookback_bars=100,
            interval="1h"
        )

        assert result == values

    def test_get_values_missing_symbol(self):
        """Test that missing symbols return 0.0."""
        values = {"BTCUSDT": 65.4}
        provider = MockIndicatorProvider(values)

        result = provider.get_values(
            symbols=["BTCUSDT", "ETHUSDT"],  # ETHUSDT not in values
            data_provider=None,
        )

        assert result["BTCUSDT"] == 65.4
        assert result["ETHUSDT"] == 0.0

    def test_get_values_ignores_parameters(self):
        """Test that mock provider ignores data_provider and other params."""
        values = {"BTCUSDT": 65.4}
        provider = MockIndicatorProvider(values)

        # Pass None for data_provider - should work fine
        result = provider.get_values(
            symbols=["BTCUSDT"],
            data_provider=None,
            lookback_bars=999,
            interval="invalid"
        )

        assert result["BTCUSDT"] == 65.4


class TestIndicatorProviderInterface:
    """Test IndicatorProvider interface/ABC."""

    def test_cannot_instantiate_abc(self):
        """Test that IndicatorProvider ABC cannot be instantiated."""
        with pytest.raises(TypeError):
            IndicatorProvider()

    def test_single_provider_implements_interface(self):
        """Test that SingleIndicatorProvider implements interface."""
        indicator = RSI(period=14, field='close')
        provider = SingleIndicatorProvider(indicator)

        assert isinstance(provider, IndicatorProvider)
        assert hasattr(provider, 'get_values')

    def test_mock_provider_implements_interface(self):
        """Test that MockIndicatorProvider implements interface."""
        provider = MockIndicatorProvider({"BTCUSDT": 65.4})

        assert isinstance(provider, IndicatorProvider)
        assert hasattr(provider, 'get_values')


class TestProviderEdgeCases:
    """Test edge cases and error handling."""

    def _create_mock_data(self, symbols, num_bars=10):
        """Helper to create mock OHLCV data."""
        data = []
        base_time = datetime(2024, 1, 1)

        for symbol in symbols:
            for i in range(num_bars):
                timestamp = pd.Timestamp(base_time) + pd.Timedelta(hours=i)
                price = 29000 + i * 200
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

    def test_empty_symbols_list(self):
        """Test get_values with empty symbols list."""
        indicator = RSI(period=5, field='close')
        provider = SingleIndicatorProvider(indicator)

        mock_data = self._create_mock_data(["BTCUSDT"], num_bars=10)
        data_provider = MockMarketDataProvider({"BTCUSDT": mock_data})

        values = provider.get_values(
            symbols=[],  # Empty
            data_provider=data_provider
        )

        assert values == {}

    def test_insufficient_data(self):
        """Test get_values with insufficient data for indicator."""
        indicator = RSI(period=14, field='close')
        provider = SingleIndicatorProvider(indicator)

        # Only 5 bars, RSI needs 14+
        mock_data = self._create_mock_data(["BTCUSDT"], num_bars=5)
        data_provider = MockMarketDataProvider({"BTCUSDT": mock_data})

        from tools.indicators.exceptions import InsufficientDataError
        with pytest.raises(InsufficientDataError):
            values = provider.get_values(
                symbols=["BTCUSDT"],
                data_provider=data_provider,
                lookback_bars=5
            )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
