"""
Multi-asset factor analysis and portfolio backtesting (RESEARCH/LEGACY).

⚠️ NOTICE: This module is maintained for backward compatibility with existing
research notebooks and examples. For production use, prefer:

- Data loading: tools.market_data.DeltaLakeMarketDataProvider
- Cost models: tools.trading_cost
- Live metrics: tools.metrics.portfolio.PortfolioMetrics
- Factor weights: tools.factors.portfolio.PortfolioConstructor (KEEP)

Active components (still recommended):
- PortfolioConstructor: Strategy signals → Portfolio weights
- WeightsCalculator: Cross-sectional standardization
- PortfolioBacktest: Backtest with transaction costs
- PerformanceMetrics: Comprehensive backtest metrics

Deprecated components (use alternatives above):
- S3Loader → tools.market_data.DeltaLakeMarketDataProvider
- config → Use environment variables
- cost_models → tools.trading_cost

This module provides tools for:
- Computing cross-sectional factors (indicators)
- Ranking assets and constructing portfolios
- Backtesting factor-based strategies
- Analyzing performance with comprehensive metrics
"""
from .core import DataLoader, DataLoaderSpec, WeightingScheme, RankOrder, RebalanceFrequency
from .loaders import S3Loader
from .transforms import PivotTransform, RankTransform
from .portfolio import (
    WeightsCalculator,
    PortfolioConstructor,
    PortfolioBacktest,
    PerformanceMetrics,
    PortfolioReturns,
)
from .pipeline import FactorPipeline
from .utils import get_liquid_100_symbols
from .exceptions import (
    FactorError,
    FactorValidationError,
    DataLoadError,
    TransformError,
    WeightingError,
    BacktestError,
)

# Re-export trading_cost for backward compatibility (deprecated)
import warnings
from tools import trading_cost

def _deprecated_cost_models_import():
    """Provide backward compatibility for cost_models imports."""
    warnings.warn(
        "Importing from tools.factors.portfolio.cost_models is deprecated. "
        "Use 'from tools.trading_cost import ...' instead.",
        DeprecationWarning,
        stacklevel=3
    )

__all__ = [
    # Core types
    "DataLoader",
    "DataLoaderSpec",
    "WeightingScheme",
    "RankOrder",
    "RebalanceFrequency",
    # Data loading
    "S3Loader",
    # Transformations
    "PivotTransform",
    "RankTransform",
    # Portfolio
    "WeightsCalculator",
    "PortfolioConstructor",
    "PortfolioBacktest",
    "PerformanceMetrics",
    "PortfolioReturns",
    # Pipeline
    "FactorPipeline",
    # Utilities
    "get_liquid_100_symbols",
    # Exceptions
    "FactorError",
    "FactorValidationError",
    "DataLoadError",
    "TransformError",
    "WeightingError",
    "BacktestError",
]
