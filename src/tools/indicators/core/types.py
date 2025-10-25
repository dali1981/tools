"""
Type definitions and enums for the indicators library.
"""
from enum import Enum, auto


class IndicatorType(Enum):
    """
    Classification of indicators by their primary purpose.

    This categorization helps with:
    - Organizing indicators
    - Filtering indicators by category
    - Understanding indicator behavior
    """
    TREND = auto()         # Indicators that identify trend direction (SMA, EMA, MACD)
    MOMENTUM = auto()      # Indicators that measure rate of change (RSI, ROC, Stochastic)
    VOLATILITY = auto()    # Indicators that measure price variability (ATR, Bollinger Bands)
    VOLUME = auto()        # Indicators based on volume data (OBV, Volume Profile)
    STATISTICAL = auto()   # Statistical measures (Z-Score, Rank, Percentile)
    ADVANCED = auto()      # Complex indicators (Fractional Differentiation, AR models)


class BackendType(Enum):
    """
    Supported computation backends.

    Each backend has different performance characteristics:
    - PANDAS: Most compatible, good for small-medium datasets
    - POLARS: Fast, memory-efficient, good for large datasets
    - ARROW: Zero-copy operations, best for streaming/large-scale
    """
    PANDAS = "pandas"
    POLARS = "polars"
    ARROW = "arrow"
