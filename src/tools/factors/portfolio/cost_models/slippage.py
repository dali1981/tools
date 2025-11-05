"""
Slippage cost model implementations.
"""
from tools.factors.portfolio.cost_models.base import SlippageModel
from tools.factors.portfolio.cost_models.types import MarketState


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
        market_state: MarketState,
    ) -> float:
        """Return fixed slippage cost."""
        return self.slippage_bps


class VolumeBasedSlippage(SlippageModel):
    """
    Slippage scales with order size relative to daily volume.

    Linear model: slippage = base + (alpha × VPR × 100)

    Rationale: Larger orders relative to daily volume experience more
    slippage as they move through the order book and face adverse selection.

    Example:
        model = VolumeBasedSlippage(
            base_slippage_bps=0.5,  # Minimum slippage
            alpha=10.0,              # 10 bps per 1% of daily volume
        )

        # $10K order with $1M daily volume = 1% VPR
        # Slippage = 0.5 + (10.0 × 0.01 × 100) = 0.5 + 10 = 10.5 bps
        cost = model.estimate_slippage('BTCUSDT', 10_000, market_state)
    """

    def __init__(
        self,
        base_slippage_bps: float = 0.5,
        alpha: float = 10.0,
    ):
        """
        Initialize volume-based slippage model.

        Args:
            base_slippage_bps: Minimum slippage for small orders
            alpha: Linear scaling coefficient (bps per % of daily volume)
        """
        self.base_slippage_bps = base_slippage_bps
        self.alpha = alpha

    def estimate_slippage(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: MarketState,
    ) -> float:
        """
        Estimate slippage based on order size relative to volume.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            market_state: Market state with daily volumes

        Returns:
            Slippage cost in basis points
        """
        # Get daily volume for symbol
        daily_volume = market_state.daily_volumes.get(symbol, float('inf'))

        # Handle zero volume edge case
        if daily_volume == 0:
            # High slippage if no liquidity
            return self.base_slippage_bps * 5

        # Calculate VPR (Volume Participation Rate)
        vpr = order_size_usd / daily_volume

        # Linear formula: base + (alpha × VPR × 100)
        # Multiply by 100 to convert VPR (0.01 = 1%) to percentage
        slippage_bps = self.base_slippage_bps + (self.alpha * vpr * 100)

        return slippage_bps
