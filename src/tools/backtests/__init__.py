"""
Backtesting and performance analysis tools.

This module provides comprehensive backtesting infrastructure for portfolio strategies:
- Backtest: Strategy-based backtesting using live trading pipeline (dependency injection)
- PerformanceMetrics: Comprehensive backtest analysis and attribution
- Pydantic models: Type-safe data structures for all results

Refactored (Nov 2025) to use dependency injection and RebalanceFrequency enum.

Example:
    from tools.backtests import (
        Backtest,
        BacktestPipeline,
        BacktestDataProvider,
        RebalanceScheduler,
        SimulatedExecutor,
    )
    from tools.strategies import FactorStrategy
    from tools.factors.portfolio import PortfolioConstructor
    from tools.risk import PositionSizer
    from tools.execution.core import OrderGenerator
    from tools.core.models import RiskConstraints, RebalanceFrequency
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

    # Construct components explicitly
    symbols = ["BTCUSDT", "ETHUSDT"]
    pipeline = BacktestPipeline(
        strategy=strategy,
        portfolio_constructor=PortfolioConstructor(),
        position_sizer=PositionSizer(RiskConstraints(max_leverage=1.0, allow_short=False)),
        order_generator=OrderGenerator(min_notional=10.0),
    )
    scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)  # Enum required
    data_provider = BacktestDataProvider(BinanceMarketDataProvider(exchange))
    executor = SimulatedExecutor(cost_bps=10.0, trade_recorder=None)

    # Inject components
    backtest = Backtest(
        pipeline=pipeline,
        scheduler=scheduler,
        data_provider=data_provider,
        executor=executor,
        validator=None,
        initial_capital=100_000,
        symbols=symbols,
    )

    # Run backtest
    result = backtest.run(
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
from tools.backtests.utils import (
    validate_symbols,
    BacktestDateCalculator,
    convert_datetimes_to_polars_series,
)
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
from tools.backtests.analysis import (
    # Time-based analysis
    TimeOfDayAnalyzer,
    CalendarAnalyzer,
    CustomWindowAnalyzer,
    AnalysisVisualizer,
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
    "BacktestDateCalculator",
    "convert_datetimes_to_polars_series",
    "BacktestValidationError",
    # Performance analysis
    "PerformanceMetrics",
    # Time-based analysis (NEW - Nov 2025)
    "TimeOfDayAnalyzer",
    "CalendarAnalyzer",
    "CustomWindowAnalyzer",
    "AnalysisVisualizer",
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
