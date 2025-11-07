"""
Pydantic models for cost estimation data structures.
"""
from typing import Dict, Literal
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class Order(BaseModel):
    """
    Represents a single order for cost estimation.

    Attributes:
        symbol: Trading pair (e.g., 'BTCUSDT')
        size_usd: Order size in USD
        side: Order side ('buy' or 'sell')
    """
    model_config = ConfigDict(frozen=True)

    symbol: str = Field(..., description="Trading pair (e.g., 'BTCUSDT')")
    size_usd: float = Field(..., gt=0, description="Order size in USD")
    side: Literal['buy', 'sell'] = Field(..., description="Order side")


class MarketState(BaseModel):
    """
    Market data for cost estimation.

    Attributes:
        daily_volumes: Daily trading volume by symbol (USD)
        prices: Current prices by symbol (USD)
        volatility: Optional volatility by symbol
        timestamp: Market data timestamp
    """
    model_config = ConfigDict(frozen=True)

    daily_volumes: Dict[str, float] = Field(
        default_factory=dict,
        description="Daily trading volume by symbol (USD)"
    )
    prices: Dict[str, float] = Field(
        default_factory=dict,
        description="Current prices by symbol (USD)"
    )
    volatility: Dict[str, float] = Field(
        default_factory=dict,
        description="Volatility by symbol (optional)"
    )
    timestamp: datetime = Field(..., description="Market data timestamp")


class CostBreakdown(BaseModel):
    """
    Transaction cost breakdown.

    Attributes:
        total_cost_bps: Total one-way cost in basis points
        spread_cost_bps: Spread component in basis points
        slippage_cost_bps: Slippage component in basis points
        impact_cost_bps: Market impact component in basis points
        per_order_costs: Costs by symbol in basis points
    """
    model_config = ConfigDict(frozen=True)

    total_cost_bps: float = Field(..., ge=0, description="Total one-way cost in basis points")
    spread_cost_bps: float = Field(..., ge=0, description="Spread component in basis points")
    slippage_cost_bps: float = Field(..., ge=0, description="Slippage component in basis points")
    impact_cost_bps: float = Field(..., ge=0, description="Market impact component in basis points")
    per_order_costs: Dict[str, float] = Field(
        default_factory=dict,
        description="Costs by symbol in basis points"
    )
