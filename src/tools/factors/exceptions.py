"""
Exceptions for the factors module.
"""


class FactorError(Exception):
    """Base exception for all factor-related errors."""
    pass


class FactorValidationError(FactorError):
    """Raised when factor parameters are invalid."""
    pass


class DataLoadError(FactorError):
    """Raised when data loading fails."""
    pass


class TransformError(FactorError):
    """Raised when data transformation fails."""
    pass


class WeightingError(FactorError):
    """Raised when weight computation fails."""
    pass


class BacktestError(FactorError):
    """Raised when backtesting fails."""
    pass


class InsufficientDataError(FactorError):
    """Raised when there is insufficient data for computation."""
    pass
