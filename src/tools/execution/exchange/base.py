from abc import ABC, abstractmethod
from typing import Dict, List

from tools.core.models import Order, ExecutionResult
from tools.execution.core.symbol_info import SymbolInfo


class Exchange(ABC):
    """
    Abstract interface for exchange operations.

    This interface separates exchange-specific API operations from execution orchestration.
    Implementations handle exchange-specific formatting, API calls, and response parsing.

    Implementations: BinanceExchange, KrakenExchange, MockExchange
    """

    @abstractmethod
    def submit_order_raw(self, order_params: Dict) -> Dict:
        """
        Submit order to exchange API.

        Args:
            order_params: Exchange-specific order parameters

        Returns:
            Raw exchange response (dict)

        Raises:
            ExchangeAPIError: If API call fails
        """
        pass

    @abstractmethod
    def get_symbol_info(self, symbol: str) -> SymbolInfo:
        """
        Get trading rules for symbol.

        Returns:
            SymbolInfo with quantity_precision, min_notional, etc.

        Raises:
            ExchangeAPIError: If symbol not found or API call fails
        """
        pass

    @abstractmethod
    def get_exchange_info(self, symbols: List[str]) -> Dict[str, SymbolInfo]:
        """
        Fetch trading rules for multiple symbols (batch operation).

        Called once on startup for efficient batch fetching.

        Args:
            symbols: List of symbol names (e.g., ["BTCUSDT", "ETHUSDT"])

        Returns:
            Dictionary mapping symbol names to SymbolInfo objects

        Raises:
            ExchangeAPIError: If API call fails
        """
        pass

    @abstractmethod
    def get_account_balance(self) -> Dict[str, float]:
        """
        Get account balances for all assets.

        Returns:
            Dictionary mapping asset names to available balances
            Example: {"USDT": 1000.0, "BTC": 0.5, "ETH": 2.0}
            Only non-zero balances are included.

        Raises:
            ExchangeAPIError: If API call fails
        """
        pass

    @abstractmethod
    def get_order_status(self, order_id: str, symbol: str) -> Dict:
        """
        Get current status of an order.

        Args:
            order_id: Exchange order ID
            symbol: Trading pair symbol

        Returns:
            Raw exchange response with order status

        Raises:
            ExchangeAPIError: If order not found or API call fails
        """
        pass

    @abstractmethod
    def cancel_order(self, order_id: str, symbol: str) -> Dict:
        """
        Cancel a pending order.

        Args:
            order_id: Exchange order ID
            symbol: Trading pair symbol

        Returns:
            Raw exchange response

        Raises:
            ExchangeAPIError: If order not found or API call fails
        """
        pass

    @abstractmethod
    def build_order_params(self, order: Order) -> Dict:
        """
        Convert Order object to exchange-specific parameters.

        Each exchange has different parameter names and formats:
        - Binance: {"symbol": "BTCUSDT", "side": "BUY", "type": "MARKET", ...}
        - Kraken: {"pair": "XXBTZUSD", "type": "buy", "ordertype": "market", ...}

        Args:
            order: Typed Order object (MarketOrder, LimitOrder, etc.)

        Returns:
            Dictionary of exchange-specific parameters ready for API submission
        """
        pass

    @abstractmethod
    def parse_order_response(self, response: Dict, original_order: Order) -> ExecutionResult:
        """
        Parse exchange response into ExecutionResult.

        Each exchange has different response formats. This method normalizes
        the response into our standard ExecutionResult model.

        Args:
            response: Raw exchange API response
            original_order: Original Order object that was submitted

        Returns:
            ExecutionResult with normalized order execution details
        """
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        """
        Exchange name identifier.

        Returns:
            Exchange name (e.g., 'Binance', 'Kraken', 'Mock')
        """
        pass
