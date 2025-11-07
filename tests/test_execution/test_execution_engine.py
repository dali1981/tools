"""Unit tests for ExecutionEngine."""

import pytest
from pathlib import Path

from tools.core.models import MarketOrder, OrderSide


class TestExecutionEngineInit:
    """Test ExecutionEngine initialization."""

    def test_execution_engine_creation(self):
        """Test ExecutionEngine can be created with exchange."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange

        exchange = MockExchange()
        engine = ExecutionEngine(exchange, track_metrics=False)

        assert engine.exchange == exchange
        assert engine.commission_rate == 0.001  # Default
        assert engine.track_metrics is False

    def test_execution_engine_with_custom_settings(self):
        """Test ExecutionEngine with custom settings."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange

        exchange = MockExchange()
        engine = ExecutionEngine(
            exchange=exchange,
            commission_rate=0.002,
            track_metrics=True,
            metrics_db_path="test_metrics.db"
        )

        assert engine.commission_rate == 0.002
        assert engine.track_metrics is True


class TestExecutionEngineSubmitOrder:
    """Test single order submission."""

    def test_submit_order_success(self):
        """Test successful order submission."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange

        exchange = MockExchange(mock_balances={"USDT": 10000.0})
        engine = ExecutionEngine(exchange, track_metrics=False)

        order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
        result = engine.submit_order(order)

        assert result.symbol == "BTCUSDT"
        assert result.side == OrderSide.BUY
        assert result.filled_quantity == 0.001

    def test_submit_order_stores_metrics(self):
        """Test order submission with metrics tracking."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_metrics.db"

            exchange = MockExchange(mock_balances={"USDT": 10000.0})
            engine = ExecutionEngine(
                exchange,
                track_metrics=True,
                metrics_db_path=str(db_path)
            )

            order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
            result = engine.submit_order(order)

            assert result.filled_quantity == 0.001
            assert db_path.exists()


class TestExecutionEngineBatchSubmission:
    """Test batch order submission."""

    def test_submit_orders_batch(self):
        """Test batch order submission."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange

        exchange = MockExchange(mock_balances={"USDT": 10000.0})
        engine = ExecutionEngine(exchange, track_metrics=False)

        orders = [
            MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001),
            MarketOrder(symbol="ETHUSDT", side=OrderSide.BUY, quantity=0.01),
        ]

        results = engine.submit_orders(orders)

        assert len(results) == 2
        assert all(r.is_ok() for r in results)

    def test_submit_orders_partial_failure(self):
        """Test batch submission with some failures."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange
        from unittest.mock import patch

        exchange = MockExchange(mock_balances={"USDT": 10000.0})
        engine = ExecutionEngine(exchange, track_metrics=False)

        orders = [
            MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001),
            MarketOrder(symbol="ETHUSDT", side=OrderSide.BUY, quantity=0.01),
        ]

        # Mock second order to fail
        original_submit = engine.submit_order
        call_count = [0]

        def mock_submit(order):
            call_count[0] += 1
            if call_count[0] == 2:
                raise Exception("Simulated failure")
            return original_submit(order)

        with patch.object(engine, 'submit_order', side_effect=mock_submit):
            results = engine.submit_orders(orders)

        assert len(results) == 2
        assert results[0].is_ok()
        assert not results[1].is_ok()


class TestExecutionEngineBalanceValidation:
    """Test startup balance validation."""

    def test_validate_startup_balance_sufficient(self):
        """Test balance validation passes when sufficient."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange

        exchange = MockExchange(mock_balances={"USDT": 10000.0})
        engine = ExecutionEngine(exchange, track_metrics=False)

        # Should not raise
        account = engine.validate_startup_balance(initial_capital=5000.0)

        assert account.get_balance("USDT") == 10000.0
        assert account.exchange == "Mock"

    def test_validate_startup_balance_insufficient(self):
        """Test balance validation fails when insufficient."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange
        from tools.execution.exchange.exceptions import ExchangeAPIError

        exchange = MockExchange(mock_balances={"USDT": 500.0})
        engine = ExecutionEngine(exchange, track_metrics=False)

        with pytest.raises(ExchangeAPIError, match="INSUFFICIENT BALANCE"):
            engine.validate_startup_balance(initial_capital=1000.0)

    def test_validate_startup_balance_different_quote_asset(self):
        """Test balance validation with non-USDT quote asset."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange

        exchange = MockExchange(mock_balances={"BTC": 1.0, "USDT": 100.0})
        engine = ExecutionEngine(exchange, track_metrics=False)

        # Validate with BTC as quote asset
        account = engine.validate_startup_balance(
            initial_capital=0.5,
            quote_asset="BTC"
        )

        assert account.get_balance("BTC") == 1.0


class TestExecutionEngineOrderValidation:
    """Test order validation before submission."""

    def test_validate_orders_all_valid(self):
        """Test validation when all orders are valid."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange

        exchange = MockExchange(mock_balances={"USDT": 10000.0})
        engine = ExecutionEngine(exchange, track_metrics=False)

        orders = [
            MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001),
            MarketOrder(symbol="ETHUSDT", side=OrderSide.BUY, quantity=0.01),
        ]

        prices = {"BTCUSDT": 50000.0, "ETHUSDT": 3000.0}

        results = engine.validate_orders(orders, prices)

        assert len(results) == 2
        assert all(r.is_ok() for r in results)

    def test_validate_orders_insufficient_balance(self):
        """Test validation catches insufficient balance."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange

        exchange = MockExchange(mock_balances={"USDT": 100.0})  # Low balance
        engine = ExecutionEngine(exchange, track_metrics=False)

        orders = [
            MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.1),  # Needs $5000
        ]

        prices = {"BTCUSDT": 50000.0}

        results = engine.validate_orders(orders, prices)

        assert len(results) == 1
        assert not results[0].is_ok()
        assert "Insufficient balance" in results[0].error

    def test_validate_orders_below_min_notional(self):
        """Test validation catches orders below min notional."""
        from tools.execution.engines.execution_engine import ExecutionEngine
        from tools.execution.exchange import MockExchange

        exchange = MockExchange(mock_balances={"USDT": 10000.0})
        engine = ExecutionEngine(exchange, track_metrics=False)

        # Use 0.001 which is valid precision but value is only $0.10 (below $10 min notional)
        orders = [
            MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001),
        ]

        prices = {"BTCUSDT": 100.0}  # Low price so 0.001 * 100 = $0.10 (below $10 min)

        results = engine.validate_orders(orders, prices)

        assert len(results) == 1
        assert not results[0].is_ok()
        assert "below minimum" in results[0].error
