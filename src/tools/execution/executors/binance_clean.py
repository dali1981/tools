"""
Clean Binance executor - pure API interface without strategy logic.

This executor provides a direct interface to Binance API for:
- Order submission (market/limit)
- Order status tracking
- Position and balance queries

Strategy logic (when to buy/sell, position checks) should be in separate modules.
"""

import logging
from typing import Dict, List, Optional
from datetime import datetime
from decimal import Decimal

try:
    from binance.client import Client
    from binance.exceptions import BinanceAPIException
except ImportError:
    Client = None
    BinanceAPIException = None

from .base import BaseExecutor
from ..core.exceptions import OrderExecutionError, ExchangeAPIError
from ..core.symbol_info import SymbolInfo, OrderValidator

logger = logging.getLogger(__name__)


class BinanceExecutor(BaseExecutor):
    """
    Clean Binance API executor.

    Provides direct interface to Binance testnet/live without strategy logic.

    Example:
        >>> executor = BinanceExecutor(
        ...     api_key="your_key",
        ...     api_secret="your_secret",
        ...     testnet=True
        ... )
        >>>
        >>> # Submit market order
        >>> result = executor.submit_order(
        ...     symbol="BTCUSDT",
        ...     side="BUY",
        ...     quantity=0.001
        ... )
        >>>
        >>> # Get current positions
        >>> positions = executor.get_positions()
        >>>
        >>> # Submit batch orders
        >>> orders = [
        ...     {"symbol": "BTCUSDT", "side": "BUY", "quantity": 0.001},
        ...     {"symbol": "ETHUSDT", "side": "BUY", "quantity": 0.01},
        ... ]
        >>> results = executor.submit_orders(orders)
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        testnet: bool = True,
    ):
        """
        Initialize Binance executor.

        Args:
            api_key: Binance API key
            api_secret: Binance API secret
            testnet: Use testnet endpoint
        """
        if Client is None:
            raise ImportError(
                "python-binance is required. Install with: uv add python-binance"
            )

        self.testnet = testnet

        # Initialize Binance client
        if testnet:
            self.client = Client(
                api_key, api_secret, testnet=True, tld="vision"
            )
        else:
            self.client = Client(api_key, api_secret)

        # Symbol info cache to avoid repeated API calls
        self._symbol_info_cache: Dict[str, SymbolInfo] = {}

        logger.info(
            f"Initialized BinanceExecutor ({'testnet' if testnet else 'live'})"
        )

    def submit_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        order_type: str = "MARKET",
        price: Optional[float] = None,
        **kwargs
    ) -> Dict:
        """
        Submit a single order to Binance.

        Automatically validates and rounds quantity/price to exchange precision.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            side: "BUY" or "SELL"
            quantity: Order quantity in base asset
            order_type: "MARKET" or "LIMIT"
            price: Limit price (required for LIMIT orders)
            **kwargs: Additional Binance order parameters

        Returns:
            Dict with order result

        Raises:
            OrderExecutionError: If order submission fails
            ValueError: If quantity/price violates exchange constraints
        """
        try:
            # Get symbol info for validation
            symbol_info = self._get_or_cache_symbol_info(symbol)

            # Prepare order parameters
            order_params = {
                "symbol": symbol,
                "side": side.upper(),
                "type": order_type.upper(),
                "quantity": quantity,
                **kwargs
            }

            # Add price for limit orders
            if order_type.upper() == "LIMIT":
                if price is None:
                    raise OrderExecutionError("Price required for LIMIT orders")
                order_params["price"] = price
                order_params["timeInForce"] = kwargs.get("timeInForce", "GTC")

            # Validate and round order parameters
            order_params = OrderValidator.preprocess_order(order_params, symbol_info)

            # Submit order
            logger.info(
                f"Submitting {side} order: {symbol} "
                f"qty={order_params['quantity']} (rounded from {quantity})"
            )
            response = self.client.create_order(**order_params)

            # Parse response
            result = {
                "order_id": str(response["orderId"]),
                "symbol": response["symbol"],
                "side": response["side"],
                "quantity": float(response["origQty"]),
                "price": float(response.get("price", 0)),
                "status": response["status"],
                "filled_quantity": float(response.get("executedQty", 0)),
                "commission": 0.0,  # TODO: Parse from fills
                "timestamp": datetime.fromtimestamp(response["transactTime"] / 1000),
            }

            logger.info(
                f"Order submitted: {result['order_id']} "
                f"status={result['status']}"
            )
            return result

        except BinanceAPIException as e:
            logger.error(f"Binance API error: {e}")
            raise ExchangeAPIError(f"Order submission failed: {e}") from e
        except Exception as e:
            logger.error(f"Order execution error: {e}")
            raise OrderExecutionError(f"Failed to submit order: {e}") from e

    def submit_orders(self, orders: List[Dict]) -> List[Dict]:
        """
        Submit multiple orders in batch.

        Note: Binance doesn't have native batch order API, so this submits sequentially.
        For true batch orders, consider using Binance Futures API.

        Args:
            orders: List of order dicts

        Returns:
            List of order results
        """
        results = []
        for order in orders:
            try:
                result = self.submit_order(**order)
                results.append(result)
            except Exception as e:
                logger.error(f"Failed to submit order {order}: {e}")
                # Add error result
                results.append({
                    "symbol": order.get("symbol"),
                    "side": order.get("side"),
                    "error": str(e),
                    "status": "FAILED",
                })
        return results

    def get_order_status(self, order_id: str, symbol: str) -> Dict:
        """
        Get current status of an order.

        Args:
            order_id: Binance order ID
            symbol: Trading symbol

        Returns:
            Dict with order status
        """
        try:
            response = self.client.get_order(symbol=symbol, orderId=int(order_id))
            return {
                "order_id": str(response["orderId"]),
                "symbol": response["symbol"],
                "side": response["side"],
                "status": response["status"],
                "quantity": float(response["origQty"]),
                "filled_quantity": float(response["executedQty"]),
                "price": float(response.get("price", 0)),
            }
        except BinanceAPIException as e:
            raise ExchangeAPIError(f"Failed to get order status: {e}") from e

    def cancel_order(self, order_id: str, symbol: str) -> Dict:
        """
        Cancel a pending order.

        Args:
            order_id: Binance order ID
            symbol: Trading symbol

        Returns:
            Dict with cancellation result
        """
        try:
            response = self.client.cancel_order(symbol=symbol, orderId=int(order_id))
            return {
                "order_id": str(response["orderId"]),
                "symbol": response["symbol"],
                "status": response["status"],
            }
        except BinanceAPIException as e:
            raise ExchangeAPIError(f"Failed to cancel order: {e}") from e

    def get_account_balance(self) -> Dict[str, float]:
        """
        Get current account balances.

        Returns:
            Dict mapping asset symbols to available balances
        """
        try:
            account_info = self.client.get_account()
            balances = {}
            for balance in account_info["balances"]:
                asset = balance["asset"]
                free = float(balance["free"])
                if free > 0:  # Only include non-zero balances
                    balances[asset] = free
            return balances
        except BinanceAPIException as e:
            raise ExchangeAPIError(f"Failed to get account balance: {e}") from e

    def get_positions(self) -> Dict[str, Dict]:
        """
        Get current positions for all symbols.

        Note: Binance Spot doesn't have native position tracking.
        This reconstructs positions from account balances.

        For proper position tracking, use the PortfolioManager class.

        Returns:
            Dict mapping symbols to position info
        """
        balances = self.get_account_balance()

        # For spot trading, "positions" are just non-zero balances
        # Reconstructing full position info requires trade history
        positions = {}

        for asset, quantity in balances.items():
            if asset != "USDT" and quantity > 0:
                # Approximate position for non-quote assets
                positions[f"{asset}USDT"] = {
                    "quantity": quantity,
                    "entry_price": 0.0,  # Unknown without trade history
                    "current_price": 0.0,  # Would need price query
                    "unrealized_pnl": 0.0,
                    "side": "LONG" if quantity > 0 else "FLAT",
                }

        return positions

    def get_position(self, symbol: str) -> Dict:
        """
        Get current position for a specific symbol.

        Args:
            symbol: Trading symbol

        Returns:
            Dict with position info
        """
        positions = self.get_positions()
        return positions.get(symbol, {
            "quantity": 0.0,
            "entry_price": 0.0,
            "current_price": 0.0,
            "unrealized_pnl": 0.0,
            "side": "FLAT",
        })

    def _get_or_cache_symbol_info(self, symbol: str) -> SymbolInfo:
        """
        Get SymbolInfo from cache or fetch from exchange.

        Args:
            symbol: Trading symbol

        Returns:
            SymbolInfo object with exact exchange constraints
        """
        if symbol not in self._symbol_info_cache:
            self._symbol_info_cache[symbol] = self._fetch_symbol_info(symbol)
        return self._symbol_info_cache[symbol]

    def _fetch_symbol_info(self, symbol: str) -> SymbolInfo:
        """
        Fetch symbol information from Binance and create SymbolInfo object.

        Args:
            symbol: Trading symbol

        Returns:
            SymbolInfo with parsed exchange filters

        Raises:
            ExchangeAPIError: If API call fails
        """
        try:
            info = self.client.get_symbol_info(symbol)

            # Extract filters
            step_size = Decimal("0.00001")  # Default
            min_qty = Decimal("0.00001")
            max_qty = Decimal("9000")
            tick_size = Decimal("0.01")
            min_notional = Decimal("10.0")

            for filter_data in info.get("filters", []):
                if filter_data["filterType"] == "LOT_SIZE":
                    step_size = Decimal(filter_data["stepSize"])
                    min_qty = Decimal(filter_data["minQty"])
                    max_qty = Decimal(filter_data["maxQty"])
                elif filter_data["filterType"] == "PRICE_FILTER":
                    tick_size = Decimal(filter_data["tickSize"])
                elif filter_data["filterType"] == "MIN_NOTIONAL":
                    min_notional = Decimal(filter_data.get("minNotional", "10.0"))

            # Calculate precision from step_size
            step_str = str(step_size)
            if '.' in step_str:
                precision = len(step_str.split('.')[-1].rstrip('0'))
            else:
                precision = 0

            return SymbolInfo(
                symbol=info["symbol"],
                base_asset=info["baseAsset"],
                quote_asset=info["quoteAsset"],
                step_size=step_size,
                min_qty=min_qty,
                max_qty=max_qty,
                tick_size=tick_size,
                min_notional=min_notional,
                precision=precision,
            )

        except BinanceAPIException as e:
            raise ExchangeAPIError(f"Failed to get symbol info: {e}") from e

    def get_symbol_info(self, symbol: str) -> SymbolInfo:
        """
        Get trading rules and symbol information.

        Returns SymbolInfo object with exact exchange constraints.
        Results are cached to avoid repeated API calls.

        Args:
            symbol: Trading symbol

        Returns:
            SymbolInfo object

        Example:
            >>> info = executor.get_symbol_info("BTCUSDT")
            >>> print(f"Step size: {info.step_size}")
            >>> print(f"Precision: {info.precision}")
        """
        return self._get_or_cache_symbol_info(symbol)
