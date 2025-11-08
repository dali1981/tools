"""
Unified trading cost interface for backtests and live execution.

This module provides a simplified API for trading costs that separates
configuration (offline) from application (runtime).

Architecture:
    - TradingCosts: Simple encapsulation of cost rate (bps)
    - Configuration: Set cost rate directly or estimate from components
    - Application: Apply cost rate to order sizes during execution

Example (Simple):
    from tools.trading_cost import TradingCosts

    # Direct cost rate
    costs = TradingCosts(cost_bps=2.5)

    # Apply during backtest
    order_cost_usd = costs.calculate_cost(order_size_usd=10_000)
    # Returns: 2.5 (0.025% of $10,000)

Example (Advanced - from components):
    from tools.trading_cost import (
        TradingCosts,
        ConstantSpread,
        ConstantSlippage,
        KyleLambdaImpact,
    )

    # Estimate typical cost from components (offline)
    costs = TradingCosts.from_components(
        spread=ConstantSpread(1.5),
        slippage=ConstantSlippage(0.5),
        impact=KyleLambdaImpact(lambda_params={'BTCUSDT': 0.0003}),
        typical_order_size_usd=10_000,
        typical_daily_volume_usd=1_000_000_000,
    )

    # Use in backtest (same simple API)
    order_cost_usd = costs.calculate_cost(order_size_usd=10_000)
"""
from typing import Optional, List, Dict
from pydantic import BaseModel, Field, ConfigDict

from tools.trading_cost.base import SpreadModel, SlippageModel, MarketImpactModel
from tools.trading_cost.types import Order, MarketState


class TradingCosts:
    """
    Encapsulates trading cost calculation.

    Cost rate is configured upfront (offline), then applied during execution/backtest.
    Internal composition (spread + slippage + impact) is an implementation detail.

    Attributes:
        cost_bps: One-way transaction cost rate in basis points

    Example:
        # Simple usage
        costs = TradingCosts(cost_bps=10.0)
        cost_usd = costs.calculate_cost(order_size_usd=50_000)
        # Returns: 50.0 (10 bps of $50,000)

        # Batch calculation
        orders = [
            {'size_usd': 10_000},
            {'size_usd': 20_000},
            {'size_usd': 5_000},
        ]
        total_cost = costs.calculate_cost_batch([o['size_usd'] for o in orders])
        # Returns: 35.0 (10 bps of $35,000 total)
    """

    def __init__(self, cost_bps: float):
        """
        Initialize with a fixed cost rate.

        Args:
            cost_bps: One-way transaction cost in basis points (e.g., 10 = 0.1%)

        Raises:
            ValueError: If cost_bps is negative
        """
        if cost_bps < 0:
            raise ValueError(f"cost_bps must be non-negative, got {cost_bps}")

        self._cost_bps = cost_bps
        self._components: Optional[tuple] = None  # For debugging/introspection

    @property
    def cost_bps(self) -> float:
        """Get the cost rate in basis points."""
        return self._cost_bps

    @classmethod
    def from_components(
        cls,
        spread: Optional[SpreadModel] = None,
        slippage: Optional[SlippageModel] = None,
        impact: Optional[MarketImpactModel] = None,
        typical_order_size_usd: float = 10_000.0,
        typical_daily_volume_usd: float = 1_000_000_000.0,
        typical_price: float = 50_000.0,
    ) -> "TradingCosts":
        """
        Estimate typical cost from component models (offline configuration).

        This method evaluates the component models at typical market conditions
        to derive a single cost rate. This is a one-time configuration step.

        Args:
            spread: Spread model (None = zero spread cost)
            slippage: Slippage model (None = zero slippage)
            impact: Market impact model (None = zero impact)
            typical_order_size_usd: Typical order size for cost estimation
            typical_daily_volume_usd: Typical daily volume for cost estimation
            typical_price: Typical price for cost estimation

        Returns:
            TradingCosts instance with estimated cost rate

        Example:
            from tools.trading_cost import ConstantSpread, KyleLambdaImpact

            costs = TradingCosts.from_components(
                spread=ConstantSpread(2.5),
                impact=KyleLambdaImpact(lambda_params={'BTCUSDT': 0.0003}),
                typical_order_size_usd=10_000,
                typical_daily_volume_usd=1_000_000_000,
            )
            # Returns TradingCosts with cost_bps ≈ 2.5-3.0
        """
        # Create typical market state for estimation
        from datetime import datetime

        market_state = MarketState(
            daily_volumes={'TYPICAL_SYMBOL': typical_daily_volume_usd},
            prices={'TYPICAL_SYMBOL': typical_price},
            timestamp=datetime.now(),
        )

        # Estimate each component at typical conditions
        total_cost_bps = 0.0

        if spread is not None:
            spread_bps = spread.estimate_spread(
                'TYPICAL_SYMBOL',
                typical_order_size_usd,
                market_state
            )
            total_cost_bps += spread_bps

        if slippage is not None:
            slippage_bps = slippage.estimate_slippage(
                'TYPICAL_SYMBOL',
                typical_order_size_usd,
                market_state
            )
            total_cost_bps += slippage_bps

        if impact is not None:
            impact_bps = impact.estimate_impact(
                'TYPICAL_SYMBOL',
                typical_order_size_usd,
                market_state
            )
            total_cost_bps += impact_bps

        # Create instance with estimated cost
        instance = cls(total_cost_bps)
        instance._components = (spread, slippage, impact)  # Store for debugging

        return instance

    def calculate_cost(self, order_size_usd: float) -> float:
        """
        Calculate transaction cost for a single order.

        Args:
            order_size_usd: Order size in USD (absolute value)

        Returns:
            Transaction cost in USD

        Example:
            costs = TradingCosts(cost_bps=10.0)
            cost = costs.calculate_cost(order_size_usd=50_000)
            # Returns: 50.0 ($50,000 * 0.001)
        """
        return self._cost_bps / 10_000.0 * abs(order_size_usd)

    def calculate_cost_batch(self, order_sizes_usd: List[float]) -> float:
        """
        Calculate total transaction cost for multiple orders.

        Args:
            order_sizes_usd: List of order sizes in USD

        Returns:
            Total transaction cost in USD

        Example:
            costs = TradingCosts(cost_bps=10.0)
            total_cost = costs.calculate_cost_batch([10_000, 20_000, 5_000])
            # Returns: 35.0 (10 bps of $35,000)
        """
        return sum(self.calculate_cost(size) for size in order_sizes_usd)

    def __repr__(self) -> str:
        """String representation."""
        if self._components is not None:
            spread, slippage, impact = self._components
            components_str = f" (from spread={spread}, slippage={slippage}, impact={impact})"
        else:
            components_str = ""

        return f"TradingCosts(cost_bps={self._cost_bps:.2f}{components_str})"