"""
Trading tools library.

This library provides comprehensive tools for trading analytics:
- Technical indicators (tools.indicators)
- Data sampling and aggregation (tools.sampling)
- Multi-asset factor analysis and portfolio backtesting (tools.factors)
- Market microstructure analysis (tools.market_data)
- Logging utilities (tools.utils.logging)

All tools support multiple backends: pandas, polars, and pyarrow.
"""

__version__ = "0.1.0"

# Import submodules for easy access
from . import indicators
from . import sampling
from . import factors
from . import market_data
from . import utils

# Import commonly used utilities
from .utils.logging import setup_logging, get_logger

__all__ = [
    "indicators",
    "sampling",
    "factors",
    "market_data",
    "utils",
    "setup_logging",
    "get_logger",
]
