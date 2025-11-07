"""Mock exchange for testing (no real API calls)."""

from typing import Dict, List
import uuid
from decimal import Decimal
from datetime import datetime

from tools.execution.exchange.base import Exchange
from tools.execution.core.symbol_info import SymbolInfo
from tools.core.models import (
    Order, ExecutionResult, OrderStatus, OrderType,
    MarketOrder, LimitOrder
)


class MockExchange(Exchange):
    """
    Mock exchange for testing purposes.

    Simulates exchange behavior without making real API calls.
    Useful for unit tests and development.
    """

    def __init__(self, mock_balances: Dict[str, float] = None):
        """
        Initialize mock exchange.

        Args:
            mock_balances: Initial account balances. Defaults to {"USDT": 10000.0}
        """
        self._balances = mock_balances or {"USDT": 10000.0}
        self._symbol_infos: Dict[str, SymbolInfo] = {}
        self._orders: Dict[str, Dict] = {}

    @property
    def name(self) -> str:
        return "Mock"

    def submit_order_raw(self, order_params: Dict) -> Dict:
        """
        Simulate order submission.

        Returns a mock successful response.
        """
        order_id = str(uuid.uuid4())
        quantity = order_params.get("quantity", 0.0)
        symbol = order_params.get("symbol", "UNKNOWN")

        # Mock price (simplified)
        mock_price = 50000.0 if "BTC" in symbol else 3000.0

        response = {
            "orderId": order_id,
            "symbol": symbol,
            "status": "FILLED",
            "executedQty": str(quantity),
            "cummulativeQuoteQty": str(quantity * mock_price),
            "fills": [
                {
                    "price": str(mock_price),
                    "qty": str(quantity),
                    "commission": str(quantity * mock_price * 0.001),
                    "commissionAsset": "USDT"
                }
            ]
        }

        # Store order
        self._orders[order_id] = response
        return response

    def get_symbol_info(self, symbol: str) -> SymbolInfo:
        """Return mock symbol info."""
        if symbol not in self._symbol_infos:
            # Parse base and quote assets from symbol
            # Assume format like "BTCUSDT"
            if "USDT" in symbol:
                base_asset = symbol.replace("USDT", "")
                quote_asset = "USDT"
            elif "BTC" in symbol:
                base_asset = symbol.replace("BTC", "")
                quote_asset = "BTC"
            else:
                base_asset = symbol[:3]
                quote_asset = symbol[3:]

            self._symbol_infos[symbol] = SymbolInfo(
                symbol=symbol,
                base_asset=base_asset,
                quote_asset=quote_asset,
                step_size=Decimal("0.001"),
                min_qty=Decimal("0.001"),
                max_qty=Decimal("9000.0"),
                tick_size=Decimal("0.01"),
                min_notional=Decimal("10.0"),
                precision=3,
            )
        return self._symbol_infos[symbol]

    def get_exchange_info(self, symbols: List[str]) -> Dict[str, SymbolInfo]:
        """Return mock exchange info for all requested symbols."""
        return {symbol: self.get_symbol_info(symbol) for symbol in symbols}

    def get_account_balance(self) -> Dict[str, float]:
        """Return mock account balances."""
        return self._balances.copy()

    def get_order_status(self, order_id: str, symbol: str) -> Dict:
        """Return mock order status."""
        if order_id in self._orders:
            return self._orders[order_id]
        return {"orderId": order_id, "status": "FILLED"}

    def cancel_order(self, order_id: str, symbol: str) -> Dict:
        """Simulate order cancellation."""
        return {"orderId": order_id, "status": "CANCELED"}

    def build_order_params(self, order: Order) -> Dict:
        """
        Convert Order to mock exchange parameters.

        Simplified version - just extracts basic fields.
        """
        params = {
            "symbol": order.symbol,
            "side": order.side.value,
            "quantity": order.quantity,
            "type": "MARKET"  # Simplified
        }

        # Handle limit orders
        if isinstance(order, LimitOrder):
            params["type"] = "LIMIT"
            params["price"] = order.price
            params["timeInForce"] = order.time_in_force or "GTC"

        return params

    def parse_order_response(self, response: Dict, original_order: Order) -> ExecutionResult:
        """
        Parse mock response into ExecutionResult.

        Converts mock exchange response format to our standard ExecutionResult model.
        """
        order_id = response["orderId"]
        status_str = response.get("status", "FILLED")

        # Map status
        status_map = {
            "NEW": OrderStatus.NEW,
            "FILLED": OrderStatus.FILLED,
            "CANCELED": OrderStatus.CANCELED,
            "REJECTED": OrderStatus.REJECTED,
        }
        status = status_map.get(status_str, OrderStatus.FILLED)

        # Parse execution details
        executed_qty = float(response.get("executedQty", 0.0))
        executed_value = float(response.get("cummulativeQuoteQty", 0.0))
        avg_price = executed_value / executed_qty if executed_qty > 0 else 0.0

        # Parse commission
        fills = response.get("fills", [])
        commission = 0.0
        commission_asset = "USDT"

        if fills:
            commission = float(fills[0].get("commission", 0.0))
            commission_asset = fills[0].get("commissionAsset", "USDT")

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
