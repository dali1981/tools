"""Strategy module for generating trading signals."""

from .base import Strategy
from .factor_strategy import FactorStrategy

__all__ = ["Strategy", "FactorStrategy"]
