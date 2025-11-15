"""
Shared Pydantic models for the trading tools library.

These models provide type-safe data structures across all modules:
strategies, factors, risk, and execution.
"""

from pydantic import BaseModel, Field, ConfigDict, field_validator
from datetime import datetime, timedelta
from typing import Dict, Any, Literal, Union
from dataclasses import dataclass
from typing import TypeVar, Generic
from enum import Enum

# Import order models from orders module
from tools.orders import (
    Order,
    MarketOrder,
    LimitOrder,
    StopLossOrder,
    StopLossLimitOrder,
    ExecutionResult,
    OrderSide,
    OrderType,
    OrderStatus,
    PositionSide,
)


# ============================================================================
# Rebalancing Frequency Enum
# ============================================================================


class RebalanceFrequency(str, Enum):
    """
    Rebalancing frequency for backtests and live trading.

    Enum values are pandas-compatible frequency strings.
    Supported frequencies range from 1-minute to weekly rebalancing.

    Special value BAR triggers rebalancing on every bar (legacy support).
    """

    # Minute frequencies
    MIN_1 = "1min"
    MIN_5 = "5min"
    MIN_15 = "15min"
    MIN_30 = "30min"

    # Hour frequencies
    HOUR_1 = "1H"
    HOUR_4 = "4H"
    HOUR_12 = "12H"

    # Day/Week frequencies
    DAILY = "1D"
    WEEKLY = "1W"

    # Special: rebalance every bar (legacy compatibility)
    BAR = "bar"

    def to_timedelta(self) -> timedelta:
        """
        Convert frequency to timedelta for iteration-based rebalancing.

        Used by tools.backtests.engine.Backtest for timestamp-based rebalancing.

        Returns:
            timedelta: Time interval between rebalances

        Raises:
            ValueError: If frequency is BAR (not convertible to timedelta)
        """
        freq_map = {
            RebalanceFrequency.MIN_1: timedelta(minutes=1),
            RebalanceFrequency.MIN_5: timedelta(minutes=5),
            RebalanceFrequency.MIN_15: timedelta(minutes=15),
            RebalanceFrequency.MIN_30: timedelta(minutes=30),
            RebalanceFrequency.HOUR_1: timedelta(hours=1),
            RebalanceFrequency.HOUR_4: timedelta(hours=4),
            RebalanceFrequency.HOUR_12: timedelta(hours=12),
            RebalanceFrequency.DAILY: timedelta(days=1),
            RebalanceFrequency.WEEKLY: timedelta(weeks=1),
        }

        if self == RebalanceFrequency.BAR:
            raise ValueError(
                "BAR frequency cannot be converted to timedelta. "
                "Use resample-based rebalancing instead."
            )

        return freq_map[self]


# ============================================================================
# Data Interval Enum
# ============================================================================


class DataInterval(str, Enum):
    """
    OHLCV data bar intervals for market data fetching and indicator computation.

    Uses Binance API format internally (e.g., '1m', '5m', '1h', '1d').
    Provides type safety for interval parameters throughout the codebase.

    Distinct from RebalanceFrequency:
    - DataInterval: Granularity of OHLCV bars (data resolution)
    - RebalanceFrequency: How often to execute strategy and rebalance portfolio

    Example:
        >>> # Fetch 5-minute bars but rebalance every 15 minutes
        >>> interval = DataInterval.MIN_5
        >>> frequency = RebalanceFrequency.MIN_15
    """

    # Minute intervals
    MIN_1 = "1m"
    MIN_5 = "5m"
    MIN_15 = "15m"
    MIN_30 = "30m"

    # Hour intervals
    HOUR_1 = "1h"
    HOUR_4 = "4h"
    HOUR_12 = "12h"

    # Day/Week intervals
    DAILY = "1d"
    WEEKLY = "1w"

    def to_timedelta(self) -> timedelta:
        """
        Convert interval to timedelta for time calculations.

        Used by validation and scheduler for lookback calculations.

        Returns:
            timedelta: Duration of one bar

        Example:
            >>> DataInterval.MIN_5.to_timedelta()
            timedelta(minutes=5)
        """
        interval_map = {
            DataInterval.MIN_1: timedelta(minutes=1),
            DataInterval.MIN_5: timedelta(minutes=5),
            DataInterval.MIN_15: timedelta(minutes=15),
            DataInterval.MIN_30: timedelta(minutes=30),
            DataInterval.HOUR_1: timedelta(hours=1),
            DataInterval.HOUR_4: timedelta(hours=4),
            DataInterval.HOUR_12: timedelta(hours=12),
            DataInterval.DAILY: timedelta(days=1),
            DataInterval.WEEKLY: timedelta(weeks=1),
        }
        return interval_map[self]

    def to_minutes(self) -> int:
        """
        Convert interval to minutes for Binance API limit calculations.

        Used by BacktestDateCalculator to compute required data fetch limits.

        Returns:
            int: Number of minutes in one bar

        Example:
            >>> DataInterval.HOUR_1.to_minutes()
            60
        """
        minutes_map = {
            DataInterval.MIN_1: 1,
            DataInterval.MIN_5: 5,
            DataInterval.MIN_15: 15,
            DataInterval.MIN_30: 30,
            DataInterval.HOUR_1: 60,
            DataInterval.HOUR_4: 240,
            DataInterval.HOUR_12: 720,
            DataInterval.DAILY: 1440,
            DataInterval.WEEKLY: 10080,
        }
        return minutes_map[self]

    @classmethod
    def from_string(cls, interval: str) -> "DataInterval":
        """
        Convert string interval to DataInterval enum.

        Provides backward compatibility with string-based intervals.

        Args:
            interval: String interval ('1m', '5m', '1h', etc.)

        Returns:
            DataInterval enum value

        Raises:
            ValueError: If interval string is not recognized

        Example:
            >>> DataInterval.from_string('5m')
            <DataInterval.MIN_5: '5m'>
        """
        # Normalize case (accept '1D' or '1d')
        normalized = interval.lower()

        for member in cls:
            if member.value.lower() == normalized:
                return member

        raise ValueError(
            f"Unknown interval '{interval}'. "
            f"Valid intervals: {', '.join(m.value for m in cls)}"
        )


# ============================================================================
# Strategy Models
# ============================================================================


class StrategySignal(BaseModel):
    """
    Signal for a single symbol from a strategy.

    Contains the factor value computed by the strategy.
    Does NOT contain weights (weights come from factors module).
    """
    model_config = ConfigDict(frozen=True)

    symbol: str
    factor_value: float
    timestamp: datetime
    metadata: Dict[str, Any] = Field(default_factory=dict)


class StrategyResult(BaseModel):
    """
    Complete result from strategy execution.

    Contains all signals (factors) for all symbols.
    Strategy generates factors, NOT weights.
    """
    model_config = ConfigDict(frozen=True)

    timestamp: datetime
    signals: Dict[str, StrategySignal]
    metadata: Dict[str, Any] = Field(default_factory=dict)


class PortfolioWeights(BaseModel):
    """
    Portfolio weights generated from factors.

    Generated by factors.portfolio module, NOT by strategy.
    """
    weights: Dict[str, float]
    timestamp: datetime
    method: str = "cross_sectional_ranking"
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def gross_leverage(self) -> float:
        """Calculate gross leverage (sum of absolute weights)."""
        return sum(abs(w) for w in self.weights.values())


class RiskConstraints(BaseModel):
    """
    Risk constraints to apply to portfolio weights.

    Used by risk module to constrain positions.

    Attributes:
        max_leverage: Maximum gross leverage (sum of absolute weights)
        max_position_pct: Maximum single position size as fraction of total
        allow_short: Whether to allow short positions
        min_position_value: Minimum notional value per position (in quote currency)
        use_volatility_targeting: Enable volatility-based position sizing
        target_volatility: Target volatility per position (annualized, e.g., 0.15 = 15%)
        volatility_floor: Minimum volatility to prevent division by zero
    """
    max_leverage: float = 1.0
    max_position_pct: float = 0.95
    allow_short: bool = False
    min_position_value: float = 10.0

    # Volatility targeting parameters
    use_volatility_targeting: bool = False
    target_volatility: float | None = None
    volatility_floor: float = 0.01

    @classmethod
    def for_volatility_targeting(
        cls,
        target_volatility: float,
        allow_short: bool = True,
        max_leverage: float = 1.0,
        max_position_pct: float = 0.95,
        min_position_value: float = 10.0,
        volatility_floor: float = 0.01
    ) -> "RiskConstraints":
        """
        Convenience factory for volatility-targeted risk constraints.

        Creates RiskConstraints with volatility targeting enabled.
        Useful for single-asset strategies that want risk-based position sizing.

        Args:
            target_volatility: Target volatility (annualized), e.g., 0.15 = 15%
            allow_short: Whether to allow short positions (default: True)
            max_leverage: Maximum gross leverage (default: 1.0)
            max_position_pct: Maximum single position as % of portfolio (default: 0.95)
            min_position_value: Minimum notional value per position (default: 10.0)
            volatility_floor: Minimum volatility to prevent division by zero (default: 0.01)

        Returns:
            RiskConstraints with volatility targeting enabled

        Example:
            >>> # 15% target volatility, allow both long and short
            >>> constraints = RiskConstraints.for_volatility_targeting(
            ...     target_volatility=0.15,
            ...     allow_short=True
            ... )
            >>>
            >>> # 20% target volatility, long-only
            >>> constraints = RiskConstraints.for_volatility_targeting(
            ...     target_volatility=0.20,
            ...     allow_short=False,
            ...     max_leverage=2.0
            ... )
        """
        return cls(
            max_leverage=max_leverage,
            max_position_pct=max_position_pct,
            allow_short=allow_short,
            min_position_value=min_position_value,
            use_volatility_targeting=True,
            target_volatility=target_volatility,
            volatility_floor=volatility_floor
        )


# ============================================================================
# Result Type for Error Handling
# ============================================================================

T = TypeVar('T')
E = TypeVar('E', bound=Exception)


@dataclass(frozen=True)
class Success(Generic[T]):
    """Successful result wrapper."""
    value: T

    def is_ok(self) -> bool:
        return True

    def is_err(self) -> bool:
        return False

    def unwrap(self) -> T:
        return self.value

    def unwrap_or(self, default: T) -> T:
        return self.value


@dataclass(frozen=True)
class Failure(Generic[E]):
    """Failed result wrapper with error."""
    error: E

    def is_ok(self) -> bool:
        return False

    def is_err(self) -> bool:
        return True

    def unwrap(self):
        raise self.error

    def unwrap_or(self, default):
        return default


# Result type for error handling
Result = Union[Success[T], Failure[E]]


# Note: Order models (MarketOrder, LimitOrder, etc.) and ExecutionResult
# have been moved to tools.orders module to improve separation of concerns
# and prevent circular imports.


class Positions:
    """
    Portfolio positions collection (symbol → quantity).

    Mutable dict-like container for tracking position quantities.
    Used by PortfolioManager for state tracking during rebalancing.

    Example:
        >>> positions = Positions(["BTCUSDT", "ETHUSDT"])
        >>> positions.update("BTCUSDT", 0.5)
        >>> positions.get("BTCUSDT")
        0.5
        >>> list(positions)
        ['BTCUSDT', 'ETHUSDT']
    """

    def __init__(self, symbols: list[str]):
        """Initialize positions for given symbols (all start at 0.0)."""
        self._holdings: Dict[str, float] = {symbol: 0.0 for symbol in symbols}

    def get(self, symbol: str) -> float:
        """Get position quantity for a symbol (returns 0.0 if not found)."""
        return self._holdings.get(symbol, 0.0)

    def update(self, symbol: str, quantity: float) -> None:
        """Update position quantity for a symbol."""
        if symbol not in self._holdings:
            raise ValueError(f"Unknown symbol: {symbol}")
        self._holdings[symbol] = quantity

    def reset(self) -> None:
        """Reset all positions to 0.0."""
        for symbol in self._holdings:
            self._holdings[symbol] = 0.0

    def items(self):
        """Iterator over (symbol, quantity) pairs."""
        return self._holdings.items()

    def symbols(self) -> list[str]:
        """Get list of all symbols."""
        return list(self._holdings.keys())

    def __getitem__(self, symbol: str) -> float:
        """Dict-like access: positions[symbol]."""
        return self._holdings[symbol]

    def __iter__(self):
        """Iterator over symbols."""
        return iter(self._holdings)

    def __len__(self) -> int:
        """Number of symbols tracked."""
        return len(self._holdings)

    def __repr__(self) -> str:
        active = {s: q for s, q in self._holdings.items() if q != 0.0}
        return f"Positions({active})"


class PositionStats(BaseModel):
    """
    Statistics for a single position.

    Immutable snapshot of position metrics.
    """
    model_config = ConfigDict(frozen=True)

    quantity: float
    entry_price: float
    current_price: float
    value: float
    unrealized_pnl: float
    unrealized_pnl_pct: float


class PortfolioStats(BaseModel):
    """
    Portfolio statistics snapshot.

    Immutable data structure containing all portfolio metrics.
    Computed by tools.metrics.portfolio.PortfolioMetrics.
    """
    model_config = ConfigDict(frozen=True)

    initial_balance: float
    cash_balance: float
    position_value: float
    total_value: float
    realized_pnl: float
    unrealized_pnl: float
    total_pnl: float
    returns: float  # Decimal format (0.05 = 5%)
    drawdown: float  # Decimal format
    total_commission: float
    total_trades: int
    active_positions: int
    positions: Dict[str, PositionStats]

    @property
    def total_return_pct(self) -> float:
        """Returns as percentage (backward compatibility)."""
        return self.returns * 100


class ReturnMetrics(BaseModel):
    """
    Return statistics (shared between live and backtest metrics).

    Basic return metrics computed from period returns.
    """
    model_config = ConfigDict(frozen=True)

    mean_return: float = Field(description="Mean period return")
    median_return: float = Field(description="Median period return")
    std_return: float = Field(description="Standard deviation of returns")
    total_return: float = Field(description="Total return (decimal)")
    total_return_pct: float = Field(description="Total return (percentage)")
    annualized_return: float = Field(
        description="Annualized return using geometric mean (decimal)"
    )
    annualized_return_pct: float = Field(
        description="Annualized return using geometric mean (percentage)"
    )


class RiskMetrics(BaseModel):
    """
    Risk-adjusted performance metrics (shared between live and backtest metrics).

    Volatility and risk-adjusted performance ratios.
    """
    model_config = ConfigDict(frozen=True)

    volatility: float = Field(description="Period volatility (std dev)")
    annualized_volatility: float = Field(description="Annualized volatility (decimal)")
    annualized_volatility_pct: float = Field(
        description="Annualized volatility (percentage)"
    )
    sharpe_ratio: float = Field(
        description="Sharpe ratio (excess return / volatility)"
    )
    sortino_ratio: float = Field(
        description="Sortino ratio (excess return / downside deviation)"
    )
    calmar_ratio: float = Field(
        description="Calmar ratio (annualized return / max drawdown)"
    )


class DrawdownMetrics(BaseModel):
    """
    Drawdown analysis (shared between live and backtest metrics).

    Drawdown metrics and underwater periods.
    """
    model_config = ConfigDict(frozen=True)

    max_drawdown: float = Field(description="Maximum drawdown (decimal)")
    max_drawdown_pct: float = Field(description="Maximum drawdown (percentage)")
    avg_drawdown: float = Field(description="Average drawdown (decimal)")
    avg_drawdown_pct: float = Field(description="Average drawdown (percentage)")
    max_drawdown_duration: int = Field(
        description="Maximum drawdown duration (number of periods)"
    )


class LiveTransactionMetrics(BaseModel):
    """
    Transaction metrics computed from live trading history.

    Derived from PortfolioManager's trades database table.
    """
    model_config = ConfigDict(frozen=True)

    total_transaction_costs: float = Field(description="Total commissions paid (USD)")
    total_trades: int = Field(description="Number of trades executed")
    avg_commission_per_trade: float = Field(description="Average commission per trade")
    commission_pct_of_capital: float = Field(
        description="Total commissions as % of initial capital"
    )


class LivePerformanceMetrics(BaseModel):
    """
    Time-series performance metrics for live trading.

    Computed from PortfolioManager snapshot history, provides same
    risk-adjusted metrics as backtesting for apples-to-apples comparison.

    Extracted from portfolio_snapshots database table.
    """
    model_config = ConfigDict(frozen=True)

    returns: 'ReturnMetrics' = Field(description="Return metrics")
    risk: 'RiskMetrics' = Field(description="Risk metrics (Sharpe, Sortino, Calmar)")
    drawdown: 'DrawdownMetrics' = Field(description="Drawdown analysis")
    transaction: LiveTransactionMetrics = Field(description="Transaction metrics")

    # Metadata
    num_periods: int = Field(description="Number of snapshots analyzed")
    start_date: datetime = Field(description="First snapshot timestamp")
    end_date: datetime = Field(description="Last snapshot timestamp")
    frequency: str = Field(description="Rebalancing frequency (e.g., '5min')")


class IterationMetrics(BaseModel):
    """
    Metrics for one trading iteration.

    Captures all data needed for logging and analysis.
    """
    iteration: int
    timestamp: datetime
    portfolio_value: float
    cash_balance: float
    realized_pnl: float
    unrealized_pnl: float
    returns: float
    orders_generated: int
    orders_executed: int
    orders_failed: int
    signals: Dict[str, StrategySignal]
    weights: Dict[str, float]
    prices: Dict[str, float]

    @classmethod
    def from_iteration(
        cls,
        iteration: int,
        portfolio_stats: 'PortfolioStats',
        strategy_result: 'StrategyResult',
        constrained_weights: 'PortfolioWeights',
        prices: Dict[str, float],
        orders_generated: int,
        orders_executed: int,
        orders_failed: int,
    ) -> 'IterationMetrics':
        """
        Factory method to construct IterationMetrics from iteration components.

        Args:
            iteration: Iteration number
            portfolio_stats: Portfolio statistics snapshot
            strategy_result: Strategy signals
            constrained_weights: Risk-constrained weights
            prices: Current market prices
            orders_generated: Number of orders generated
            orders_executed: Number of orders successfully executed
            orders_failed: Number of orders that failed

        Returns:
            IterationMetrics instance
        """
        return cls(
            iteration=iteration,
            timestamp=datetime.now(),
            portfolio_value=portfolio_stats.total_value,
            cash_balance=portfolio_stats.cash_balance,
            realized_pnl=portfolio_stats.realized_pnl,
            unrealized_pnl=portfolio_stats.unrealized_pnl,
            returns=portfolio_stats.returns,
            orders_generated=orders_generated,
            orders_executed=orders_executed,
            orders_failed=orders_failed,
            signals=strategy_result.signals,
            weights=constrained_weights.weights,
            prices=prices,
        )

    def to_csv_row(self) -> Dict[str, Any]:
        """
        Convert to flat dictionary for CSV export.

        Handles nested structures by flattening per-symbol data.
        """
        row = {
            'timestamp': self.timestamp.isoformat(),
            'iteration': self.iteration,
            'total_value': self.portfolio_value,
            'cash': self.cash_balance,
            'pnl': self.realized_pnl,
            'returns': self.returns,
            'orders_generated': self.orders_generated,
            'orders_executed': self.orders_executed,
            'orders_failed': self.orders_failed,
        }

        # Add per-symbol data
        for symbol, signal in self.signals.items():
            key = symbol.lower().replace('usdt', '')
            row[f'{key}_factor'] = signal.factor_value

        for symbol, weight in self.weights.items():
            key = symbol.lower().replace('usdt', '')
            row[f'{key}_weight'] = weight

        for symbol, price in self.prices.items():
            key = symbol.lower().replace('usdt', '')
            row[f'{key}_price'] = price

        return row
