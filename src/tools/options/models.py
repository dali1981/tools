"""
Core data models for options trading.

This module provides the fundamental data structures for representing:
- Options legs and multi-leg positions
- Greeks (delta, gamma, vega, theta, rho)
- Trading signals for options strategies
- Position types (calendar spreads, verticals, etc.)
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import List, Optional, Dict, Any, Literal
from enum import Enum


class PositionType(Enum):
    """Types of multi-leg options positions."""

    CALENDAR_SPREAD = "calendar_spread"
    VERTICAL_SPREAD = "vertical_spread"
    IRON_CONDOR = "iron_condor"
    BUTTERFLY = "butterfly"
    NAKED_OPTION = "naked_option"
    STRADDLE = "straddle"
    STRANGLE = "strangle"


class SignalType(Enum):
    """Options trading signal types."""

    ENTER_SPREAD = "enter_spread"
    EXIT_POSITION = "exit_position"
    ADJUST_POSITION = "adjust_position"


@dataclass
class Leg:
    """
    Single leg of a multi-leg options position.

    Attributes:
        instrument: Option identifier (e.g., "AAPL-250117-150-C")
        side: Trade direction ("BUY" or "SELL")
        quantity: Number of contracts
        entry_price: Execution price per contract
        entry_timestamp: When the leg was entered
        commission: Commission paid for this leg
    """

    instrument: str
    side: Literal["BUY", "SELL"]
    quantity: Decimal
    entry_price: Decimal
    entry_timestamp: datetime
    commission: Decimal = Decimal("0.0")

    def current_pnl(self, current_price: float) -> float:
        """
        Calculate profit/loss for this leg.

        Args:
            current_price: Current market price

        Returns:
            P&L in dollars (positive = profit, negative = loss)
        """
        price_delta = current_price - float(self.entry_price)
        pnl = price_delta * float(self.quantity)

        # Invert for short positions
        return pnl if self.side == "BUY" else -pnl

    @property
    def entry_cost(self) -> Decimal:
        """Calculate total entry cost including commission."""
        return (self.entry_price * self.quantity) + self.commission


@dataclass
class Greeks:
    """
    Options Greeks snapshot.

    The Greeks measure different dimensions of risk in an options position:
    - Delta: Sensitivity to underlying price changes
    - Gamma: Sensitivity of delta to underlying price changes
    - Vega: Sensitivity to volatility changes
    - Theta: Time decay (daily P&L from passage of time)
    - Rho: Sensitivity to interest rate changes
    - IV: Implied volatility

    Attributes:
        delta: Price sensitivity (0-1 for calls, -1-0 for puts)
        gamma: Rate of delta change
        vega: Volatility sensitivity ($ change per 1% IV change)
        theta: Time decay ($ change per day)
        rho: Interest rate sensitivity
        iv: Implied volatility (annualized)
        timestamp: When these Greeks were calculated
    """

    delta: float
    gamma: float
    vega: float
    theta: float
    rho: float
    iv: float
    timestamp: datetime

    def __add__(self, other: "Greeks") -> "Greeks":
        """
        Add Greeks together (for portfolio aggregation).

        Args:
            other: Greeks to add

        Returns:
            Aggregated Greeks
        """
        return Greeks(
            delta=self.delta + other.delta,
            gamma=self.gamma + other.gamma,
            vega=self.vega + other.vega,
            theta=self.theta + other.theta,
            rho=self.rho + other.rho,
            iv=(self.iv + other.iv) / 2.0,  # Average IV
            timestamp=max(self.timestamp, other.timestamp),
        )

    def __mul__(self, scalar: float) -> "Greeks":
        """
        Scale Greeks by a multiplier.

        Args:
            scalar: Multiplier (e.g., quantity, or -1 for short)

        Returns:
            Scaled Greeks
        """
        return Greeks(
            delta=self.delta * scalar,
            gamma=self.gamma * scalar,
            vega=self.vega * scalar,
            theta=self.theta * scalar,
            rho=self.rho * scalar,
            iv=self.iv,  # IV doesn't scale
            timestamp=self.timestamp,
        )

    @classmethod
    def zero(cls) -> "Greeks":
        """Create zero Greeks (for initialization)."""
        return cls(
            delta=0.0,
            gamma=0.0,
            vega=0.0,
            theta=0.0,
            rho=0.0,
            iv=0.0,
            timestamp=datetime.now(),
        )


@dataclass
class Position:
    """
    Multi-leg options position with Greeks tracking.

    A position represents a complete trade that may consist of multiple
    option legs (e.g., calendar spread = sell front + buy back).

    Attributes:
        position_id: Unique identifier
        legs: List of option legs in this position
        entry_greeks: Greeks at position entry
        current_greeks: Current Greeks (updated during backtest)
        expiration: Earliest expiration date of all legs
        position_type: Type of spread/strategy
        entry_cost: Total debit/credit at entry
        metadata: Additional strategy-specific data
    """

    position_id: str
    legs: List[Leg]
    entry_greeks: Greeks
    current_greeks: Optional[Greeks] = None
    expiration: datetime = field(default_factory=datetime.now)
    position_type: PositionType = PositionType.NAKED_OPTION
    entry_cost: Decimal = Decimal("0.0")
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        """Calculate derived fields after initialization."""
        # Calculate total entry cost if not provided
        if self.entry_cost == Decimal("0.0"):
            self.entry_cost = sum(
                (leg.entry_price * leg.quantity + leg.commission)
                * (1 if leg.side == "BUY" else -1)
                for leg in self.legs
            )

    def mark_to_market(
        self,
        prices: Dict[str, float],
        greeks: Optional[Dict[str, Greeks]] = None,
    ) -> float:
        """
        Calculate current position P&L.

        Args:
            prices: Current market prices for each instrument
            greeks: Current Greeks for each instrument (optional)

        Returns:
            Current unrealized P&L in dollars
        """
        total_pnl = Decimal("0.0")

        for leg in self.legs:
            if leg.instrument not in prices:
                continue

            current_price = prices[leg.instrument]
            leg_pnl = leg.current_pnl(current_price)
            total_pnl += Decimal(str(leg_pnl))

        return float(total_pnl)

    def update_greeks(self, greeks: Dict[str, Greeks]) -> None:
        """
        Update position Greeks from current leg Greeks.

        Args:
            greeks: Current Greeks for each instrument
        """
        if not greeks:
            self.current_greeks = Greeks.zero()
            return

        # Aggregate Greeks across all legs
        total_greeks = Greeks.zero()

        for leg in self.legs:
            if leg.instrument not in greeks:
                continue

            leg_greeks = greeks[leg.instrument]

            # Scale by quantity and direction (buy = +1, sell = -1)
            multiplier = float(leg.quantity) * (1.0 if leg.side == "BUY" else -1.0)
            scaled_greeks = leg_greeks * multiplier

            total_greeks = total_greeks + scaled_greeks

        self.current_greeks = total_greeks

    def days_to_expiry(self, current_date: datetime) -> int:
        """
        Calculate days until position expiration.

        Args:
            current_date: Current date

        Returns:
            Days until expiration (negative if expired)
        """
        return (self.expiration.date() - current_date.date()).days

    @property
    def is_expired(self) -> bool:
        """Check if position has expired."""
        return self.expiration < datetime.now()

    @property
    def underlying_symbol(self) -> Optional[str]:
        """Extract underlying symbol from first leg."""
        if not self.legs:
            return None

        # Parse instrument format: "AAPL-250117-150-C"
        parts = self.legs[0].instrument.split("-")
        return parts[0] if parts else None

    def __repr__(self) -> str:
        """Human-readable representation."""
        dte = self.days_to_expiry(datetime.now())
        return (
            f"Position({self.position_id}, "
            f"type={self.position_type.value}, "
            f"legs={len(self.legs)}, "
            f"dte={dte}, "
            f"cost={float(self.entry_cost):.2f})"
        )


@dataclass
class Signal:
    """
    Options strategy signal.

    A signal represents a trading action that should be taken,
    such as entering a new spread or closing a position.

    Attributes:
        signal_type: Type of signal (enter, exit, adjust)
        spread_type: Type of spread if entering new position
        legs: Option legs to execute
        greeks_filter: Optional Greeks constraints for entry
        metadata: Additional signal metadata
    """

    signal_type: SignalType
    spread_type: Optional[PositionType]
    legs: List[Leg]
    greeks_filter: Optional[Dict[str, tuple[float, float]]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def total_cost(self) -> Decimal:
        """Calculate total signal cost (debit/credit)."""
        return sum(
            leg.entry_cost * (1 if leg.side == "BUY" else -1)
            for leg in self.legs
        )

    @property
    def is_debit_spread(self) -> bool:
        """Check if this is a debit spread (pays premium)."""
        return self.total_cost > 0

    @property
    def is_credit_spread(self) -> bool:
        """Check if this is a credit spread (receives premium)."""
        return self.total_cost < 0

    def __repr__(self) -> str:
        """Human-readable representation."""
        cost = float(self.total_cost)
        cost_str = f"debit ${abs(cost):.2f}" if cost > 0 else f"credit ${abs(cost):.2f}"
        return (
            f"Signal({self.signal_type.value}, "
            f"spread={self.spread_type.value if self.spread_type else 'None'}, "
            f"legs={len(self.legs)}, "
            f"{cost_str})"
        )
