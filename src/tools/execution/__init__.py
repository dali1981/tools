"""
Live trading execution module.

Provides production-ready infrastructure for executing algorithmic trading
strategies on Binance and other exchanges.

Key components:
- Executors: Pure API interface to exchanges
- Portfolio: Multi-symbol position tracking and PnL
- Safety: Circuit breakers and risk controls
- Streaming: Real-time market data

Example:
    >>> from tools.execution import BinanceExecutor, PortfolioManager, SafetyGuard
    >>>
    >>> # Initialize executor
    >>> executor = BinanceExecutor(
    ...     api_key="your_key",
    ...     api_secret="your_secret",
    ...     testnet=True
    ... )
    >>>
    >>> # Submit orders
    >>> orders = [
    ...     {"symbol": "BTCUSDT", "side": "BUY", "quantity": 0.001},
    ...     {"symbol": "ETHUSDT", "side": "BUY", "quantity": 0.01},
    ... ]
    >>> results = executor.submit_orders(orders)
    >>>
    >>> # Track portfolio
    >>> portfolio = PortfolioManager(
    ...     initial_balance=10000,
    ...     symbols=["BTCUSDT", "ETHUSDT"]
    ... )
"""

# Core types and exceptions
from .core.types import OrderSide, OrderType, PositionSide, OrderStatus, ActionType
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
from .core.symbol_info import SymbolInfo, OrderValidator

# Executors
from .executors.base import BaseExecutor
from .executors.binance_clean import BinanceExecutor

# Portfolio management
from .portfolio.manager import PortfolioManager

# Safety and risk controls
from .safety.circuit_breaker import SafetyGuard, ConnectionMonitor, CircuitBreakerState

# Streaming (with graceful import failure)
try:
    from .streaming.binance import StreamConsumer
    _STREAMING_AVAILABLE = True
except ImportError:
    StreamConsumer = None
    _STREAMING_AVAILABLE = False

# Strategies
from .strategies import FactorStrategy

__all__ = [
    # Core types
    "OrderSide",
    "OrderType",
    "PositionSide",
    "OrderStatus",
    "ActionType",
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
    "OrderValidator",
    # Executors
    "BaseExecutor",
    "BinanceExecutor",
    # Portfolio
    "PortfolioManager",
    # Safety
    "SafetyGuard",
    "ConnectionMonitor",
    "CircuitBreakerState",
    # Streaming
    "StreamConsumer",
    # Strategies
    "FactorStrategy",
]

__version__ = "0.1.0"
