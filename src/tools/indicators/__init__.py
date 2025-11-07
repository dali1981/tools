"""
Multi-backend technical indicators library.

This library provides a comprehensive set of technical indicators with support for
multiple computation backends (pandas, polars, pyarrow).

Architecture:
- **Indicators**: Backend-agnostic indicator implementations
- **Engines**: Backend-specific computation implementations
- **Executor**: Orchestrates indicator computation
- **Registry**: Dynamic indicator management

Example:
    from tools.indicators import SMA, RSI, IndicatorExecutor

    # Create indicators
    sma = SMA(period=20, field='close')
    rsi = RSI(period=14, field='close')

    # Execute with pandas backend
    executor = IndicatorExecutor(engine='pandas')
    df_with_sma = executor.compute(sma, df)
    df_with_both = executor.compute(rsi, df_with_sma)

    # Or compute multiple at once
    df_result = executor.compute_multiple([sma, rsi], df)
"""

# Core abstractions
from .core import (
    Indicator,
    IndicatorSpec,
    IndicatorResult,
    IndicatorType,
    BackendType,
    IndicatorRegistry,
)

# Engines
from .engines import (
    ComputeEngine,
    PandasEngine,
    PolarsEngine,
    ArrowEngine,
    EngineFactory,
)

# Executor
from .executor import IndicatorExecutor

# Providers
from .provider import (
    IndicatorProvider,
    SingleIndicatorProvider,
    MockIndicatorProvider,
)

# All indicators
from .indicators import (
    # Trend
    SMA,
    EMA,
    WMA,
    DEMA,
    MACDLine,
    MACDSignal,
    MACDHistogram,
    # Momentum
    RSI,
    ROC,
    Momentum,
    Stochastic,
    # Volatility
    ATR,
    BollingerBandUpper,
    BollingerBandLower,
    Volatility,
    # Volume
    OBV,
    VolumeZScore,
    # Statistical
    RollingZScore,
    Rank,
    Ratio,
    Range,
    LogReturn,
    StandardDeviation,
    # Advanced
    FractionalDifferentiation,
    AR1Residual,
    BollingerBandPosition,
    # Composite
    ScalarMultiply,
    Negate,
    Minus,
    Plus,
    Times,
    Divide,
)

# Exceptions
from .exceptions import (
    IndicatorError,
    IndicatorValidationError,
    IndicatorComputationError,
    InsufficientDataError,
    MissingFieldError,
    UnsupportedBackendError,
    EngineCompatibilityError,
    IndicatorNotFoundError,
)

__version__ = "0.1.0"

__all__ = [
    # Core
    "Indicator",
    "IndicatorSpec",
    "IndicatorResult",
    "IndicatorType",
    "BackendType",
    "IndicatorRegistry",
    # Engines
    "ComputeEngine",
    "PandasEngine",
    "PolarsEngine",
    "ArrowEngine",
    "EngineFactory",
    # Executor
    "IndicatorExecutor",
    # Providers
    "IndicatorProvider",
    "SingleIndicatorProvider",
    "MockIndicatorProvider",
    # Trend Indicators
    "SMA",
    "EMA",
    "WMA",
    "DEMA",
    "MACDLine",
    "MACDSignal",
    "MACDHistogram",
    # Momentum Indicators
    "RSI",
    "ROC",
    "Momentum",
    "Stochastic",
    # Volatility Indicators
    "ATR",
    "BollingerBandUpper",
    "BollingerBandLower",
    "Volatility",
    # Volume Indicators
    "OBV",
    "VolumeZScore",
    # Statistical Indicators
    "RollingZScore",
    "Rank",
    "Ratio",
    "Range",
    "LogReturn",
    "StandardDeviation",
    # Advanced Indicators
    "FractionalDifferentiation",
    "AR1Residual",
    "BollingerBandPosition",
    # Composite Indicators
    "ScalarMultiply",
    "Negate",
    "Minus",
    "Plus",
    "Times",
    "Divide",
    # Exceptions
    "IndicatorError",
    "IndicatorValidationError",
    "IndicatorComputationError",
    "InsufficientDataError",
    "MissingFieldError",
    "UnsupportedBackendError",
    "EngineCompatibilityError",
    "IndicatorNotFoundError",
]
