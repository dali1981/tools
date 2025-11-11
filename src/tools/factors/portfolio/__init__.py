"""
Portfolio construction from factor signals (research module).

⚠️ NOTICE: This module is maintained for backward compatibility with research notebooks.
For production use, prefer:
- Portfolio construction: tools.factors.portfolio.PortfolioConstructor (KEEP)
- Backtesting: tools.backtests.Backtest (MOVED - use this for backtesting)
- Metrics: tools.backtests.PerformanceMetrics (MOVED - use this for metrics)
- Portfolio tracking: tools.portfolio.PortfolioManager (live) or BacktestPortfolio (backtest)

Active components:
- PortfolioConstructor: Factor signals → Portfolio weights (cross-sectional ranking)
- WeightsCalculator: Cross-sectional standardization
- PortfolioReturns: Returns calculation utilities

Deprecated/Moved:
- PortfolioBacktest → tools.backtests.Backtest (refactored to Strategy pipeline)
- PerformanceMetrics → tools.backtests.PerformanceMetrics
- cost_models → tools.trading_cost
"""
import warnings
from .weights import PortfolioWeights as WeightsCalculator
from .constructor import PortfolioConstructor
from .returns import PortfolioReturns

# Re-export metrics and backtest for backward compatibility (deprecated)
from tools.backtests import PerformanceMetrics, Backtest as PortfolioBacktest
from tools import trading_cost

# Show deprecation warning when PortfolioBacktest is imported from this module
def __getattr__(name):
    if name == "PortfolioBacktest":
        warnings.warn(
            "Importing PortfolioBacktest from tools.factors.portfolio is deprecated. "
            "Use 'from tools.backtests import Backtest' instead. "
            "The new Backtest class uses Strategy objects and reuses live trading components.",
            DeprecationWarning,
            stacklevel=2
        )
        from tools.backtests import Backtest
        return Backtest
    elif name == "PerformanceMetrics":
        warnings.warn(
            "Importing PerformanceMetrics from tools.factors.portfolio is deprecated. "
            "Use 'from tools.backtests import PerformanceMetrics' instead.",
            DeprecationWarning,
            stacklevel=2
        )
        from tools.backtests import PerformanceMetrics
        return PerformanceMetrics
    elif name == "cost_models":
        # Create cost_models alias that shows deprecation warning on access
        class _DeprecatedCostModels:
            """Backward compatibility shim for cost_models -> trading_cost migration."""

            def __getattr__(self, attr_name):
                warnings.warn(
                    f"Importing {attr_name} from tools.factors.portfolio.cost_models is deprecated. "
                    f"Use 'from tools.trading_cost import {attr_name}' instead.",
                    DeprecationWarning,
                    stacklevel=2
                )
                return getattr(trading_cost, attr_name)

        return _DeprecatedCostModels()

    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")

__all__ = [
    # ✅ Active - Factor-specific portfolio construction
    "PortfolioConstructor",
    "WeightsCalculator",
    "PortfolioReturns",
    # ⚠️ Deprecated - Moved to tools.backtests
    "PortfolioBacktest",  # Use tools.backtests.Backtest
    "PerformanceMetrics",  # Use tools.backtests.PerformanceMetrics
    "cost_models",  # Use tools.trading_cost
]
