"""
Transaction cost model composition.
"""
from typing import Dict, Optional, List
from datetime import datetime

from .base import SpreadModel, SlippageModel, MarketImpactModel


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
        orders: List[Dict],
        market_state: Dict,
        timestamp: datetime,
    ) -> Dict[str, float]:
        """
        Estimate total transaction costs for a set of orders.

        Args:
            orders: List of order dicts with keys:
                - symbol: str (e.g., 'BTCUSDT')
                - size_usd: float (order size in USD)
                - side: str ('buy' or 'sell')
            market_state: Market data dict with keys:
                - daily_volumes: Dict[str, float] (symbol -> volume USD)
                - prices: Dict[str, float] (symbol -> price USD)
                - volatility: Dict[str, float] (optional)
            timestamp: Execution timestamp

        Returns:
            Cost breakdown dict:
                - total_cost_bps: float (total one-way cost)
                - spread_cost_bps: float (spread component)
                - slippage_cost_bps: float (slippage component)
                - impact_cost_bps: float (market impact component)
                - per_order_costs: Dict[str, float] (costs by symbol)

        Example:
            orders = [
                {'symbol': 'BTCUSDT', 'size_usd': 10_000, 'side': 'buy'},
                {'symbol': 'ETHUSDT', 'size_usd': 5_000, 'side': 'sell'},
            ]
            market_state = {
                'daily_volumes': {'BTCUSDT': 1e9, 'ETHUSDT': 5e8},
                'prices': {'BTCUSDT': 50000, 'ETHUSDT': 3000},
            }

            result = cost_model.estimate_cost(orders, market_state, datetime.now())
            # Returns: {'total_cost_bps': 2.8, 'spread_cost_bps': 2.5, ...}
        """
        total_spread = 0.0
        total_slippage = 0.0
        total_impact = 0.0
        per_order_costs = {}

        for order in orders:
            symbol = order['symbol']
            size_usd = order['size_usd']

            # Estimate each component (0 if None)
            spread_cost = 0.0
            if self.spread is not None:
                spread_cost = self.spread.estimate_spread(
                    symbol, size_usd, market_state, timestamp
                )

            slippage_cost = 0.0
            if self.slippage is not None:
                slippage_cost = self.slippage.estimate_slippage(
                    symbol, size_usd, market_state, timestamp
                )

            impact_cost = 0.0
            if self.market_impact is not None:
                daily_volume = market_state.get('daily_volumes', {}).get(symbol, 0.0)
                impact_cost = self.market_impact.estimate_impact(
                    symbol, size_usd, daily_volume, market_state, timestamp
                )

            # Accumulate costs
            order_total = spread_cost + slippage_cost + impact_cost
            per_order_costs[symbol] = order_total

            total_spread += spread_cost
            total_slippage += slippage_cost
            total_impact += impact_cost

        return {
            'total_cost_bps': total_spread + total_slippage + total_impact,
            'spread_cost_bps': total_spread,
            'slippage_cost_bps': total_slippage,
            'impact_cost_bps': total_impact,
            'per_order_costs': per_order_costs,
        }
