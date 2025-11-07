"""Core shared models and utilities.

This module contains cross-cutting models used by strategies, factors, and risk modules.
Order-related types have been moved to tools.orders module.
"""

from .models import (
    StrategySignal,
    StrategyResult,
    PortfolioWeights,
    RiskConstraints,
    IterationMetrics,
)

# Re-export from orders for backward compatibility
from tools.orders import (
    Order,
    MarketOrder,
    LimitOrder,
    StopLossOrder,
    StopLossLimitOrder,
    ExecutionResult,
    OrderSide,
    OrderType,
    OrderStatus,
    PositionSide,
)

__all__ = [
    # Core strategy/portfolio/risk models
    "StrategySignal",
    "StrategyResult",
    "PortfolioWeights",
    "RiskConstraints",
    "IterationMetrics",
    # Order types (re-exported from tools.orders)
    "Order",
    "MarketOrder",
    "LimitOrder",
    "StopLossOrder",
    "StopLossLimitOrder",
    "ExecutionResult",
    "OrderSide",
    "OrderType",
    "OrderStatus",
    "PositionSide",
]
