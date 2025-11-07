"""Order and execution result models."""

from pydantic import BaseModel, Field, ConfigDict
from datetime import datetime
from typing import Literal, Union

from tools.orders.types import OrderSide, OrderType, OrderStatus


# ============================================================================
# Order Type Hierarchy (Discriminated Union)
# ============================================================================

class BaseOrder(BaseModel):
    """
    Base class for all order types.

    Orders are immutable (frozen) to prevent accidental modifications.
    Use discriminated union pattern for type-safe order handling.
    """
    model_config = ConfigDict(frozen=True)

    symbol: str
    side: OrderSide
    quantity: float = Field(gt=0, description="Order quantity (must be positive)")

    @property
    def order_type(self) -> OrderType:
        """Return the order type (implemented by subclasses)."""
        raise NotImplementedError


class MarketOrder(BaseOrder):
    """
    Market order - executes immediately at current market price.

    No price specification needed. Order fills at best available price.
    """
    order_type_discriminator: Literal["MARKET"] = "MARKET"

    @property
    def order_type(self) -> OrderType:
        return OrderType.MARKET


class LimitOrder(BaseOrder):
    """
    Limit order - executes at specified price or better.

    For BUY: Executes at limit price or lower
    For SELL: Executes at limit price or higher
    """
    order_type_discriminator: Literal["LIMIT"] = "LIMIT"
    price: float = Field(gt=0, description="Limit price")
    time_in_force: Literal["GTC", "IOC", "FOK"] = Field(
        default="GTC",
        description="Time in force: GTC (Good Till Cancel), IOC (Immediate or Cancel), FOK (Fill or Kill)"
    )

    @property
    def order_type(self) -> OrderType:
        return OrderType.LIMIT


class StopLossOrder(BaseOrder):
    """
    Stop loss order - triggers market order when stop price reached.

    Used to limit losses. When market price hits stop_price,
    a market order is triggered.
    """
    order_type_discriminator: Literal["STOP_LOSS"] = "STOP_LOSS"
    stop_price: float = Field(gt=0, description="Stop trigger price")

    @property
    def order_type(self) -> OrderType:
        return OrderType.STOP_LOSS


class StopLossLimitOrder(BaseOrder):
    """
    Stop loss limit order - triggers limit order when stop price reached.

    When market price hits stop_price, a limit order at 'price' is placed.
    Provides price protection after stop is triggered.
    """
    order_type_discriminator: Literal["STOP_LOSS_LIMIT"] = "STOP_LOSS_LIMIT"
    price: float = Field(gt=0, description="Limit price after stop triggered")
    stop_price: float = Field(gt=0, description="Stop trigger price")
    time_in_force: Literal["GTC", "IOC", "FOK"] = "GTC"

    @property
    def order_type(self) -> OrderType:
        return OrderType.STOP_LOSS_LIMIT


# Discriminated union for type-safe order handling
Order = Union[MarketOrder, LimitOrder, StopLossOrder, StopLossLimitOrder]


# ============================================================================
# Execution Result
# ============================================================================

class ExecutionResult(BaseModel):
    """
    Result of order execution (immutable).

    Contains all details from exchange API response with type-safe enums.
    """
    model_config = ConfigDict(frozen=True)

    order_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    status: OrderStatus
    filled_quantity: float
    average_price: float = Field(description="Average fill price across all fills")
    commission: float
    commission_asset: str = Field(default="USDT", description="Commission currency")
    timestamp: datetime

    # Optional fields for partial fills
    total_quantity: float | None = Field(default=None, description="Original order quantity")
    remaining_quantity: float | None = Field(default=None, description="Unfilled quantity")

    @property
    def is_filled(self) -> bool:
        """Check if order is completely filled."""
        return self.status == OrderStatus.FILLED

    @property
    def is_partial(self) -> bool:
        """Check if order is partially filled."""
        return self.status == OrderStatus.PARTIALLY_FILLED

    @property
    def fill_percentage(self) -> float:
        """Calculate fill percentage (0-100)."""
        if self.total_quantity and self.total_quantity > 0:
            return (self.filled_quantity / self.total_quantity) * 100
        return 100.0 if self.filled_quantity > 0 else 0.0
