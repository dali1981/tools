"""Binance exchange implementation."""

import logging
from typing import Dict, List
from decimal import Decimal
from datetime import datetime

from binance.client import Client
from binance.exceptions import BinanceAPIException

from tools.execution.exchange.base import Exchange
from tools.execution.exchange.exceptions import ExchangeAPIError
from tools.execution.core.symbol_info import SymbolInfo
from tools.core.models import (
    Order, ExecutionResult, MarketOrder, LimitOrder,
    OrderSide, OrderStatus, OrderType
)

logger = logging.getLogger(__name__)


class BinanceExchange(Exchange):
    """
    Binance exchange implementation.

    Handles all Binance-specific API operations including:
    - Order submission and status queries
    - Account balance retrieval
    - Symbol info and exchange constraints
    - Response parsing and normalization
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        testnet: bool = True,
    ):
        """
        Initialize Binance exchange connection.

        Args:
            api_key: Binance API key
            api_secret: Binance API secret
            testnet: Use testnet if True, production otherwise
        """
        self.api_key = api_key
        self.api_secret = api_secret
        self.testnet = testnet

        # Initialize Binance client
        if testnet:
            self.client = Client(api_key, api_secret, testnet=True, tld="vision")
        else:
            self.client = Client(api_key, api_secret)

        # Cache for symbol info
        self._symbol_info_cache: Dict[str, SymbolInfo] = {}

        logger.info(f"Initialized BinanceExchange (testnet={testnet})")

    @property
    def name(self) -> str:
        return "Binance"

    def submit_order_raw(self, order_params: Dict) -> Dict:
        """Submit order to Binance API."""
        try:
            logger.debug(f"Submitting order to Binance: {order_params}")
            response = self.client.create_order(**order_params)
            logger.debug(f"Binance response: {response}")
            return response
        except BinanceAPIException as e:
            error_msg = f"Binance API error: {e}"
            logger.error(error_msg)
            raise ExchangeAPIError(error_msg) from e

    def get_symbol_info(self, symbol: str) -> SymbolInfo:
        """Get symbol info (with caching)."""
        if symbol not in self._symbol_info_cache:
            logger.debug(f"Cache miss for {symbol}, fetching from API")
            self._symbol_info_cache[symbol] = self._fetch_symbol_info(symbol)
        return self._symbol_info_cache[symbol]

    def get_exchange_info(self, symbols: List[str]) -> Dict[str, SymbolInfo]:
        """
        Fetch trading rules for multiple symbols (batch operation).

        Called once on startup to populate cache efficiently.
        """
        logger.info(f"Fetching exchange info for {len(symbols)} symbols")

        try:
            exchange_info = self.client.get_exchange_info()

            result = {}
            for symbol_data in exchange_info["symbols"]:
                symbol_name = symbol_data["symbol"]

                # Only process requested symbols
                if symbol_name not in symbols:
                    continue

                # Parse filters
                filters = {f["filterType"]: f for f in symbol_data["filters"]}

                # Extract LOT_SIZE
                lot_size = filters.get("LOT_SIZE", {})
                step_size_str = lot_size.get("stepSize", "0.001")
                step_size = Decimal(step_size_str)
                precision = self._get_precision(step_size_str)

                # Extract MIN_NOTIONAL
                min_notional_filter = filters.get("MIN_NOTIONAL") or filters.get("NOTIONAL")
                min_notional = Decimal(min_notional_filter.get("minNotional", "10.0")) if min_notional_filter else Decimal("10.0")

                # Extract PRICE_FILTER
                price_filter = filters.get("PRICE_FILTER", {})
                tick_size_str = price_filter.get("tickSize", "0.01")
                tick_size = Decimal(tick_size_str)

                # Get base and quote assets
                base_asset = symbol_data.get("baseAsset", "")
                quote_asset = symbol_data.get("quoteAsset", "")

                # Create SymbolInfo
                symbol_info = SymbolInfo(
                    symbol=symbol_name,
                    base_asset=base_asset,
                    quote_asset=quote_asset,
                    step_size=step_size,
                    min_qty=Decimal(lot_size.get("minQty", "0.0")),
                    max_qty=Decimal(lot_size.get("maxQty", "9000000.0")),
                    tick_size=tick_size,
                    min_notional=min_notional,
                    precision=precision,
                )

                # Cache and add to result
                self._symbol_info_cache[symbol_name] = symbol_info
                result[symbol_name] = symbol_info

                logger.debug(
                    f"{symbol_name}: precision={precision}, "
                    f"min_notional={min_notional}, "
                    f"step={step_size}"
                )

            logger.info(f"✓ Fetched exchange info for {len(result)} symbols")
            return result

        except BinanceAPIException as e:
            error_msg = f"Failed to fetch exchange info: {e}"
            logger.error(error_msg)
            raise ExchangeAPIError(error_msg) from e

    def _fetch_symbol_info(self, symbol: str) -> SymbolInfo:
        """Fetch single symbol info from API."""
        # Reuse get_exchange_info logic for single symbol
        result = self.get_exchange_info([symbol])
        if symbol not in result:
            raise ExchangeAPIError(f"Symbol {symbol} not found on {self.name}")
        return result[symbol]

    @staticmethod
    def _get_precision(step_size: str) -> int:
        """
        Calculate precision from step size.

        Examples:
            "0.001" -> 3
            "0.0001" -> 4
            "1.0" -> 0
        """
        step_str = str(step_size).rstrip('0')
        if '.' in step_str:
            return len(step_str.split('.')[1])
        return 0

    def get_account_balance(self) -> Dict[str, float]:
        """Get account balances."""
        try:
            logger.debug("Fetching account balance from Binance")
            account_info = self.client.get_account()

            balances = {}
            for balance in account_info["balances"]:
                asset = balance["asset"]
                free = float(balance["free"])
                locked = float(balance["locked"])
                total = free + locked

                # Only include non-zero balances
                if total > 0:
                    balances[asset] = total

            logger.debug(f"Account balances: {balances}")
            return balances

        except BinanceAPIException as e:
            error_msg = f"Failed to get account balance: {e}"
            logger.error(error_msg)
            raise ExchangeAPIError(error_msg) from e

    def get_order_status(self, order_id: str, symbol: str) -> Dict:
        """Get order status."""
        try:
            return self.client.get_order(symbol=symbol, orderId=order_id)
        except BinanceAPIException as e:
            raise ExchangeAPIError(f"Failed to get order status: {e}") from e

    def cancel_order(self, order_id: str, symbol: str) -> Dict:
        """Cancel order."""
        try:
            return self.client.cancel_order(symbol=symbol, orderId=order_id)
        except BinanceAPIException as e:
            raise ExchangeAPIError(f"Failed to cancel order: {e}") from e

    def build_order_params(self, order: Order) -> Dict:
        """
        Convert Order to Binance API parameters.

        Binance format:
        {
            "symbol": "BTCUSDT",
            "side": "BUY" | "SELL",
            "type": "MARKET" | "LIMIT" | ...,
            "quantity": 0.001,
            "price": 50000.0,  # For limit orders
            "timeInForce": "GTC",  # For limit orders
        }
        """
        params = {
            "symbol": order.symbol,
            "side": order.side.value.upper(),  # BUY or SELL
            "quantity": order.quantity,
        }

        # Order type-specific params
        match order:
            case MarketOrder():
                params["type"] = "MARKET"

            case LimitOrder():
                params["type"] = "LIMIT"
                params["price"] = order.price
                params["timeInForce"] = order.time_in_force or "GTC"

            # Add other order types as needed
            # case StopLossOrder(): ...

        return params

    def parse_order_response(self, response: Dict, original_order: Order) -> ExecutionResult:
        """
        Parse Binance response into ExecutionResult.

        Binance response format:
        {
            "orderId": 123456,
            "symbol": "BTCUSDT",
            "status": "FILLED",
            "executedQty": "0.001",
            "cummulativeQuoteQty": "50.5",
            "fills": [
                {"price": "50500", "qty": "0.001", "commission": "0.05", "commissionAsset": "USDT"}
            ]
        }
        """
        order_id = str(response.get("orderId", ""))
        status_str = response.get("status", "UNKNOWN")

        # Map Binance status to OrderStatus enum
        status_map = {
            "NEW": OrderStatus.NEW,
            "PARTIALLY_FILLED": OrderStatus.PARTIALLY_FILLED,
            "FILLED": OrderStatus.FILLED,
            "CANCELED": OrderStatus.CANCELED,
            "REJECTED": OrderStatus.REJECTED,
            "EXPIRED": OrderStatus.EXPIRED,
        }
        status = status_map.get(status_str, OrderStatus.NEW)

        # Parse fills
        executed_qty = float(response.get("executedQty", 0.0))
        executed_value = float(response.get("cummulativeQuoteQty", 0.0))

        # Calculate average price
        avg_price = executed_value / executed_qty if executed_qty > 0 else 0.0

        # Parse commission
        commission, commission_asset = self._parse_commission_from_fills(response)

        # If testnet and no commission, simulate it
        if self.testnet and commission == 0.0 and executed_value > 0:
            commission = executed_value * 0.001  # 0.1% default
            commission_asset = "USDT"
            logger.debug(f"Testnet: Simulated commission ${commission:.4f}")

        return ExecutionResult(
            order_id=order_id,
            symbol=original_order.symbol,
            side=original_order.side,
            order_type=original_order.order_type,
            status=status,
            filled_quantity=executed_qty,
            average_price=avg_price,
            commission=commission,
            commission_asset=commission_asset,
            timestamp=datetime.now(),
            total_quantity=original_order.quantity,
        )

    def _parse_commission_from_fills(self, response: Dict) -> tuple[float, str]:
        """
        Parse commission from fills array.

        Returns:
            (commission_amount, commission_asset)
        """
        fills = response.get("fills", [])
        if not fills:
            return (0.0, "USDT")

        # Sum commissions (could be in different assets)
        total_commission = 0.0
        commission_asset = fills[0].get("commissionAsset", "USDT")

        for fill in fills:
            total_commission += float(fill.get("commission", 0.0))

        return (total_commission, commission_asset)
