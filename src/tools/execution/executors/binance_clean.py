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
import time
import sqlite3
from pathlib import Path

try:
    from binance.client import Client
    from binance.exceptions import BinanceAPIException
except ImportError:
    Client = None
    BinanceAPIException = None

from .base import BaseExecutor
from ..core.exceptions import OrderExecutionError, ExchangeAPIError
from ..core.symbol_info import SymbolInfo, OrderValidator
from ..core.types import OrderSide, OrderType, OrderStatus

# Delay imports to avoid circular dependency
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from tools.core.models import (
        Order, MarketOrder, LimitOrder, StopLossOrder, StopLossLimitOrder,
        ExecutionResult, Success, Failure, Result
    )

logger = logging.getLogger(__name__)


class BinanceExecutor(BaseExecutor):
    """
    Clean Binance API executor.

    Provides direct interface to Binance testnet/live without strategy logic.

    Example:
        >>> from tools.core.models import MarketOrder, OrderSide
        >>> executor = BinanceExecutor(
        ...     api_key="your_key",
        ...     api_secret="your_secret",
        ...     testnet=True
        ... )
        >>>
        >>> # Submit market order
        >>> order = MarketOrder(
        ...     symbol="BTCUSDT",
        ...     side=OrderSide.BUY,
        ...     quantity=0.001
        ... )
        >>> result = executor.submit_order(order)
        >>> print(f"Order {result.order_id}: {result.status.value}")
        >>>
        >>> # Check if filled
        >>> if result.is_filled:
        ...     print(f"Filled at ${result.average_price:.2f}")
        >>>
        >>> # Submit batch orders
        >>> orders = [
        ...     MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001),
        ...     MarketOrder(symbol="ETHUSDT", side=OrderSide.BUY, quantity=0.01),
        ... ]
        >>> results = executor.submit_orders(orders)
        >>> for r in results:
        ...     if r.is_ok():
        ...         print(f"Success: {r.unwrap().order_id}")
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        testnet: bool = True,
        commission_rate: float = 0.001,
        metrics_db_path: str = "execution_metrics.db",
        track_metrics: bool = True,
    ):
        """
        Initialize Binance executor.

        Args:
            api_key: Binance API key
            api_secret: Binance API secret
            testnet: Use testnet endpoint
            commission_rate: Commission rate for testnet simulation (default 0.1%)
            metrics_db_path: Path to metrics database
            track_metrics: Enable performance metrics tracking
        """
        if Client is None:
            raise ImportError(
                "python-binance is required. Install with: uv add python-binance"
            )

        self.testnet = testnet
        self.commission_rate = commission_rate
        self.track_metrics = track_metrics

        # Initialize Binance client
        if testnet:
            self.client = Client(
                api_key, api_secret, testnet=True, tld="vision"
            )
        else:
            self.client = Client(api_key, api_secret)

        # Symbol info cache to avoid repeated API calls
        self._symbol_info_cache: Dict[str, SymbolInfo] = {}

        # Metrics tracking
        if self.track_metrics:
            self.metrics_db_path = Path(metrics_db_path)
            self._init_metrics_database()

        logger.info(
            f"Initialized BinanceExecutor ({'testnet' if testnet else 'live'}, "
            f"commission_rate={commission_rate:.2%}, metrics={'on' if track_metrics else 'off'})"
        )

    def _init_metrics_database(self):
        """Initialize database for execution metrics."""
        with sqlite3.connect(self.metrics_db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS api_calls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    method TEXT NOT NULL,
                    symbol TEXT,
                    latency_ms REAL NOT NULL,
                    success BOOLEAN NOT NULL,
                    error TEXT
                )
            """)
            conn.commit()

        logger.debug(f"Initialized execution metrics database: {self.metrics_db_path}")

    def _log_api_call(self, method: str, latency_ms: float, success: bool,
                      symbol: str = None, error: str = None):
        """Log API call metrics to database."""
        if not self.track_metrics:
            return

        with sqlite3.connect(self.metrics_db_path) as conn:
            conn.execute("""
                INSERT INTO api_calls (timestamp, method, symbol, latency_ms, success, error)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                method,
                symbol,
                latency_ms,
                success,
                error
            ))
            conn.commit()

    def _parse_commission_from_fills(self, response: Dict) -> float:
        """
        Parse total commission from Binance order response fills.

        Args:
            response: Binance order response dict

        Returns:
            Total commission amount (in quote asset, e.g., USDT)

        Note:
            - Live API: Returns actual commission from fills array
            - Testnet: Returns 0.0 (testnet doesn't simulate fees)
        """
        fills = response.get("fills", [])

        if not fills:
            return 0.0

        total_commission = 0.0

        for fill in fills:
            commission = float(fill.get("commission", 0))
            # Note: If commission is paid in a different asset (e.g., BNB),
            # you may need to convert to quote asset using current prices.
            # For now, we sum all commission values.
            total_commission += commission

        return total_commission

    def _calculate_commission(self, response: Dict, order_value: float) -> float:
        """
        Calculate commission from order response.

        Strategy:
        - Testnet: Simulate using commission_rate (testnet doesn't return fees)
        - Live: Parse actual commission from fills array

        Args:
            response: Binance order response dict
            order_value: Total order value (quantity * price)

        Returns:
            Commission amount

        Example:
            >>> # Testnet with $1000 order and 0.1% rate
            >>> commission = executor._calculate_commission(response, 1000.0)
            >>> # Returns 1.0 (simulated)
        """
        if self.testnet:
            # Testnet doesn't simulate fees, so calculate manually
            commission = order_value * self.commission_rate
            logger.debug(
                f"Testnet commission (simulated): {commission:.2f} "
                f"({self.commission_rate:.2%} of {order_value:.2f})"
            )
            return commission
        else:
            # Live: Parse actual commission from fills
            commission = self._parse_commission_from_fills(response)
            logger.debug(f"Live commission (from fills): {commission:.2f}")
            return commission

    def submit_order(self, order: 'Order') -> 'ExecutionResult':
        """
        Submit a single order to Binance.

        Args:
            order: Typed Order object (MarketOrder, LimitOrder, etc.)

        Returns:
            ExecutionResult with order details and status

        Raises:
            OrderExecutionError: If order submission fails
        """
        # Runtime import to avoid circular dependency
        from tools.core.models import Order, ExecutionResult

        start_time = time.time()
        error_msg = None

        try:
            # Get symbol info for validation
            symbol_info = self._get_or_cache_symbol_info(order.symbol)

            # Build Binance API parameters based on order type
            order_params = self._build_order_params(order)

            # Validate and round order parameters
            order_params = OrderValidator.preprocess_order(order_params, symbol_info)

            # Request FULL response type to get fills array
            order_params["newOrderRespType"] = "FULL"

            # Submit order
            logger.info(
                f"Submitting {order.order_type.value} order: {order.side.value} "
                f"{order_params['quantity']} {order.symbol}"
            )
            response = self.client.create_order(**order_params)

            # Calculate latency
            latency_ms = (time.time() - start_time) * 1000

            # Parse response and create ExecutionResult
            result = self._parse_order_response(response, order)

            logger.info(
                f"Order submitted: {result.order_id} "
                f"status={result.status.value} latency={latency_ms:.0f}ms"
            )

            # Log metrics
            self._log_api_call("submit_order", latency_ms, True, symbol=order.symbol)

            return result

        except BinanceAPIException as e:
            latency_ms = (time.time() - start_time) * 1000
            error_msg = str(e)
            logger.error(f"Binance API error: {e}")
            self._log_api_call("submit_order", latency_ms, False, symbol=order.symbol, error=error_msg)
            raise ExchangeAPIError(f"Order submission failed: {e}") from e
        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            error_msg = str(e)
            logger.error(f"Order execution error: {e}")
            self._log_api_call("submit_order", latency_ms, False, symbol=order.symbol, error=error_msg)
            raise OrderExecutionError(f"Failed to submit order: {e}") from e

    def _build_order_params(self, order: 'Order') -> Dict:
        """
        Build Binance API parameters from Order object.

        Uses pattern matching (Python 3.10+) for order type discrimination.

        Args:
            order: Typed Order object

        Returns:
            Dict with Binance API parameters
        """
        # Runtime imports
        from tools.core.models import MarketOrder, LimitOrder, StopLossOrder, StopLossLimitOrder

        # Base parameters
        params = {
            "symbol": order.symbol,
            "side": order.side.value,  # Enum to string
            "quantity": order.quantity,
        }

        # Add type-specific parameters using pattern matching
        match order:
            case MarketOrder():
                params["type"] = "MARKET"

            case LimitOrder():
                params["type"] = "LIMIT"
                params["price"] = order.price
                params["timeInForce"] = order.time_in_force

            case StopLossOrder():
                params["type"] = "STOP_LOSS"
                params["stopPrice"] = order.stop_price

            case StopLossLimitOrder():
                params["type"] = "STOP_LOSS_LIMIT"
                params["price"] = order.price
                params["stopPrice"] = order.stop_price
                params["timeInForce"] = order.time_in_force

            case _:
                raise OrderExecutionError(f"Unsupported order type: {type(order)}")

        return params

    def _parse_order_response(self, response: Dict, original_order: 'Order') -> 'ExecutionResult':
        """
        Parse Binance API response into ExecutionResult.

        Args:
            response: Binance API response dict
            original_order: Original Order object submitted

        Returns:
            ExecutionResult with parsed data and enums
        """
        # Runtime import
        from tools.core.models import ExecutionResult

        # Parse fills array for commission and average price
        fills = response.get("fills", [])
        total_commission = sum(float(fill["commission"]) for fill in fills)
        commission_asset = fills[0]["commissionAsset"] if fills else "USDT"

        # Calculate average fill price
        if fills:
            total_value = sum(float(fill["price"]) * float(fill["qty"]) for fill in fills)
            total_qty = sum(float(fill["qty"]) for fill in fills)
            avg_price = total_value / total_qty if total_qty > 0 else 0.0
        else:
            # Use cummulativeQuoteQty for market orders if available
            if "cummulativeQuoteQty" in response:
                executed_qty = float(response.get("executedQty", 0))
                quote_qty = float(response["cummulativeQuoteQty"])
                avg_price = quote_qty / executed_qty if executed_qty > 0 else 0.0
            else:
                avg_price = float(response.get("price", 0))

        # If testnet and no fills, simulate commission
        if not fills and self.testnet:
            executed_qty = float(response.get("executedQty", 0))
            if "cummulativeQuoteQty" in response:
                order_value = float(response["cummulativeQuoteQty"])
            else:
                order_value = executed_qty * avg_price
            total_commission = order_value * self.commission_rate

        # Map Binance status to our OrderStatus enum
        binance_status = response["status"]
        status_mapping = {
            "NEW": OrderStatus.NEW,
            "PARTIALLY_FILLED": OrderStatus.PARTIALLY_FILLED,
            "FILLED": OrderStatus.FILLED,
            "CANCELED": OrderStatus.CANCELED,
            "REJECTED": OrderStatus.REJECTED,
            "EXPIRED": OrderStatus.EXPIRED,
        }
        status = status_mapping.get(binance_status, OrderStatus.REJECTED)

        filled_qty = float(response.get("executedQty", 0))
        orig_qty = float(response.get("origQty", 0))

        return ExecutionResult(
            order_id=str(response["orderId"]),
            symbol=response["symbol"],
            side=original_order.side,  # Use enum from original order
            order_type=original_order.order_type,  # Use enum from original order
            status=status,
            filled_quantity=filled_qty,
            average_price=avg_price,
            commission=total_commission,
            commission_asset=commission_asset,
            timestamp=datetime.fromtimestamp(response["transactTime"] / 1000),
            total_quantity=orig_qty,
            remaining_quantity=orig_qty - filled_qty,
        )

    def submit_orders(self, orders: List['Order']) -> List['Result']:
        """
        Submit multiple orders in batch.

        Args:
            orders: List of Order objects

        Returns:
            List of Result objects - Success[ExecutionResult] or Failure[OrderExecutionError]
        """
        # Runtime imports
        from tools.core.models import Success, Failure

        results = []

        for order in orders:
            try:
                execution_result = self.submit_order(order)
                results.append(Success(execution_result))
            except OrderExecutionError as e:
                results.append(Failure(e))
            except Exception as e:
                # Wrap unexpected errors
                results.append(Failure(OrderExecutionError(f"Unexpected error: {e}")))

        logger.info(
            f"Batch submission complete: "
            f"{sum(1 for r in results if r.is_ok())}/{len(results)} successful"
        )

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
