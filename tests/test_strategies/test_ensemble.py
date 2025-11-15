"""
Unit tests for MultiStrategyEnsemble.

Tests the ensemble strategy's responsibilities:
- Combine multiple strategies (single-asset or multi-asset)
- Support four combination modes:
  1. EQUAL_CAPITAL: Equal allocation
  2. WEIGHTED_CAPITAL: Custom allocation weights
  3. SEPARATE_ACCOUNTS: Independent portfolios
  4. SIGNAL_AGGREGATION: Average signals
- Validate allocation weights
- Handle overlapping and non-overlapping symbols
"""

import pytest
import polars as pl
import numpy as np
from datetime import datetime
from unittest.mock import Mock

from tools.strategies.ensemble import MultiStrategyEnsemble, EnsembleMode
from tools.core.models import StrategyResult, StrategySignal
from tools.market_data import MockLiveMarketDataProvider


def create_mock_data_provider():
    """Helper to create a mock data provider with minimal data."""
    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "ADAUSDT", "SYM1USDT", "SYM2USDT", "SYM3USDT", "SYM4USDT", "SYM5USDT"]
    data = {}
    for symbol in symbols:
        data[symbol] = pl.DataFrame({
            "symbol": [symbol] * 1000,
            "timestamp": pl.datetime_range(
                datetime(2024, 1, 1),
                datetime(2024, 12, 31),
                "1h",
                eager=True
            )[:1000],
            "open": [50000.0] * 1000,
            "high": [51000.0] * 1000,
            "low": [49000.0] * 1000,
            "close": [50500.0] * 1000,
            "volume": [1000.0] * 1000,
        })
    return MockLiveMarketDataProvider(data)


def create_mock_strategy(symbol, signal_value, lookback=100):
    """Helper to create a mock strategy."""
    strategy = Mock()
    strategy.symbols = [symbol]
    strategy.get_required_lookback.return_value = lookback

    def generate_signals(data_provider, **kwargs):
        signal = StrategySignal(
            symbol=symbol,
            factor_value=signal_value,
            timestamp=datetime.now()
        )
        return StrategyResult(
            timestamp=datetime.now(),
            signals={symbol: signal}
        )

    strategy.generate_signals = generate_signals
    return strategy


class TestMultiStrategyEnsembleInit:
    """Test MultiStrategyEnsemble initialization."""

    def test_init_equal_capital(self):
        """Test initialization with EQUAL_CAPITAL mode."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.5),
            create_mock_strategy("ETHUSDT", 0.3)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.EQUAL_CAPITAL
        )

        assert ensemble._mode == EnsembleMode.EQUAL_CAPITAL
        assert len(ensemble._strategies) == 2
        assert set(ensemble.symbols) == {"BTCUSDT", "ETHUSDT"}

    def test_init_weighted_capital(self):
        """Test initialization with WEIGHTED_CAPITAL mode."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.5),
            create_mock_strategy("ETHUSDT", 0.3),
            create_mock_strategy("SOLUSDT", 0.2)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.WEIGHTED_CAPITAL,
            allocation_weights=[0.5, 0.3, 0.2]
        )

        assert ensemble._mode == EnsembleMode.WEIGHTED_CAPITAL
        assert ensemble._allocation_weights == [0.5, 0.3, 0.2]

    def test_init_separate_accounts(self):
        """Test initialization with SEPARATE_ACCOUNTS mode."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.5),
            create_mock_strategy("ETHUSDT", 0.3)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.SEPARATE_ACCOUNTS
        )

        assert ensemble._mode == EnsembleMode.SEPARATE_ACCOUNTS

    def test_init_signal_aggregation(self):
        """Test initialization with SIGNAL_AGGREGATION mode."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.5),
            create_mock_strategy("BTCUSDT", 0.3)  # Same symbol
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.SIGNAL_AGGREGATION
        )

        assert ensemble._mode == EnsembleMode.SIGNAL_AGGREGATION

    def test_init_default_mode(self):
        """Test that default mode is EQUAL_CAPITAL."""
        strategies = [create_mock_strategy("BTCUSDT", 0.5)]

        ensemble = MultiStrategyEnsemble(strategies=strategies)

        assert ensemble._mode == EnsembleMode.EQUAL_CAPITAL


class TestMultiStrategyEnsembleValidation:
    """Test validation and error handling."""

    def test_empty_strategies(self):
        """Test error when no strategies provided."""
        with pytest.raises(ValueError, match="at least one strategy"):
            MultiStrategyEnsemble(strategies=[])

    def test_weighted_without_allocation(self):
        """Test error when WEIGHTED_CAPITAL but no weights."""
        strategies = [create_mock_strategy("BTCUSDT", 0.5)]

        with pytest.raises(ValueError, match="allocation_weights required"):
            MultiStrategyEnsemble(
                strategies=strategies,
                mode=EnsembleMode.WEIGHTED_CAPITAL
            )

    def test_weighted_wrong_length(self):
        """Test error when weights length doesn't match strategies."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.5),
            create_mock_strategy("ETHUSDT", 0.3)
        ]

        with pytest.raises(ValueError, match="length.*must match"):
            MultiStrategyEnsemble(
                strategies=strategies,
                mode=EnsembleMode.WEIGHTED_CAPITAL,
                allocation_weights=[0.5, 0.3, 0.2]  # Wrong length
            )

    def test_weighted_not_sum_to_one(self):
        """Test error when weights don't sum to 1.0."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.5),
            create_mock_strategy("ETHUSDT", 0.3)
        ]

        with pytest.raises(ValueError, match="must sum to 1.0"):
            MultiStrategyEnsemble(
                strategies=strategies,
                mode=EnsembleMode.WEIGHTED_CAPITAL,
                allocation_weights=[0.5, 0.6]  # Sums to 1.1
            )

    def test_weighted_almost_one_accepted(self):
        """Test that weights close to 1.0 are accepted (tolerance)."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.5),
            create_mock_strategy("ETHUSDT", 0.3)
        ]

        # Should not raise (within tolerance)
        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.WEIGHTED_CAPITAL,
            allocation_weights=[0.5, 0.50000001]  # Very close to 1.0
        )

        assert ensemble is not None


class TestMultiStrategyEnsembleEqualCapital:
    """Test EQUAL_CAPITAL mode."""

    def test_equal_capital_two_strategies(self):
        """Test equal capital with two strategies."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.6),
            create_mock_strategy("ETHUSDT", 0.4)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.EQUAL_CAPITAL
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        assert len(result.signals) == 2
        # Each strategy gets 1/2 weight
        btc_signal = result.signals["BTCUSDT"]
        eth_signal = result.signals["ETHUSDT"]

        assert abs(btc_signal.factor_value - 0.3) < 1e-6  # 0.6 * 0.5
        assert abs(eth_signal.factor_value - 0.2) < 1e-6  # 0.4 * 0.5

    def test_equal_capital_three_strategies(self):
        """Test equal capital with three strategies."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.9),
            create_mock_strategy("ETHUSDT", 0.6),
            create_mock_strategy("SOLUSDT", 0.3)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.EQUAL_CAPITAL
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        assert len(result.signals) == 3
        # Each strategy gets 1/3 weight
        expected_weights = {"BTCUSDT": 0.3, "ETHUSDT": 0.2, "SOLUSDT": 0.1}

        for symbol, signal in result.signals.items():
            expected = expected_weights[symbol]
            assert abs(signal.factor_value - expected) < 1e-6

    def test_equal_capital_metadata(self):
        """Test that ensemble_weight metadata is added."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.5),
            create_mock_strategy("ETHUSDT", 0.3)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.EQUAL_CAPITAL
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        for symbol, signal in result.signals.items():
            assert signal.metadata["ensemble_weight"] == 0.5
            assert "original_signal" in signal.metadata


class TestMultiStrategyEnsembleWeightedCapital:
    """Test WEIGHTED_CAPITAL mode."""

    def test_weighted_capital_basic(self):
        """Test weighted capital with custom weights."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.8),
            create_mock_strategy("ETHUSDT", 0.4),
            create_mock_strategy("SOLUSDT", 0.2)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.WEIGHTED_CAPITAL,
            allocation_weights=[0.5, 0.3, 0.2]
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        # Expected: BTC=0.8*0.5=0.4, ETH=0.4*0.3=0.12, SOL=0.2*0.2=0.04
        expected_weights = {"BTCUSDT": 0.4, "ETHUSDT": 0.12, "SOLUSDT": 0.04}

        for symbol, signal in result.signals.items():
            expected = expected_weights[symbol]
            assert abs(signal.factor_value - expected) < 1e-6

    def test_weighted_capital_metadata(self):
        """Test that allocation weights are in metadata."""
        strategies = [
            create_mock_strategy("BTCUSDT", 1.0),
            create_mock_strategy("ETHUSDT", 1.0)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.WEIGHTED_CAPITAL,
            allocation_weights=[0.7, 0.3]
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        btc_signal = result.signals["BTCUSDT"]
        eth_signal = result.signals["ETHUSDT"]

        assert btc_signal.metadata["ensemble_weight"] == 0.7
        assert eth_signal.metadata["ensemble_weight"] == 0.3


class TestMultiStrategyEnsembleSeparateAccounts:
    """Test SEPARATE_ACCOUNTS mode."""

    def test_separate_accounts_no_scaling(self):
        """Test that signals are not scaled in separate accounts."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.8),
            create_mock_strategy("ETHUSDT", 0.6)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.SEPARATE_ACCOUNTS
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        # Signals should be unchanged
        btc_signal = result.signals["BTCUSDT"]
        eth_signal = result.signals["ETHUSDT"]

        assert btc_signal.factor_value == 0.8
        assert eth_signal.factor_value == 0.6

    def test_separate_accounts_metadata(self):
        """Test that strategy_index metadata is added."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.5),
            create_mock_strategy("ETHUSDT", 0.3),
            create_mock_strategy("SOLUSDT", 0.2)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.SEPARATE_ACCOUNTS
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        for i, (symbol, signal) in enumerate(result.signals.items()):
            assert signal.metadata["strategy_index"] == i
            assert signal.metadata["separate_account"] is True


class TestMultiStrategyEnsembleSignalAggregation:
    """Test SIGNAL_AGGREGATION mode."""

    def test_signal_aggregation_overlapping_symbols(self):
        """Test averaging signals for same symbol."""
        # Two strategies for BTCUSDT with different signals
        strategies = [
            create_mock_strategy("BTCUSDT", 0.8),
            create_mock_strategy("BTCUSDT", 0.4)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.SIGNAL_AGGREGATION
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        # Should have only one signal for BTCUSDT (averaged)
        assert len(result.signals) == 1
        assert "BTCUSDT" in result.signals
        assert result.signals["BTCUSDT"].symbol == "BTCUSDT"
        assert abs(result.signals["BTCUSDT"].factor_value - 0.6) < 1e-6  # (0.8 + 0.4) / 2

    def test_signal_aggregation_non_overlapping_symbols(self):
        """Test that non-overlapping symbols are preserved."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.8),
            create_mock_strategy("ETHUSDT", 0.4),
            create_mock_strategy("SOLUSDT", 0.2)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.SIGNAL_AGGREGATION
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        assert len(result.signals) == 3
        symbols = set(result.signals.keys())
        assert symbols == {"BTCUSDT", "ETHUSDT", "SOLUSDT"}

    def test_signal_aggregation_mixed_overlap(self):
        """Test with some overlapping and some unique symbols."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.8),
            create_mock_strategy("BTCUSDT", 0.4),  # Overlap
            create_mock_strategy("ETHUSDT", 0.6)   # Unique
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.SIGNAL_AGGREGATION
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        assert len(result.signals) == 2  # BTC averaged, ETH unique

        btc_signal = result.signals["BTCUSDT"]
        eth_signal = result.signals["ETHUSDT"]

        assert abs(btc_signal.factor_value - 0.6) < 1e-6  # Average
        assert abs(eth_signal.factor_value - 0.6) < 1e-6  # Unchanged

    def test_signal_aggregation_metadata(self):
        """Test that aggregation metadata is added."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.8),
            create_mock_strategy("BTCUSDT", 0.4),
            create_mock_strategy("BTCUSDT", 0.2)
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.SIGNAL_AGGREGATION
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        signal = result.signals["BTCUSDT"]
        metadata = signal.metadata

        assert metadata["num_strategies"] == 3
        assert len(metadata["signal_values"]) == 3
        assert set(metadata["signal_values"]) == {0.8, 0.4, 0.2}
        assert "signal_std" in metadata
        assert "signal_min" in metadata
        assert "signal_max" in metadata


class TestMultiStrategyEnsembleProperties:
    """Test ensemble properties and methods."""

    def test_symbols_property(self):
        """Test that symbols property returns all unique symbols."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.5),
            create_mock_strategy("ETHUSDT", 0.3),
            create_mock_strategy("BTCUSDT", 0.2)  # Duplicate
        ]

        ensemble = MultiStrategyEnsemble(strategies=strategies)

        assert set(ensemble.symbols) == {"BTCUSDT", "ETHUSDT"}
        assert len(ensemble.symbols) == 2

    def test_get_required_lookback(self):
        """Test get_required_lookback returns maximum."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.5, lookback=50),
            create_mock_strategy("ETHUSDT", 0.3, lookback=100),
            create_mock_strategy("SOLUSDT", 0.2, lookback=75)
        ]

        ensemble = MultiStrategyEnsemble(strategies=strategies)

        assert ensemble.get_required_lookback() == 100


class TestMultiStrategyEnsembleErrorHandling:
    """Test error handling in ensemble."""

    def test_strategy_failure(self):
        """Test error when a strategy fails."""
        working_strategy = create_mock_strategy("BTCUSDT", 0.5)

        failing_strategy = Mock()
        failing_strategy.symbols = ["ETHUSDT"]
        failing_strategy.generate_signals.side_effect = RuntimeError("Strategy failed")

        ensemble = MultiStrategyEnsemble(
            strategies=[working_strategy, failing_strategy]
        )

        data_provider = create_mock_data_provider()

        with pytest.raises(RuntimeError, match="Strategy 1.*failed"):
            ensemble.generate_signals(data_provider, lookback_bars=100)


class TestMultiStrategyEnsembleComplexScenarios:
    """Test complex multi-strategy scenarios."""

    def test_five_strategies_equal_capital(self):
        """Test with 5 strategies in equal capital mode."""
        strategies = [create_mock_strategy(f"SYM{i}USDT", i * 0.2) for i in range(1, 6)]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.EQUAL_CAPITAL
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        assert len(result.signals) == 5
        # Each gets 1/5 = 0.2 weight
        for i, (symbol, signal) in enumerate(result.signals.items(), start=1):
            expected = (i * 0.2) * 0.2
            assert abs(signal.factor_value - expected) < 1e-6

    def test_complex_weighted_allocation(self):
        """Test complex weighted allocation."""
        strategies = [
            create_mock_strategy("BTCUSDT", 1.0),
            create_mock_strategy("ETHUSDT", 1.0),
            create_mock_strategy("BNBUSDT", 1.0),
            create_mock_strategy("SOLUSDT", 1.0),
            create_mock_strategy("ADAUSDT", 1.0)
        ]

        weights = [0.4, 0.25, 0.15, 0.12, 0.08]  # Sum = 1.0

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.WEIGHTED_CAPITAL,
            allocation_weights=weights
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        # All strategies have signal 1.0, so final = weight
        expected = {
            "BTCUSDT": 0.4,
            "ETHUSDT": 0.25,
            "BNBUSDT": 0.15,
            "SOLUSDT": 0.12,
            "ADAUSDT": 0.08
        }

        for symbol, signal in result.signals.items():
            assert abs(signal.factor_value - expected[symbol]) < 1e-6

    def test_mixed_signal_aggregation(self):
        """Test signal aggregation with varying overlap."""
        strategies = [
            create_mock_strategy("BTCUSDT", 0.9),
            create_mock_strategy("BTCUSDT", 0.7),
            create_mock_strategy("BTCUSDT", 0.5),  # 3x overlap
            create_mock_strategy("ETHUSDT", 0.6),
            create_mock_strategy("ETHUSDT", 0.4),  # 2x overlap
            create_mock_strategy("SOLUSDT", 0.3)   # No overlap
        ]

        ensemble = MultiStrategyEnsemble(
            strategies=strategies,
            mode=EnsembleMode.SIGNAL_AGGREGATION
        )

        data_provider = create_mock_data_provider()
        result = ensemble.generate_signals(data_provider, lookback_bars=100)

        assert len(result.signals) == 3

        btc = result.signals["BTCUSDT"]
        eth = result.signals["ETHUSDT"]
        sol = result.signals["SOLUSDT"]

        assert abs(btc.factor_value - 0.7) < 1e-6  # (0.9+0.7+0.5)/3
        assert abs(eth.factor_value - 0.5) < 1e-6  # (0.6+0.4)/2
        assert abs(sol.factor_value - 0.3) < 1e-6  # 0.3/1

        assert btc.metadata["num_strategies"] == 3
        assert eth.metadata["num_strategies"] == 2
        assert sol.metadata["num_strategies"] == 1
