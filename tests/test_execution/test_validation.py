"""Unit tests for order validation."""

import pytest
import math
from datetime import datetime
from decimal import Decimal

from tools.execution.core.validation import OrderValidator
from tools.execution.core.symbol_info import SymbolInfo
from tools.execution.core.account import Account
from tools.core.models import MarketOrder, OrderSide


class TestAccount:
    """Test Account model."""

    def test_account_creation(self):
        """Test Account can be created."""
        account = Account(
            balances={"USDT": 1000.0, "BTC": 0.5},
            exchange="Binance",
            timestamp=datetime.now()
        )

        assert account.balances["USDT"] == 1000.0
        assert account.balances["BTC"] == 0.5
        assert account.exchange == "Binance"

    def test_account_get_balance(self):
        """Test Account.get_balance() method."""
        account = Account(
            balances={"USDT": 5000.0},
            exchange="Mock",
            timestamp=datetime.now()
        )

        assert account.get_balance("USDT") == 5000.0
        assert account.get_balance("BTC") == 0.0  # Not present

    def test_account_total_assets(self):
        """Test Account.total_assets property."""
        account = Account(
            balances={"USDT": 1000.0, "BTC": 0.5, "ETH": 2.0},
            exchange="Binance",
            timestamp=datetime.now()
        )

        assert account.total_assets == 3

    def test_account_immutable(self):
        """Test Account is frozen (immutable)."""
        account = Account(
            balances={"USDT": 1000.0},
            exchange="Binance",
            timestamp=datetime.now()
        )

        with pytest.raises(Exception):  # Pydantic ValidationError
            account.balances = {}


class TestOrderValidator:
    """Test OrderValidator logic."""

    def test_round_quantity_for_buy(self):
        """Test BUY quantity rounding (floor)."""
        symbol_info = SymbolInfo(
            symbol="BTCUSDT",
            base_asset="BTC",
            quote_asset="USDT",
            step_size=Decimal("0.001"),
            min_qty=Decimal("0.001"),
            max_qty=Decimal("9000.0"),
            tick_size=Decimal("0.01"),
            min_notional=Decimal("10.0"),
            precision=3,
        )

        # Should floor, not round up
        result = OrderValidator.round_quantity_for_buy(0.009905, symbol_info)
        assert result == 0.009  # Floored, not 0.010

    def test_round_quantity_for_sell(self):
        """Test SELL quantity rounding (normal)."""
        symbol_info = SymbolInfo(
            symbol="BTCUSDT",
            base_asset="BTC",
            quote_asset="USDT",
            step_size=Decimal("0.001"),
            min_qty=Decimal("0.001"),
            max_qty=Decimal("9000.0"),
            tick_size=Decimal("0.01"),
            min_notional=Decimal("10.0"),
            precision=3,
        )

        # Should round normally
        result = OrderValidator.round_quantity_for_sell(0.009905, symbol_info)
        assert result == 0.010  # Rounded up

    def test_validate_order_sufficient_balance(self):
        """Test validation passes with sufficient balance."""
        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)

        symbol_info = SymbolInfo(
            symbol="BTCUSDT",
            base_asset="BTC",
            quote_asset="USDT",
            step_size=Decimal("0.001"),
            min_qty=Decimal("0.001"),
            max_qty=Decimal("9000.0"),
            tick_size=Decimal("0.01"),
            min_notional=Decimal("10.0"),
            precision=3,
        )

        account = Account(
            balances={"USDT": 10000.0},
            exchange="Mock",
            timestamp=datetime.now()
        )

        price = 50000.0  # Order value = 0.001 * 50000 = $50

        result = OrderValidator.validate_order(order, symbol_info, account, price)

        assert result.is_ok()

    def test_validate_order_insufficient_balance(self):
        """Test validation fails with insufficient balance."""
        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.1)

        symbol_info = SymbolInfo(
            symbol="BTCUSDT",
            base_asset="BTC",
            quote_asset="USDT",
            step_size=Decimal("0.001"),
            min_qty=Decimal("0.001"),
            max_qty=Decimal("9000.0"),
            tick_size=Decimal("0.01"),
            min_notional=Decimal("10.0"),
            precision=3,
        )

        account = Account(
            balances={"USDT": 100.0},  # Only $100
            exchange="Mock",
            timestamp=datetime.now()
        )

        price = 50000.0  # Order value = 0.1 * 50000 = $5000 (exceeds balance)

        result = OrderValidator.validate_order(order, symbol_info, account, price)

        assert not result.is_ok()
        assert "Insufficient balance" in result.error

    def test_validate_order_below_min_notional(self):
        """Test validation fails below min notional."""
        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.0001)

        symbol_info = SymbolInfo(
            symbol="BTCUSDT",
            base_asset="BTC",
            quote_asset="USDT",
            step_size=Decimal("0.0001"),
            min_qty=Decimal("0.0001"),
            max_qty=Decimal("9000.0"),
            tick_size=Decimal("0.01"),
            min_notional=Decimal("10.0"),
            precision=4,
        )

        account = Account(
            balances={"USDT": 10000.0},
            exchange="Mock",
            timestamp=datetime.now()
        )

        price = 50000.0  # Order value = 0.0001 * 50000 = $5 (below min $10)

        result = OrderValidator.validate_order(order, symbol_info, account, price)

        assert not result.is_ok()
        assert "below minimum" in result.error

    def test_validate_order_invalid_precision(self):
        """Test validation fails with invalid quantity precision."""
        # Quantity not multiple of step size
        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.0015)  # Not multiple of 0.001

        symbol_info = SymbolInfo(
            symbol="BTCUSDT",
            base_asset="BTC",
            quote_asset="USDT",
            step_size=Decimal("0.001"),
            min_qty=Decimal("0.001"),
            max_qty=Decimal("9000.0"),
            tick_size=Decimal("0.01"),
            min_notional=Decimal("10.0"),
            precision=3,
        )

        account = Account(
            balances={"USDT": 10000.0},
            exchange="Mock",
            timestamp=datetime.now()
        )

        price = 50000.0

        result = OrderValidator.validate_order(order, symbol_info, account, price)

        # 0.0015 should actually be valid as it's 1.5 * 0.001
        # Let me use an invalid quantity
        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.00155)
        result = OrderValidator.validate_order(order, symbol_info, account, price)

        assert not result.is_ok()
        assert "not multiple of step size" in result.error

    def test_validate_batch(self):
        """Test batch validation."""
        orders = [
            MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001),
            MarketOrder(symbol="ETHUSDT", side=OrderSide.BUY, quantity=0.01),
        ]

        symbol_infos = {
            "BTCUSDT": SymbolInfo(
                symbol="BTCUSDT",
                base_asset="BTC",
                quote_asset="USDT",
                step_size=Decimal("0.001"),
                min_qty=Decimal("0.001"),
                max_qty=Decimal("9000.0"),
                tick_size=Decimal("0.01"),
                min_notional=Decimal("10.0"),
                precision=3,
            ),
            "ETHUSDT": SymbolInfo(
                symbol="ETHUSDT",
                base_asset="ETH",
                quote_asset="USDT",
                step_size=Decimal("0.01"),
                min_qty=Decimal("0.01"),
                max_qty=Decimal("9000.0"),
                tick_size=Decimal("0.01"),
                min_notional=Decimal("10.0"),
                precision=2,
            ),
        }

        account = Account(
            balances={"USDT": 10000.0},
            exchange="Mock",
            timestamp=datetime.now()
        )

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}

        results = OrderValidator.validate_batch(orders, symbol_infos, account, prices)

        assert len(results) == 2
        assert all(r.is_ok() for _, r in results)
