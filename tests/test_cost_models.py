"""
Tests for transaction cost models.

Following TDD approach - tests written before implementation.
Uses Pydantic models for clean, type-safe data structures.
"""
import pytest
from datetime import datetime

from tools.factors.portfolio.cost_models import (
    Order,
    MarketState,
    CostBreakdown,
)


def make_market_state(daily_volumes=None, prices=None, **kwargs):
    """Helper to create MarketState with defaults."""
    return MarketState(
        daily_volumes=daily_volumes or {},
        prices=prices or {},
        timestamp=kwargs.get('timestamp', datetime.now()),
        volatility=kwargs.get('volatility', {}),
    )


class TestAbstractBaseClasses:
    """Test that ABC interfaces are defined correctly."""

    def test_spread_model_is_abstract(self):
        """SpreadModel cannot be instantiated directly."""
        from tools.factors.portfolio.cost_models.base import SpreadModel

        with pytest.raises(TypeError):
            SpreadModel()

    def test_slippage_model_is_abstract(self):
        """SlippageModel cannot be instantiated directly."""
        from tools.factors.portfolio.cost_models.base import SlippageModel

        with pytest.raises(TypeError):
            SlippageModel()

    def test_market_impact_model_is_abstract(self):
        """MarketImpactModel cannot be instantiated directly."""
        from tools.factors.portfolio.cost_models.base import MarketImpactModel

        with pytest.raises(TypeError):
            MarketImpactModel()


class TestConstantSpread:
    """Tests for ConstantSpread model."""

    def test_constant_spread_returns_fixed_value(self):
        """ConstantSpread returns the same spread regardless of inputs."""
        from tools.factors.portfolio.cost_models import ConstantSpread

        model = ConstantSpread(spread_bps=2.5)
        market_state = make_market_state()

        # Different order sizes should return same spread
        cost1 = model.estimate_spread('BTCUSDT', 1_000, market_state)
        cost2 = model.estimate_spread('BTCUSDT', 1_000_000, market_state)

        assert cost1 == 2.5
        assert cost2 == 2.5
        assert cost1 == cost2

    def test_constant_spread_different_symbols(self):
        """ConstantSpread returns same value for different symbols."""
        from tools.factors.portfolio.cost_models import ConstantSpread

        model = ConstantSpread(spread_bps=5.0)
        market_state = make_market_state()

        btc_cost = model.estimate_spread('BTCUSDT', 10_000, market_state)
        eth_cost = model.estimate_spread('ETHUSDT', 10_000, market_state)

        assert btc_cost == 5.0
        assert eth_cost == 5.0


class TestTieredSpread:
    """Tests for TieredSpread model."""

    def test_tiered_spread_small_order(self):
        """TieredSpread returns small_order_bps for orders <1% daily volume."""
        from tools.factors.portfolio.cost_models import TieredSpread

        model = TieredSpread(
            small_order_bps=0.5,
            medium_order_bps=2.5,
            large_order_bps=9.0,
        )

        market_state = make_market_state(daily_volumes={'BTCUSDT': 1_000_000})
        order_size = 5_000  # 0.5% of daily volume

        cost = model.estimate_spread('BTCUSDT', order_size, market_state)

        assert cost == 0.5

    def test_tiered_spread_medium_order(self):
        """TieredSpread returns medium_order_bps for orders 1-10% daily volume."""
        from tools.factors.portfolio.cost_models import TieredSpread

        model = TieredSpread(
            small_order_bps=0.5,
            medium_order_bps=2.5,
            large_order_bps=9.0,
        )

        market_state = make_market_state(daily_volumes={'BTCUSDT': 1_000_000})
        order_size = 50_000  # 5% of daily volume

        cost = model.estimate_spread('BTCUSDT', order_size, market_state)

        assert cost == 2.5

    def test_tiered_spread_large_order(self):
        """TieredSpread returns large_order_bps for orders >10% daily volume."""
        from tools.factors.portfolio.cost_models import TieredSpread

        model = TieredSpread(
            small_order_bps=0.5,
            medium_order_bps=2.5,
            large_order_bps=9.0,
        )

        market_state = make_market_state(daily_volumes={'BTCUSDT': 1_000_000})
        order_size = 150_000  # 15% of daily volume

        cost = model.estimate_spread('BTCUSDT', order_size, market_state)

        assert cost == 9.0

    def test_tiered_spread_zero_volume(self):
        """TieredSpread handles zero volume gracefully."""
        from tools.factors.portfolio.cost_models import TieredSpread

        model = TieredSpread()

        market_state = make_market_state(daily_volumes={'BTCUSDT': 0})

        cost = model.estimate_spread('BTCUSDT', 1_000, market_state)

        # Should return large order spread (worst case)
        assert cost == 9.0

    def test_tiered_spread_missing_symbol(self):
        """TieredSpread handles missing symbol in volumes."""
        from tools.factors.portfolio.cost_models import TieredSpread

        model = TieredSpread()

        market_state = make_market_state(daily_volumes={})  # No BTCUSDT

        cost = model.estimate_spread('BTCUSDT', 1_000, market_state)

        # Should return small order spread (assumes infinite liquidity fallback)
        assert cost == 0.5


class TestConstantSlippage:
    """Tests for ConstantSlippage model."""

    def test_constant_slippage_returns_fixed_value(self):
        """ConstantSlippage returns the same value regardless of inputs."""
        from tools.factors.portfolio.cost_models import ConstantSlippage

        model = ConstantSlippage(slippage_bps=1.5)
        market_state = make_market_state()

        cost1 = model.estimate_slippage('BTCUSDT', 1_000, market_state)
        cost2 = model.estimate_slippage('BTCUSDT', 1_000_000, market_state)

        assert cost1 == 1.5
        assert cost2 == 1.5


class TestKyleLambdaImpact:
    """Tests for KyleLambdaImpact model."""

    def test_kyle_lambda_sqrt_relationship(self):
        """KyleLambdaImpact follows sqrt(size) relationship."""
        from tools.factors.portfolio.cost_models import KyleLambdaImpact

        model = KyleLambdaImpact(lambda_params={'BTCUSDT': 0.0003})

        market_state = make_market_state(daily_volumes={'BTCUSDT': 1_000_000_000})

        # 4x order size should result in 2x impact (sqrt(4) = 2)
        impact_1x = model.estimate_impact('BTCUSDT', 100_000, market_state)
        impact_4x = model.estimate_impact('BTCUSDT', 400_000, market_state)

        assert abs(impact_4x / impact_1x - 2.0) < 0.01  # Within 1%

    def test_kyle_lambda_formula(self):
        """KyleLambdaImpact uses correct formula: λ × √(size/volume) × 10000."""
        from tools.factors.portfolio.cost_models import KyleLambdaImpact

        model = KyleLambdaImpact(lambda_params={'BTCUSDT': 0.0003})

        order_size = 100_000
        daily_volume = 1_000_000_000

        market_state = make_market_state(daily_volumes={'BTCUSDT': daily_volume})

        impact = model.estimate_impact('BTCUSDT', order_size, market_state)

        # Manual calculation: 0.0003 × √(100_000 / 1_000_000_000) × 10000
        # = 0.0003 × √0.0001 × 10000
        # = 0.0003 × 0.01 × 10000
        # = 0.03 bps
        expected = 0.0003 * (100_000 / 1_000_000_000) ** 0.5 * 10000

        assert abs(impact - expected) < 0.001

    def test_kyle_lambda_zero_volume(self):
        """KyleLambdaImpact handles zero volume."""
        from tools.factors.portfolio.cost_models import KyleLambdaImpact

        model = KyleLambdaImpact(lambda_params={'BTCUSDT': 0.0003})

        market_state = make_market_state(daily_volumes={'BTCUSDT': 0})

        impact = model.estimate_impact('BTCUSDT', 100_000, market_state)

        # Should return prohibitive impact
        assert impact == 100.0

    def test_kyle_lambda_default_lambda(self):
        """KyleLambdaImpact uses default_lambda for unknown symbols."""
        from tools.factors.portfolio.cost_models import KyleLambdaImpact

        model = KyleLambdaImpact(
            lambda_params={'BTCUSDT': 0.0003},
            default_lambda=0.0005,
        )

        market_state = make_market_state(daily_volumes={'XYZUSDT': 1_000_000_000})

        # Unknown symbol should use default
        impact = model.estimate_impact('XYZUSDT', 100_000, market_state)

        expected = 0.0005 * (100_000 / 1_000_000_000) ** 0.5 * 10000

        assert abs(impact - expected) < 0.001


class TestLinearImpact:
    """Tests for LinearImpact model."""

    def test_linear_impact_formula(self):
        """LinearImpact uses formula: α × (size/volume) × 10000."""
        from tools.factors.portfolio.cost_models import LinearImpact

        model = LinearImpact(alpha=0.5)

        order_size = 100_000
        daily_volume = 1_000_000_000

        market_state = make_market_state(daily_volumes={'BTCUSDT': daily_volume})

        impact = model.estimate_impact('BTCUSDT', order_size, market_state)

        # Manual: 0.5 × (100_000 / 1_000_000_000) × 10000 = 0.5 bps
        expected = 0.5 * (100_000 / 1_000_000_000) * 10000

        assert abs(impact - expected) < 0.001

    def test_linear_impact_doubles_with_size(self):
        """LinearImpact doubles when order size doubles."""
        from tools.factors.portfolio.cost_models import LinearImpact

        model = LinearImpact(alpha=0.5)

        market_state = make_market_state(daily_volumes={'BTCUSDT': 1_000_000_000})

        impact_1x = model.estimate_impact('BTCUSDT', 100_000, market_state)
        impact_2x = model.estimate_impact('BTCUSDT', 200_000, market_state)

        assert abs(impact_2x / impact_1x - 2.0) < 0.01


class TestTransactionCostModel:
    """Tests for TransactionCostModel composition."""

    def test_transaction_cost_model_all_none(self):
        """TransactionCostModel with all None returns zero costs."""
        from tools.factors.portfolio.cost_models import TransactionCostModel

        cost_model = TransactionCostModel()  # All None

        orders = [Order(symbol='BTCUSDT', size_usd=10_000, side='buy')]
        market_state = make_market_state(
            daily_volumes={'BTCUSDT': 1_000_000_000},
            prices={'BTCUSDT': 50000},
        )

        result = cost_model.estimate_cost(orders, market_state)

        assert result.total_cost_bps == 0.0
        assert result.spread_cost_bps == 0.0
        assert result.slippage_cost_bps == 0.0
        assert result.impact_cost_bps == 0.0

    def test_transaction_cost_model_only_spread(self):
        """TransactionCostModel with only spread works correctly."""
        from tools.factors.portfolio.cost_models import (
            TransactionCostModel,
            ConstantSpread,
        )

        cost_model = TransactionCostModel(
            spread=ConstantSpread(2.5),
        )

        orders = [Order(symbol='BTCUSDT', size_usd=10_000, side='buy')]
        market_state = make_market_state(
            daily_volumes={'BTCUSDT': 1_000_000_000},
            prices={'BTCUSDT': 50000}
        )

        result = cost_model.estimate_cost(orders, market_state)

        assert result.total_cost_bps == 2.5
        assert result.spread_cost_bps == 2.5
        assert result.slippage_cost_bps == 0.0
        assert result.impact_cost_bps == 0.0

    def test_transaction_cost_model_full_composition(self):
        """TransactionCostModel composes all components correctly."""
        from tools.factors.portfolio.cost_models import (
            TransactionCostModel,
            ConstantSpread,
            ConstantSlippage,
            LinearImpact,
        )

        cost_model = TransactionCostModel(
            spread=ConstantSpread(2.0),
            slippage=ConstantSlippage(0.5),
            market_impact=LinearImpact(alpha=0.5),
        )

        orders = [Order(symbol='BTCUSDT', size_usd=10_000, side='buy')]
        market_state = make_market_state(
            daily_volumes={'BTCUSDT': 1_000_000_000},
            prices={'BTCUSDT': 50000},
        )

        result = cost_model.estimate_cost(orders, market_state)

        assert result.spread_cost_bps == 2.0
        assert result.slippage_cost_bps == 0.5
        assert result.impact_cost_bps > 0  # Will be computed by LinearImpact
        assert result.total_cost_bps == result.spread_cost_bps + result.slippage_cost_bps + result.impact_cost_bps

    def test_transaction_cost_model_multiple_orders(self):
        """TransactionCostModel handles multiple orders."""
        from tools.factors.portfolio.cost_models import (
            TransactionCostModel,
            ConstantSpread,
        )

        cost_model = TransactionCostModel(
            spread=ConstantSpread(2.0),
        )

        orders = [
            Order(symbol='BTCUSDT', size_usd=10_000, side='buy'),
            Order(symbol='ETHUSDT', size_usd=5_000, side='sell'),
        ]
        market_state = make_market_state(
            daily_volumes={'BTCUSDT': 1_000_000_000, 'ETHUSDT': 500_000_000},
            prices={'BTCUSDT': 50000, 'ETHUSDT': 3000},
        )

        result = cost_model.estimate_cost(orders, market_state)

        # Should have per-order costs
        assert 'BTCUSDT' in result.per_order_costs
        assert 'ETHUSDT' in result.per_order_costs

        # Total spread should be sum of both orders (2 bps each)
        assert result.spread_cost_bps == 4.0


class TestCustomSpread:
    """Tests for CustomSpread model (formerly EffectiveSpread)."""

    def test_custom_spread_calibrated_symbol(self):
        """CustomSpread returns calibrated one-way cost for known symbols."""
        from tools.factors.portfolio.cost_models import CustomSpread

        # One-way costs (from effective spread / 2)
        spreads_oneway = {
            'BTCUSDT': 1.11,  # 2.22 / 2
            'ETHUSDT': 2.52,  # 5.04 / 2
        }
        model = CustomSpread(spreads_oneway_bps=spreads_oneway, default_spread_bps=2.5)
        market_state = make_market_state()

        btc_cost = model.estimate_spread('BTCUSDT', 10_000, market_state)
        eth_cost = model.estimate_spread('ETHUSDT', 10_000, market_state)

        assert btc_cost == 1.11
        assert eth_cost == 2.52

    def test_custom_spread_unknown_symbol(self):
        """CustomSpread returns default for unknown symbols."""
        from tools.factors.portfolio.cost_models import CustomSpread

        spreads_oneway = {'BTCUSDT': 1.11}
        model = CustomSpread(spreads_oneway_bps=spreads_oneway, default_spread_bps=2.5)
        market_state = make_market_state()

        sol_cost = model.estimate_spread('SOLUSDT', 10_000, market_state)

        assert sol_cost == 2.5

    def test_custom_spread_size_independent(self):
        """CustomSpread ignores order size."""
        from tools.factors.portfolio.cost_models import CustomSpread

        spreads_oneway = {'BTCUSDT': 1.11}
        model = CustomSpread(spreads_oneway_bps=spreads_oneway)
        market_state = make_market_state()

        cost1 = model.estimate_spread('BTCUSDT', 1_000, market_state)
        cost2 = model.estimate_spread('BTCUSDT', 1_000_000, market_state)

        assert cost1 == cost2 == 1.11

    def test_backward_compatibility_alias(self):
        """EffectiveSpread alias still works for backward compatibility."""
        from tools.factors.portfolio.cost_models import EffectiveSpread

        spreads_oneway = {'BTCUSDT': 1.11}
        model = EffectiveSpread(spreads_oneway_bps=spreads_oneway)
        market_state = make_market_state()

        cost = model.estimate_spread('BTCUSDT', 10_000, market_state)
        assert cost == 1.11


class TestPiecewiseSpread:
    """Tests for PiecewiseSpread model."""

    def test_piecewise_spread_matches_range(self):
        """PiecewiseSpread returns correct value for VPR range."""
        from tools.factors.portfolio.cost_models import PiecewiseSpread

        breakpoints = {
            (0.0, 0.01): 0.5,        # <1%: 0.5 bps
            (0.01, 0.05): 2.0,       # 1-5%: 2 bps
            (0.05, 0.10): 5.0,       # 5-10%: 5 bps
            (0.10, float('inf')): 15.0,  # >10%: 15 bps
        }
        model = PiecewiseSpread(breakpoints)

        market_state = make_market_state(daily_volumes={'BTCUSDT': 1_000_000})

        # Test each range
        cost_small = model.estimate_spread('BTCUSDT', 5_000, market_state)  # 0.5% VPR
        cost_medium = model.estimate_spread('BTCUSDT', 30_000, market_state)  # 3% VPR
        cost_large = model.estimate_spread('BTCUSDT', 70_000, market_state)  # 7% VPR
        cost_xlarge = model.estimate_spread('BTCUSDT', 150_000, market_state)  # 15% VPR

        assert cost_small == 0.5
        assert cost_medium == 2.0
        assert cost_large == 5.0
        assert cost_xlarge == 15.0

    def test_piecewise_spread_boundary(self):
        """PiecewiseSpread handles range boundaries correctly."""
        from tools.factors.portfolio.cost_models import PiecewiseSpread

        breakpoints = {
            (0.0, 0.01): 0.5,
            (0.01, 0.10): 2.5,
        }
        model = PiecewiseSpread(breakpoints, default_spread_bps=10.0)

        market_state = make_market_state(daily_volumes={'BTCUSDT': 1_000_000})

        # Exactly at boundary (1%)
        cost_boundary = model.estimate_spread('BTCUSDT', 10_000, market_state)  # 1% VPR
        assert cost_boundary == 2.5  # Should be in second range

    def test_piecewise_spread_default_fallback(self):
        """PiecewiseSpread uses default when no range matches."""
        from tools.factors.portfolio.cost_models import PiecewiseSpread

        breakpoints = {
            (0.0, 0.01): 0.5,
        }
        model = PiecewiseSpread(breakpoints, default_spread_bps=10.0)

        market_state = make_market_state(daily_volumes={'BTCUSDT': 1_000_000})

        # VPR > 1% (outside defined ranges)
        cost = model.estimate_spread('BTCUSDT', 20_000, market_state)  # 2% VPR

        assert cost == 10.0


class TestVolumeBasedSlippage:
    """Tests for VolumeBasedSlippage model."""

    def test_volume_based_slippage_formula(self):
        """VolumeBasedSlippage uses formula: base + (alpha × VPR × 100)."""
        from tools.factors.portfolio.cost_models import VolumeBasedSlippage

        model = VolumeBasedSlippage(
            base_slippage_bps=0.5,
            alpha=10.0,
        )

        market_state = make_market_state(daily_volumes={'BTCUSDT': 1_000_000})

        # $10K order with $1M volume = 1% VPR
        # Slippage = 0.5 + (10.0 × 0.01 × 100) = 0.5 + 10 = 10.5 bps
        cost = model.estimate_slippage('BTCUSDT', 10_000, market_state)

        expected = 0.5 + (10.0 * 0.01 * 100)
        assert abs(cost - expected) < 0.001

    def test_volume_based_slippage_scales_linearly(self):
        """VolumeBasedSlippage scales linearly with order size."""
        from tools.factors.portfolio.cost_models import VolumeBasedSlippage

        model = VolumeBasedSlippage(base_slippage_bps=0.5, alpha=10.0)

        market_state = make_market_state(daily_volumes={'BTCUSDT': 1_000_000})

        cost_1x = model.estimate_slippage('BTCUSDT', 10_000, market_state)
        cost_2x = model.estimate_slippage('BTCUSDT', 20_000, market_state)

        # Variable part should double
        # cost_1x = 0.5 + 10 = 10.5
        # cost_2x = 0.5 + 20 = 20.5
        # Ratio: (20.5 - 0.5) / (10.5 - 0.5) = 2.0
        ratio = (cost_2x - 0.5) / (cost_1x - 0.5)
        assert abs(ratio - 2.0) < 0.01

    def test_volume_based_slippage_zero_volume(self):
        """VolumeBasedSlippage handles zero volume."""
        from tools.factors.portfolio.cost_models import VolumeBasedSlippage

        model = VolumeBasedSlippage(base_slippage_bps=0.5)

        market_state = make_market_state(daily_volumes={'BTCUSDT': 0})

        cost = model.estimate_slippage('BTCUSDT', 10_000, market_state)

        # Should return base × 5
        assert cost == 0.5 * 5


class TestAlmgrenChrissImpact:
    """Tests for AlmgrenChrissImpact model."""

    def test_almgren_chriss_permanent_impact(self):
        """AlmgrenChrissImpact computes permanent impact correctly."""
        from tools.factors.portfolio.cost_models import AlmgrenChrissImpact

        model = AlmgrenChrissImpact(
            eta=0.1,
            gamma=0.0,  # No temporary impact for this test
            default_execution_time_hours=1.0,
        )

        order_size = 100_000
        daily_volume = 1_000_000_000

        market_state = make_market_state(daily_volumes={'BTCUSDT': daily_volume})

        impact = model.estimate_impact('BTCUSDT', order_size, market_state)

        # Permanent: 0.1 × (100_000 / 1_000_000_000) × 10000 = 0.1 bps
        expected_permanent = 0.1 * (order_size / daily_volume) * 10000

        assert abs(impact - expected_permanent) < 0.001

    def test_almgren_chriss_temporary_impact(self):
        """AlmgrenChrissImpact computes temporary impact correctly."""
        from tools.factors.portfolio.cost_models import AlmgrenChrissImpact

        model = AlmgrenChrissImpact(
            eta=0.0,  # No permanent impact for this test
            gamma=0.5,
            default_execution_time_hours=1.0,
        )

        order_size = 100_000
        daily_volume = 1_000_000_000

        market_state = make_market_state(daily_volumes={'BTCUSDT': daily_volume})

        impact = model.estimate_impact('BTCUSDT', order_size, market_state)

        # Temporary: 0.5 × (100_000 / 1hr) / (1_000_000_000 / 24hr) × 10000
        execution_rate = order_size / 1.0
        volume_rate = daily_volume / 24
        expected_temporary = 0.5 * (execution_rate / volume_rate) * 10000

        assert abs(impact - expected_temporary) < 0.001

    def test_almgren_chriss_full_impact(self):
        """AlmgrenChrissImpact sums permanent and temporary components."""
        from tools.factors.portfolio.cost_models import AlmgrenChrissImpact

        model = AlmgrenChrissImpact(
            eta=0.1,
            gamma=0.5,
            default_execution_time_hours=1.0,
        )

        order_size = 100_000
        daily_volume = 1_000_000_000

        market_state = make_market_state(daily_volumes={'BTCUSDT': daily_volume})

        impact = model.estimate_impact('BTCUSDT', order_size, market_state)

        # Manual calculation
        vpr = order_size / daily_volume
        permanent = 0.1 * vpr * 10000
        execution_rate = order_size / 1.0
        volume_rate = daily_volume / 24
        temporary = 0.5 * (execution_rate / volume_rate) * 10000
        expected = permanent + temporary

        assert abs(impact - expected) < 0.001

    def test_almgren_chriss_execution_time_effect(self):
        """AlmgrenChrissImpact: faster execution → higher temporary impact."""
        from tools.factors.portfolio.cost_models import AlmgrenChrissImpact

        # Fast execution (0.5 hours)
        model_fast = AlmgrenChrissImpact(
            eta=0.1,
            gamma=0.5,
            default_execution_time_hours=0.5,
        )

        # Slow execution (2 hours)
        model_slow = AlmgrenChrissImpact(
            eta=0.1,
            gamma=0.5,
            default_execution_time_hours=2.0,
        )

        market_state = make_market_state(daily_volumes={'BTCUSDT': 1_000_000_000})

        impact_fast = model_fast.estimate_impact('BTCUSDT', 100_000, market_state)
        impact_slow = model_slow.estimate_impact('BTCUSDT', 100_000, market_state)

        # Faster execution should have higher impact (higher urgency)
        assert impact_fast > impact_slow

    def test_almgren_chriss_zero_volume(self):
        """AlmgrenChrissImpact handles zero volume."""
        from tools.factors.portfolio.cost_models import AlmgrenChrissImpact

        model = AlmgrenChrissImpact()

        market_state = make_market_state(daily_volumes={'BTCUSDT': 0})

        impact = model.estimate_impact('BTCUSDT', 100_000, market_state)

        # Should return prohibitive impact
        assert impact == 100.0
