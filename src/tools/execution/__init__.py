"""
Live trading execution module.

Provides production-ready infrastructure for executing algorithmic trading
strategies on Binance and other exchanges.

Key components:
- Executors: Pure API interface to exchanges
- Portfolio: Multi-symbol position tracking and PnL
- Safety: Circuit breakers and risk controls
- Streaming: Real-time market data
- Core: Order generation and trading session orchestration

Example:
    >>> from tools.execution import BinanceExecutor, PortfolioManager, SafetyGuard, TradingSession
    >>> from tools.strategies import FactorStrategy
    >>> from tools.core.models import RiskConstraints
    >>>
    >>> # Initialize executor
    >>> executor = BinanceExecutor(
    ...     api_key="your_key",
    ...     api_secret="your_secret",
    ...     testnet=True
    ... )
    >>>
    >>> # Initialize trading session
    >>> session = TradingSession(
    ...     strategy=FactorStrategy(symbols=["BTCUSDT", "ETHUSDT"]),
    ...     risk_constraints=RiskConstraints(max_leverage=1.0, allow_short=False),
    ... )
    >>>
    >>> # Run iteration
    >>> metrics = session.run_iteration(executor, portfolio, guard, iteration=1)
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
from .core.order_generator import OrderGenerator
from .core.trading_session import TradingSession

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

# Backward compatibility: Re-export old FactorStrategy for legacy scripts
# New code should import from tools.strategies instead
from .strategies import FactorStrategy as _LegacyFactorStrategy
FactorStrategy = _LegacyFactorStrategy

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
    # Order generation and session
    "OrderGenerator",
    "TradingSession",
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
    # Backward compatibility
    "FactorStrategy",
]

__version__ = "0.1.0"
