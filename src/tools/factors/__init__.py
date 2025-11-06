"""
Multi-asset factor analysis and portfolio backtesting.

This module provides tools for:
- Loading multi-asset data from S3/MinIO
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
from . import config
from .exceptions import (
    FactorError,
    FactorValidationError,
    DataLoadError,
    TransformError,
    WeightingError,
    BacktestError,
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
    "config",
    # Exceptions
    "FactorError",
    "FactorValidationError",
    "DataLoadError",
    "TransformError",
    "WeightingError",
    "BacktestError",
]
