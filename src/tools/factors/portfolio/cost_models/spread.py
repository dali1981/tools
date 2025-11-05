"""
Spread cost model implementations.
"""
from typing import Dict
from datetime import datetime

from .base import SpreadModel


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
        market_state: Dict,
        timestamp: datetime,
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
        market_state: Dict,
        timestamp: datetime,
    ) -> float:
        """
        Estimate spread based on order size relative to daily volume.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            market_state: Must contain 'daily_volumes' dict mapping symbol to volume
            timestamp: Execution time (unused but required by interface)

        Returns:
            Spread cost in basis points based on VPR tier
        """
        # Get daily volume for symbol
        daily_volumes = market_state.get('daily_volumes', {})
        daily_volume = daily_volumes.get(symbol, float('inf'))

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
