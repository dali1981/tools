"""
Simulated executor for backtests.

Executes orders in simulation, updates portfolio state, and optionally records trades.

Supports both:
- Equity orders (single instrument)
- Options spreads (multi-leg positions)
"""

import logging
from typing import List, Dict, Optional, Union
from datetime import datetime
from decimal import Decimal
import uuid

from tools.portfolio import PortfolioManager
from tools.portfolio.recorder import TradeRecorder
from tools.core.models import OrderSide, Order

logger = logging.getLogger(__name__)


class SimulatedExecutor:
    """
    Execute orders in simulation.

    Updates portfolio state directly and optionally records trades.
    """

    def __init__(
        self,
        cost_bps: float = 10.0,
        trade_recorder: Optional[TradeRecorder] = None,
    ):
        """
        Initialize simulated executor.

        Args:
            cost_bps: Constant transaction cost in basis points (default: 10 bps)
            trade_recorder: Optional trade recorder for persistence
        """
        self.cost_bps = cost_bps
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

        # Execute each order
        for order in orders:
            cost = self._execute_order(order, portfolio, prices, timestamp)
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
        timestamp: datetime,
    ) -> float:
        """
        Execute single order and update portfolio.

        Args:
            order: Order to execute
            portfolio: Portfolio to update
            prices: Current market prices
            timestamp: Execution timestamp

        Returns:
            Transaction cost (USD)
        """
        symbol = order.symbol
        price = prices.get(symbol, 0.0)

        if price <= 0:
            logger.warning(f"Invalid price for {symbol}: {price}")
            return 0.0

        # Calculate transaction cost (constant bps)
        cost_usd = (self.cost_bps / 10000.0) * order.quantity * price

        # Note: PnL is not tracked per-trade in rebalanced portfolios
        # Portfolio-level PnL is calculated from total value changes
        pnl = None

        # Update portfolio state
        if order.side == OrderSide.BUY:
            # Deduct cash (price + commission)
            portfolio.cash -= (order.quantity * price + cost_usd)
            # Update position
            portfolio.update_position(symbol, order.quantity)
            action = "BUY"
        else:  # SELL
            # Add cash (price - commission)
            portfolio.cash += (order.quantity * price - cost_usd)
            # Clear position
            portfolio.update_position(symbol, 0)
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

    # ========================================================================
    # Options Spread Execution
    # ========================================================================

    def execute_spread_order(
        self,
        signal: "Signal",
        portfolio: PortfolioManager,
        option_prices: Dict[str, float],
        option_greeks: Dict[str, "Greeks"],
        timestamp: datetime,
        commission_per_contract: float = 0.65,
    ) -> Optional["Position"]:
        """
        Execute multi-leg options spread atomically (all-or-nothing).

        Args:
            signal: Signal containing spread legs to execute
            portfolio: Portfolio to update
            option_prices: Current option prices
            option_greeks: Current Greeks for each option
            timestamp: Execution timestamp
            commission_per_contract: Commission per contract (default $0.65)

        Returns:
            Position if executed successfully, None if failed

        Example:
            >>> signal = Signal(...)  # Calendar spread
            >>> position = executor.execute_spread_order(
            ...     signal, portfolio, option_prices, option_greeks, timestamp
            ... )
            >>> if position:
            ...     print(f"Entered position: {position.position_id}")
        """
        try:
            from tools.options.models import Position, Leg
        except ImportError:
            logger.error("tools.options not available, cannot execute spread")
            return None

        # 1. Check all legs can be filled
        total_debit = Decimal("0.0")
        filled_legs = []

        for leg_template in signal.legs:
            price = option_prices.get(leg_template.instrument)
            if price is None:
                logger.warning(
                    f"Cannot execute spread: no price for {leg_template.instrument}"
                )
                return None  # Cannot fill

            # Create filled leg with actual prices
            filled_leg = Leg(
                instrument=leg_template.instrument,
                side=leg_template.side,
                quantity=leg_template.quantity,
                entry_price=Decimal(str(price)),
                entry_timestamp=timestamp,
                commission=Decimal(str(commission_per_contract)) * leg_template.quantity,
            )

            filled_legs.append(filled_leg)

            # Calculate net debit/credit
            leg_cost = filled_leg.entry_price * filled_leg.quantity
            commission = filled_leg.commission

            if filled_leg.side == "BUY":
                total_debit += leg_cost + commission
            else:  # SELL
                total_debit -= leg_cost - commission  # Receive credit, pay commission

        # 2. Check sufficient capital (if net debit)
        if total_debit > 0 and Decimal(str(portfolio.cash)) < total_debit:
            logger.warning(
                f"Insufficient capital for spread: "
                f"need ${float(total_debit):.2f}, have ${portfolio.cash:.2f}"
            )
            return None  # Insufficient capital

        # 3. Calculate entry Greeks
        entry_greeks = self._calculate_position_greeks(filled_legs, option_greeks)

        # 4. Find earliest expiration
        expiration = self._get_earliest_expiration(filled_legs)

        # 5. Create position
        position = Position(
            position_id=f"pos_{uuid.uuid4().hex[:8]}",
            legs=filled_legs,
            entry_greeks=entry_greeks,
            expiration=expiration,
            position_type=signal.spread_type,
            entry_cost=total_debit,
            metadata=signal.metadata.copy() if signal.metadata else {},
        )

        # 6. Update portfolio
        portfolio.cash -= float(total_debit)
        portfolio.update_option_position(position)

        logger.info(
            f"Executed spread: {position.position_id} "
            f"({position.position_type.value}, {len(filled_legs)} legs, "
            f"cost=${float(total_debit):.2f})"
        )

        return position

    def close_spread_position(
        self,
        position_id: str,
        portfolio: PortfolioManager,
        option_prices: Dict[str, float],
        timestamp: datetime,
        commission_per_contract: float = 0.65,
    ) -> Optional[float]:
        """
        Close an existing options spread position.

        Args:
            position_id: ID of position to close
            portfolio: Portfolio containing the position
            option_prices: Current option prices
            timestamp: Close timestamp
            commission_per_contract: Commission per contract

        Returns:
            Realized P&L or None if position not found
        """
        position = portfolio.get_option_position(position_id)
        if not position:
            logger.warning(f"Position not found: {position_id}")
            return None

        # Calculate closing value (opposite of entry)
        total_credit = Decimal("0.0")

        for leg in position.legs:
            price = option_prices.get(leg.instrument)
            if price is None:
                logger.warning(
                    f"Cannot close position: no price for {leg.instrument}"
                )
                return None

            leg_value = Decimal(str(price)) * leg.quantity
            commission = Decimal(str(commission_per_contract)) * leg.quantity

            # Opposite of entry: BUY becomes SELL, SELL becomes BUY
            if leg.side == "BUY":
                # Sell to close
                total_credit += leg_value - commission
            else:  # SELL
                # Buy to close
                total_credit -= leg_value + commission

        # Calculate realized P&L
        realized_pnl = float(total_credit + position.entry_cost)

        # Update portfolio
        portfolio.cash += float(total_credit)
        portfolio.close_option_position(position_id)

        logger.info(
            f"Closed spread: {position_id} "
            f"(P&L=${realized_pnl:.2f}, proceeds=${float(total_credit):.2f})"
        )

        return realized_pnl

    def _calculate_position_greeks(
        self,
        legs: List["Leg"],
        option_greeks: Dict[str, "Greeks"],
    ) -> "Greeks":
        """
        Calculate net Greeks for a position from its legs.

        Args:
            legs: Position legs
            option_greeks: Greeks for each option instrument

        Returns:
            Aggregated position Greeks
        """
        try:
            from tools.options.models import Greeks
        except ImportError:
            return None

        total_greeks = Greeks.zero()

        for leg in legs:
            if leg.instrument not in option_greeks:
                continue

            leg_greeks = option_greeks[leg.instrument]
            multiplier = float(leg.quantity) * (1.0 if leg.side == "BUY" else -1.0)

            scaled_greeks = leg_greeks * multiplier
            total_greeks = total_greeks + scaled_greeks

        return total_greeks

    def _get_earliest_expiration(self, legs: List["Leg"]) -> datetime:
        """
        Get earliest expiration from position legs.

        Args:
            legs: Position legs

        Returns:
            Earliest expiration datetime
        """
        # Parse expiration from instrument name: "AAPL-250117-150-C"
        # Format: SYMBOL-YYMMDD-STRIKE-RIGHT

        expirations = []
        for leg in legs:
            parts = leg.instrument.split('-')
            if len(parts) >= 2:
                exp_str = parts[1]  # YYMMDD
                try:
                    expiry = datetime.strptime(exp_str, "%y%m%d")
                    expirations.append(expiry)
                except ValueError:
                    logger.warning(f"Cannot parse expiration from {leg.instrument}")

        return min(expirations) if expirations else datetime.now()
