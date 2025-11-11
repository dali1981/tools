"""
Order generation from portfolio rebalancing.

Converts target weights to executable orders based on current positions.
"""
import logging
from typing import List, Dict, Optional, TYPE_CHECKING

from tools.orders import OrderSide

if TYPE_CHECKING:
    from tools.core.models import PortfolioWeights, Order, MarketOrder
    from tools.portfolio import PortfolioManager
    from tools.execution.core.symbol_info import SymbolInfo

logger = logging.getLogger(__name__)


class OrderGenerator:
    """
    Generate rebalancing orders from target weights.

    Compares target weights with current positions to compute required trades.

    Responsibilities:
    - Convert weights to target quantities
    - Compare with current positions
    - Generate typed Order objects
    - Apply exchange constraints (min notional, step size)

    Example:
        >>> generator = OrderGenerator(min_notional=10.0)
        >>> orders = generator.generate_orders(
        ...     target_weights=weights,
        ...     portfolio=portfolio,
        ...     prices={"BTCUSDT": 67000, "ETHUSDT": 3500},
        ...     total_capital=10000,
        ... )
    """

    def __init__(
        self,
        min_notional: float = 10.0,
    ):
        """
        Initialize order generator.

        Args:
            min_notional: Minimum order value (default fallback)
                         Prefer using SymbolInfo.min_notional from exchange

        Note:
            quantity_precision parameter has been removed.
            Use symbol_infos parameter in generate_orders() for asset-specific precision.
        """
        self.min_notional = min_notional

    def generate_orders(
        self,
        target_weights: 'PortfolioWeights',
        portfolio: 'PortfolioManager',
        prices: Dict[str, float],
        total_capital: float,
        symbol_infos: Optional[Dict[str, 'SymbolInfo']] = None,
    ) -> List['Order']:
        """
        Generate rebalancing orders from target weights.

        Process:
        1. Convert target weights to target quantities
        2. Compare with current positions
        3. Generate orders for the delta
        4. Filter orders below min_notional
        5. Round quantities to precision

        Args:
            target_weights: Target portfolio weights
            portfolio: Current portfolio state
            prices: Current market prices
            total_capital: Total portfolio value (for sizing)
            symbol_infos: Optional dict of SymbolInfo for asset-specific rounding.
                         If provided, uses exchange precision rules (floor for BUY, round for SELL).
                         If not provided, uses default 3 decimal precision.

        Returns:
            List of typed Order objects ready for execution

        Example:
            Current positions:
                BTCUSDT: 0.05 @ $67000 = $3350
                ETHUSDT: 0.0

            Target weights (with $10k capital):
                BTCUSDT: 0.6 → $6000 / $67000 = 0.0896 BTC
                ETHUSDT: 0.4 → $4000 / $3500 = 1.1429 ETH

            Generated orders:
                BUY 0.040 BTCUSDT (delta: 0.0896 - 0.05)
                BUY 1.143 ETHUSDT (delta: 1.1429 - 0.0)
        """
        # Runtime imports to avoid circular dependency
        from tools.core.models import MarketOrder

        orders = []

        for symbol, target_weight in target_weights.weights.items():
            if symbol not in prices:
                logger.warning(f"No price for {symbol}, skipping")
                continue

            price = prices[symbol]
            if price <= 0:
                logger.warning(f"Invalid price for {symbol}: {price}")
                continue

            # Current position
            current_quantity = portfolio.positions.get(symbol)

            # Target quantity
            target_value = target_weight * total_capital
            target_quantity = target_value / price

            # Delta
            delta_quantity = target_quantity - current_quantity

            # Skip if delta is too small
            delta_value = abs(delta_quantity) * price
            if delta_value < self.min_notional:
                logger.debug(
                    f"Skipping {symbol}: delta_value={delta_value:.2f} "
                    f"< min_notional={self.min_notional}"
                )
                continue

            # Determine side
            side = OrderSide.BUY if delta_quantity > 0 else OrderSide.SELL

            # Round quantity using SymbolInfo if available
            if symbol_infos and symbol in symbol_infos:
                from tools.execution.core.validation import OrderValidator
                symbol_info = symbol_infos[symbol]

                if side == OrderSide.BUY:
                    # Floor for BUY to stay under budget
                    rounded_quantity = OrderValidator.round_quantity_for_buy(
                        abs(delta_quantity), symbol_info
                    )
                else:
                    # Normal rounding for SELL
                    rounded_quantity = OrderValidator.round_quantity_for_sell(
                        abs(delta_quantity), symbol_info
                    )
            else:
                # Fallback to default precision if symbol_infos not provided
                logger.debug(f"No SymbolInfo for {symbol}, using default 3 decimal precision")
                rounded_quantity = round(abs(delta_quantity), 3)

            # Create typed MarketOrder
            if rounded_quantity > 0:
                order = MarketOrder(
                    symbol=symbol,
                    side=side,
                    quantity=rounded_quantity,
                )

                orders.append(order)

                logger.info(
                    f"Generated order: {side.value} {rounded_quantity} {symbol} "
                    f"(current: {current_quantity:.3f}, target: {target_quantity:.3f})"
                )

        return orders
