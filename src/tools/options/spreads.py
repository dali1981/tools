"""
Spread construction utilities for options trading.

This module provides tools to construct multi-leg option spreads from
option chains, including:
- Calendar spreads (horizontal time spreads)
- Vertical spreads (bull/bear call/put spreads)
- Other complex spreads

Key classes:
- OptionContract: Single option from chain
- OptionChain: Complete option chain snapshot
- SpreadConstructor: Build spreads from chains
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional, Literal, Dict
from decimal import Decimal

from .models import Signal, Leg, SignalType, PositionType


@dataclass
class OptionContract:
    """
    Single option contract from an option chain.

    Attributes:
        instrument: Unique identifier (e.g., "AAPL-250117-150-C")
        underlying: Underlying symbol
        expiry: Expiration date
        strike: Strike price
        right: 'C' for call, 'P' for put
        bid: Bid price
        ask: Ask price
        mid: Mid price (bid + ask) / 2
        volume: Trading volume
        open_interest: Open interest
        last: Last traded price
    """

    instrument: str
    underlying: str
    expiry: datetime
    strike: float
    right: str  # 'C' or 'P'
    bid: float
    ask: float
    mid: float
    volume: int = 0
    open_interest: int = 0
    last: Optional[float] = None

    @property
    def dte(self) -> int:
        """Days to expiration."""
        return (self.expiry.date() - datetime.now().date()).days

    @property
    def bid_ask_spread(self) -> float:
        """Bid-ask spread in dollars."""
        return self.ask - self.bid

    @property
    def bid_ask_spread_pct(self) -> float:
        """Bid-ask spread as percentage of mid."""
        if self.mid == 0:
            return 0.0
        return (self.ask - self.bid) / self.mid

    def __repr__(self) -> str:
        """Human-readable representation."""
        return (
            f"OptionContract({self.instrument}, "
            f"strike={self.strike}, dte={self.dte}, "
            f"mid={self.mid:.2f})"
        )


@dataclass
class OptionChain:
    """
    Complete option chain snapshot for an underlying.

    Attributes:
        underlying: Underlying symbol
        timestamp: When chain was captured
        contracts: List of all available option contracts
        spot_price: Current underlying price (optional)
    """

    underlying: str
    timestamp: datetime
    contracts: List[OptionContract]
    spot_price: Optional[float] = None

    def filter_by_expiry(self, expiry: datetime) -> List[OptionContract]:
        """
        Get all contracts for a specific expiration.

        Args:
            expiry: Expiration date

        Returns:
            List of contracts expiring on that date
        """
        return [c for c in self.contracts if c.expiry.date() == expiry.date()]

    def filter_by_strike(self, strike: float) -> List[OptionContract]:
        """
        Get all contracts for a specific strike.

        Args:
            strike: Strike price

        Returns:
            List of contracts at that strike
        """
        return [c for c in self.contracts if c.strike == strike]

    def filter_by_dte_range(self, min_dte: int, max_dte: int) -> List[OptionContract]:
        """
        Get contracts within DTE range.

        Args:
            min_dte: Minimum days to expiration
            max_dte: Maximum days to expiration

        Returns:
            List of contracts in range
        """
        return [
            c for c in self.contracts
            if min_dte <= c.dte <= max_dte
        ]

    def get_available_expiries(self) -> List[datetime]:
        """Get unique expiration dates, sorted."""
        expiries = list(set(c.expiry for c in self.contracts))
        return sorted(expiries)

    def get_available_strikes(self, expiry: Optional[datetime] = None) -> List[float]:
        """
        Get available strikes, optionally filtered by expiry.

        Args:
            expiry: Optional expiration to filter by

        Returns:
            Sorted list of unique strikes
        """
        if expiry:
            contracts = self.filter_by_expiry(expiry)
        else:
            contracts = self.contracts

        strikes = list(set(c.strike for c in contracts))
        return sorted(strikes)

    def find_contract(
        self,
        expiry: datetime,
        strike: float,
        right: str,
    ) -> Optional[OptionContract]:
        """
        Find specific contract by parameters.

        Args:
            expiry: Expiration date
            strike: Strike price
            right: 'C' or 'P'

        Returns:
            Matching contract or None
        """
        for contract in self.contracts:
            if (contract.expiry.date() == expiry.date() and
                contract.strike == strike and
                contract.right.upper() == right.upper()):
                return contract
        return None

    def __len__(self) -> int:
        """Number of contracts in chain."""
        return len(self.contracts)

    def __repr__(self) -> str:
        """Human-readable representation."""
        expiries = self.get_available_expiries()
        return (
            f"OptionChain({self.underlying}, "
            f"timestamp={self.timestamp.date()}, "
            f"contracts={len(self.contracts)}, "
            f"expiries={len(expiries)})"
        )


class SpreadConstructor:
    """
    Build multi-leg option spreads from option chains.

    This class provides methods to construct various spread types:
    - Calendar spreads (time spreads)
    - Vertical spreads (price spreads)
    - Complex spreads (iron condors, butterflies, etc.)
    """

    def build_calendar_spread(
        self,
        underlying: str,
        spot_price: float,
        option_chain: OptionChain,
        front_dte: int = 14,
        back_dte: int = 42,
        strike_selection: Literal["ATM", "DELTA", "FIXED"] = "ATM",
        target_delta: Optional[float] = None,
        fixed_strike: Optional[float] = None,
        option_type: str = "C",
    ) -> Optional[Signal]:
        """
        Construct a calendar spread (sell front month, buy back month).

        A calendar spread profits from time decay and volatility changes
        when the underlying stays near the strike price.

        Args:
            underlying: Underlying symbol
            spot_price: Current underlying price
            option_chain: Available option contracts
            front_dte: Target DTE for front month (short leg)
            back_dte: Target DTE for back month (long leg)
            strike_selection: How to select strike ("ATM", "DELTA", "FIXED")
            target_delta: Target delta if using DELTA selection
            fixed_strike: Specific strike if using FIXED selection
            option_type: 'C' for calls, 'P' for puts

        Returns:
            Signal with spread legs, or None if spread cannot be constructed

        Example:
            >>> constructor = SpreadConstructor()
            >>> signal = constructor.build_calendar_spread(
            ...     underlying="AAPL",
            ...     spot_price=150.0,
            ...     option_chain=chain,
            ...     front_dte=14,
            ...     back_dte=42,
            ...     strike_selection="ATM",
            ...     option_type="C"
            ... )
        """
        # Find suitable expirations
        front_expiry = self._find_expiry_near_dte(option_chain, front_dte)
        back_expiry = self._find_expiry_near_dte(option_chain, back_dte)

        if not front_expiry or not back_expiry:
            return None

        if back_expiry <= front_expiry:
            return None  # Back must be later than front

        # Select strike
        if strike_selection == "ATM":
            strike = self._find_atm_strike(option_chain, spot_price, front_expiry)
        elif strike_selection == "DELTA":
            if target_delta is None:
                raise ValueError("target_delta required for DELTA strike selection")
            strike = fixed_strike  # TODO: Implement delta-based strike selection
        elif strike_selection == "FIXED":
            if fixed_strike is None:
                raise ValueError("fixed_strike required for FIXED strike selection")
            strike = fixed_strike
        else:
            raise ValueError(f"Unknown strike_selection: {strike_selection}")

        if strike is None:
            return None

        # Find contracts
        front_contract = option_chain.find_contract(front_expiry, strike, option_type)
        back_contract = option_chain.find_contract(back_expiry, strike, option_type)

        if not front_contract or not back_contract:
            return None

        # Ensure back contract is more expensive (sanity check)
        if back_contract.mid <= front_contract.mid:
            return None

        # Build signal
        legs = [
            Leg(
                instrument=front_contract.instrument,
                side="SELL",
                quantity=Decimal("1"),
                entry_price=Decimal(str(front_contract.mid)),
                entry_timestamp=option_chain.timestamp,
                commission=Decimal("0.65"),  # Typical option commission
            ),
            Leg(
                instrument=back_contract.instrument,
                side="BUY",
                quantity=Decimal("1"),
                entry_price=Decimal(str(back_contract.mid)),
                entry_timestamp=option_chain.timestamp,
                commission=Decimal("0.65"),
            ),
        ]

        return Signal(
            signal_type=SignalType.ENTER_SPREAD,
            spread_type=PositionType.CALENDAR_SPREAD,
            legs=legs,
            metadata={
                "underlying": underlying,
                "spot_price": spot_price,
                "strike": strike,
                "front_dte": front_contract.dte,
                "back_dte": back_contract.dte,
                "front_expiry": front_expiry.isoformat(),
                "back_expiry": back_expiry.isoformat(),
                "option_type": option_type,
                "debit": float(back_contract.mid - front_contract.mid),
            },
        )

    def build_vertical_spread(
        self,
        underlying: str,
        spot_price: float,
        option_chain: OptionChain,
        expiry: datetime,
        long_strike: float,
        short_strike: float,
        option_type: str = "C",
    ) -> Optional[Signal]:
        """
        Construct a vertical spread (same expiry, different strikes).

        Args:
            underlying: Underlying symbol
            spot_price: Current underlying price
            option_chain: Available option contracts
            expiry: Expiration date for both legs
            long_strike: Strike to buy
            short_strike: Strike to sell
            option_type: 'C' for calls, 'P' for puts

        Returns:
            Signal with spread legs, or None if spread cannot be constructed
        """
        # Find contracts
        long_contract = option_chain.find_contract(expiry, long_strike, option_type)
        short_contract = option_chain.find_contract(expiry, short_strike, option_type)

        if not long_contract or not short_contract:
            return None

        # Build signal
        legs = [
            Leg(
                instrument=long_contract.instrument,
                side="BUY",
                quantity=Decimal("1"),
                entry_price=Decimal(str(long_contract.mid)),
                entry_timestamp=option_chain.timestamp,
                commission=Decimal("0.65"),
            ),
            Leg(
                instrument=short_contract.instrument,
                side="SELL",
                quantity=Decimal("1"),
                entry_price=Decimal(str(short_contract.mid)),
                entry_timestamp=option_chain.timestamp,
                commission=Decimal("0.65"),
            ),
        ]

        # Determine spread type
        debit = long_contract.mid - short_contract.mid

        return Signal(
            signal_type=SignalType.ENTER_SPREAD,
            spread_type=PositionType.VERTICAL_SPREAD,
            legs=legs,
            metadata={
                "underlying": underlying,
                "spot_price": spot_price,
                "long_strike": long_strike,
                "short_strike": short_strike,
                "expiry": expiry.isoformat(),
                "option_type": option_type,
                "debit": debit,
                "spread_width": abs(long_strike - short_strike),
            },
        )

    def _find_atm_strike(
        self,
        chain: OptionChain,
        spot: float,
        expiry: datetime,
    ) -> Optional[float]:
        """
        Find at-the-money strike closest to spot price.

        Args:
            chain: Option chain
            spot: Current underlying price
            expiry: Expiration to search

        Returns:
            ATM strike or None
        """
        contracts = chain.filter_by_expiry(expiry)
        if not contracts:
            return None

        # Find strike closest to spot
        return min(contracts, key=lambda c: abs(c.strike - spot)).strike

    def _find_expiry_near_dte(
        self,
        chain: OptionChain,
        target_dte: int,
    ) -> Optional[datetime]:
        """
        Find expiration closest to target DTE.

        Args:
            chain: Option chain
            target_dte: Target days to expiration

        Returns:
            Expiration date or None
        """
        expiries = chain.get_available_expiries()

        if not expiries:
            return None

        # Calculate DTE for each expiry
        current_date = chain.timestamp.date()
        expiry_dtes = [
            (exp, (exp.date() - current_date).days)
            for exp in expiries
        ]

        # Find closest to target
        return min(expiry_dtes, key=lambda x: abs(x[1] - target_dte))[0]

    def _find_strike_by_delta(
        self,
        chain: OptionChain,
        spot: float,
        expiry: datetime,
        target_delta: float,
        option_type: str,
    ) -> Optional[float]:
        """
        Find strike with delta closest to target.

        Note: This requires Greeks to be pre-calculated for contracts.
        Not implemented yet - returns ATM as fallback.

        Args:
            chain: Option chain
            spot: Current underlying price
            expiry: Expiration
            target_delta: Target delta (0.0 - 1.0)
            option_type: 'C' or 'P'

        Returns:
            Strike or None
        """
        # TODO: Implement delta-based strike selection
        # For now, fallback to ATM
        return self._find_atm_strike(chain, spot, expiry)
