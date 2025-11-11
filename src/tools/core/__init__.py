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
    Positions,
    PositionStats,
    PortfolioStats,
    ReturnMetrics,
    RiskMetrics,
    DrawdownMetrics,
    LiveTransactionMetrics,
    LivePerformanceMetrics,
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
    # Portfolio state and stats models
    "Positions",
    "PositionStats",
    "PortfolioStats",
    # Shared metrics models (used by both live and backtest)
    "ReturnMetrics",
    "RiskMetrics",
    "DrawdownMetrics",
    "LiveTransactionMetrics",
    "LivePerformanceMetrics",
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
