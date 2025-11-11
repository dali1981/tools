"""
Multi-asset factor analysis and portfolio backtesting (RESEARCH/LEGACY).

⚠️ NOTICE: This module is maintained for backward compatibility with existing
research notebooks and examples. For production use, prefer:

- Data loading: tools.market_data.DeltaLakeMarketDataProvider
- Backtesting: tools.backtests (PerformanceMetrics, models)
- Cost models: tools.trading_cost
- Live metrics: tools.metrics (PortfolioMetrics, LiveMetrics)
- Factor weights: tools.factors.portfolio.PortfolioConstructor (KEEP)

Active components (still recommended):
- PortfolioConstructor: Strategy signals → Portfolio weights
- WeightsCalculator: Cross-sectional standardization
- PortfolioBacktest: LEGACY dict-based API (use tools.backtests for Pydantic models)
- PerformanceMetrics: Re-exported from tools.backtests (MOVED Nov 2025)

Deprecated components (use alternatives above):
- S3Loader → tools.market_data.DeltaLakeMarketDataProvider
- config → Use environment variables
- cost_models → Removed (use tools.trading_cost)
- PerformanceMetrics → tools.backtests.PerformanceMetrics

This module provides tools for:
- Computing cross-sectional factors (indicators)
- Ranking assets and constructing portfolios
- Backtesting factor-based strategies
- Analyzing performance with comprehensive metrics
"""

# Public API - Components actually used in examples and notebooks
from .loaders import S3Loader  # Deprecated but kept for backward compat
from .portfolio import (
    WeightsCalculator,
    PortfolioConstructor,
    PortfolioBacktest,
    PerformanceMetrics,
    PortfolioReturns,
)
from .pipeline import FactorPipeline
from .utils import get_liquid_100_symbols

# Re-export for notebooks that use these (keep minimal)
from .transforms import PivotTransform, RankTransform

# Internal imports - not exported by default but available if needed
# (core, exceptions are implementation details)

__all__ = [
    # ✅ Primary API - Recommended for production use
    "PortfolioConstructor",      # Signals → Weights (cross-sectional ranking)
    "WeightsCalculator",         # Cross-sectional standardization
    "PortfolioBacktest",         # Backtest with transaction costs
    "PerformanceMetrics",        # Comprehensive metrics (Sharpe, Sortino, etc.)
    "PortfolioReturns",          # Returns calculation
    # ⚠️ Deprecated/Legacy - Use alternatives
    "S3Loader",                  # DEPRECATED: Use DeltaLakeMarketDataProvider
    "FactorPipeline",            # LEGACY: Research tool only
    # ✅ Utilities
    "get_liquid_100_symbols",    # Symbol selection helper
    # ✅ Transforms - Used in notebooks
    "PivotTransform",            # Long → Wide format
    "RankTransform",             # Cross-sectional ranking
]
