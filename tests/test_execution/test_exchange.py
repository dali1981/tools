"""Unit tests for Exchange implementations."""

import pytest
from datetime import datetime

from tools.core.models import MarketOrder, LimitOrder, OrderSide, OrderStatus, OrderType
from tools.execution.core.symbol_info import SymbolInfo


class TestMockExchange:
    """Test MockExchange implementation."""

    def test_mock_exchange_name(self):
        """Test MockExchange returns correct name."""
        from tools.execution.exchange.mock import MockExchange

        exchange = MockExchange()
        assert exchange.name == "Mock"

    def test_mock_exchange_get_balance(self):
        """Test MockExchange balance query."""
        from tools.execution.exchange.mock import MockExchange

        exchange = MockExchange(mock_balances={"USDT": 5000.0, "BTC": 0.5})
        balances = exchange.get_account_balance()

        assert balances["USDT"] == 5000.0
        assert balances["BTC"] == 0.5
        assert len(balances) == 2

    def test_mock_exchange_get_balance_default(self):
        """Test MockExchange with default balance."""
        from tools.execution.exchange.mock import MockExchange

        exchange = MockExchange()
        balances = exchange.get_account_balance()

        # Default should have USDT balance
        assert "USDT" in balances
        assert balances["USDT"] > 0

    def test_mock_exchange_get_symbol_info(self):
        """Test MockExchange symbol info retrieval."""
        from tools.execution.exchange.mock import MockExchange

        exchange = MockExchange()
        info = exchange.get_symbol_info("BTCUSDT")

        assert isinstance(info, SymbolInfo)
        assert info.symbol == "BTCUSDT"
        assert info.precision >= 0
        assert info.min_notional > 0

    def test_mock_exchange_get_exchange_info_batch(self):
        """Test MockExchange batch symbol info retrieval."""
        from tools.execution.exchange.mock import MockExchange

        exchange = MockExchange()
        symbols = ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
        info_dict = exchange.get_exchange_info(symbols)

        assert len(info_dict) == 3
        assert all(symbol in info_dict for symbol in symbols)
        assert all(isinstance(info, SymbolInfo) for info in info_dict.values())

    def test_mock_exchange_build_order_params_market(self):
        """Test MockExchange builds correct params for market order."""
        from tools.execution.exchange.mock import MockExchange

        exchange = MockExchange()
        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)

        params = exchange.build_order_params(order)

        assert params["symbol"] == "BTCUSDT"
        assert params["side"] == OrderSide.BUY.value
        assert params["quantity"] == 0.001
        assert params["type"] == "MARKET"

    def test_mock_exchange_build_order_params_limit(self):
        """Test MockExchange builds correct params for limit order."""
        from tools.execution.exchange.mock import MockExchange

        exchange = MockExchange()
        order = LimitOrder(
            symbol="ETHUSDT",
            side=OrderSide.SELL,
            quantity=1.0,
            price=3000.0,
            time_in_force="GTC"
        )

        params = exchange.build_order_params(order)

        assert params["symbol"] == "ETHUSDT"
        assert params["side"] == OrderSide.SELL.value
        assert params["quantity"] == 1.0
        # Note: MockExchange may simplify this

    def test_mock_exchange_submit_order_raw(self):
        """Test MockExchange order submission."""
        from tools.execution.exchange.mock import MockExchange

        exchange = MockExchange(mock_balances={"USDT": 10000.0})
        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
        params = exchange.build_order_params(order)

        response = exchange.submit_order_raw(params)

        assert "orderId" in response
        assert response["symbol"] == "BTCUSDT"
        assert response["status"] == "FILLED"
        assert "executedQty" in response

    def test_mock_exchange_parse_order_response(self):
        """Test MockExchange response parsing."""
        from tools.execution.exchange.mock import MockExchange

        exchange = MockExchange()
        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
        params = exchange.build_order_params(order)
        response = exchange.submit_order_raw(params)

        result = exchange.parse_order_response(response, order)

        assert result.symbol == "BTCUSDT"
        assert result.side == OrderSide.BUY
        assert result.order_type == OrderType.MARKET
        assert result.status == OrderStatus.FILLED
        assert result.total_quantity == 0.001
        assert result.filled_quantity > 0
        assert result.average_price > 0
        assert result.timestamp is not None

    def test_mock_exchange_get_order_status(self):
        """Test MockExchange order status query."""
        from tools.execution.exchange.mock import MockExchange

        exchange = MockExchange()
        status = exchange.get_order_status("12345", "BTCUSDT")

        assert "orderId" in status
        assert "status" in status

    def test_mock_exchange_cancel_order(self):
        """Test MockExchange order cancellation."""
        from tools.execution.exchange.mock import MockExchange

        exchange = MockExchange()
        result = exchange.cancel_order("12345", "BTCUSDT")

        assert "orderId" in result
        assert result["status"] == "CANCELED"


class TestBinanceExchange:
    """Test BinanceExchange implementation."""

    # Note: These tests would require actual Binance API credentials
    # For now, we'll focus on MockExchange tests
    # Integration tests with real Binance can be added later

    def test_binance_exchange_name(self):
        """Test BinanceExchange returns correct name."""
        from tools.execution.exchange.binance import BinanceExchange

        # This test doesn't require API calls
        exchange = BinanceExchange(
            api_key="test_key",
            api_secret="test_secret",
            testnet=True
        )
        assert exchange.name == "Binance"

    def test_binance_exchange_initialization(self):
        """Test BinanceExchange initializes correctly."""
        from tools.execution.exchange.binance import BinanceExchange

        exchange = BinanceExchange(
            api_key="test_key",
            api_secret="test_secret",
            testnet=True
        )

        assert exchange.api_key == "test_key"
        assert exchange.testnet is True
        assert hasattr(exchange, "client")
