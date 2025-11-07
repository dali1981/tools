"""Portfolio construction and backtesting."""
from .weights import PortfolioWeights as WeightsCalculator
from .constructor import PortfolioConstructor
from .backtest import PortfolioBacktest
from .metrics import PerformanceMetrics
from .returns import PortfolioReturns

# Backward compatibility: redirect cost_models to tools.trading_cost
import warnings
from tools import trading_cost

# Create cost_models alias that shows deprecation warning on access
class _DeprecatedCostModels:
    """Backward compatibility shim for cost_models -> trading_cost migration."""

    def __getattr__(self, name):
        warnings.warn(
            f"Importing {name} from tools.factors.portfolio.cost_models is deprecated. "
            f"Use 'from tools.trading_cost import {name}' instead.",
            DeprecationWarning,
            stacklevel=2
        )
        return getattr(trading_cost, name)

cost_models = _DeprecatedCostModels()

__all__ = [
    "WeightsCalculator",
    "PortfolioConstructor",
    "PortfolioBacktest",
    "PerformanceMetrics",
    "PortfolioReturns",
    "cost_models",  # Deprecated - use tools.trading_cost
]
