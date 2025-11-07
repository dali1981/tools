"""
Live trading execution module.

Provides production-ready infrastructure for submitting orders to exchanges.

Key components:
- Executors: Pure API interface to exchanges
- Safety: Circuit breakers and risk controls
- Core: Order generation and trading session orchestration

Note:
- Portfolio tracking moved to tools.portfolio
- Streaming moved to tools.streaming
- Historical data in tools.market_data

Example:
    >>> from tools.execution import BinanceExecutor, SafetyGuard, TradingSession
    >>> from tools.portfolio import PortfolioManager
    >>> from tools.strategies import FactorStrategy
    >>> from tools.core.models import RiskConstraints
    >>> from tools.market_data import BinanceMarketDataProvider, BinanceMarketPriceService
    >>>
    >>> # Initialize components
    >>> executor = BinanceExecutor(api_key="key", api_secret="secret", testnet=True)
    >>> portfolio = PortfolioManager(initial_balance=10000, symbols=["BTCUSDT"])
    >>> guard = SafetyGuard(initial_balance=10000, max_drawdown=0.20)
    >>>
    >>> # Initialize data services
    >>> historical_data = BinanceMarketDataProvider(executor)
    >>> price_service = BinanceMarketPriceService(executor)
    >>>
    >>> # Initialize trading session
    >>> session = TradingSession(
    ...     strategy=strategy,
    ...     risk_constraints=RiskConstraints(max_leverage=1.0, allow_short=False),
    ...     historical_data_provider=historical_data,
    ...     price_service=price_service
    ... )
    >>>
    >>> # Run iteration
    >>> metrics = session.run_iteration(executor, portfolio, guard, iteration=1)
"""

# Core types (imported from tools.orders)
from tools.orders import OrderSide, OrderType, PositionSide, OrderStatus
from .core.exceptions import (
    ExecutionError,
    OrderExecutionError,
    InsufficientBalanceError,
    InvalidOrderError,
    ExchangeAPIError,
    PositionError,
    StreamError,
    SafetyViolationError,
)
from .core.symbol_info import SymbolInfo, OrderValidator as SymbolOrderValidator
from .core.order_generator import OrderGenerator
from .core.account import Account
# OrderValidator from validation.py is not exported at top level to avoid circular import
# Import directly as: from tools.execution.core.validation import OrderValidator

# TradingSession import delayed to avoid circular dependency
# It will be imported on first use via __getattr__

# New architecture (direct imports - no circular dependency now!)
from .exchange import Exchange, BinanceExchange, MockExchange
from .engines import ExecutionEngine

# Executors (deprecated - backward compatibility)
from .executors.base import BaseExecutor
from .executors.binance_clean import BinanceExecutor

# Safety and risk controls
from .safety.circuit_breaker import SafetyGuard, CircuitBreakerState

__all__ = [
    # Core types (from tools.orders)
    "OrderSide",
    "OrderType",
    "PositionSide",
    "OrderStatus",
    # Exceptions
    "ExecutionError",
    "OrderExecutionError",
    "InsufficientBalanceError",
    "InvalidOrderError",
    "ExchangeAPIError",
    "PositionError",
    "StreamError",
    "SafetyViolationError",
    # Symbol info and validation
    "SymbolInfo",
    "SymbolOrderValidator",  # From symbol_info.py
    # Account and core models
    "Account",
    # Order generation and session
    "OrderGenerator",
    "TradingSession",
    # New architecture (preferred)
    "Exchange",
    "BinanceExchange",
    "MockExchange",
    "ExecutionEngine",
    # Executors (deprecated - backward compatibility)
    "BaseExecutor",
    "BinanceExecutor",
    # Safety
    "SafetyGuard",
    "CircuitBreakerState",
]

__version__ = "0.1.0"


def __getattr__(name):
    """Lazy import for TradingSession to avoid circular dependency."""
    if name == "TradingSession":
        from .core.trading_session import TradingSession
        return TradingSession
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
