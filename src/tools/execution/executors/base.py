"""
Abstract base class for order executors.

Defines the interface that all executor implementations must follow.
"""
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from tools.core.models import Order, ExecutionResult, Result
    from tools.execution.core.exceptions import OrderExecutionError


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
    def submit_order(self, order: 'Order') -> 'ExecutionResult':
        """
        Submit a single order to the exchange.

        Args:
            order: Typed Order object (MarketOrder, LimitOrder, StopLossOrder, etc.)

        Returns:
            ExecutionResult with order details and status

        Raises:
            OrderExecutionError: If order submission fails
            InsufficientBalanceError: If account lacks funds
            InvalidOrderError: If order parameters are invalid

        Example:
            >>> from tools.core.models import MarketOrder, OrderSide
            >>> order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
            >>> result = executor.submit_order(order)
            >>> if result.is_filled:
            ...     print(f"Filled at ${result.average_price:.2f}")
        """
        pass

    @abstractmethod
    def submit_orders(self, orders: List['Order']) -> List['Result']:
        """
        Submit multiple orders in batch.

        Args:
            orders: List of Order objects

        Returns:
            List of Result objects - Success[ExecutionResult] or Failure[OrderExecutionError]
            Each result can be checked individually for success/failure.

        Example:
            >>> results = executor.submit_orders([order1, order2, order3])
            >>> for i, result in enumerate(results):
            ...     if result.is_ok():
            ...         exec_result = result.unwrap()
            ...         print(f"Order {i+1} filled: {exec_result.order_id}")
            ...     else:
            ...         print(f"Order {i+1} failed: {result.error}")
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
