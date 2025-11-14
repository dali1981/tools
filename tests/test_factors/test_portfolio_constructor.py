"""
Unit tests for PortfolioConstructor.

Tests the portfolio construction responsibility:
- Convert factor signals to portfolio weights
- Apply cross-sectional ranking (top 50% long, bottom 50% short)
- Equal-weight allocation within groups
- NOT apply risk constraints (that's risk module)
"""
import pytest
from datetime import datetime

from tools.factors.portfolio import PortfolioConstructor
from tools.core.models import StrategySignal, StrategyResult, PortfolioWeights


class TestPortfolioConstructorInit:
    """Test PortfolioConstructor initialization."""

    def test_init(self):
        """Test basic initialization."""
        constructor = PortfolioConstructor()
        assert constructor is not None


class TestPortfolioConstructorBasic:
    """Test basic portfolio construction."""

    def test_construct_two_symbols(self):
        """Test construction with 2 symbols (1 long, 1 short)."""
        constructor = PortfolioConstructor()

        # Create strategy result
        signals = {
            "BTCUSDT": StrategySignal(
                symbol="BTCUSDT",
                factor_value=-85.0,  # Lower factor value
                timestamp=datetime.now(),
                metadata={}
            ),
            "ETHUSDT": StrategySignal(
                symbol="ETHUSDT",
                factor_value=-15.0,  # Higher factor value
                timestamp=datetime.now(),
                metadata={}
            ),
        }

        result = StrategyResult(
            timestamp=datetime.now(),
            signals=signals,
            metadata={"strategy": "test"}
        )

        weights = constructor.construct_portfolio(result)

        assert isinstance(weights, PortfolioWeights)
        assert len(weights.weights) == 2
        assert weights.method == "cross_sectional_ranking"

        # ETH should be long (higher factor: -15 > -85)
        assert weights.weights["ETHUSDT"] > 0
        # BTC should be short (lower factor: -85 < -15)
        assert weights.weights["BTCUSDT"] < 0

        # Equal weight: 0.5 each side
        assert weights.weights["ETHUSDT"] == 0.5
        assert weights.weights["BTCUSDT"] == -0.5

    def test_construct_four_symbols(self):
        """Test construction with 4 symbols (2 long, 2 short)."""
        constructor = PortfolioConstructor()

        signals = {
            "BTCUSDT": StrategySignal(
                symbol="BTCUSDT",
                factor_value=-90.0,  # Lowest (most negative)
                timestamp=datetime.now(),
                metadata={}
            ),
            "ETHUSDT": StrategySignal(
                symbol="ETHUSDT",
                factor_value=-70.0,  # Second lowest
                timestamp=datetime.now(),
                metadata={}
            ),
            "BNBUSDT": StrategySignal(
                symbol="BNBUSDT",
                factor_value=-30.0,  # Second highest
                timestamp=datetime.now(),
                metadata={}
            ),
            "SOLUSDT": StrategySignal(
                symbol="SOLUSDT",
                factor_value=-10.0,  # Highest (closest to 0)
                timestamp=datetime.now(),
                metadata={}
            ),
        }

        result = StrategyResult(
            timestamp=datetime.now(),
            signals=signals,
            metadata={}
        )

        weights = constructor.construct_portfolio(result)

        # Top 2 long (SOL, BNB) - highest factors
        assert weights.weights["SOLUSDT"] > 0
        assert weights.weights["BNBUSDT"] > 0

        # Bottom 2 short (ETH, BTC) - lowest factors
        assert weights.weights["ETHUSDT"] < 0
        assert weights.weights["BTCUSDT"] < 0

        # Equal weight: 0.25 each side
        assert weights.weights["SOLUSDT"] == 0.25
        assert weights.weights["BNBUSDT"] == 0.25
        assert weights.weights["ETHUSDT"] == -0.25
        assert weights.weights["BTCUSDT"] == -0.25


class TestPortfolioConstructorProperties:
    """Test portfolio properties and constraints."""

    def test_sum_of_weights_is_zero(self):
        """Test that sum(weights) = 0 (market neutral)."""
        constructor = PortfolioConstructor()

        signals = {
            f"SYM{i}": StrategySignal(
                symbol=f"SYM{i}",
                factor_value=-float(100 - i*10),
                timestamp=datetime.now(),
                metadata={}
            )
            for i in range(6)
        }

        result = StrategyResult(
            timestamp=datetime.now(),
            signals=signals,
            metadata={}
        )

        weights = constructor.construct_portfolio(result)

        # Sum should be ~0 (market neutral)
        total = sum(weights.weights.values())
        assert abs(total) < 1e-10

    def test_gross_leverage_is_one(self):
        """Test that sum(abs(weights)) = 1."""
        constructor = PortfolioConstructor()

        signals = {
            "BTCUSDT": StrategySignal(
                symbol="BTCUSDT",
                factor_value=-80.0,
                timestamp=datetime.now(),
                metadata={}
            ),
            "ETHUSDT": StrategySignal(
                symbol="ETHUSDT",
                factor_value=-20.0,
                timestamp=datetime.now(),
                metadata={}
            ),
        }

        result = StrategyResult(
            timestamp=datetime.now(),
            signals=signals,
            metadata={}
        )

        weights = constructor.construct_portfolio(result)

        # Gross leverage should be 1.0
        gross = weights.gross_leverage()
        assert abs(gross - 1.0) < 1e-10


class TestPortfolioConstructorEdgeCases:
    """Test edge cases."""

    def test_empty_signals(self):
        """Test with no signals."""
        constructor = PortfolioConstructor()

        result = StrategyResult(
            timestamp=datetime.now(),
            signals={},
            metadata={}
        )

        weights = constructor.construct_portfolio(result)

        assert len(weights.weights) == 0
        assert weights.metadata["num_symbols"] == 0

    def test_single_symbol(self):
        """Test with single symbol."""
        constructor = PortfolioConstructor()

        signals = {
            "BTCUSDT": StrategySignal(
                symbol="BTCUSDT",
                factor_value=-50.0,
                timestamp=datetime.now(),
                metadata={}
            ),
        }

        result = StrategyResult(
            timestamp=datetime.now(),
            signals=signals,
            metadata={}
        )

        weights = constructor.construct_portfolio(result)

        # 1 symbol: top 50% = 0 symbols long, remaining = 1 short
        assert len(weights.weights) == 1
        # With 1 symbol, top 50% = 0, bottom 50% = 1
        # Should be -0.5 weight
        assert weights.weights["BTCUSDT"] == -0.5

    def test_odd_number_symbols(self):
        """Test with odd number of symbols (3)."""
        constructor = PortfolioConstructor()

        signals = {
            "BTCUSDT": StrategySignal(
                symbol="BTCUSDT",
                factor_value=-90.0,  # Lowest
                timestamp=datetime.now(),
                metadata={}
            ),
            "ETHUSDT": StrategySignal(
                symbol="ETHUSDT",
                factor_value=-50.0,  # Middle
                timestamp=datetime.now(),
                metadata={}
            ),
            "BNBUSDT": StrategySignal(
                symbol="BNBUSDT",
                factor_value=-10.0,  # Highest
                timestamp=datetime.now(),
                metadata={}
            ),
        }

        result = StrategyResult(
            timestamp=datetime.now(),
            signals=signals,
            metadata={}
        )

        weights = constructor.construct_portfolio(result)

        # 3 symbols: top 50% = 1 long, bottom 50% = 2 short
        # BNB long (highest factor: -10)
        assert weights.weights["BNBUSDT"] > 0
        assert abs(weights.weights["BNBUSDT"] - 0.5) < 1e-10

        # ETH, BTC short (lower factors: -50, -90)
        assert weights.weights["ETHUSDT"] < 0
        assert weights.weights["BTCUSDT"] < 0
        assert abs(weights.weights["ETHUSDT"] - (-0.25)) < 1e-10
        assert abs(weights.weights["BTCUSDT"] - (-0.25)) < 1e-10


class TestPortfolioConstructorRanking:
    """Test ranking logic."""

    def test_ranking_correct_order(self):
        """Test that ranking is correct (high factor → long)."""
        constructor = PortfolioConstructor()

        signals = {
            "A": StrategySignal(symbol="A", factor_value=100.0, timestamp=datetime.now(), metadata={}),
            "B": StrategySignal(symbol="B", factor_value=50.0, timestamp=datetime.now(), metadata={}),
            "C": StrategySignal(symbol="C", factor_value=-50.0, timestamp=datetime.now(), metadata={}),
            "D": StrategySignal(symbol="D", factor_value=-100.0, timestamp=datetime.now(), metadata={}),
        }

        result = StrategyResult(timestamp=datetime.now(), signals=signals, metadata={})
        weights = constructor.construct_portfolio(result)

        # A, B should be long (top 50%)
        assert weights.weights["A"] > 0
        assert weights.weights["B"] > 0

        # C, D should be short (bottom 50%)
        assert weights.weights["C"] < 0
        assert weights.weights["D"] < 0

    def test_equal_factors_handled(self):
        """Test that equal factors are handled gracefully."""
        constructor = PortfolioConstructor()

        signals = {
            "A": StrategySignal(symbol="A", factor_value=-50.0, timestamp=datetime.now(), metadata={}),
            "B": StrategySignal(symbol="B", factor_value=-50.0, timestamp=datetime.now(), metadata={}),
            "C": StrategySignal(symbol="C", factor_value=-50.0, timestamp=datetime.now(), metadata={}),
            "D": StrategySignal(symbol="D", factor_value=-50.0, timestamp=datetime.now(), metadata={}),
        }

        result = StrategyResult(timestamp=datetime.now(), signals=signals, metadata={})
        weights = constructor.construct_portfolio(result)

        # Should still allocate 50/50
        longs = [s for s, w in weights.weights.items() if w > 0]
        shorts = [s for s, w in weights.weights.items() if w < 0]

        assert len(longs) == 2
        assert len(shorts) == 2


class TestPortfolioConstructorMetadata:
    """Test metadata tracking."""

    def test_metadata_includes_counts(self):
        """Test that metadata includes symbol counts."""
        constructor = PortfolioConstructor()

        signals = {
            "A": StrategySignal(symbol="A", factor_value=-80.0, timestamp=datetime.now(), metadata={}),
            "B": StrategySignal(symbol="B", factor_value=-60.0, timestamp=datetime.now(), metadata={}),
            "C": StrategySignal(symbol="C", factor_value=-40.0, timestamp=datetime.now(), metadata={}),
            "D": StrategySignal(symbol="D", factor_value=-20.0, timestamp=datetime.now(), metadata={}),
        }

        result = StrategyResult(
            timestamp=datetime.now(),
            signals=signals,
            metadata={"strategy": "RSI_mean_reversion"}
        )

        weights = constructor.construct_portfolio(result)

        assert weights.metadata["num_symbols"] == 4
        assert weights.metadata["num_long"] == 2
        assert weights.metadata["num_short"] == 2
        assert weights.metadata["strategy"] == "RSI_mean_reversion"


class TestPortfolioConstructorRegressions:
    """Regression tests for previous bugs."""

    def test_no_leverage_constraints(self):
        """Regression: Constructor should NOT apply leverage constraints."""
        constructor = PortfolioConstructor()

        # Constructor should not have these attributes
        assert not hasattr(constructor, "max_leverage")
        assert not hasattr(constructor, "allow_short")

    def test_returns_pydantic_model(self):
        """Regression: Should return typed PortfolioWeights, not dict."""
        constructor = PortfolioConstructor()

        signals = {
            "BTCUSDT": StrategySignal(
                symbol="BTCUSDT",
                factor_value=-50.0,
                timestamp=datetime.now(),
                metadata={}
            ),
        }

        result = StrategyResult(timestamp=datetime.now(), signals=signals, metadata={})
        weights = constructor.construct_portfolio(result)

        assert isinstance(weights, PortfolioWeights)
        assert hasattr(weights, "gross_leverage")
        assert callable(weights.gross_leverage)


class TestPortfolioConstructorTopK:
    """Test top_k feature for limiting long/short positions."""

    def test_top_k_init_validation(self):
        """Test that top_k <= 0 raises ValueError."""
        with pytest.raises(ValueError, match="top_k must be > 0"):
            PortfolioConstructor(top_k=0)

        with pytest.raises(ValueError, match="top_k must be > 0"):
            PortfolioConstructor(top_k=-1)

    def test_top_k_none_backward_compatibility(self):
        """Test that top_k=None maintains 50% split behavior."""
        constructor = PortfolioConstructor(top_k=None)

        signals = {
            f"SYM{i}": StrategySignal(
                symbol=f"SYM{i}",
                factor_value=-float(100 - i*10),
                timestamp=datetime.now(),
                metadata={}
            )
            for i in range(4)
        }

        result = StrategyResult(timestamp=datetime.now(), signals=signals, metadata={})
        weights = constructor.construct_portfolio(result)

        # 4 symbols → 2 long, 2 short (50% split)
        longs = [s for s, w in weights.weights.items() if w > 0]
        shorts = [s for s, w in weights.weights.items() if w < 0]

        assert len(longs) == 2
        assert len(shorts) == 2
        assert weights.metadata["num_long"] == 2
        assert weights.metadata["num_short"] == 2

    def test_top_k_two_with_ten_symbols(self):
        """Test top_k=2 with 10 symbols → 2 longs, 2 shorts, 6 filtered."""
        constructor = PortfolioConstructor(top_k=2)

        # Create 10 symbols with clear ranking
        # SYM0: -100, SYM1: -90, ..., SYM8: -10, SYM9: 0
        signals = {
            f"SYM{i}": StrategySignal(
                symbol=f"SYM{i}",
                factor_value=-float(100 - i*10),
                timestamp=datetime.now(),
                metadata={}
            )
            for i in range(10)
        }

        result = StrategyResult(timestamp=datetime.now(), signals=signals, metadata={})
        weights = constructor.construct_portfolio(result)

        # Should have exactly 4 positions (2 long + 2 short)
        assert len(weights.weights) == 4

        # Top 2 (highest factor values): SYM9 (0), SYM8 (-10) → long
        assert weights.weights["SYM9"] > 0
        assert weights.weights["SYM8"] > 0

        # Bottom 2 (lowest factor values): SYM0 (-100), SYM1 (-90) → short
        assert weights.weights["SYM0"] < 0
        assert weights.weights["SYM1"] < 0

        # Middle 6 should be filtered
        for i in range(2, 8):
            assert f"SYM{i}" not in weights.weights

        # Each long gets 0.5 / 2 = 0.25
        assert abs(weights.weights["SYM9"] - 0.25) < 1e-10
        assert abs(weights.weights["SYM8"] - 0.25) < 1e-10

        # Each short gets -0.5 / 2 = -0.25
        assert abs(weights.weights["SYM0"] - (-0.25)) < 1e-10
        assert abs(weights.weights["SYM1"] - (-0.25)) < 1e-10

        # Metadata
        assert weights.metadata["num_long"] == 2
        assert weights.metadata["num_short"] == 2

    def test_top_k_one_with_four_symbols(self):
        """Test top_k=1 with 4 symbols → 1 long, 1 short."""
        constructor = PortfolioConstructor(top_k=1)

        signals = {
            "A": StrategySignal(symbol="A", factor_value=-90.0, timestamp=datetime.now(), metadata={}),
            "B": StrategySignal(symbol="B", factor_value=-60.0, timestamp=datetime.now(), metadata={}),
            "C": StrategySignal(symbol="C", factor_value=-40.0, timestamp=datetime.now(), metadata={}),
            "D": StrategySignal(symbol="D", factor_value=-10.0, timestamp=datetime.now(), metadata={}),
        }

        result = StrategyResult(timestamp=datetime.now(), signals=signals, metadata={})
        weights = constructor.construct_portfolio(result)

        # Should have exactly 2 positions (1 long + 1 short)
        assert len(weights.weights) == 2

        # D is highest (-10) → long
        assert weights.weights["D"] == 0.5

        # A is lowest (-90) → short
        assert weights.weights["A"] == -0.5

        # B, C filtered
        assert "B" not in weights.weights
        assert "C" not in weights.weights

    def test_top_k_exceeds_available_symbols(self):
        """Test top_k > n_symbols → use all available with warning."""
        constructor = PortfolioConstructor(top_k=10)

        signals = {
            "A": StrategySignal(symbol="A", factor_value=-80.0, timestamp=datetime.now(), metadata={}),
            "B": StrategySignal(symbol="B", factor_value=-60.0, timestamp=datetime.now(), metadata={}),
            "C": StrategySignal(symbol="C", factor_value=-40.0, timestamp=datetime.now(), metadata={}),
            "D": StrategySignal(symbol="D", factor_value=-20.0, timestamp=datetime.now(), metadata={}),
        }

        result = StrategyResult(timestamp=datetime.now(), signals=signals, metadata={})

        # Should log warning and use all 4 symbols
        weights = constructor.construct_portfolio(result)

        # All 4 symbols should be included
        assert len(weights.weights) == 4

        # With 4 symbols: n_long = min(10, 4) = 4, n_short = min(10, 0) = 0
        # Actually, all 4 should be long
        longs = [s for s, w in weights.weights.items() if w > 0]
        shorts = [s for s, w in weights.weights.items() if w < 0]

        assert len(longs) == 4
        assert len(shorts) == 0

    def test_top_k_properties_maintained(self):
        """Test that sum=0 and gross_leverage=1 still hold with top_k."""
        constructor = PortfolioConstructor(top_k=3)

        signals = {
            f"SYM{i}": StrategySignal(
                symbol=f"SYM{i}",
                factor_value=-float(100 - i*10),
                timestamp=datetime.now(),
                metadata={}
            )
            for i in range(10)
        }

        result = StrategyResult(timestamp=datetime.now(), signals=signals, metadata={})
        weights = constructor.construct_portfolio(result)

        # Sum should be ~0 (market neutral)
        total = sum(weights.weights.values())
        assert abs(total) < 1e-10

        # Gross leverage should be 1.0
        gross = weights.gross_leverage()
        assert abs(gross - 1.0) < 1e-10

    def test_top_k_with_odd_symbols(self):
        """Test top_k=2 with 5 symbols → 2 longs, 2 shorts, 1 filtered."""
        constructor = PortfolioConstructor(top_k=2)

        signals = {
            "A": StrategySignal(symbol="A", factor_value=-90.0, timestamp=datetime.now(), metadata={}),
            "B": StrategySignal(symbol="B", factor_value=-70.0, timestamp=datetime.now(), metadata={}),
            "C": StrategySignal(symbol="C", factor_value=-50.0, timestamp=datetime.now(), metadata={}),
            "D": StrategySignal(symbol="D", factor_value=-30.0, timestamp=datetime.now(), metadata={}),
            "E": StrategySignal(symbol="E", factor_value=-10.0, timestamp=datetime.now(), metadata={}),
        }

        result = StrategyResult(timestamp=datetime.now(), signals=signals, metadata={})
        weights = constructor.construct_portfolio(result)

        # Should have exactly 4 positions
        assert len(weights.weights) == 4

        # Top 2: E (-10), D (-30) → long
        assert weights.weights["E"] > 0
        assert weights.weights["D"] > 0

        # Bottom 2: B (-70), A (-90) → short
        assert weights.weights["B"] < 0
        assert weights.weights["A"] < 0

        # Middle 1: C filtered
        assert "C" not in weights.weights


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
