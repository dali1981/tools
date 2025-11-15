"""
Single-Asset Portfolio Weights Calculator

Converts single-asset strategy signals into portfolio weights.
Unlike cross-sectional ranking (PortfolioConstructor), this directly
maps indicator signals to asset allocation weights.
"""

import logging
from typing import Callable

import numpy as np

from tools.core.models import PortfolioWeights, StrategyResult

logger = logging.getLogger(__name__)


class SingleAssetWeightsCalculator:
    """
    Convert single-asset strategy signals to portfolio weights.

    This calculator applies a signal mapper function to convert the raw
    indicator signal into a portfolio weight representing allocation to
    the asset. The remaining capital is implicitly allocated to cash.

    Weight Semantics:
    - weight ∈ [-1, 1]
    - Positive: long position (e.g., 0.5 = 50% long, 50% cash)
    - Negative: short position (e.g., -0.3 = 30% short, 130% cash)
    - Zero: 100% cash

    Args:
        signal_mapper: Optional callable to transform signal → weight
                      If None, uses identity mapping (signal = weight)
                      Must return values that can be clipped to [-1, 1]
                      Signature: (signal_value: float) -> float

    Example:
        >>> # Default: direct signal → weight
        >>> calculator = SingleAssetWeightsCalculator()
        >>> weights = calculator.construct_portfolio(strategy_result)
        >>>
        >>> # Custom mapper: inverse relationship
        >>> def inverse_mapper(signal):
        ...     if abs(signal) < 0.01:
        ...         return 0.0
        ...     return 1.0 / signal
        >>>
        >>> calculator = SingleAssetWeightsCalculator(signal_mapper=inverse_mapper)
        >>> weights = calculator.construct_portfolio(strategy_result)
    """

    def __init__(self, signal_mapper: Callable[[float], float] | None = None):
        """
        Initialize single-asset weights calculator.

        Args:
            signal_mapper: Optional function to transform signal → weight
                          If None, uses identity mapping (signal = weight)
        """
        self._signal_mapper = signal_mapper or (lambda x: x)

    def construct_portfolio(self, strategy_result: StrategyResult) -> PortfolioWeights:
        """
        Construct portfolio weights from single-asset strategy signal.

        Process:
        1. Validate that strategy_result contains exactly one symbol
        2. Extract the signal value
        3. Apply signal mapper to get raw weight
        4. Clip weight to [-1, 1] range
        5. Return PortfolioWeights with the single asset

        Args:
            strategy_result: Strategy output containing signal for ONE symbol

        Returns:
            PortfolioWeights with single asset allocation

        Raises:
            ValueError: If strategy_result contains zero or multiple symbols

        Example:
            Input signal:
                BTCUSDT: factor_value = 0.65

            Process:
                raw_weight = signal_mapper(0.65)  # e.g., returns 0.65
                clipped_weight = clip(0.65, -1, 1)  # = 0.65

            Output weights:
                BTCUSDT: 0.65 (65% long, 35% cash)
        """
        signals = strategy_result.signals

        # Validate single symbol
        if len(signals) == 0:
            raise ValueError("Strategy result contains no signals")
        if len(signals) > 1:
            raise ValueError(
                f"SingleAssetWeightsCalculator expects exactly 1 symbol, "
                f"got {len(signals)}: {list(signals.keys())}"
            )

        # Extract signal (dict has single entry)
        symbol = list(signals.keys())[0]
        signal = signals[symbol]
        signal_value = signal.factor_value

        # Apply signal mapper
        try:
            raw_weight = self._signal_mapper(signal_value)
        except Exception as e:
            raise RuntimeError(
                f"Signal mapper failed for {symbol} with signal={signal_value}: {e}"
            ) from e

        # Clip to valid range [-1, 1]
        clipped_weight = float(np.clip(raw_weight, -1.0, 1.0))

        # Log if clipping occurred
        if abs(raw_weight - clipped_weight) > 1e-6:
            logger.warning(
                f"Weight clipped for {symbol}: raw={raw_weight:.4f} → {clipped_weight:.4f}"
            )

        # Create weights dict
        weights_dict = {symbol: clipped_weight}

        # Return PortfolioWeights
        return PortfolioWeights(
            weights=weights_dict,
            timestamp=signal.timestamp if hasattr(signal, 'timestamp') else None,
            metadata={
                "signal_value": signal_value,
                "raw_weight": raw_weight,
                "clipped_weight": clipped_weight,
                "signal_metadata": signal.metadata if signal.metadata else {}
            }
        )


# Common signal mapper functions for convenience

def identity_mapper(signal: float) -> float:
    """Identity mapper: signal value = weight (default)."""
    return signal


def inverse_mapper(signal: float, min_threshold: float = 0.01) -> float:
    """
    Inverse relationship: weight = 1 / signal.

    Args:
        signal: Input signal value
        min_threshold: Minimum absolute value to avoid division by zero

    Returns:
        1/signal if |signal| >= min_threshold, else 0.0
    """
    if abs(signal) < min_threshold:
        return 0.0
    return 1.0 / signal


def rsi_contrarian_mapper(rsi_value: float) -> float:
    """
    RSI mean-reversion mapper.

    Maps RSI [0, 100] to weight [-1, 1]:
    - RSI > 70 (overbought) → negative weight (short)
    - RSI < 30 (oversold) → positive weight (long)
    - RSI = 50 (neutral) → zero weight (cash)

    Args:
        rsi_value: RSI indicator value [0, 100]

    Returns:
        Weight in [-1, 1] range
    """
    return (50.0 - rsi_value) / 50.0


def zscore_mapper(signal: float, mean: float = 0.0, std: float = 1.0, scale: float = 3.0) -> float:
    """
    Z-score normalization mapper.

    Standardizes signal to z-score and maps to [-1, 1]:
    - signal = mean → weight = 0
    - signal = mean ± scale*std → weight = ±1

    Args:
        signal: Input signal value
        mean: Expected mean of signal distribution
        std: Expected standard deviation of signal
        scale: Number of standard deviations to map to ±1

    Returns:
        Weight in [-1, 1] range
    """
    if std <= 0:
        return 0.0
    zscore = (signal - mean) / std
    return float(np.clip(zscore / scale, -1.0, 1.0))


def sigmoid_mapper(signal: float, scale: float = 1.0) -> float:
    """
    Sigmoid transformation mapper.

    Applies smooth S-curve transformation:
    - signal → -∞ : weight → -1
    - signal → 0   : weight → 0
    - signal → +∞ : weight → +1

    Args:
        signal: Input signal value
        scale: Steepness of the curve (higher = steeper)

    Returns:
        Weight in [-1, 1] range
    """
    return 2.0 / (1.0 + np.exp(-scale * signal)) - 1.0


def threshold_mapper(
    signal: float,
    long_threshold: float = 0.3,
    short_threshold: float = -0.3,
    long_weight: float = 1.0,
    short_weight: float = -1.0
) -> float:
    """
    Binary threshold mapper.

    Maps signal to discrete weights based on thresholds:
    - signal > long_threshold → long_weight
    - signal < short_threshold → short_weight
    - otherwise → 0 (cash)

    Args:
        signal: Input signal value
        long_threshold: Threshold for long position
        short_threshold: Threshold for short position
        long_weight: Weight for long signals (default: 1.0)
        short_weight: Weight for short signals (default: -1.0)

    Returns:
        One of {long_weight, 0.0, short_weight}
    """
    if signal > long_threshold:
        return long_weight
    elif signal < short_threshold:
        return short_weight
    else:
        return 0.0
