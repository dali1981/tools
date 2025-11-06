"""
Trading strategies for live execution.

Encapsulates strategy logic separate from execution infrastructure.
"""

from .factor_strategy import FactorStrategy

__all__ = ["FactorStrategy"]
