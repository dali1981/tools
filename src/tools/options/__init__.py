"""
Options trading models and utilities.

This package provides:
- Core data models (Position, Leg, Greeks, Signal)
- Options pricing and Greeks calculation (Black-Scholes)
- Spread construction utilities
- Validation logic for options positions
"""

from .models import (
    Leg,
    Greeks,
    Position,
    Signal,
    PositionType,
    SignalType,
)
from .pricing import GreeksCalculator
from .spreads import SpreadConstructor, OptionContract, OptionChain
from .validators import OptionsValidator

__all__ = [
    # Models
    "Leg",
    "Greeks",
    "Position",
    "Signal",
    "PositionType",
    "SignalType",
    # Pricing
    "GreeksCalculator",
    # Spreads
    "SpreadConstructor",
    "OptionContract",
    "OptionChain",
    # Validators
    "OptionsValidator",
]
