"""
Slippage cost model implementations.
"""
from typing import Dict
from datetime import datetime

from .base import SlippageModel


class ConstantSlippage(SlippageModel):
    """
    Fixed slippage for all orders.

    Simplest slippage model - same cost regardless of order size or market conditions.

    Example:
        model = ConstantSlippage(slippage_bps=1.5)
        cost = model.estimate_slippage('BTCUSDT', 10_000, {}, datetime.now())
        # Returns: 1.5 bps for any order
    """

    def __init__(self, slippage_bps: float):
        """
        Initialize with fixed slippage.

        Args:
            slippage_bps: Fixed slippage in basis points
        """
        self.slippage_bps = slippage_bps

    def estimate_slippage(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: Dict,
        timestamp: datetime,
    ) -> float:
        """Return fixed slippage cost."""
        return self.slippage_bps
