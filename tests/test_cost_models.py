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
