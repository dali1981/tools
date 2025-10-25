"""
Type definitions for the sampling module.
"""
from enum import Enum


class SamplerType(Enum):
    """
    Categories of samplers.

    - INFORMATION_DRIVEN: Bars sampled based on information flow (dollar volume, volume, ticks)
    - TIME_BASED: Bars sampled at fixed time intervals
    - IMBALANCE: Bars sampled based on order flow imbalance (future extension)
    """
    INFORMATION_DRIVEN = "information_driven"
    TIME_BASED = "time_based"
    IMBALANCE = "imbalance"


class AggregationMethod(Enum):
    """
    Methods for aggregating data within a bar.

    For OHLCV data:
    - FIRST: First value in the bar (Open)
    - LAST: Last value in the bar (Close)
    - MAX: Maximum value in the bar (High)
    - MIN: Minimum value in the bar (Low)
    - SUM: Sum of values (Volume)
    - MEAN: Average value
    - STD: Standard deviation
    - COUNT: Number of observations
    - MEDIAN: Median value
    - VWAP: Volume-weighted average price
    """
    FIRST = "first"
    LAST = "last"
    MAX = "max"
    MIN = "min"
    SUM = "sum"
    MEAN = "mean"
    STD = "std"
    COUNT = "count"
    MEDIAN = "median"
    VWAP = "vwap"


class BackendType(Enum):
    """
    Supported computation backends.
    """
    PANDAS = "pandas"
    POLARS = "polars"
    ARROW = "arrow"
