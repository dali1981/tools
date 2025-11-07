# Execution Architecture Refactoring Plan

**Author:** Architecture Refactoring Team
**Date:** 2025-11-07
**Status:** Planning Phase
**Goal:** Separate exchange operations from execution orchestration, then implement balance sync and order validation features

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Current Architecture Analysis](#current-architecture-analysis)
3. [Proposed Architecture](#proposed-architecture)
4. [Detailed Implementation Plan](#detailed-implementation-plan)
5. [Migration Strategy](#migration-strategy)
6. [Testing Strategy](#testing-strategy)
7. [Rollout Timeline](#rollout-timeline)

---

## Executive Summary

### Problem Statement

The current `BinanceExecutor` conflates two distinct concerns:
1. **Exchange operations** (Binance API calls, request/response formatting)
2. **Execution orchestration** (validation, metrics, batch processing)

This tight coupling causes:
- Difficulty adding new exchanges (Kraken, Coinbase)
- Hard to test (requires live Binance connection)
- Leaky abstractions (market data modules reach into `.client`)
- Order sizing bugs (no balance sync, incorrect rounding)

### Solution

Refactor into clean abstractions:
- **Exchange** (interface) → Exchange-specific API operations
- **BinanceExchange** (concrete) → Binance implementation
- **ExecutionEngine** → Universal orchestration logic
- **Account** (model) → Account state from exchange

Then implement critical features:
- Balance synchronization on startup
- Pre-order validation (balance, min notional, precision)
- Asset-specific rounding (fetch from Binance exchangeInfo)
- Comprehensive logging

### Success Criteria

- ✅ Orders never exceed available account balance
- ✅ Orders respect exchange constraints (min notional, LOT_SIZE)
- ✅ System errors on startup if underfunded
- ✅ All existing tests pass (153+ tests)
- ✅ No breaking changes for existing code
- ✅ Clear deprecation path for old API

---

## Current Architecture Analysis

### BinanceExecutor Responsibilities (Mixed)

**File:** `src/tools/execution/executors/binance_clean.py`

```python
class BinanceExecutor(BaseExecutor):
    # EXCHANGE-SPECIFIC (should be in Exchange)
    self.client: Client                    # Binance SDK
    def submit_order(order) -> ExecutionResult
    def get_account_balance() -> Dict
    def get_symbol_info(symbol) -> SymbolInfo
    def _build_order_params(order) -> Dict
    def _parse_order_response(response) -> ExecutionResult

    # ORCHESTRATION (should be in ExecutionEngine)
    def submit_orders(orders) -> List[Result]  # Batch processing
    self.commission_rate: float                # Configuration
    self.track_metrics: bool                   # Metrics flag
    def _init_metrics_database()              # Metrics setup
    def _log_api_call(...)                     # Metrics logging
```

### Current Order Submission Flow

```
User Code
  ↓
OrderGenerator.generate_orders()
  → Creates Order objects
  ↓
TradingSession.run_iteration()
  → executor.submit_order(order)
     ↓
     BinanceExecutor.submit_order()
       1. Get SymbolInfo (cached or API call)
       2. Build Binance params ← EXCHANGE-SPECIFIC
       3. Call self.client.create_order() ← EXCHANGE-SPECIFIC
       4. Parse response ← EXCHANGE-SPECIFIC
       5. Calculate commission ← EXCHANGE-SPECIFIC
       6. Log metrics ← ORCHESTRATION
       7. Return ExecutionResult
```

### Issues Identified

1. **No Balance Synchronization**
   - `PortfolioManager` uses hardcoded `initial_balance=$1000`
   - Never queries actual exchange balance
   - Orders fail with "insufficient balance" error

2. **Incorrect Rounding**
   - Uses `round(0.009905, 3)` → `0.010` (rounds UP)
   - BUY orders should floor to stay under budget
   - Hardcoded 3 decimals (should be exchange-specific)

3. **No Pre-Order Validation**
   - Orders submitted blindly to exchange
   - No check: balance, min notional, position limits
   - Errors discovered only after API rejection

4. **Leaky Abstractions**
   - `BinanceMarketDataProvider` accesses `executor.client` directly
   - Breaks encapsulation, tight coupling to Binance

5. **Hard to Extend**
   - Adding Kraken/Coinbase requires duplicating orchestration logic
   - No clear interface for exchange operations

---

## Proposed Architecture

### Module Structure

```
src/tools/execution/
├── exchange/                          # NEW: Exchange abstraction
│   ├── __init__.py
│   ├── base.py                       # Exchange interface (ABC)
│   ├── binance.py                    # BinanceExchange implementation
│   ├── mock.py                       # MockExchange for testing
│   └── exceptions.py                 # ExchangeAPIError, etc.
│
├── engines/                           # NEW: Execution engines
│   ├── __init__.py
│   └── execution_engine.py           # ExecutionEngine class
│
├── core/
│   ├── account.py                    # NEW: Account model
│   ├── symbol_info.py                # EXISTING: Keep as-is
│   ├── order_generator.py            # UPDATE: Use SymbolInfo for rounding
│   ├── trading_session.py            # UPDATE: Use ExecutionEngine
│   └── validation.py                 # NEW: Order validation logic
│
├── executors/                         # EXISTING: Backward compatibility
│   ├── base.py                       # Keep BaseExecutor interface
│   ├── binance_clean.py              # REFACTOR: Wrap ExecutionEngine
│   └── binance.py                    # Already deprecated
│
└── metrics/                           # EXISTING: Keep as-is
    └── execution_metrics.py
```

### Class Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                        Exchange (ABC)                        │
├─────────────────────────────────────────────────────────────┤
│ + submit_order_raw(params: Dict) -> Dict                    │
│ + get_symbol_info(symbol: str) -> SymbolInfo               │
│ + get_account_balance() -> Dict[str, float]                │
│ + get_order_status(order_id, symbol) -> Dict               │
│ + cancel_order(order_id, symbol) -> Dict                   │
│ + build_order_params(order: Order) -> Dict                 │
│ + parse_order_response(response, order) -> ExecutionResult │
│ + name: str                                                 │
└─────────────────────────────────────────────────────────────┘
                            △
                            │ implements
                            │
        ┌───────────────────┴───────────────────┐
        │                                       │
┌───────────────────┐              ┌────────────────────┐
│ BinanceExchange   │              │  MockExchange      │
├───────────────────┤              ├────────────────────┤
│ - client: Client  │              │ - mock_data: Dict  │
│ - testnet: bool   │              │                    │
│ - _cache: Dict    │              │                    │
└───────────────────┘              └────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                      ExecutionEngine                         │
├─────────────────────────────────────────────────────────────┤
│ - exchange: Exchange                                        │
│ - commission_rate: float                                    │
│ - track_metrics: bool                                       │
│ - metrics_db_path: str                                      │
├─────────────────────────────────────────────────────────────┤
│ + submit_order(order: Order) -> ExecutionResult            │
│ + submit_orders(orders: List[Order]) -> List[Result]       │
│ + validate_startup_balance(initial_capital: float) -> None │
│ + validate_order_batch(orders: List[Order]) -> List[Result]│
│ - _init_metrics_database()                                 │
│ - _log_api_call(method, latency, success, ...)            │
└─────────────────────────────────────────────────────────────┘
                            │ uses
                            ▽
                     ┌──────────────┐
                     │   Exchange   │
                     └──────────────┘

┌─────────────────────────────────────────────────────────────┐
│                      Account (Pydantic)                      │
├─────────────────────────────────────────────────────────────┤
│ + balances: Dict[str, float]                                │
│ + exchange: str                                             │
│ + timestamp: datetime                                       │
│ + total_usd: float                                          │
└─────────────────────────────────────────────────────────────┘
```

### Responsibility Matrix

| Component | Responsibilities | Does NOT Handle |
|-----------|------------------|-----------------|
| **Exchange** | • Submit to API<br>• Format requests/responses<br>• Fetch account data<br>• Cache symbol info | • Validation<br>• Metrics<br>• Batch processing<br>• Strategy logic |
| **ExecutionEngine** | • Validate orders<br>• Submit to Exchange<br>• Track metrics<br>• Batch processing<br>• Error handling | • Exchange APIs<br>• Portfolio state<br>• Strategy logic |
| **TradingSession** | • Orchestrate pipeline<br>• Call strategy → factors → risk → execution<br>• Coordinate modules | • Direct order submission<br>• Exchange operations |
| **Account** | • Store balance snapshot<br>• Immutable data model | • Fetch data<br>• Update state |

---

## Detailed Implementation Plan

### Phase 1: Create Exchange Abstraction

#### Step 1.1: Create Exchange Interface

**File:** `src/tools/execution/exchange/base.py`

```python
from abc import ABC, abstractmethod
from typing import Dict, List, Optional
from tools.core.models import Order, ExecutionResult
from tools.execution.core.symbol_info import SymbolInfo

class Exchange(ABC):
    """
    Abstract interface for exchange operations.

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
        """
        pass

    @abstractmethod
    def get_exchange_info(self, symbols: List[str]) -> Dict[str, SymbolInfo]:
        """
        Fetch trading rules for multiple symbols.

        Called once on startup for batch fetching.
        """
        pass

    @abstractmethod
    def get_account_balance(self) -> Dict[str, float]:
        """
        Get account balances for all assets.

        Returns:
            {"USDT": 1000.0, "BTC": 0.5, ...}
        """
        pass

    @abstractmethod
    def get_order_status(self, order_id: str, symbol: str) -> Dict:
        """Get current status of an order."""
        pass

    @abstractmethod
    def cancel_order(self, order_id: str, symbol: str) -> Dict:
        """Cancel a pending order."""
        pass

    @abstractmethod
    def build_order_params(self, order: Order) -> Dict:
        """
        Convert Order object to exchange-specific parameters.

        Each exchange has different param names/formats.
        Binance: {"symbol": "BTCUSDT", "side": "BUY", ...}
        Kraken: {"pair": "XXBTZUSD", "type": "buy", ...}
        """
        pass

    @abstractmethod
    def parse_order_response(self, response: Dict, original_order: Order) -> ExecutionResult:
        """
        Parse exchange response into ExecutionResult.

        Each exchange has different response formats.
        """
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        """Exchange name (e.g., 'Binance', 'Kraken')."""
        pass
```

**Implementation notes:**
- Pure interface, no implementation
- All exchange-specific logic deferred to concrete classes
- Returns typed objects (SymbolInfo, ExecutionResult)
- Raises typed exceptions (ExchangeAPIError)

#### Step 1.2: Create BinanceExchange Implementation

**File:** `src/tools/execution/exchange/binance.py`

```python
import logging
from typing import Dict, List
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
    """Binance exchange implementation."""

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
        Fetch trading rules for multiple symbols (batch).

        Called once on startup to populate cache.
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
                quantity_precision = self._get_precision(lot_size.get("stepSize", "0.001"))

                # Extract MIN_NOTIONAL
                min_notional_filter = filters.get("MIN_NOTIONAL") or filters.get("NOTIONAL")
                min_notional = float(min_notional_filter.get("minNotional", 10.0)) if min_notional_filter else 10.0

                # Extract PRICE_FILTER
                price_filter = filters.get("PRICE_FILTER", {})
                price_precision = self._get_precision(price_filter.get("tickSize", "0.01"))

                # Create SymbolInfo
                symbol_info = SymbolInfo(
                    symbol=symbol_name,
                    quantity_precision=quantity_precision,
                    price_precision=price_precision,
                    min_notional=min_notional,
                    lot_size_step=float(lot_size.get("stepSize", "0.001")),
                    min_qty=float(lot_size.get("minQty", "0.0")),
                    max_qty=float(lot_size.get("maxQty", "9000000.0")),
                )

                # Cache and add to result
                self._symbol_info_cache[symbol_name] = symbol_info
                result[symbol_name] = symbol_info

                logger.debug(
                    f"{symbol_name}: precision={quantity_precision}, "
                    f"min_notional=${min_notional:.2f}, "
                    f"step={lot_size.get('stepSize')}"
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
            "NEW": OrderStatus.PENDING,
            "PARTIALLY_FILLED": OrderStatus.PARTIALLY_FILLED,
            "FILLED": OrderStatus.FILLED,
            "CANCELED": OrderStatus.CANCELLED,
            "REJECTED": OrderStatus.REJECTED,
            "EXPIRED": OrderStatus.EXPIRED,
        }
        status = status_map.get(status_str, OrderStatus.PENDING)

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
            quantity=original_order.quantity,
            executed_quantity=executed_qty,
            average_price=avg_price,
            commission=commission,
            commission_asset=commission_asset,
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
```

**Key features:**
- Implements all Exchange interface methods
- Handles Binance-specific API format
- Caches symbol info to reduce API calls
- Testnet commission simulation
- Comprehensive error handling
- Detailed logging

#### Step 1.3: Create MockExchange for Testing

**File:** `src/tools/execution/exchange/mock.py`

```python
from typing import Dict, List
from datetime import datetime
import uuid

from tools.execution.exchange.base import Exchange
from tools.execution.core.symbol_info import SymbolInfo
from tools.core.models import Order, ExecutionResult, OrderStatus

class MockExchange(Exchange):
    """Mock exchange for testing (no real API calls)."""

    def __init__(self, mock_balances: Dict[str, float] = None):
        self._balances = mock_balances or {"USDT": 10000.0}
        self._symbol_infos = {}
        self._orders = {}

    @property
    def name(self) -> str:
        return "Mock"

    def submit_order_raw(self, order_params: Dict) -> Dict:
        """Simulate order submission."""
        order_id = str(uuid.uuid4())
        return {
            "orderId": order_id,
            "symbol": order_params["symbol"],
            "status": "FILLED",
            "executedQty": str(order_params["quantity"]),
            "cummulativeQuoteQty": str(order_params["quantity"] * 50000),  # Mock price
            "fills": [
                {
                    "price": "50000",
                    "qty": str(order_params["quantity"]),
                    "commission": "0.05",
                    "commissionAsset": "USDT"
                }
            ]
        }

    def get_symbol_info(self, symbol: str) -> SymbolInfo:
        """Return mock symbol info."""
        if symbol not in self._symbol_infos:
            self._symbol_infos[symbol] = SymbolInfo(
                symbol=symbol,
                quantity_precision=3,
                price_precision=2,
                min_notional=10.0,
                lot_size_step=0.001,
                min_qty=0.001,
                max_qty=9000.0,
            )
        return self._symbol_infos[symbol]

    def get_exchange_info(self, symbols: List[str]) -> Dict[str, SymbolInfo]:
        """Return mock exchange info for all symbols."""
        return {symbol: self.get_symbol_info(symbol) for symbol in symbols}

    def get_account_balance(self) -> Dict[str, float]:
        """Return mock balances."""
        return self._balances.copy()

    def get_order_status(self, order_id: str, symbol: str) -> Dict:
        return {"orderId": order_id, "status": "FILLED"}

    def cancel_order(self, order_id: str, symbol: str) -> Dict:
        return {"orderId": order_id, "status": "CANCELED"}

    def build_order_params(self, order: Order) -> Dict:
        return {
            "symbol": order.symbol,
            "side": order.side.value,
            "quantity": order.quantity,
            "type": "MARKET"
        }

    def parse_order_response(self, response: Dict, original_order: Order) -> ExecutionResult:
        return ExecutionResult(
            order_id=response["orderId"],
            symbol=original_order.symbol,
            side=original_order.side,
            order_type=original_order.order_type,
            status=OrderStatus.FILLED,
            quantity=original_order.quantity,
            executed_quantity=float(response["executedQty"]),
            average_price=50000.0,
            commission=0.05,
            commission_asset="USDT",
        )
```

#### Step 1.4: Create Exchange Exceptions

**File:** `src/tools/execution/exchange/exceptions.py`

```python
class ExchangeAPIError(Exception):
    """Base exception for exchange API errors."""
    pass

class InsufficientBalanceError(ExchangeAPIError):
    """Raised when account has insufficient balance."""
    pass

class InvalidOrderError(ExchangeAPIError):
    """Raised when order parameters are invalid."""
    pass

class RateLimitError(ExchangeAPIError):
    """Raised when exchange rate limit is exceeded."""
    pass
```

#### Step 1.5: Update __init__.py

**File:** `src/tools/execution/exchange/__init__.py`

```python
from tools.execution.exchange.base import Exchange
from tools.execution.exchange.binance import BinanceExchange
from tools.execution.exchange.mock import MockExchange
from tools.execution.exchange.exceptions import (
    ExchangeAPIError,
    InsufficientBalanceError,
    InvalidOrderError,
    RateLimitError,
)

__all__ = [
    "Exchange",
    "BinanceExchange",
    "MockExchange",
    "ExchangeAPIError",
    "InsufficientBalanceError",
    "InvalidOrderError",
    "RateLimitError",
]
```

---

### Phase 2: Create ExecutionEngine

#### Step 2.1: Create Account Model

**File:** `src/tools/execution/core/account.py`

```python
from pydantic import BaseModel, ConfigDict
from typing import Dict
from datetime import datetime

class Account(BaseModel):
    """
    Immutable snapshot of account state from exchange.

    Populated by querying Exchange.get_account_balance().
    """
    model_config = ConfigDict(frozen=True)

    balances: Dict[str, float]  # {"USDT": 1000.0, "BTC": 0.5}
    exchange: str  # "Binance", "Kraken", etc.
    timestamp: datetime

    @property
    def get_balance(self, asset: str) -> float:
        """Get balance for specific asset (0.0 if not found)."""
        return self.balances.get(asset, 0.0)

    @property
    def total_assets(self) -> int:
        """Count of non-zero assets."""
        return len(self.balances)

    def __repr__(self) -> str:
        balance_str = ", ".join(f"{k}={v:.4f}" for k, v in self.balances.items())
        return f"Account(exchange={self.exchange}, {balance_str})"
```

#### Step 2.2: Create Order Validator

**File:** `src/tools/execution/core/validation.py`

```python
import logging
import math
from typing import List, Tuple
from tools.core.models import Order, OrderSide, Result, Success, Failure
from tools.execution.core.symbol_info import SymbolInfo
from tools.execution.core.account import Account

logger = logging.getLogger(__name__)

class OrderValidator:
    """
    Validates orders before submission to exchange.

    Checks:
    - Account balance sufficiency
    - Minimum notional value
    - Quantity precision (LOT_SIZE)
    - Position limits
    """

    @staticmethod
    def validate_order(
        order: Order,
        symbol_info: SymbolInfo,
        account: Account,
        price: float,
    ) -> Result:
        """
        Validate single order.

        Args:
            order: Order to validate
            symbol_info: Exchange constraints for symbol
            account: Current account state
            price: Current market price

        Returns:
            Success(order) if valid, Failure(error) otherwise
        """
        # Check 1: Quantity precision
        precision_result = OrderValidator._validate_quantity_precision(
            order, symbol_info
        )
        if not precision_result.is_ok():
            logger.warning(f"❌ Precision validation failed: {precision_result.error}")
            return precision_result

        # Check 2: Minimum notional
        order_value = order.quantity * price
        if order_value < symbol_info.min_notional:
            error = (
                f"Order value ${order_value:.2f} below minimum "
                f"${symbol_info.min_notional:.2f} for {order.symbol}"
            )
            logger.warning(f"❌ {error}")
            return Failure(error)

        # Check 3: Account balance (for BUY orders)
        if order.side == OrderSide.BUY:
            required_balance = order_value
            available_balance = account.get_balance("USDT")  # Assume USDT quote

            if available_balance < required_balance:
                error = (
                    f"Insufficient balance: need ${required_balance:.2f}, "
                    f"have ${available_balance:.2f}"
                )
                logger.warning(f"❌ {error}")
                return Failure(error)

        # All checks passed
        logger.debug(f"✓ Validation passed: {order.symbol} {order.side.value} {order.quantity}")
        return Success(order)

    @staticmethod
    def _validate_quantity_precision(order: Order, symbol_info: SymbolInfo) -> Result:
        """Validate quantity matches LOT_SIZE step."""
        step = symbol_info.lot_size_step
        quantity = order.quantity

        # Check if quantity is multiple of step size
        remainder = quantity % step
        if remainder > 1e-8:  # Small tolerance for floating point
            error = (
                f"Quantity {quantity} not multiple of step size {step} "
                f"for {order.symbol}"
            )
            return Failure(error)

        # Check min/max quantity
        if quantity < symbol_info.min_qty:
            error = (
                f"Quantity {quantity} below minimum {symbol_info.min_qty} "
                f"for {order.symbol}"
            )
            return Failure(error)

        if quantity > symbol_info.max_qty:
            error = (
                f"Quantity {quantity} exceeds maximum {symbol_info.max_qty} "
                f"for {order.symbol}"
            )
            return Failure(error)

        return Success(order)

    @staticmethod
    def validate_batch(
        orders: List[Order],
        symbol_infos: dict[str, SymbolInfo],
        account: Account,
        prices: dict[str, float],
    ) -> List[Tuple[Order, Result]]:
        """
        Validate batch of orders.

        Returns:
            List of (order, validation_result) tuples
        """
        results = []

        for order in orders:
            symbol_info = symbol_infos.get(order.symbol)
            price = prices.get(order.symbol)

            if not symbol_info:
                results.append((order, Failure(f"No symbol info for {order.symbol}")))
                continue

            if not price:
                results.append((order, Failure(f"No price for {order.symbol}")))
                continue

            validation = OrderValidator.validate_order(order, symbol_info, account, price)
            results.append((order, validation))

        # Log summary
        valid_count = sum(1 for _, r in results if r.is_ok())
        logger.info(
            f"Batch validation: {valid_count}/{len(orders)} orders valid"
        )

        return results

    @staticmethod
    def round_quantity_for_buy(
        quantity: float,
        symbol_info: SymbolInfo,
    ) -> float:
        """
        Round quantity for BUY order (floor to stay under budget).

        Args:
            quantity: Raw calculated quantity
            symbol_info: Exchange constraints

        Returns:
            Rounded quantity (floored)
        """
        precision = symbol_info.quantity_precision
        multiplier = 10 ** precision

        # Floor to stay under budget
        rounded = math.floor(quantity * multiplier) / multiplier

        logger.debug(
            f"Rounded BUY quantity: {quantity:.8f} → {rounded:.8f} "
            f"(precision={precision})"
        )

        return rounded

    @staticmethod
    def round_quantity_for_sell(
        quantity: float,
        symbol_info: SymbolInfo,
    ) -> float:
        """
        Round quantity for SELL order (normal rounding).

        Args:
            quantity: Raw calculated quantity
            symbol_info: Exchange constraints

        Returns:
            Rounded quantity
        """
        precision = symbol_info.quantity_precision
        rounded = round(quantity, precision)

        logger.debug(
            f"Rounded SELL quantity: {quantity:.8f} → {rounded:.8f} "
            f"(precision={precision})"
        )

        return rounded
```

#### Step 2.3: Create ExecutionEngine

**File:** `src/tools/execution/engines/execution_engine.py`

```python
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
            InsufficientBalanceError: If account balance < initial_capital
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
```

**Key features:**
- Exchange-agnostic (uses Exchange interface)
- Comprehensive validation before submission
- Balance checking on startup
- Batch processing with error handling
- Metrics tracking to SQLite
- Detailed logging at every step

#### Step 2.4: Update __init__.py

**File:** `src/tools/execution/engines/__init__.py`

```python
from tools.execution.engines.execution_engine import ExecutionEngine

__all__ = ["ExecutionEngine"]
```

**File:** `src/tools/execution/core/__init__.py` (update)

```python
# Add to existing exports
from tools.execution.core.account import Account
from tools.execution.core.validation import OrderValidator

__all__ = [
    # ... existing exports
    "Account",
    "OrderValidator",
]
```

---

### Phase 3: Update Order Generator with Asset-Specific Rounding

**File:** `src/tools/execution/core/order_generator.py` (modifications)

```python
# Add imports
from tools.execution.core.validation import OrderValidator

class OrderGenerator:
    def __init__(
        self,
        min_order_value: float = 10.0,
        quantity_precision: int = 3,  # DEPRECATED: Use SymbolInfo instead
    ):
        self.min_order_value = min_order_value
        self.quantity_precision = quantity_precision  # Fallback only

        logger.warning(
            "OrderGenerator.quantity_precision is deprecated. "
            "Use SymbolInfo.quantity_precision instead."
        )

    def generate_orders(
        self,
        target_weights: Dict[str, float],
        portfolio: PortfolioManager,
        prices: Dict[str, float],
        total_capital: float,
        symbol_infos: Dict[str, SymbolInfo] = None,  # NEW parameter
    ) -> List[Order]:
        """
        Generate rebalancing orders.

        Args:
            target_weights: Target portfolio weights
            portfolio: Current portfolio state
            prices: Current market prices
            total_capital: Total portfolio value
            symbol_infos: Exchange constraints per symbol (NEW)
        """
        # ... existing logic ...

        # Calculate target quantity
        target_value = target_weight * total_capital
        target_quantity = target_value / price

        # Round using SymbolInfo if available
        if symbol_infos and symbol in symbol_infos:
            symbol_info = symbol_infos[symbol]

            if side == OrderSide.BUY:
                # Floor for BUY to stay under budget
                rounded_quantity = OrderValidator.round_quantity_for_buy(
                    abs(delta_quantity), symbol_info
                )
            else:
                # Normal rounding for SELL
                rounded_quantity = OrderValidator.round_quantity_for_sell(
                    abs(delta_quantity), symbol_info
                )
        else:
            # Fallback to old behavior (deprecated)
            logger.warning(
                f"No SymbolInfo for {symbol}, using default precision "
                f"{self.quantity_precision}"
            )
            rounded_quantity = round(abs(delta_quantity), self.quantity_precision)

        # ... rest of logic ...
```

---

### Phase 4: Refactor BinanceExecutor (Backward Compatibility)

**File:** `src/tools/execution/executors/binance_clean.py` (refactored)

```python
import warnings
import logging
from typing import List, Dict

from tools.execution.executors.base import BaseExecutor
from tools.execution.exchange.binance import BinanceExchange
from tools.execution.engines.execution_engine import ExecutionEngine
from tools.core.models import Order, ExecutionResult, Result

logger = logging.getLogger(__name__)

class BinanceExecutor(BaseExecutor):
    """
    Backward-compatible wrapper around ExecutionEngine + BinanceExchange.

    DEPRECATED: Use ExecutionEngine with BinanceExchange directly.

    This class will be removed in v0.5.0.
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        testnet: bool = True,
        commission_rate: float = 0.001,
        track_metrics: bool = True,
        metrics_db_path: str = "execution_metrics.db",
    ):
        warnings.warn(
            "BinanceExecutor is deprecated. Use ExecutionEngine with BinanceExchange instead:\n"
            "  from tools.execution import ExecutionEngine\n"
            "  from tools.execution.exchange import BinanceExchange\n"
            "  exchange = BinanceExchange(api_key, api_secret, testnet=True)\n"
            "  engine = ExecutionEngine(exchange)\n",
            DeprecationWarning,
            stacklevel=2,
        )

        # Initialize new architecture internally
        self._exchange = BinanceExchange(api_key, api_secret, testnet=testnet)
        self._engine = ExecutionEngine(
            exchange=self._exchange,
            commission_rate=commission_rate,
            track_metrics=track_metrics,
            metrics_db_path=metrics_db_path,
        )

        # Expose client for backward compatibility (market data modules)
        self.client = self._exchange.client

        logger.debug("Initialized BinanceExecutor (compatibility mode)")

    def submit_order(self, order: Order) -> ExecutionResult:
        """Submit order via ExecutionEngine."""
        return self._engine.submit_order(order)

    def submit_orders(self, orders: List[Order]) -> List[Result]:
        """Submit batch via ExecutionEngine."""
        return self._engine.submit_orders(orders)

    def get_order_status(self, order_id: str, symbol: str) -> Dict:
        """Get order status from exchange."""
        return self._exchange.get_order_status(order_id, symbol)

    def cancel_order(self, order_id: str, symbol: str) -> Dict:
        """Cancel order via exchange."""
        return self._exchange.cancel_order(order_id, symbol)

    def get_account_balance(self) -> Dict[str, float]:
        """Get account balance from exchange."""
        return self._exchange.get_account_balance()

    def get_positions(self) -> Dict[str, Dict]:
        """Get positions (not implemented in new architecture)."""
        raise NotImplementedError(
            "get_positions() not available in new architecture. "
            "Use PortfolioManager instead."
        )

    def get_position(self, symbol: str) -> Dict:
        """Get position (not implemented in new architecture)."""
        raise NotImplementedError(
            "get_position() not available in new architecture. "
            "Use PortfolioManager instead."
        )

    def get_symbol_info(self, symbol: str):
        """Get symbol info from exchange."""
        return self._exchange.get_symbol_info(symbol)
```

---

### Phase 5: Update Consumers

#### Step 5.1: Update TradingSession

**File:** `src/tools/execution/core/trading_session.py` (modifications)

```python
# Update imports
from tools.execution.engines.execution_engine import ExecutionEngine
from tools.execution.exchange.base import Exchange

class TradingSession:
    def __init__(
        self,
        strategy: Strategy,
        risk_constraints: RiskConstraints,
        historical_data_provider: MarketDataProvider,
        price_service: MarketPriceService,
        min_notional: float = 10.0,
    ):
        # ... existing code ...

        # NEW: Store exchange reference for fetching symbol info
        self._exchange: Exchange = None
        self._symbol_infos: Dict[str, SymbolInfo] = {}

    def run_iteration(
        self,
        engine: ExecutionEngine,  # Changed from executor
        portfolio: PortfolioManager,
        guard: SafetyGuard,
        iteration: int,
    ) -> IterationMetrics:
        """Run single trading iteration."""

        # Store exchange reference on first call
        if self._exchange is None:
            self._exchange = engine.exchange

            # Fetch symbol info for all symbols
            logger.info("Fetching exchange info for symbols...")
            self._symbol_infos = self._exchange.get_exchange_info(
                self.strategy.symbols
            )
            logger.info(f"✓ Fetched info for {len(self._symbol_infos)} symbols")

        # Validate balance on first iteration
        if iteration == 1:
            logger.info("Validating account balance...")
            engine.validate_startup_balance(
                initial_capital=portfolio.initial_balance,
                quote_asset="USDT"
            )

        # ... existing signal generation, portfolio construction ...

        # Generate orders with SymbolInfo
        orders = order_generator.generate_orders(
            target_weights=sized_weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
            symbol_infos=self._symbol_infos,  # NEW parameter
        )

        # Validate orders before submission
        validation_results = engine.validate_orders(orders, prices)

        # Filter to valid orders only
        valid_orders = [
            order for order, result in zip(orders, validation_results)
            if result.is_ok()
        ]

        if len(valid_orders) < len(orders):
            invalid_count = len(orders) - len(valid_orders)
            logger.warning(
                f"Skipping {invalid_count} invalid orders "
                f"(see validation errors above)"
            )

        # Submit valid orders
        submission_results = engine.submit_orders(valid_orders)

        # ... rest of logic ...
```

#### Step 5.2: Update Market Data Providers

**File:** `src/tools/market_data/providers.py` (modifications)

```python
# Change from BinanceExecutor to BinanceExchange
from tools.execution.exchange.binance import BinanceExchange

class BinanceMarketDataProvider(MarketDataProvider):
    def __init__(self, exchange: BinanceExchange):  # Changed parameter type
        """
        Initialize Binance market data provider.

        Args:
            exchange: BinanceExchange instance (not BinanceExecutor)
        """
        self.exchange = exchange
        self._client = exchange.client  # Direct access to client

    def get_ohlcv(self, symbol: str, interval: str, limit: int) -> pl.DataFrame:
        """Fetch OHLCV data."""
        # Use self._client instead of self.executor.client
        klines = self._client.get_klines(
            symbol=symbol,
            interval=interval,
            limit=limit
        )
        # ... rest of logic ...
```

**File:** `src/tools/market_data/prices.py` (modifications)

```python
# Same changes as providers.py
from tools.execution.exchange.binance import BinanceExchange

class BinanceMarketPriceService(MarketPriceService):
    def __init__(self, exchange: BinanceExchange):
        self.exchange = exchange
        self._client = exchange.client

    # ... rest of implementation ...
```

#### Step 5.3: Update Examples

**File:** `examples/21_live_trading_refactored.py` (modifications)

```python
# Update imports
from tools.execution import ExecutionEngine
from tools.execution.exchange import BinanceExchange
from tools.market_data import BinanceMarketDataProvider, BinanceMarketPriceService

# ... existing code ...

# Initialize exchange (NEW)
logger.info("Initializing Binance exchange...")
exchange = BinanceExchange(
    api_key=API_KEY,
    api_secret=API_SECRET,
    testnet=True
)
logger.info("✓ BinanceExchange initialized")

# Initialize execution engine (NEW)
logger.info("Initializing execution engine...")
engine = ExecutionEngine(
    exchange=exchange,
    commission_rate=COMMISSION_RATE,
    track_metrics=True,
    metrics_db_path="execution_metrics.db"
)
logger.info("✓ ExecutionEngine initialized")

# Validate balance on startup (NEW)
logger.info("Validating account balance...")
try:
    account = engine.validate_startup_balance(
        initial_capital=INITIAL_CAPITAL,
        quote_asset="USDT"
    )
    logger.info(f"✓ Account balance validated: {account}")
except Exception as e:
    logger.error(f"❌ Balance validation failed: {e}")
    logger.error("Please fund your testnet account and try again.")
    sys.exit(1)

# Initialize market data providers (updated to use exchange)
logger.info("Initializing market data providers...")
historical_data = BinanceMarketDataProvider(exchange)
price_service = BinanceMarketPriceService(exchange)
logger.info("✓ Market data providers initialized")

# ... rest of setup ...

# Main loop
while True:
    try:
        # Run iteration with engine (not executor)
        metrics = session.run_iteration(
            engine=engine,  # Changed from executor
            portfolio=portfolio,
            guard=guard,
            iteration=iteration
        )

        # ... rest of loop ...
```

---

### Phase 6: Testing

#### Step 6.1: Unit Tests for Exchange

**File:** `tests/test_execution/test_exchange.py` (NEW)

```python
import pytest
from tools.execution.exchange import BinanceExchange, MockExchange
from tools.execution.exchange.exceptions import ExchangeAPIError
from tools.core.models import MarketOrder, OrderSide

def test_mock_exchange_submit_order():
    """Test MockExchange order submission."""
    exchange = MockExchange(mock_balances={"USDT": 10000.0})

    order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
    params = exchange.build_order_params(order)

    response = exchange.submit_order_raw(params)

    assert response["status"] == "FILLED"
    assert response["symbol"] == "BTCUSDT"

def test_mock_exchange_get_balance():
    """Test MockExchange balance query."""
    exchange = MockExchange(mock_balances={"USDT": 5000.0, "BTC": 0.5})

    balances = exchange.get_account_balance()

    assert balances["USDT"] == 5000.0
    assert balances["BTC"] == 0.5

def test_mock_exchange_symbol_info():
    """Test MockExchange symbol info."""
    exchange = MockExchange()

    info = exchange.get_symbol_info("BTCUSDT")

    assert info.symbol == "BTCUSDT"
    assert info.quantity_precision == 3
    assert info.min_notional == 10.0
```

#### Step 6.2: Unit Tests for ExecutionEngine

**File:** `tests/test_execution/test_execution_engine.py` (NEW)

```python
import pytest
from tools.execution import ExecutionEngine
from tools.execution.exchange import MockExchange
from tools.core.models import MarketOrder, OrderSide

def test_execution_engine_submit_order():
    """Test ExecutionEngine order submission."""
    exchange = MockExchange(mock_balances={"USDT": 10000.0})
    engine = ExecutionEngine(exchange, track_metrics=False)

    order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
    result = engine.submit_order(order)

    assert result.status.value == "FILLED"
    assert result.symbol == "BTCUSDT"

def test_execution_engine_balance_validation_success():
    """Test balance validation passes when sufficient."""
    exchange = MockExchange(mock_balances={"USDT": 10000.0})
    engine = ExecutionEngine(exchange, track_metrics=False)

    # Should not raise
    account = engine.validate_startup_balance(initial_capital=5000.0)

    assert account.get_balance("USDT") == 10000.0

def test_execution_engine_balance_validation_failure():
    """Test balance validation fails when insufficient."""
    exchange = MockExchange(mock_balances={"USDT": 500.0})
    engine = ExecutionEngine(exchange, track_metrics=False)

    with pytest.raises(ExchangeAPIError, match="INSUFFICIENT BALANCE"):
        engine.validate_startup_balance(initial_capital=1000.0)

def test_execution_engine_batch_submission():
    """Test batch order submission."""
    exchange = MockExchange(mock_balances={"USDT": 10000.0})
    engine = ExecutionEngine(exchange, track_metrics=False)

    orders = [
        MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001),
        MarketOrder(symbol="ETHUSDT", side=OrderSide.BUY, quantity=0.01),
    ]

    results = engine.submit_orders(orders)

    assert len(results) == 2
    assert all(r.is_ok() for r in results)
```

#### Step 6.3: Unit Tests for OrderValidator

**File:** `tests/test_execution/test_validation.py` (NEW)

```python
import pytest
import math
from tools.execution.core.validation import OrderValidator
from tools.execution.core.symbol_info import SymbolInfo
from tools.execution.core.account import Account
from tools.core.models import MarketOrder, OrderSide
from datetime import datetime

def test_round_quantity_for_buy():
    """Test BUY quantity rounding (floor)."""
    symbol_info = SymbolInfo(
        symbol="BTCUSDT",
        quantity_precision=3,
        price_precision=2,
        min_notional=10.0,
        lot_size_step=0.001,
        min_qty=0.001,
        max_qty=9000.0,
    )

    # Should floor, not round up
    result = OrderValidator.round_quantity_for_buy(0.009905, symbol_info)

    assert result == 0.009  # Floored, not 0.010

def test_round_quantity_for_sell():
    """Test SELL quantity rounding (normal)."""
    symbol_info = SymbolInfo(
        symbol="BTCUSDT",
        quantity_precision=3,
        price_precision=2,
        min_notional=10.0,
        lot_size_step=0.001,
        min_qty=0.001,
        max_qty=9000.0,
    )

    # Should round normally
    result = OrderValidator.round_quantity_for_sell(0.009905, symbol_info)

    assert result == 0.010  # Rounded up

def test_validate_order_sufficient_balance():
    """Test validation passes with sufficient balance."""
    order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)

    symbol_info = SymbolInfo(
        symbol="BTCUSDT",
        quantity_precision=3,
        price_precision=2,
        min_notional=10.0,
        lot_size_step=0.001,
        min_qty=0.001,
        max_qty=9000.0,
    )

    account = Account(
        balances={"USDT": 10000.0},
        exchange="Mock",
        timestamp=datetime.now()
    )

    price = 50000.0  # Order value = 0.001 * 50000 = $50

    result = OrderValidator.validate_order(order, symbol_info, account, price)

    assert result.is_ok()

def test_validate_order_insufficient_balance():
    """Test validation fails with insufficient balance."""
    order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.1)

    symbol_info = SymbolInfo(
        symbol="BTCUSDT",
        quantity_precision=3,
        price_precision=2,
        min_notional=10.0,
        lot_size_step=0.001,
        min_qty=0.001,
        max_qty=9000.0,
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

def test_validate_order_below_min_notional():
    """Test validation fails below min notional."""
    order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.0001)

    symbol_info = SymbolInfo(
        symbol="BTCUSDT",
        quantity_precision=4,
        price_precision=2,
        min_notional=10.0,
        lot_size_step=0.0001,
        min_qty=0.0001,
        max_qty=9000.0,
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
```

#### Step 6.4: Integration Tests

**File:** `tests/test_execution/test_integration.py` (NEW)

```python
import pytest
from tools.execution import ExecutionEngine
from tools.execution.exchange import MockExchange
from tools.portfolio import PortfolioManager
from tools.execution.core.trading_session import TradingSession
from tools.strategies import FactorStrategy
from tools.risk import RiskConstraints
from tools.indicators import RSI, ScalarMultiply, IndicatorExecutor
from tools.market_data import MockMarketDataProvider, MockMarketPriceService

def test_full_trading_iteration():
    """Test complete trading iteration with new architecture."""
    # Setup
    symbols = ["BTCUSDT", "ETHUSDT"]
    exchange = MockExchange(mock_balances={"USDT": 10000.0})
    engine = ExecutionEngine(exchange, track_metrics=False)
    portfolio = PortfolioManager(initial_balance=10000.0, symbols=symbols)

    # Create strategy
    indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
    strategy = FactorStrategy(
        symbols=symbols,
        indicator=indicator,
        indicator_executor=IndicatorExecutor()
    )

    # Create session
    constraints = RiskConstraints(max_leverage=1.0, allow_short=False)
    data_provider = MockMarketDataProvider({})  # Add mock data
    price_service = MockMarketPriceService({"BTCUSDT": 50000.0, "ETHUSDT": 3000.0})

    session = TradingSession(
        strategy=strategy,
        risk_constraints=constraints,
        historical_data_provider=data_provider,
        price_service=price_service
    )

    # Run iteration
    from tools.execution.safety import SafetyGuard
    guard = SafetyGuard(initial_balance=10000.0, max_drawdown=0.20)

    metrics = session.run_iteration(engine, portfolio, guard, iteration=1)

    # Assertions
    assert metrics is not None
    assert metrics.iteration == 1
```

#### Step 6.5: Run Existing Tests

```bash
# Ensure all 153+ existing tests still pass
uv run pytest tests/ -v

# Run with coverage
uv run pytest tests/ --cov=tools --cov-report=html
```

---

### Phase 7: Documentation

#### Step 7.1: Update CLAUDE.md

Add section:

```markdown
## Execution Refactoring (2025-11)

### New Architecture

Execution logic has been refactored into separate concerns:

1. **Exchange** (interface) - Exchange-specific API operations
2. **BinanceExchange** - Binance implementation
3. **ExecutionEngine** - Universal orchestration
4. **Account** - Immutable account state

### Usage (New API)

```python
from tools.execution import ExecutionEngine
from tools.execution.exchange import BinanceExchange

# Initialize exchange
exchange = BinanceExchange(api_key, api_secret, testnet=True)

# Initialize engine
engine = ExecutionEngine(exchange, commission_rate=0.001)

# Validate balance on startup
account = engine.validate_startup_balance(initial_capital=1000.0)

# Submit orders
result = engine.submit_order(order)
```

### Migration from BinanceExecutor

**Old:**
```python
from tools.execution import BinanceExecutor
executor = BinanceExecutor(api_key, api_secret, testnet=True)
```

**New:**
```python
from tools.execution import ExecutionEngine
from tools.execution.exchange import BinanceExchange

exchange = BinanceExchange(api_key, api_secret, testnet=True)
engine = ExecutionEngine(exchange)
```

`BinanceExecutor` is deprecated and will be removed in v0.5.0.
```

#### Step 7.2: Create Migration Guide

**File:** `docs/MIGRATION_EXECUTION_REFACTORING.md` (NEW)

```markdown
# Migration Guide: Execution Refactoring

## Overview

The execution module has been refactored to separate exchange operations from execution orchestration.

## Breaking Changes

### 1. BinanceExecutor → ExecutionEngine

**Before:**
```python
from tools.execution import BinanceExecutor
executor = BinanceExecutor(api_key, api_secret, testnet=True)
result = executor.submit_order(order)
```

**After:**
```python
from tools.execution import ExecutionEngine
from tools.execution.exchange import BinanceExchange

exchange = BinanceExchange(api_key, api_secret, testnet=True)
engine = ExecutionEngine(exchange)
result = engine.submit_order(order)
```

### 2. Market Data Providers

**Before:**
```python
from tools.execution import BinanceExecutor
from tools.market_data import BinanceMarketDataProvider

executor = BinanceExecutor(api_key, api_secret, testnet=True)
provider = BinanceMarketDataProvider(executor)
```

**After:**
```python
from tools.execution.exchange import BinanceExchange
from tools.market_data import BinanceMarketDataProvider

exchange = BinanceExchange(api_key, api_secret, testnet=True)
provider = BinanceMarketDataProvider(exchange)
```

### 3. TradingSession

**Before:**
```python
session.run_iteration(executor, portfolio, guard, iteration)
```

**After:**
```python
session.run_iteration(engine, portfolio, guard, iteration)
```

## Deprecation Timeline

- **v0.4.0** (current): New architecture introduced, `BinanceExecutor` deprecated
- **v0.4.x**: Both APIs supported (deprecation warnings)
- **v0.5.0**: `BinanceExecutor` removed

## Benefits

1. **Exchange agnostic**: Easy to add Kraken, Coinbase, etc.
2. **Testable**: Use MockExchange for unit tests
3. **Clear separation**: Exchange operations vs. orchestration
4. **Type safe**: All interfaces well-defined
```

---

### Phase 8: Update Package Exports

**File:** `src/tools/execution/__init__.py` (update)

```python
# New exports (priority)
from tools.execution.engines.execution_engine import ExecutionEngine
from tools.execution.exchange import Exchange, BinanceExchange, MockExchange
from tools.execution.core.account import Account
from tools.execution.core.validation import OrderValidator

# Deprecated exports (backward compatibility)
from tools.execution.executors.binance_clean import BinanceExecutor

# Existing exports
from tools.execution.safety import SafetyGuard
from tools.execution.core.trading_session import TradingSession
from tools.execution.core.order_generator import OrderGenerator

__all__ = [
    # New API (preferred)
    "ExecutionEngine",
    "Exchange",
    "BinanceExchange",
    "MockExchange",
    "Account",
    "OrderValidator",

    # Deprecated (will be removed in v0.5.0)
    "BinanceExecutor",

    # Existing
    "SafetyGuard",
    "TradingSession",
    "OrderGenerator",
]
```

---

## Rollout Timeline

### Week 1: Phase 1-2 (Foundation)
- **Day 1-2**: Create Exchange abstraction (interface, Binance impl, Mock)
- **Day 3-4**: Create ExecutionEngine
- **Day 5**: Create Account model and OrderValidator
- **Deliverable**: New modules exist, no breaking changes

### Week 2: Phase 3-4 (Integration)
- **Day 1**: Update OrderGenerator with asset-specific rounding
- **Day 2-3**: Refactor BinanceExecutor as compatibility wrapper
- **Day 4-5**: Write comprehensive unit tests
- **Deliverable**: All tests pass (new + existing 153+)

### Week 3: Phase 5-6 (Migration)
- **Day 1-2**: Update TradingSession, market data providers
- **Day 3**: Update all examples (18-21)
- **Day 4-5**: Integration testing with Binance testnet
- **Deliverable**: All examples work with new architecture

### Week 4: Phase 7-8 (Documentation)
- **Day 1-2**: Update CLAUDE.md, create migration guide
- **Day 3**: Update package exports and deprecation warnings
- **Day 4-5**: Final testing, bug fixes
- **Deliverable**: Ready for production use

---

## Testing Strategy

### 1. Unit Tests

**Coverage targets:**
- Exchange interface: 100%
- BinanceExchange: 90%+
- MockExchange: 100%
- ExecutionEngine: 95%+
- OrderValidator: 100%
- Account model: 100%

**Test files:**
- `tests/test_execution/test_exchange.py`
- `tests/test_execution/test_execution_engine.py`
- `tests/test_execution/test_validation.py`
- `tests/test_execution/test_account.py`

### 2. Integration Tests

**Scenarios:**
- Full trading iteration (strategy → execution)
- Balance validation (sufficient, insufficient)
- Order validation (all checks)
- Batch submission (success, partial failure)
- Error handling (API errors, network failures)

### 3. Regression Tests

**Ensure no breakage:**
- All 153+ existing tests pass
- Examples 18-21 run without errors
- Market data fetching still works
- Portfolio tracking still works

### 4. Manual Testing with Binance Testnet

**Test cases:**
1. Startup with insufficient balance (should error)
2. Startup with sufficient balance (should proceed)
3. Order submission (BUY, SELL)
4. Order validation (below min notional, invalid precision)
5. Batch submission (multiple orders)
6. Commission tracking (testnet simulation)
7. Metrics logging (SQLite)

---

## Risk Mitigation

### Risk 1: Breaking Existing Code

**Mitigation:**
- Keep `BinanceExecutor` as compatibility wrapper
- Add deprecation warnings (not errors)
- Provide clear migration guide
- Test all existing code paths

### Risk 2: Testnet API Changes

**Mitigation:**
- Use MockExchange for most tests
- Only critical tests require real API
- Handle API errors gracefully

### Risk 3: Performance Regression

**Mitigation:**
- Profile before/after refactoring
- Ensure symbol info caching works
- Minimize API calls

### Risk 4: Missing Edge Cases

**Mitigation:**
- Comprehensive unit tests
- Integration tests with real exchange
- Manual testing checklist

---

## Success Metrics

### Functional Requirements
- ✅ Orders never exceed available balance
- ✅ Orders respect min notional ($10)
- ✅ Quantities rounded correctly (floor for BUY)
- ✅ System errors on startup if underfunded
- ✅ Detailed logging throughout execution

### Technical Requirements
- ✅ All 153+ existing tests pass
- ✅ New architecture has 95%+ test coverage
- ✅ No breaking changes for users (deprecation path)
- ✅ Examples work with both old and new API
- ✅ Documentation complete and accurate

### Non-Functional Requirements
- ✅ Performance: No regression (< 5% slower)
- ✅ Maintainability: Clear separation of concerns
- ✅ Extensibility: Easy to add new exchanges
- ✅ Testability: Can test without API calls

---

## Appendix: File Checklist

### New Files (Phase 1-2)
- [ ] `src/tools/execution/exchange/__init__.py`
- [ ] `src/tools/execution/exchange/base.py`
- [ ] `src/tools/execution/exchange/binance.py`
- [ ] `src/tools/execution/exchange/mock.py`
- [ ] `src/tools/execution/exchange/exceptions.py`
- [ ] `src/tools/execution/engines/__init__.py`
- [ ] `src/tools/execution/engines/execution_engine.py`
- [ ] `src/tools/execution/core/account.py`
- [ ] `src/tools/execution/core/validation.py`

### Modified Files (Phase 3-5)
- [ ] `src/tools/execution/core/order_generator.py`
- [ ] `src/tools/execution/executors/binance_clean.py`
- [ ] `src/tools/execution/core/trading_session.py`
- [ ] `src/tools/market_data/providers.py`
- [ ] `src/tools/market_data/prices.py`
- [ ] `examples/18_*.py`
- [ ] `examples/19_*.py`
- [ ] `examples/20_*.py`
- [ ] `examples/21_live_trading_refactored.py`

### Test Files (Phase 6)
- [ ] `tests/test_execution/test_exchange.py`
- [ ] `tests/test_execution/test_execution_engine.py`
- [ ] `tests/test_execution/test_validation.py`
- [ ] `tests/test_execution/test_account.py`
- [ ] `tests/test_execution/test_integration.py`

### Documentation (Phase 7)
- [ ] `CLAUDE.md` (update)
- [ ] `docs/MIGRATION_EXECUTION_REFACTORING.md` (new)
- [ ] `README.md` (update examples)

### Package Files (Phase 8)
- [ ] `src/tools/execution/__init__.py`
- [ ] `src/tools/execution/core/__init__.py`

---

## Conclusion

This refactoring creates a clean separation between exchange operations and execution orchestration, making the codebase:
        
1. **More maintainable**: Clear responsibilities per module
2. **More testable**: Mock exchanges for unit tests
3. **More extensible**: Easy to add new exchanges
4. **More robust**: Pre-order validation prevents errors

The backward compatibility layer ensures existing code continues to work while users migrate to the new architecture at their own pace.

**Total effort:** ~4 weeks (1 developer)
**Risk level:** Medium (mitigated by compatibility layer)
**Impact:** High (improves architecture significantly)
