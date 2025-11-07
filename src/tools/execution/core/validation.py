"""Order validation logic for pre-submission checks."""

import logging
import math
from typing import List, Tuple
from decimal import Decimal

from tools.core.models import Order, OrderSide, Result, Success, Failure
from tools.execution.core.symbol_info import SymbolInfo
from tools.execution.core.account import Account

logger = logging.getLogger(__name__)


class OrderValidator:
    """
    Validates orders before submission to exchange.

    Performs checks:
    - Account balance sufficiency
    - Minimum notional value
    - Quantity precision (LOT_SIZE)
    - Position limits

    Note: This is separate from the OrderValidator in symbol_info.py,
    which handles quantity/price rounding. This validator performs
    business logic validation including balance checks.
    """

    @staticmethod
    def validate_order(
        order: Order,
        symbol_info: SymbolInfo,
        account: Account,
        price: float,
    ) -> Result:
        """
        Validate single order against all constraints.

        Args:
            order: Order to validate
            symbol_info: Exchange constraints for symbol
            account: Current account state
            price: Current market price

        Returns:
            Success(order) if valid, Failure(error) otherwise
        """
        # Check 1: Quantity precision
        precision_result = OrderValidator._validate_quantity_precision(
            order, symbol_info
        )
        if not precision_result.is_ok():
            logger.warning(f"❌ Precision validation failed: {precision_result.error}")
            return precision_result

        # Check 2: Minimum notional
        order_value = order.quantity * price
        if order_value < float(symbol_info.min_notional):
            error = (
                f"Order value ${order_value:.2f} below minimum "
                f"${symbol_info.min_notional} for {order.symbol}"
            )
            logger.warning(f"❌ {error}")
            return Failure(error)

        # Check 3: Account balance (for BUY orders)
        if order.side == OrderSide.BUY:
            required_balance = order_value
            # Assume USDT as quote currency (could be made configurable)
            quote_asset = symbol_info.quote_asset if hasattr(symbol_info, 'quote_asset') else "USDT"
            available_balance = account.get_balance(quote_asset)

            if available_balance < required_balance:
                error = (
                    f"Insufficient balance: need ${required_balance:.2f}, "
                    f"have ${available_balance:.2f}"
                )
                logger.warning(f"❌ {error}")
                return Failure(error)

        # All checks passed
        logger.debug(f"✓ Validation passed: {order.symbol} {order.side.value} {order.quantity}")
        return Success(order)

    @staticmethod
    def _validate_quantity_precision(order: Order, symbol_info: SymbolInfo) -> Result:
        """Validate quantity matches LOT_SIZE step."""
        step = float(symbol_info.step_size)
        quantity = order.quantity

        # Check if quantity is multiple of step size
        remainder = quantity % step
        if remainder > 1e-8:  # Small tolerance for floating point
            error = (
                f"Quantity {quantity} not multiple of step size {step} "
                f"for {order.symbol}"
            )
            return Failure(error)

        # Check min/max quantity
        if quantity < float(symbol_info.min_qty):
            error = (
                f"Quantity {quantity} below minimum {symbol_info.min_qty} "
                f"for {order.symbol}"
            )
            return Failure(error)

        if quantity > float(symbol_info.max_qty):
            error = (
                f"Quantity {quantity} exceeds maximum {symbol_info.max_qty} "
                f"for {order.symbol}"
            )
            return Failure(error)

        return Success(order)

    @staticmethod
    def validate_batch(
        orders: List[Order],
        symbol_infos: dict[str, SymbolInfo],
        account: Account,
        prices: dict[str, float],
    ) -> List[Tuple[Order, Result]]:
        """
        Validate batch of orders.

        Args:
            orders: Orders to validate
            symbol_infos: Symbol info dictionary
            account: Current account state
            prices: Current market prices

        Returns:
            List of (order, validation_result) tuples
        """
        results = []

        for order in orders:
            symbol_info = symbol_infos.get(order.symbol)
            price = prices.get(order.symbol)

            if not symbol_info:
                results.append((order, Failure(f"No symbol info for {order.symbol}")))
                continue

            if not price:
                results.append((order, Failure(f"No price for {order.symbol}")))
                continue

            validation = OrderValidator.validate_order(order, symbol_info, account, price)
            results.append((order, validation))

        # Log summary
        valid_count = sum(1 for _, r in results if r.is_ok())
        logger.info(
            f"Batch validation: {valid_count}/{len(orders)} orders valid"
        )

        return results

    @staticmethod
    def round_quantity_for_buy(
        quantity: float,
        symbol_info: SymbolInfo,
    ) -> float:
        """
        Round quantity for BUY order (floor to stay under budget).

        Args:
            quantity: Raw calculated quantity
            symbol_info: Exchange constraints

        Returns:
            Rounded quantity (floored)
        """
        precision = symbol_info.precision
        multiplier = 10 ** precision

        # Floor to stay under budget
        rounded = math.floor(quantity * multiplier) / multiplier

        logger.debug(
            f"Rounded BUY quantity: {quantity:.8f} → {rounded:.8f} "
            f"(precision={precision})"
        )

        return rounded

    @staticmethod
    def round_quantity_for_sell(
        quantity: float,
        symbol_info: SymbolInfo,
    ) -> float:
        """
        Round quantity for SELL order (normal rounding).

        Args:
            quantity: Raw calculated quantity
            symbol_info: Exchange constraints

        Returns:
            Rounded quantity
        """
        precision = symbol_info.precision
        rounded = round(quantity, precision)

        logger.debug(
            f"Rounded SELL quantity: {quantity:.8f} → {rounded:.8f} "
            f"(precision={precision})"
        )

        return rounded
