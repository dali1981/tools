"""
Performance metrics for portfolio backtesting.

⚠️ DEPRECATED: This module has been moved to tools.backtests.metrics (Nov 2025).

For new code, use:
    from tools.backtests import PerformanceMetrics

This re-export is maintained for backward compatibility with existing
research notebooks and examples.

The metrics implementation has been unified across live and backtest contexts:
- Shared computation logic in tools.metrics.common.CommonMetrics
- Live trading: tools.metrics.live.LiveMetrics
- Backtesting: tools.backtests.metrics.PerformanceMetrics

All metrics now return Pydantic models instead of dicts for type safety.
"""
import warnings

# Re-export from new location
from tools.backtests.metrics import PerformanceMetrics

# Show deprecation warning when imported
warnings.warn(
    "tools.factors.portfolio.PerformanceMetrics is deprecated. "
    "Use 'from tools.backtests import PerformanceMetrics' instead. "
    "This re-export will be removed in a future version.",
    DeprecationWarning,
    stacklevel=2
)

__all__ = ["PerformanceMetrics"]
