"""
Transaction cost model composition.
"""
from typing import Optional, List

from tools.trading_cost.base import SpreadModel, SlippageModel, MarketImpactModel
from tools.trading_cost.types import Order, MarketState, CostBreakdown


class TransactionCostModel:
    """
    Composed transaction cost model.

    Combines spread, slippage, and market impact components.
    All components are optional (None = zero cost).

    Example:
        # No costs (theoretical backtest)
        cost_model = TransactionCostModel()

        # Only spread
        cost_model = TransactionCostModel(
            spread=ConstantSpread(2.5)
        )

        # Full realistic model
        cost_model = TransactionCostModel(
            spread=TieredSpread(...),
            market_impact=KyleLambdaImpact(...),
            slippage=None,  # Implicit in impact
        )
    """

    def __init__(
        self,
        spread: Optional[SpreadModel] = None,
        slippage: Optional[SlippageModel] = None,
        market_impact: Optional[MarketImpactModel] = None,
    ):
        """
        Initialize transaction cost model with components.

        Args:
            spread: Spread model (None = zero spread cost)
            slippage: Slippage model (None = zero slippage)
            market_impact: Impact model (None = zero impact)
        """
        self.spread = spread
        self.slippage = slippage
        self.market_impact = market_impact

    def estimate_cost(
        self,
        orders: List[Order],
        market_state: MarketState,
    ) -> CostBreakdown:
        """
        Estimate total transaction costs for a set of orders.

        Args:
            orders: List of Order objects
            market_state: MarketState with daily volumes, prices, timestamp

        Returns:
            CostBreakdown with total and component costs

        Example:
            from datetime import datetime

            orders = [
                Order(symbol='BTCUSDT', size_usd=10_000, side='buy'),
                Order(symbol='ETHUSDT', size_usd=5_000, side='sell'),
            ]
            market_state = MarketState(
                daily_volumes={'BTCUSDT': 1e9, 'ETHUSDT': 5e8},
                prices={'BTCUSDT': 50000, 'ETHUSDT': 3000},
                timestamp=datetime.now(),
            )

            result = cost_model.estimate_cost(orders, market_state)
            # Returns: CostBreakdown(total_cost_bps=2.8, spread_cost_bps=2.5, ...)
        """
        total_spread = 0.0
        total_slippage = 0.0
        total_impact = 0.0
        per_order_costs = {}

        for order in orders:
            # Estimate each component (0 if None)
            spread_cost = 0.0
            if self.spread is not None:
                spread_cost = self.spread.estimate_spread(
                    order.symbol, order.size_usd, market_state
                )

            slippage_cost = 0.0
            if self.slippage is not None:
                slippage_cost = self.slippage.estimate_slippage(
                    order.symbol, order.size_usd, market_state
                )

            impact_cost = 0.0
            if self.market_impact is not None:
                impact_cost = self.market_impact.estimate_impact(
                    order.symbol, order.size_usd, market_state
                )

            # Accumulate costs
            order_total = spread_cost + slippage_cost + impact_cost
            per_order_costs[order.symbol] = order_total

            total_spread += spread_cost
            total_slippage += slippage_cost
            total_impact += impact_cost

        return CostBreakdown(
            total_cost_bps=total_spread + total_slippage + total_impact,
            spread_cost_bps=total_spread,
            slippage_cost_bps=total_slippage,
            impact_cost_bps=total_impact,
            per_order_costs=per_order_costs,
        )
