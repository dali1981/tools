"""
Simulated executor for backtests.

Executes orders in simulation, updates portfolio state, and optionally records trades.
"""

import logging
from typing import List, Dict, Optional
from datetime import datetime

from tools.portfolio import PortfolioManager
from tools.portfolio.recorder import TradeRecorder
from tools.trading_cost import TransactionCostModel, MarketState
from tools.core.models import OrderSide, Order

logger = logging.getLogger(__name__)


class SimulatedExecutor:
    """
    Execute orders in simulation.

    Updates portfolio state directly and optionally records trades.
    """

    def __init__(
        self,
        cost_model: TransactionCostModel,
        trade_recorder: Optional[TradeRecorder] = None,
    ):
        """
        Initialize simulated executor.

        Args:
            cost_model: Transaction cost model
            trade_recorder: Optional trade recorder for persistence
        """
        self.cost_model = cost_model
        self.trade_recorder = trade_recorder

    def execute(
        self,
        orders: List[Order],
        portfolio: PortfolioManager,
        prices: Dict[str, float],
        timestamp: datetime,
    ) -> Dict:
        """
        Execute all orders and update portfolio state.

        Args:
            orders: List of orders to execute
            portfolio: Portfolio to update
            prices: Current market prices
            timestamp: Execution timestamp

        Returns:
            Dict with execution metrics (total_costs, turnover, volume_traded)
        """
        total_costs = 0.0
        total_volume = 0.0
        portfolio_value = portfolio.value(prices)

        # Build market state for cost estimation
        market_state = MarketState(
            prices=prices,
            volumes={symbol: 1_000_000.0 for symbol in prices.keys()},  # Placeholder
            timestamp=timestamp,
        )

        # Execute each order
        for order in orders:
            cost = self._execute_order(order, portfolio, prices, market_state, timestamp)
            total_costs += cost
            total_volume += abs(order.quantity * prices.get(order.symbol, 0.0))

        # Compute turnover (fraction of portfolio traded)
        turnover = total_volume / portfolio_value if portfolio_value > 0 else 0.0

        return {
            "total_costs": total_costs,
            "turnover": turnover,
            "volume_traded": total_volume,
        }

    def _execute_order(
        self,
        order: Order,
        portfolio: PortfolioManager,
        prices: Dict[str, float],
        market_state: MarketState,
        timestamp: datetime,
    ) -> float:
        """
        Execute single order and update portfolio.

        Args:
            order: Order to execute
            portfolio: Portfolio to update
            prices: Current market prices
            market_state: Market state for cost estimation
            timestamp: Execution timestamp

        Returns:
            Transaction cost (USD)
        """
        symbol = order.symbol
        price = prices.get(symbol, 0.0)

        if price <= 0:
            logger.warning(f"Invalid price for {symbol}: {price}")
            return 0.0

        # Estimate transaction cost
        cost_breakdown = self.cost_model.estimate_cost([order], market_state)
        cost_bps = cost_breakdown.total_cost_bps
        cost_usd = (cost_bps / 10000.0) * order.quantity * price

        # Calculate PnL for SELL orders
        pnl = None
        if order.side == OrderSide.SELL:
            entry_price = portfolio.get_entry_price(symbol)
            old_quantity = portfolio.get_position(symbol)
            if old_quantity > 0:
                # Realized PnL = (sell_price - entry_price) * quantity - costs
                pnl = (price - entry_price) * order.quantity - cost_usd

        # Update portfolio state
        if order.side == OrderSide.BUY:
            # Deduct cash (price + commission)
            portfolio.cash -= (order.quantity * price + cost_usd)
            # Update position
            portfolio.update_position(symbol, order.quantity, price)
            action = "BUY"
        else:  # SELL
            # Add cash (price - commission)
            portfolio.cash += (order.quantity * price - cost_usd)
            # Clear position
            portfolio.update_position(symbol, 0, 0)
            action = "SELL"

        # Record trade (optional)
        if self.trade_recorder:
            self.trade_recorder.record(
                symbol=symbol,
                action=action,
                quantity=order.quantity,
                price=price,
                commission=cost_usd,
                cash_after=portfolio.cash,
                pnl=pnl,
                timestamp=timestamp,
            )

        logger.debug(
            f"Executed {action}: {order.quantity:.8f} {symbol} @ ${price:.2f} "
            f"(cost=${cost_usd:.2f})"
        )

        return cost_usd
