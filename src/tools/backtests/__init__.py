"""
Backtesting and performance analysis tools.

This module provides comprehensive backtesting infrastructure for portfolio strategies:
- PortfolioBacktest: Simulate trading with transaction costs and rebalancing
- PerformanceMetrics: Comprehensive backtest analysis and attribution
- Pydantic models: Type-safe data structures for all results

Moved from tools.factors.portfolio (Nov 2025).

Example:
    from tools.backtests import PortfolioBacktest, PerformanceMetrics
    from tools.trading_cost import TransactionCostModel, ConstantSpread

    # Run backtest
    cost_model = TransactionCostModel(spread=ConstantSpread(10))
    backtest = PortfolioBacktest(
        rebalancing_freq='1D',
        cost_model=cost_model,
        initial_capital=100_000,
    )

    result = backtest.run(prices=price_data, weights=weight_data)

    # Type-safe access to results
    print(f"Final value: ${result.summary.final_value:,.2f}")
    print(f"Sharpe ratio: {result.summary.sharpe_ratio_annual:.2f}")

    # Comprehensive analysis
    metrics = PerformanceMetrics(asset_class='crypto')
    analysis = metrics.compute_all(result.time_series, frequency='1D')

    print(f"Sortino ratio: {analysis.risk.sortino_ratio:.2f}")
    print(f"Max drawdown: {analysis.drawdown.max_drawdown_pct:.2f}%")
"""

from tools.backtests.portfolio import PortfolioBacktest
from tools.backtests.metrics import PerformanceMetrics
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
    "PortfolioBacktest",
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
