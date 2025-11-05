"""
Market impact cost model implementations.
"""
from typing import Dict
from datetime import datetime

from .base import MarketImpactModel


class KyleLambdaImpact(MarketImpactModel):
    """
    Kyle's lambda square-root impact model.

    Formula: Impact (bps) = λ × √(Order_Size / Daily_Volume) × 10000

    Characteristics:
    - Square-root relationship: 4x order → 2x impact
    - Volume-normalized: accounts for liquidity differences
    - Empirically validated on 500K Binance trades (R² ~0.15)

    Reference:
        Kyle, A. S. (1985). "Continuous Auctions and Insider Trading"

    Calibration:
        From examples/14_trade_level_impact_and_spread.ipynb:
        - BTCUSDT: λ = 0.000320 (R² = 0.15)
        - ETHUSDT: λ = 0.000450 (R² = 0.12)

    Example:
        model = KyleLambdaImpact(
            lambda_params={'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045},
            default_lambda=0.0005,
        )

        # $100K order with $1B daily volume
        impact = model.estimate_impact('BTCUSDT', 100_000, 1_000_000_000, {}, datetime.now())
        # Returns: 0.00032 × √(0.0001) × 10000 = 0.032 bps
    """

    def __init__(
        self,
        lambda_params: Dict[str, float],
        default_lambda: float = 0.0005,
    ):
        """
        Initialize Kyle's lambda model.

        Args:
            lambda_params: Dict mapping symbol to calibrated lambda parameter
            default_lambda: Fallback lambda for unknown symbols
        """
        self.lambda_params = lambda_params
        self.default_lambda = default_lambda

    def estimate_impact(
        self,
        symbol: str,
        order_size_usd: float,
        daily_volume_usd: float,
        market_state: Dict,
        timestamp: datetime,
    ) -> float:
        """
        Estimate market impact using Kyle's lambda formula.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            daily_volume_usd: 24-hour volume in USD
            market_state: Market data (unused but required by interface)
            timestamp: Execution time (unused but required by interface)

        Returns:
            Market impact cost in basis points
        """
        # Handle zero volume edge case
        if daily_volume_usd == 0:
            return 100.0  # Prohibitive impact if no liquidity

        # Get lambda for this symbol (or use default)
        lambda_param = self.lambda_params.get(symbol, self.default_lambda)

        # Kyle's formula: λ × √(size / volume) × 10000
        impact_bps = lambda_param * (order_size_usd / daily_volume_usd) ** 0.5 * 10000

        return impact_bps


class LinearImpact(MarketImpactModel):
    """
    Simple linear impact model.

    Formula: Impact (bps) = α × (Order_Size / Daily_Volume) × 10000

    Simpler than Kyle's lambda but less realistic for large orders.
    Useful for comparison or when square-root relationship doesn't fit data.

    Example:
        model = LinearImpact(alpha=0.5)

        # $100K order with $1B daily volume
        impact = model.estimate_impact('BTCUSDT', 100_000, 1_000_000_000, {}, datetime.now())
        # Returns: 0.5 × (100_000 / 1_000_000_000) × 10000 = 0.5 bps
    """

    def __init__(self, alpha: float = 0.5):
        """
        Initialize linear impact model.

        Args:
            alpha: Linear coefficient (impact per % of daily volume)
        """
        self.alpha = alpha

    def estimate_impact(
        self,
        symbol: str,
        order_size_usd: float,
        daily_volume_usd: float,
        market_state: Dict,
        timestamp: datetime,
    ) -> float:
        """
        Estimate market impact using linear formula.

        Args:
            symbol: Trading pair (unused but required by interface)
            order_size_usd: Order size in USD
            daily_volume_usd: 24-hour volume in USD
            market_state: Market data (unused but required by interface)
            timestamp: Execution time (unused but required by interface)

        Returns:
            Market impact cost in basis points
        """
        # Handle zero volume edge case
        if daily_volume_usd == 0:
            return 100.0  # Prohibitive impact if no liquidity

        # Linear formula: α × (size / volume) × 10000
        vpr = order_size_usd / daily_volume_usd
        impact_bps = self.alpha * vpr * 10000

        return impact_bps
