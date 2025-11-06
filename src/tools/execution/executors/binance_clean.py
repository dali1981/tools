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
        # Start timing
        start_time = time.time()
        error_msg = None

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

            # Request FULL response type to get fills array
            order_params["newOrderRespType"] = "FULL"

            # Submit order
            logger.info(
                f"Submitting {side} order: {symbol} "
                f"qty={order_params['quantity']} (rounded from {quantity})"
            )
            response = self.client.create_order(**order_params)

            # Calculate latency
            latency_ms = (time.time() - start_time) * 1000

            # Calculate order value for commission calculation
            filled_qty = float(response.get("executedQty", 0))
            # For market orders, use cummulativeQuoteQty; for limit orders, use price
            if "cummulativeQuoteQty" in response:
                order_value = float(response["cummulativeQuoteQty"])
            else:
                avg_price = float(response.get("price", 0))
                order_value = filled_qty * avg_price

            # Calculate commission
            commission = self._calculate_commission(response, order_value)

            # Parse response
            result = {
                "order_id": str(response["orderId"]),
                "symbol": response["symbol"],
                "side": response["side"],
                "quantity": float(response["origQty"]),
                "price": float(response.get("price", 0)),
                "status": response["status"],
                "filled_quantity": filled_qty,
                "commission": commission,
                "timestamp": datetime.fromtimestamp(response["transactTime"] / 1000),
            }

            logger.info(
                f"Order submitted: {result['order_id']} "
                f"status={result['status']} latency={latency_ms:.0f}ms"
            )

            # Log metrics
            self._log_api_call("submit_order", latency_ms, True, symbol=symbol)

            return result

        except BinanceAPIException as e:
            latency_ms = (time.time() - start_time) * 1000
            error_msg = str(e)
            logger.error(f"Binance API error: {e}")
            self._log_api_call("submit_order", latency_ms, False, symbol=symbol, error=error_msg)
            raise ExchangeAPIError(f"Order submission failed: {e}") from e
        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            error_msg = str(e)
            logger.error(f"Order execution error: {e}")
            self._log_api_call("submit_order", latency_ms, False, symbol=symbol, error=error_msg)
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
