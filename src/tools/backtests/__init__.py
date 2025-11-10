"""
Backtesting and performance analysis tools.

This module provides comprehensive backtesting infrastructure for portfolio strategies:
- Backtest: Strategy-based backtesting using live trading pipeline
- PerformanceMetrics: Comprehensive backtest analysis and attribution
- Pydantic models: Type-safe data structures for all results

Refactored (Nov 2025) to use Strategy objects and reuse live trading components.

Example:
    from tools.backtests import Backtest, PerformanceMetrics
    from tools.strategies import FactorStrategy
    from tools.core.models import RiskConstraints
    from tools.market_data import BinanceMarketDataProvider
    from tools.indicators import RSI, ScalarMultiply
    from tools.indicators.provider import SingleIndicatorProvider
    from datetime import datetime

    # Create strategy
    indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
    provider = SingleIndicatorProvider(indicator)
    strategy = FactorStrategy(
        symbols=["BTCUSDT", "ETHUSDT"],
        indicator_provider=provider
    )

    # Run backtest
    backtest = Backtest(
        strategy=strategy,
        risk_constraints=RiskConstraints(max_leverage=1.0, allow_short=False),
        rebalancing_freq='1D',
        initial_capital=100_000,
    )

    result = backtest.run(
        data_provider=BinanceMarketDataProvider(exchange),
        start_date=datetime(2024, 1, 1),
        end_date=datetime(2024, 12, 31),
        interval='1h',
        lookback_bars=100,
    )

    # Type-safe access to comprehensive metrics
    print(f"Total return: {result.summary.returns.total_return_pct:.2f}%")
    print(f"Sharpe ratio: {result.summary.risk.sharpe_ratio:.2f}")
    print(f"Max drawdown: {result.summary.drawdown.max_drawdown_pct:.2f}%")
    print(f"Cost efficiency: {result.summary.cost_efficiency.turnover_efficiency:.4f}")
"""

from tools.backtests.engine import Backtest, PortfolioBacktest
from tools.backtests.executor import SimulatedExecutor
from tools.backtests.recorder import BacktestRecorder
from tools.backtests.metrics import PerformanceMetrics
from tools.backtests.utils import validate_symbols
from tools.backtests.validation import BacktestValidator, BacktestValidationError
from tools.backtests.data import BacktestDataProvider
from tools.backtests.scheduler import RebalanceScheduler
from tools.backtests.pipeline import BacktestPipeline
from tools.backtests.models import (
    # Backtest results
    BacktestResult,
    BacktestSummary,
    # Performance metrics
    BacktestPerformanceMetrics,
    ReturnMetrics,
    RiskMetrics,
    DrawdownMetrics,
    TransactionCostMetrics,
    CostEfficiencyMetrics,
    GrossVsNetMetrics,
    VolumeMetrics,
)

__all__ = [
    # Backtest engine
    "Backtest",
    "PortfolioBacktest",  # Backward compatibility alias
    # Backtest components (NEW - refactored for SOLID principles)
    "BacktestDataProvider",
    "RebalanceScheduler",
    "BacktestPipeline",
    "BacktestValidator",
    "SimulatedExecutor",
    "BacktestRecorder",
    # Utilities
    "validate_symbols",
    "BacktestValidationError",
    # Performance analysis
    "PerformanceMetrics",
    # Result models
    "BacktestResult",
    "BacktestSummary",
    # Metrics models
    "BacktestPerformanceMetrics",
    "ReturnMetrics",
    "RiskMetrics",
    "DrawdownMetrics",
    "TransactionCostMetrics",
    "CostEfficiencyMetrics",
    "GrossVsNetMetrics",
    "VolumeMetrics",
]
