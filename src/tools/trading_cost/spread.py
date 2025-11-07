"""
Spread cost model implementations.
"""
from typing import Dict
from tools.trading_cost.base import SpreadModel
from tools.trading_cost.types import MarketState


class ConstantSpread(SpreadModel):
    """
    Fixed spread for all orders.

    Simplest model - same spread regardless of order size or market conditions.
    Useful for quick analysis or when liquidity is abundant.

    Example:
        model = ConstantSpread(spread_bps=2.5)
        cost = model.estimate_spread('BTCUSDT', 10_000, {}, datetime.now())
        # Returns: 2.5 bps for any order size
    """

    def __init__(self, spread_bps: float):
        """
        Initialize with fixed spread.

        Args:
            spread_bps: Fixed spread in basis points
        """
        self.spread_bps = spread_bps

    def estimate_spread(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: MarketState,
    ) -> float:
        """Return fixed spread cost."""
        return self.spread_bps


class TieredSpread(SpreadModel):
    """
    Size-dependent spread based on VPR (Volume Participation Rate) thresholds.

    Rationale: Spreads widen for large orders as you need to walk through
    multiple order book levels or cross to aggressive takers.

    Calibrated from SPREAD_COMPARISON_FINDINGS.md:
    - Small orders (<1% daily vol): 0.5 bps (passive fills likely)
    - Medium orders (1-10% daily vol): 2.5 bps (median effective spread)
    - Large orders (>10% daily vol): 9.0 bps (p95 effective spread)

    Example:
        model = TieredSpread(
            small_order_bps=0.5,
            medium_order_bps=2.5,
            large_order_bps=9.0,
        )

        # $5K order with $1M daily volume = 0.5% VPR → 0.5 bps
        cost = model.estimate_spread('BTCUSDT', 5_000, {'daily_volumes': {'BTCUSDT': 1_000_000}}, datetime.now())
    """

    def __init__(
        self,
        small_order_bps: float = 0.5,
        medium_order_bps: float = 2.5,
        large_order_bps: float = 9.0,
        small_threshold: float = 0.01,   # 1% of daily volume
        medium_threshold: float = 0.10,  # 10% of daily volume
    ):
        """
        Initialize tiered spread model.

        Args:
            small_order_bps: Spread for orders < small_threshold
            medium_order_bps: Spread for orders between thresholds
            large_order_bps: Spread for orders > medium_threshold
            small_threshold: VPR threshold for small orders (default: 1%)
            medium_threshold: VPR threshold for medium orders (default: 10%)
        """
        self.small_order_bps = small_order_bps
        self.medium_order_bps = medium_order_bps
        self.large_order_bps = large_order_bps
        self.small_threshold = small_threshold
        self.medium_threshold = medium_threshold

    def estimate_spread(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: MarketState,
    ) -> float:
        """
        Estimate spread based on order size relative to daily volume.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            market_state: Market state with daily volumes

        Returns:
            Spread cost in basis points based on VPR tier
        """
        # Get daily volume for symbol
        daily_volume = market_state.daily_volumes.get(symbol, float('inf'))

        # Handle edge cases
        if daily_volume == 0:
            # No liquidity - use worst case (large order spread)
            return self.large_order_bps

        # Calculate VPR (Volume Participation Rate)
        vpr = order_size_usd / daily_volume

        # Return appropriate tier
        if vpr < self.small_threshold:
            return self.small_order_bps
        elif vpr < self.medium_threshold:
            return self.medium_order_bps
        else:
            return self.large_order_bps


class CustomSpread(SpreadModel):
    """
    Custom one-way spread costs for each symbol.

    Stores pre-calibrated one-way spread costs. Can be derived from:
    - Effective spread analysis (divide round-trip by 2)
    - Exchange fee schedules
    - Historical execution analysis
    - Manual calibration

    Note: This stores ONE-WAY costs (the cost of crossing the spread once).
    If calibrating from effective spread analysis (round-trip), divide by 2.

    Example:
        # From notebook 14 effective spread calibration (500K trades)
        # Effective spreads (round-trip): BTC=2.22 bps, ETH=5.04 bps
        # One-way costs (for backtesting): divide by 2
        spreads_oneway = {
            'BTCUSDT': 1.11,  # One-way cost (2.22 / 2)
            'ETHUSDT': 2.52,  # One-way cost (5.04 / 2)
        }
        model = CustomSpread(spreads_oneway_bps=spreads_oneway, default_spread_bps=2.5)

        cost = model.estimate_spread('BTCUSDT', 10_000, market_state)
        # Returns: 1.11 bps (one-way cost)

        cost = model.estimate_spread('SOLUSDT', 10_000, market_state)
        # Returns: 2.5 bps (default for unknown symbols)
    """

    def __init__(
        self,
        spreads_oneway_bps: Dict[str, float],
        default_spread_bps: float = 2.5,
    ):
        """
        Initialize with calibrated one-way spread costs.

        Args:
            spreads_oneway_bps: Dict mapping symbol to one-way spread cost (bps)
            default_spread_bps: Fallback one-way cost for unknown symbols
        """
        self.spreads_oneway_bps = spreads_oneway_bps
        self.default_spread_bps = default_spread_bps

    def estimate_spread(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: MarketState,
    ) -> float:
        """
        Return calibrated one-way spread cost for symbol.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD (not used, but kept for interface)
            market_state: Market state (not used, but kept for interface)

        Returns:
            One-way spread cost in basis points
        """
        return self.spreads_oneway_bps.get(symbol, self.default_spread_bps)


class PiecewiseSpread(SpreadModel):
    """
    Custom piecewise function for spreads based on VPR ranges.

    Most flexible option for research - allows arbitrary spread function.
    Define spread for any number of VPR ranges.

    Example:
        # Fine-grained spread model
        breakpoints = {
            (0.0, 0.001): 0.3,       # <0.1%: 0.3 bps (ultra small)
            (0.001, 0.01): 0.5,      # 0.1-1%: 0.5 bps (small)
            (0.01, 0.05): 2.0,       # 1-5%: 2 bps (medium-small)
            (0.05, 0.10): 5.0,       # 5-10%: 5 bps (medium)
            (0.10, float('inf')): 15.0,  # >10%: 15 bps (large)
        }
        model = PiecewiseSpread(breakpoints, default_spread_bps=10.0)

        # $500 order with $1M volume = 0.05% VPR → 0.5 bps
        cost = model.estimate_spread('BTCUSDT', 500, market_state)
    """

    def __init__(
        self,
        breakpoints: Dict[tuple[float, float], float],
        default_spread_bps: float = 10.0,
    ):
        """
        Initialize with piecewise breakpoints.

        Args:
            breakpoints: Dict mapping (vpr_min, vpr_max) to spread_bps
            default_spread_bps: Fallback if no breakpoint matches

        Note:
            Breakpoints should be non-overlapping and cover desired ranges.
            Use float('inf') for unbounded upper ranges.
        """
        self.breakpoints = breakpoints
        self.default_spread_bps = default_spread_bps

    def estimate_spread(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: MarketState,
    ) -> float:
        """
        Return spread based on VPR range.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            market_state: Market state with daily volumes

        Returns:
            Spread cost in basis points based on matching VPR range
        """
        # Get daily volume for symbol
        daily_volume = market_state.daily_volumes.get(symbol, float('inf'))

        # Handle zero volume
        if daily_volume == 0:
            return self.default_spread_bps

        # Calculate VPR
        vpr = order_size_usd / daily_volume

        # Find matching breakpoint
        for (vpr_min, vpr_max), spread_bps in self.breakpoints.items():
            if vpr_min <= vpr < vpr_max:
                return spread_bps

        # No match - return default
        return self.default_spread_bps
