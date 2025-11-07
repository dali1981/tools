"""
Market impact cost model implementations.
"""
from typing import Dict

from tools.factors.portfolio.cost_models.base import MarketImpactModel
from tools.factors.portfolio.cost_models.types import MarketState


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
        market_state: MarketState,
    ) -> float:
        """
        Estimate market impact using Kyle's lambda formula.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            market_state: Market state with daily volumes

        Returns:
            Market impact cost in basis points
        """
        # Get daily volume for symbol
        daily_volume_usd = market_state.daily_volumes.get(symbol, 0.0)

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
        market_state: MarketState,
    ) -> float:
        """
        Estimate market impact using linear formula.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            market_state: Market state with daily volumes

        Returns:
            Market impact cost in basis points
        """
        # Get daily volume for symbol
        daily_volume_usd = market_state.daily_volumes.get(symbol, 0.0)

        # Handle zero volume edge case
        if daily_volume_usd == 0:
            return 100.0  # Prohibitive impact if no liquidity

        # Linear formula: α × (size / volume) × 10000
        vpr = order_size_usd / daily_volume_usd
        impact_bps = self.alpha * vpr * 10000

        return impact_bps


class AlmgrenChrissImpact(MarketImpactModel):
    """
    Almgren-Chriss model: permanent + temporary market impact.

    Impact = Permanent + Temporary
    - Permanent: η × (Order_Size / Daily_Volume) × 10000
    - Temporary: γ × (Order_Size / Execution_Time / Hourly_Volume) × 10000

    More sophisticated than Kyle's lambda - separates:
    - Permanent impact: lasting price discovery from order
    - Temporary impact: urgency premium for fast execution

    Reference:
        Almgren, R., & Chriss, N. (2001). "Optimal Execution of Portfolio Transactions"
        Journal of Risk, 3(2), 5-40.

    Example:
        model = AlmgrenChrissImpact(
            eta=0.1,    # Permanent impact coefficient
            gamma=0.5,  # Temporary impact coefficient
            default_execution_time_hours=1.0,  # Execute over 1 hour
        )

        # $100K order with $1B daily volume, 1hr execution
        # Permanent: 0.1 × (100K / 1B) × 10000 = 0.1 bps
        # Temporary: 0.5 × (100K / 1hr) / (1B / 24hr) × 10000 ≈ 1.2 bps
        # Total: ~1.3 bps
        impact = model.estimate_impact('BTCUSDT', 100_000, market_state)
    """

    def __init__(
        self,
        eta: float = 0.1,
        gamma: float = 0.5,
        default_execution_time_hours: float = 1.0,
    ):
        """
        Initialize Almgren-Chriss impact model.

        Args:
            eta: Permanent impact coefficient (price discovery)
            gamma: Temporary impact coefficient (execution urgency)
            default_execution_time_hours: Assumed execution window in hours
        """
        self.eta = eta
        self.gamma = gamma
        self.default_execution_time_hours = default_execution_time_hours

    def estimate_impact(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: MarketState,
    ) -> float:
        """
        Estimate market impact using Almgren-Chriss model.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            market_state: Market state with daily volumes

        Returns:
            Market impact cost in basis points (permanent + temporary)
        """
        # Get daily volume for symbol
        daily_volume_usd = market_state.daily_volumes.get(symbol, 0.0)

        # Handle zero volume edge case
        if daily_volume_usd == 0:
            return 100.0  # Prohibitive impact if no liquidity

        # Calculate VPR
        vpr = order_size_usd / daily_volume_usd

        # Permanent impact: η × VPR × 10000
        permanent_impact = self.eta * vpr * 10000

        # Temporary impact: γ × (execution_rate / volume_rate) × 10000
        # Execution rate = order size / execution time (USD per hour)
        execution_rate = order_size_usd / self.default_execution_time_hours

        # Volume rate = daily volume / 24 hours (USD per hour)
        volume_rate = daily_volume_usd / 24

        # Temporary impact proportional to execution speed relative to market
        temporary_impact = self.gamma * (execution_rate / volume_rate) * 10000

        return permanent_impact + temporary_impact
