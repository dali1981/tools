"""
Symbol information and order validation.

Provides exact exchange-specific symbol information and centralized
order validation/preprocessing logic.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from typing import Dict, Any


@dataclass(frozen=True)
class SymbolInfo:
    """
    Immutable exchange-specific symbol information.

    Contains exact trading rules fetched from exchange API.
    All precision/size constraints come from exchange filters, not guesses.

    Attributes:
        symbol: Trading pair name (e.g., "BTCUSDT")
        base_asset: Base currency (e.g., "BTC")
        quote_asset: Quote currency (e.g., "USDT")
        step_size: Quantity increment from LOT_SIZE filter
        min_qty: Minimum order quantity from LOT_SIZE filter
        max_qty: Maximum order quantity from LOT_SIZE filter
        tick_size: Price increment from PRICE_FILTER
        min_notional: Minimum order value (qty * price) from MIN_NOTIONAL filter
        precision: Number of decimal places for quantity (derived from step_size)

    Example:
        >>> info = SymbolInfo(
        ...     symbol="BTCUSDT",
        ...     base_asset="BTC",
        ...     quote_asset="USDT",
        ...     step_size=Decimal("0.00001"),
        ...     min_qty=Decimal("0.00001"),
        ...     max_qty=Decimal("9000"),
        ...     tick_size=Decimal("0.01"),
        ...     min_notional=Decimal("10.0"),
        ...     precision=5
        ... )
    """
    symbol: str
    base_asset: str
    quote_asset: str
    step_size: Decimal
    min_qty: Decimal
    max_qty: Decimal
    tick_size: Decimal
    min_notional: Decimal
    precision: int


class OrderValidator:
    """
    Centralized order validation and preprocessing.

    All methods are static - this class acts as a namespace for validation logic.
    Uses SymbolInfo to apply exact exchange rules (no guessing).

    Example:
        >>> symbol_info = executor.get_symbol_info("BTCUSDT")
        >>> rounded = OrderValidator.round_quantity(0.004847430987, symbol_info)
        >>> OrderValidator.validate_quantity(rounded, symbol_info)
        >>> order_params = OrderValidator.preprocess_order(
        ...     {"quantity": 0.004847430987, "price": 103000.0},
        ...     symbol_info
        ... )
    """

    @staticmethod
    def round_quantity(qty: float, symbol_info: SymbolInfo) -> Decimal:
        """
        Round quantity to symbol's step_size precision.

        Uses ROUND_DOWN to ensure we never exceed available balance.
        Rounds to nearest step_size multiple.

        Args:
            qty: Raw quantity value
            symbol_info: Symbol information with step_size

        Returns:
            Rounded quantity as Decimal

        Example:
            >>> info = SymbolInfo(step_size=Decimal("0.00001"), precision=5, ...)
            >>> OrderValidator.round_quantity(0.004847430987, info)
            Decimal('0.00484')
        """
        qty_decimal = Decimal(str(qty))
        step_size = symbol_info.step_size

        # Round down to nearest step_size multiple
        # Formula: floor(qty / step_size) * step_size
        rounded = (qty_decimal / step_size).quantize(Decimal('1'), rounding=ROUND_DOWN) * step_size

        # Quantize to correct precision
        return rounded.quantize(step_size)

    @staticmethod
    def round_price(price: float, symbol_info: SymbolInfo) -> Decimal:
        """
        Round price to symbol's tick_size precision.

        Args:
            price: Raw price value
            symbol_info: Symbol information with tick_size

        Returns:
            Rounded price as Decimal

        Example:
            >>> info = SymbolInfo(tick_size=Decimal("0.01"), ...)
            >>> OrderValidator.round_price(103000.567, info)
            Decimal('103000.56')
        """
        price_decimal = Decimal(str(price))
        tick_size = symbol_info.tick_size

        # Round to nearest tick_size multiple
        rounded = (price_decimal / tick_size).quantize(Decimal('1'), rounding=ROUND_DOWN) * tick_size

        # Quantize to correct precision
        return rounded.quantize(tick_size)

    @staticmethod
    def validate_quantity(qty: Decimal, symbol_info: SymbolInfo) -> None:
        """
        Validate quantity against min/max bounds.

        Args:
            qty: Quantity to validate
            symbol_info: Symbol information with min_qty/max_qty

        Raises:
            ValueError: If quantity is outside valid range

        Example:
            >>> info = SymbolInfo(min_qty=Decimal("0.001"), max_qty=Decimal("9000"), ...)
            >>> OrderValidator.validate_quantity(Decimal("0.0001"), info)
            ValueError: Quantity 0.0001 below minimum 0.001 for BTCUSDT
        """
        if qty < symbol_info.min_qty:
            raise ValueError(
                f"Quantity {qty} below minimum {symbol_info.min_qty} for {symbol_info.symbol}"
            )

        if qty > symbol_info.max_qty:
            raise ValueError(
                f"Quantity {qty} exceeds maximum {symbol_info.max_qty} for {symbol_info.symbol}"
            )

    @staticmethod
    def validate_notional(qty: Decimal, price: Decimal, symbol_info: SymbolInfo) -> None:
        """
        Validate order notional value (qty * price) against minimum.

        Args:
            qty: Order quantity
            price: Order price
            symbol_info: Symbol information with min_notional

        Raises:
            ValueError: If notional value is below minimum

        Example:
            >>> info = SymbolInfo(min_notional=Decimal("10.0"), ...)
            >>> OrderValidator.validate_notional(Decimal("0.0001"), Decimal("50000"), info)
            ValueError: Notional 5.0 below minimum 10.0 for BTCUSDT
        """
        notional = qty * price

        if notional < symbol_info.min_notional:
            raise ValueError(
                f"Notional {notional} below minimum {symbol_info.min_notional} for {symbol_info.symbol}"
            )

    @staticmethod
    def preprocess_order(order_params: Dict[str, Any], symbol_info: SymbolInfo) -> Dict[str, Any]:
        """
        Preprocess order parameters for exchange submission.

        Applies all validation and rounding:
        1. Round quantity to step_size
        2. Round price to tick_size (if present)
        3. Validate quantity bounds
        4. Validate notional value (if price present)

        Args:
            order_params: Raw order parameters dict
            symbol_info: Symbol information for validation

        Returns:
            Preprocessed order parameters with rounded values

        Raises:
            ValueError: If order violates exchange constraints

        Example:
            >>> params = {"symbol": "BTCUSDT", "quantity": 0.004847, "price": 103000.0}
            >>> info = executor.get_symbol_info("BTCUSDT")
            >>> preprocessed = OrderValidator.preprocess_order(params, info)
            >>> preprocessed["quantity"]
            0.00484  # Rounded to step_size
        """
        # Copy to avoid mutating input
        processed = order_params.copy()

        # Round quantity
        if "quantity" in processed:
            raw_qty = processed["quantity"]
            rounded_qty = OrderValidator.round_quantity(raw_qty, symbol_info)

            # Validate quantity bounds
            OrderValidator.validate_quantity(rounded_qty, symbol_info)

            # Convert back to float for API
            processed["quantity"] = float(rounded_qty)

        # Round price (if present)
        if "price" in processed:
            raw_price = processed["price"]
            rounded_price = OrderValidator.round_price(raw_price, symbol_info)
            processed["price"] = float(rounded_price)

            # Validate notional if both qty and price present
            if "quantity" in processed:
                OrderValidator.validate_notional(
                    Decimal(str(processed["quantity"])),
                    rounded_price,
                    symbol_info
                )

        return processed
