"""
Indicator implementations organized by category.
"""
# Trend indicators
from .trend import (
    SMA,
    EMA,
    WMA,
    DEMA,
    MACDLine,
    MACDSignal,
    MACDHistogram,
)

# Momentum indicators
from .momentum import (
    RSI,
    ROC,
    Momentum,
    Stochastic,
)

# Volatility indicators
from .volatility import (
    ATR,
    BollingerBandUpper,
    BollingerBandLower,
    Volatility,
)

# Volume indicators
from .volume import (
    OBV,
    VolumeZScore,
)

# Statistical indicators
from .statistical import (
    RollingZScore,
    Rank,
    Ratio,
    Range,
    LogReturn,
    StandardDeviation,
)

# Advanced indicators
from .advanced import (
    FractionalDifferentiation,
    AR1Residual,
    BollingerBandPosition,
)

# Composite indicators
from .composite import (
    ScalarMultiply,
    Negate,
    Minus,
    Plus,
    Times,
    Divide,
)

__all__ = [
    # Trend
    "SMA",
    "EMA",
    "WMA",
    "DEMA",
    "MACDLine",
    "MACDSignal",
    "MACDHistogram",
    # Momentum
    "RSI",
    "ROC",
    "Momentum",
    "Stochastic",
    # Volatility
    "ATR",
    "BollingerBandUpper",
    "BollingerBandLower",
    "Volatility",
    # Volume
    "OBV",
    "VolumeZScore",
    # Statistical
    "RollingZScore",
    "Rank",
    "Ratio",
    "Range",
    "LogReturn",
    "StandardDeviation",
    # Advanced
    "FractionalDifferentiation",
    "AR1Residual",
    "BollingerBandPosition",
    # Composite
    "ScalarMultiply",
    "Negate",
    "Minus",
    "Plus",
    "Times",
    "Divide",
]
