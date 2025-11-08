"""
Transaction cost models for portfolio backtesting.

This module provides a pluggable, object-based architecture for modeling
transaction costs in backtests. Components can be composed to model:
- Bid-ask spreads (constant, tiered, calibrated)
- Slippage (constant, volume-based)
- Market impact (Kyle's lambda, linear, Almgren-Chriss)

Architecture:
    - SpreadModel: Bid-ask spread costs
    - SlippageModel: Execution slippage
    - MarketImpactModel: Market impact from order size
    - TransactionCostModel: Composes all components

Example:
    from tools.trading_cost import (
        TransactionCostModel,
        TieredSpread,
        KyleLambdaImpact,
    )

    # Compose cost model
    cost_model = TransactionCostModel(
        spread=TieredSpread(
            small_order_bps=0.5,
            medium_order_bps=2.5,
            large_order_bps=9.0,
        ),
        market_impact=KyleLambdaImpact(
            lambda_params={'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045},
        ),
        slippage=None,  # No slippage
    )

    # Estimate costs
    orders = [{'symbol': 'BTCUSDT', 'size_usd': 10_000, 'side': 'buy'}]
    market_state = {
        'daily_volumes': {'BTCUSDT': 1_000_000_000},
        'prices': {'BTCUSDT': 50000},
    }

    result = cost_model.estimate_cost(orders, market_state, datetime.now())
    # {'total_cost_bps': 3.2, 'spread_cost_bps': 2.5, 'impact_cost_bps': 0.7, ...}
"""

# Pydantic types
from .types import (
    Order,
    MarketState,
    CostBreakdown,
)

# Base abstractions
from .base import (
    SpreadModel,
    SlippageModel,
    MarketImpactModel,
)

# Spread implementations
from .spread import (
    ConstantSpread,
    TieredSpread,
    CustomSpread,
    PiecewiseSpread,
)

# Backward compatibility alias (deprecated)
EffectiveSpread = CustomSpread

# Slippage implementations
from .slippage import (
    ConstantSlippage,
    VolumeBasedSlippage,
)

# Impact implementations
from .impact import (
    KyleLambdaImpact,
    LinearImpact,
    AlmgrenChrissImpact,
)

# Composition
from .transaction import (
    TransactionCostModel,
)

# Unified interface (recommended)
from .unified import (
    TradingCosts,
)

__all__ = [
    # Types
    'Order',
    'MarketState',
    'CostBreakdown',
    # Base classes
    'SpreadModel',
    'SlippageModel',
    'MarketImpactModel',
    # Spread models
    'ConstantSpread',
    'TieredSpread',
    'CustomSpread',
    'EffectiveSpread',  # Backward compatibility (deprecated, use CustomSpread)
    'PiecewiseSpread',
    # Slippage models
    'ConstantSlippage',
    'VolumeBasedSlippage',
    # Impact models
    'KyleLambdaImpact',
    'LinearImpact',
    'AlmgrenChrissImpact',
    # Composition (legacy)
    'TransactionCostModel',
    # Unified interface (recommended)
    'TradingCosts',
]
