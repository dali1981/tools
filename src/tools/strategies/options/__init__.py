"""
Options trading strategies.

This package provides base classes and implementations for options strategies:
- Base classes for options strategy development
- Calendar spread strategies (generic, pre-earnings, IV-based)
- Other spread strategies (vertical, iron condor, etc.)
"""

from .base import OptionsStrategy
from .calendar_spread import CalendarSpreadStrategy, CalendarSpreadConfig
from .pre_earnings import PreEarningsCalendarSpreadStrategy, PreEarningsConfig
from .iv_based_entry import IVBasedCalendarSpreadStrategy, IVBasedConfig

__all__ = [
    # Base
    "OptionsStrategy",
    # Calendar Spreads
    "CalendarSpreadStrategy",
    "CalendarSpreadConfig",
    "PreEarningsCalendarSpreadStrategy",
    "PreEarningsConfig",
    "IVBasedCalendarSpreadStrategy",
    "IVBasedConfig",
]
