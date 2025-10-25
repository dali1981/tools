"""
Trading tools library.

This library provides comprehensive tools for trading analytics:
- Technical indicators (tools.indicators)
- Data sampling and aggregation (tools.sampling)

All tools support multiple backends: pandas, polars, and pyarrow.
"""

__version__ = "0.1.0"

# Import submodules for easy access
from . import indicators
from . import sampling

__all__ = ["indicators", "sampling"]
