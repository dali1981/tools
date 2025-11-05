"""
Abstract base class for order executors.

Defines the interface that all executor implementations must follow.
"""
from abc import ABC, abstractmethod
from typing import Dict, List, Optional


class BaseExecutor(ABC):
    """
    Abstract base class for order execution.

    Executors are responsible for:
    - Submitting orders to an exchange
    - Fetching order status
    - Fetching account balances and positions
    - Managing connection state

    They should NOT contain strategy logic (position checks, signal generation, etc.)
    """

    @abstractmethod
    def submit_order(
        self,
        symbol: str,
        side: str,  # "BUY" or "SELL"
        quantity: float,
        order_type: str = "MARKET",
        price: Optional[float] = None,
        **kwargs
    ) -> Dict:
        """
        Submit a single order to the exchange.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            side: Order side ("BUY" or "SELL")
            quantity: Order quantity in base asset
            order_type: Order type ("MARKET", "LIMIT", etc.)
            price: Limit price (required for LIMIT orders)
            **kwargs: Additional exchange-specific parameters

        Returns:
            Dict with order result:
            {
                "order_id": str,
                "symbol": str,
                "side": str,
                "quantity": float,
                "price": float,
                "status": str,
                "filled_quantity": float,
                "commission": float,
                "timestamp": datetime,
            }
        """
        pass

    @abstractmethod
    def submit_orders(self, orders: List[Dict]) -> List[Dict]:
        """
        Submit multiple orders in batch.

        Args:
            orders: List of order dicts, each containing:
                {
                    "symbol": str,
                    "side": str,
                    "quantity": float,
                    "order_type": str,
                    "price": float (optional),
                }

        Returns:
            List of order results (same format as submit_order)
        """
        pass

    @abstractmethod
    def get_order_status(self, order_id: str, symbol: str) -> Dict:
        """
        Get the status of a specific order.

        Args:
            order_id: Exchange order ID
            symbol: Trading symbol

        Returns:
            Dict with current order status
        """
        pass

    @abstractmethod
    def cancel_order(self, order_id: str, symbol: str) -> Dict:
        """
        Cancel a pending order.

        Args:
            order_id: Exchange order ID
            symbol: Trading symbol

        Returns:
            Dict with cancellation result
        """
        pass

    @abstractmethod
    def get_account_balance(self) -> Dict[str, float]:
        """
        Get current account balances for all assets.

        Returns:
            Dict mapping asset symbols to available balances:
            {"BTC": 0.5, "USDT": 10000.0, ...}
        """
        pass

    @abstractmethod
    def get_positions(self) -> Dict[str, Dict]:
        """
        Get current positions for all symbols.

        Returns:
            Dict mapping symbols to position info:
            {
                "BTCUSDT": {
                    "quantity": 0.1,
                    "entry_price": 67000.0,
                    "current_price": 68000.0,
                    "unrealized_pnl": 100.0,
                    "side": "LONG"
                },
                ...
            }
        """
        pass

    @abstractmethod
    def get_position(self, symbol: str) -> Dict:
        """
        Get current position for a specific symbol.

        Args:
            symbol: Trading symbol

        Returns:
            Dict with position info (same format as get_positions)
        """
        pass
