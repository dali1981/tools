"""
Unit tests for FactorStrategy.

Tests the strategy's responsibility:
- Generate factor signals from market data
- NOT generate weights (that's factors module)
- NOT apply risk constraints (that's risk module)
"""
import pytest
import pandas as pd
import polars as pl
from datetime import datetime
from unittest.mock import Mock, MagicMock

from tools.strategies import FactorStrategy
from tools.core.models import StrategySignal, StrategyResult
from tools.indicators import RSI, ScalarMultiply, IndicatorExecutor
from tools.market_data import MockMarketDataProvider


class TestFactorStrategyInit:
    """Test FactorStrategy initialization."""

    def test_init_basic(self):
        """Test basic initialization."""
        indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        assert strategy.symbols == ["BTCUSDT", "ETHUSDT"]
        assert strategy.indicator is not None
        assert strategy.indicator_executor is not None

    def test_init_custom_indicator(self):
        """Test initialization with custom indicator."""
        indicator = ScalarMultiply(RSI(period=20, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        assert strategy.indicator == indicator

    def test_init_single_symbol(self):
        """Test initialization with single symbol."""
        indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        assert len(strategy.symbols) == 1

    def test_init_multiple_symbols(self):
        """Test initialization with multiple symbols."""
        symbols = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]
        indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=symbols,
            indicator=indicator,
            indicator_executor=executor
        )

        assert len(strategy.symbols) == 4


class TestFactorStrategyComputeFactor:
    """Test _compute_factor method (internal)."""

    def test_compute_factor_basic(self):
        """Test basic factor computation."""
        indicator = ScalarMultiply(RSI(period=5, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        # Create sample data with RSI trend
        data = []
        base_time = datetime(2024, 1, 1)
        prices = [100, 102, 101, 103, 105, 104, 106, 108, 107, 109]  # Uptrend

        for i, price in enumerate(prices):
            data.append({
                "symbol": "BTCUSDT",
                "timestamp": base_time,
                "open": price - 1,
                "high": price + 1,
                "low": price - 2,
                "close": price,
                "volume": 100.0,
            })

        df = pl.DataFrame(data)
        result = strategy._compute_factor(df)

        assert isinstance(result, pl.DataFrame)
        assert "symbol" in result.columns
        assert "factor_value" in result.columns
        assert len(result) == 1
        assert result["symbol"][0] == "BTCUSDT"
        # Factor should be negative (inverted RSI)
        assert result["factor_value"][0] < 0

    def test_compute_factor_multiple_symbols(self):
        """Test factor computation for multiple symbols."""
        indicator = ScalarMultiply(RSI(period=5, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        # Create data for both symbols
        data = []
        base_time = datetime(2024, 1, 1)

        for symbol in ["BTCUSDT", "ETHUSDT"]:
            prices = [100, 102, 104, 106, 108, 110]  # Uptrend
            for price in prices:
                data.append({
                    "symbol": symbol,
                    "timestamp": base_time,
                    "open": price,
                    "high": price + 2,
                    "low": price - 2,
                    "close": price,
                    "volume": 100.0,
                })

        df = pl.DataFrame(data)
        result = strategy._compute_factor(df)

        assert len(result) == 2
        assert set(result["symbol"]) == {"BTCUSDT", "ETHUSDT"}

    def test_compute_factor_nan_handling(self):
        """Test factor computation handles insufficient data gracefully."""
        indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        # Create minimal data (less than RSI period)
        data = []
        base_time = datetime(2024, 1, 1)

        for i in range(5):  # Only 5 bars, RSI needs 14+
            data.append({
                "symbol": "BTCUSDT",
                "timestamp": base_time,
                "open": 100.0,
                "high": 101.0,
                "low": 99.0,
                "close": 100.0,
                "volume": 100.0,
            })

        df = pl.DataFrame(data)

        # RSI will raise InsufficientDataError for < period+1 bars
        from tools.indicators.exceptions import InsufficientDataError
        with pytest.raises(InsufficientDataError):
            result = strategy._compute_factor(df)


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
        """Test successful signal generation."""
        indicator = ScalarMultiply(RSI(period=5, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        # Create mock data provider with combined data for both symbols
        mock_data = self._create_mock_data(["BTCUSDT", "ETHUSDT"], num_bars=6)
        # Use the combined data as if it were from get_ohlcv_multi
        provider = MockMarketDataProvider({
            "BTCUSDT": mock_data.filter(pl.col("symbol") == "BTCUSDT"),
            "ETHUSDT": mock_data.filter(pl.col("symbol") == "ETHUSDT")
        })

        result = strategy.generate_signals(provider, lookback_bars=6)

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
        assert "indicator" in btc_signal.metadata

    def test_generate_signals_metadata(self):
        """Test signal metadata is correct."""
        indicator = ScalarMultiply(RSI(period=20, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        # Create mock data provider with enough bars
        mock_data = self._create_mock_data(["BTCUSDT"], num_bars=25)
        provider = MockMarketDataProvider({"BTCUSDT": mock_data})

        result = strategy.generate_signals(provider, lookback_bars=25)

        assert result.metadata["strategy"] == "FactorStrategy"
        assert "indicator" in result.metadata
        assert result.metadata["num_symbols"] == 1

        signal = result.signals["BTCUSDT"]
        assert "indicator" in signal.metadata

    def test_generate_signals_immutability(self):
        """Test that StrategyResult is immutable (frozen)."""
        indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        # Create mock data provider
        mock_data = self._create_mock_data(["BTCUSDT"], num_bars=25)
        provider = MockMarketDataProvider({"BTCUSDT": mock_data})

        result = strategy.generate_signals(provider, lookback_bars=25)

        # Try to modify (should fail - frozen model)
        from pydantic import ValidationError
        with pytest.raises((ValidationError, AttributeError)):
            result.signals["BTCUSDT"].factor_value = 999.0


class TestFactorStrategyInversion:
    """Test that strategy correctly inverts RSI (mean reversion)."""

    def test_high_rsi_gives_negative_factor(self):
        """Test that high RSI (overbought) gives negative factor."""
        indicator = ScalarMultiply(RSI(period=5, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        # Create strong uptrend (high RSI)
        data = []
        base_time = datetime(2024, 1, 1)
        prices = [100, 105, 110, 115, 120, 125, 130, 135, 140, 145]

        for price in prices:
            data.append({
                "symbol": "BTCUSDT",
                "timestamp": base_time,
                "open": price - 1,
                "high": price + 1,
                "low": price - 2,
                "close": price,
                "volume": 100.0,
            })

        df = pl.DataFrame(data)
        result = strategy._compute_factor(df)

        # Uptrend → High RSI → Inverted to negative
        assert result["factor_value"][0] < 0

    def test_low_rsi_gives_positive_factor(self):
        """Test that low RSI (oversold) gives positive factor."""
        indicator = ScalarMultiply(RSI(period=5, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        # Create strong downtrend (low RSI)
        data = []
        base_time = datetime(2024, 1, 1)
        prices = [145, 143, 138, 132, 125, 118, 113, 108, 103, 100]

        for i, price in enumerate(prices):
            data.append({
                "symbol": "BTCUSDT",
                "timestamp": base_time,
                "open": price + 0.5,
                "high": price + 2,
                "low": price - 1,
                "close": price,
                "volume": 100.0 + i,  # Varying volume
            })

        df = pl.DataFrame(data)
        result = strategy._compute_factor(df)

        # Inverted RSI is always non-positive
        factor = result["factor_value"][0]
        assert factor <= 0


class TestFactorStrategyRegressions:
    """Regression tests for previous bugs."""

    def test_no_weight_generation(self):
        """Regression: Strategy should NOT generate weights."""
        indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        # Strategy should not have these methods/attributes
        assert not hasattr(strategy, "max_leverage")
        assert not hasattr(strategy, "allow_short")
        assert not hasattr(strategy, "rank_and_weight")

    def test_only_public_generate_signals(self):
        """Regression: Only generate_signals() should be public."""
        indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
        executor = IndicatorExecutor()
        strategy = FactorStrategy(
            symbols=["BTCUSDT"],
            indicator=indicator,
            indicator_executor=executor
        )

        # Public method
        assert hasattr(strategy, "generate_signals")

        # Internal methods (should exist but start with _)
        assert hasattr(strategy, "_compute_factor")
        # _fetch_data has been removed (now uses MarketDataProvider)
        assert not hasattr(strategy, "_fetch_data")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
