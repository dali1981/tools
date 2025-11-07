"""ExecutionEngine - Pure execution orchestration layer."""

import logging
import time
import sqlite3
from pathlib import Path
from typing import List
from datetime import datetime

from tools.execution.exchange.base import Exchange
from tools.execution.exchange.exceptions import ExchangeAPIError
from tools.execution.core.validation import OrderValidator
from tools.execution.core.account import Account
from tools.core.models import Order, ExecutionResult, Result, Success, Failure

logger = logging.getLogger(__name__)


class ExecutionEngine:
    """
    Pure execution orchestration layer.

    Responsibilities:
    - Validate orders using exchange constraints
    - Submit orders via Exchange interface
    - Track execution metrics
    - Batch processing with error handling
    - Comprehensive logging

    Does NOT:
    - Know about specific exchanges (uses Exchange interface)
    - Handle strategy logic
    - Manage portfolio state
    - Fetch market data
    """

    def __init__(
        self,
        exchange: Exchange,
        commission_rate: float = 0.001,
        track_metrics: bool = True,
        metrics_db_path: str = "execution_metrics.db",
    ):
        """
        Initialize execution engine.

        Args:
            exchange: Exchange implementation (BinanceExchange, MockExchange, etc.)
            commission_rate: Default commission rate (used for testnet simulation)
            track_metrics: Enable metrics tracking to SQLite
            metrics_db_path: Path to metrics database
        """
        self.exchange = exchange
        self.commission_rate = commission_rate
        self.track_metrics = track_metrics
        self.metrics_db_path = Path(metrics_db_path)

        if track_metrics:
            self._init_metrics_database()

        logger.info(
            f"Initialized ExecutionEngine (exchange={exchange.name}, "
            f"commission={commission_rate:.2%}, metrics={track_metrics})"
        )

    def validate_startup_balance(
        self,
        initial_capital: float,
        quote_asset: str = "USDT",
    ) -> Account:
        """
        Validate account has sufficient balance on startup.

        Args:
            initial_capital: Required capital for strategy
            quote_asset: Quote asset (usually USDT)

        Returns:
            Account object with current balances

        Raises:
            ExchangeAPIError: If account balance < initial_capital
        """
        logger.info("=" * 70)
        logger.info("BALANCE VALIDATION")
        logger.info("=" * 70)

        try:
            # Fetch actual balance from exchange
            balances = self.exchange.get_account_balance()
            account = Account(
                balances=balances,
                exchange=self.exchange.name,
                timestamp=datetime.now()
            )

            # Check quote asset balance
            actual_balance = account.get_balance(quote_asset)

            logger.info(f"Strategy requires: ${initial_capital:,.2f} {quote_asset}")
            logger.info(f"Account balance:   ${actual_balance:,.2f} {quote_asset}")
            logger.info(f"Exchange:          {self.exchange.name}")

            if actual_balance < initial_capital:
                deficit = initial_capital - actual_balance
                error_msg = (
                    f"\n❌ INSUFFICIENT BALANCE\n"
                    f"   Required: ${initial_capital:,.2f} {quote_asset}\n"
                    f"   Available: ${actual_balance:,.2f} {quote_asset}\n"
                    f"   Deficit: ${deficit:,.2f} {quote_asset}\n\n"
                    f"   Please fund your {self.exchange.name} account before trading.\n"
                    f"   Testnet: https://testnet.binance.vision/ (request from faucet)\n"
                )
                logger.error(error_msg)
                raise ExchangeAPIError(error_msg)

            logger.info(f"✓ Balance sufficient (surplus: ${actual_balance - initial_capital:,.2f})")
            logger.info("=" * 70)

            return account

        except ExchangeAPIError as e:
            logger.error(f"Failed to validate balance: {e}")
            raise

    def submit_order(self, order: Order) -> ExecutionResult:
        """
        Submit single order with validation and metrics.

        Flow:
        1. Get SymbolInfo from exchange
        2. Build exchange-specific params
        3. Submit to exchange
        4. Parse response
        5. Log metrics

        Args:
            order: Order to submit

        Returns:
            ExecutionResult with execution details

        Raises:
            ExchangeAPIError: If submission fails
        """
        start_time = time.time()

        try:
            logger.info(
                f"Submitting {order.order_type.value} order: "
                f"{order.side.value} {order.quantity} {order.symbol}"
            )

            # Step 1: Get symbol info
            symbol_info = self.exchange.get_symbol_info(order.symbol)

            # Step 2: Build exchange params
            order_params = self.exchange.build_order_params(order)

            # Add response type for detailed fills
            order_params["newOrderRespType"] = "FULL"

            # Step 3: Submit to exchange
            logger.debug(f"Exchange params: {order_params}")
            response = self.exchange.submit_order_raw(order_params)

            # Step 4: Parse response
            result = self.exchange.parse_order_response(response, order)

            # Step 5: Log metrics
            latency_ms = (time.time() - start_time) * 1000
            self._log_api_call(
                method="submit_order",
                latency_ms=latency_ms,
                success=True,
                symbol=order.symbol,
            )

            logger.info(
                f"✓ Order {result.order_id}: {result.status.value} "
                f"at ${result.average_price:.2f} "
                f"(latency={latency_ms:.0f}ms)"
            )

            return result

        except ExchangeAPIError as e:
            latency_ms = (time.time() - start_time) * 1000
            self._log_api_call(
                method="submit_order",
                latency_ms=latency_ms,
                success=False,
                symbol=order.symbol,
                error=str(e),
            )
            logger.error(f"❌ Order failed: {order.symbol} - {e}")
            raise

    def submit_orders(self, orders: List[Order]) -> List[Result]:
        """
        Submit batch of orders with individual error handling.

        Args:
            orders: List of orders to submit

        Returns:
            List of Result objects (Success or Failure)
        """
        logger.info(f"Submitting batch of {len(orders)} orders")

        results = []
        for i, order in enumerate(orders, 1):
            try:
                result = self.submit_order(order)
                results.append(Success(result))
                logger.debug(f"  [{i}/{len(orders)}] ✓ {order.symbol}")
            except Exception as e:
                results.append(Failure(str(e)))
                logger.debug(f"  [{i}/{len(orders)}] ❌ {order.symbol}: {e}")

        # Summary
        success_count = sum(1 for r in results if r.is_ok())
        failure_count = len(results) - success_count

        logger.info(
            f"Batch complete: {success_count} successful, {failure_count} failed"
        )

        return results

    def validate_orders(
        self,
        orders: List[Order],
        prices: dict[str, float],
    ) -> List[Result]:
        """
        Validate orders before submission.

        Args:
            orders: Orders to validate
            prices: Current market prices

        Returns:
            List of Result objects (Success or Failure)
        """
        logger.info(f"Validating {len(orders)} orders")

        # Fetch account balance
        try:
            balances = self.exchange.get_account_balance()
            account = Account(
                balances=balances,
                exchange=self.exchange.name,
                timestamp=datetime.now()
            )
        except ExchangeAPIError as e:
            logger.error(f"Failed to fetch account balance: {e}")
            return [Failure(f"Balance fetch failed: {e}") for _ in orders]

        # Fetch symbol info for all symbols
        symbols = list(set(order.symbol for order in orders))
        try:
            symbol_infos = self.exchange.get_exchange_info(symbols)
        except ExchangeAPIError as e:
            logger.error(f"Failed to fetch exchange info: {e}")
            return [Failure(f"Exchange info fetch failed: {e}") for _ in orders]

        # Validate each order
        results = []
        for order in orders:
            symbol_info = symbol_infos.get(order.symbol)
            price = prices.get(order.symbol)

            if not symbol_info:
                results.append(Failure(f"No symbol info for {order.symbol}"))
                continue

            if not price:
                results.append(Failure(f"No price for {order.symbol}"))
                continue

            validation = OrderValidator.validate_order(
                order, symbol_info, account, price
            )
            results.append(validation)

        # Summary
        valid_count = sum(1 for r in results if r.is_ok())
        invalid_count = len(results) - valid_count

        logger.info(
            f"Validation complete: {valid_count} valid, {invalid_count} invalid"
        )

        # Log invalid orders
        for order, result in zip(orders, results):
            if not result.is_ok():
                logger.warning(f"  ❌ {order.symbol}: {result.error}")

        return results

    def _init_metrics_database(self):
        """Initialize SQLite database for execution metrics."""
        self.metrics_db_path.parent.mkdir(parents=True, exist_ok=True)

        conn = sqlite3.connect(self.metrics_db_path)
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS api_calls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                method TEXT NOT NULL,
                symbol TEXT,
                latency_ms REAL NOT NULL,
                success INTEGER NOT NULL,
                error TEXT,
                exchange TEXT NOT NULL
            )
        """)

        conn.commit()
        conn.close()

        logger.info(f"Initialized execution metrics database: {self.metrics_db_path}")

    def _log_api_call(
        self,
        method: str,
        latency_ms: float,
        success: bool,
        symbol: str = None,
        error: str = None,
    ):
        """Log API call to metrics database."""
        if not self.track_metrics:
            return

        try:
            conn = sqlite3.connect(self.metrics_db_path)
            cursor = conn.cursor()

            cursor.execute(
                """
                INSERT INTO api_calls (timestamp, method, symbol, latency_ms, success, error, exchange)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now().isoformat(),
                    method,
                    symbol,
                    latency_ms,
                    1 if success else 0,
                    error,
                    self.exchange.name,
                )
            )

            conn.commit()
            conn.close()
        except Exception as e:
            logger.warning(f"Failed to log metrics: {e}")
