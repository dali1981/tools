"""
Registry for indicator classes.
"""
from typing import Dict, Type, Optional, Any, List

from .base import Indicator
from ..exceptions import IndicatorNotFoundError


class IndicatorRegistry:
    """
    Registry for managing indicator classes.

    This allows:
    - Dynamic indicator discovery
    - Creating indicators by name
    - Listing available indicators
    - Registering custom indicators

    Example:
        # Register a custom indicator
        @IndicatorRegistry.register
        class MyIndicator(Indicator):
            pass

        # Or register with custom name
        IndicatorRegistry.register(MyIndicator, name='my_custom_indicator')

        # Create indicator from registry
        sma = IndicatorRegistry.create('SMA', period=20, field='close')

        # List available indicators
        print(IndicatorRegistry.available_indicators())
    """

    _registry: Dict[str, Type[Indicator]] = {}

    @classmethod
    def register(
        cls,
        indicator_cls: Type[Indicator],
        name: Optional[str] = None
    ) -> Type[Indicator]:
        """
        Register an indicator class.

        Args:
            indicator_cls: Indicator class to register
            name: Optional custom name (defaults to class name)

        Returns:
            The indicator class (for use as decorator)

        Example:
            # As decorator
            @IndicatorRegistry.register
            class MyIndicator(Indicator):
                pass

            # As function
            IndicatorRegistry.register(MyIndicator, name='my_indicator')
        """
        if name is None:
            name = indicator_cls.__name__

        cls._registry[name] = indicator_cls
        return indicator_cls

    @classmethod
    def get(cls, name: str) -> Type[Indicator]:
        """
        Get an indicator class by name.

        Args:
            name: Indicator name

        Returns:
            Indicator class

        Raises:
            IndicatorNotFoundError: If indicator not found
        """
        if name not in cls._registry:
            available = ', '.join(sorted(cls._registry.keys()))
            raise IndicatorNotFoundError(
                f"Indicator '{name}' not found. Available indicators: {available}"
            )
        return cls._registry[name]

    @classmethod
    def create(cls, name: str, **kwargs: Any) -> Indicator:
        """
        Create an indicator instance by name.

        Args:
            name: Indicator name
            **kwargs: Parameters to pass to indicator constructor

        Returns:
            Indicator instance

        Raises:
            IndicatorNotFoundError: If indicator not found
            TypeError: If invalid parameters provided

        Example:
            sma = IndicatorRegistry.create('SMA', period=20, field='close')
            rsi = IndicatorRegistry.create('RSI', period=14)
        """
        indicator_cls = cls.get(name)
        return indicator_cls(**kwargs)

    @classmethod
    def available_indicators(cls) -> List[str]:
        """
        Get list of available indicator names.

        Returns:
            Sorted list of indicator names

        Example:
            indicators = IndicatorRegistry.available_indicators()
            print(f"Available: {', '.join(indicators)}")
        """
        return sorted(cls._registry.keys())

    @classmethod
    def is_registered(cls, name: str) -> bool:
        """
        Check if an indicator is registered.

        Args:
            name: Indicator name

        Returns:
            True if registered, False otherwise
        """
        return name in cls._registry

    @classmethod
    def unregister(cls, name: str) -> None:
        """
        Remove an indicator from the registry.

        Args:
            name: Indicator name

        Raises:
            IndicatorNotFoundError: If indicator not found
        """
        if name not in cls._registry:
            raise IndicatorNotFoundError(
                f"Cannot unregister: Indicator '{name}' not found"
            )
        del cls._registry[name]

    @classmethod
    def clear(cls) -> None:
        """Clear all registered indicators."""
        cls._registry.clear()


# Auto-register all built-in indicators
def _register_builtin_indicators():
    """Register all built-in indicators."""
    from ..indicators import (
        # Trend
        SMA, EMA, WMA, DEMA, MACDLine, MACDSignal, MACDHistogram,
        # Momentum
        RSI, ROC, Momentum, Stochastic,
        # Volatility
        ATR, BollingerBandUpper, BollingerBandLower, Volatility,
        # Volume
        OBV, VolumeZScore,
        # Statistical
        RollingZScore, Rank, Ratio, Range, LogReturn, StandardDeviation,
        # Advanced
        FractionalDifferentiation, AR1Residual, BollingerBandPosition,
    )

    # Register all indicators
    indicators = [
        # Trend
        SMA, EMA, WMA, DEMA, MACDLine, MACDSignal, MACDHistogram,
        # Momentum
        RSI, ROC, Momentum, Stochastic,
        # Volatility
        ATR, BollingerBandUpper, BollingerBandLower, Volatility,
        # Volume
        OBV, VolumeZScore,
        # Statistical
        RollingZScore, Rank, Ratio, Range, LogReturn, StandardDeviation,
        # Advanced
        FractionalDifferentiation, AR1Residual, BollingerBandPosition,
    ]

    for indicator_cls in indicators:
        IndicatorRegistry.register(indicator_cls)


# Register built-in indicators on module import
_register_builtin_indicators()
