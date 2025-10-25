"""
Exception hierarchy for the indicators library.

All exceptions inherit from IndicatorError to allow catching all indicator-related errors.
NO SILENT FAILURES - all errors are explicit and should be handled by the caller.
"""


class IndicatorError(Exception):
    """
    Base exception for all indicator-related errors.

    All custom exceptions in this library inherit from this class,
    allowing users to catch all indicator errors with a single except clause.
    """
    pass


class IndicatorValidationError(IndicatorError):
    """
    Raised when indicator parameters are invalid.

    Examples:
        - Negative or zero period/window values
        - Invalid alpha values for EMA (must be 0 < alpha < 1)
        - Invalid standard deviation multipliers
        - Missing required parameters

    This error is typically raised in the indicator's __init__ method
    before any computation takes place.
    """
    pass


class IndicatorComputationError(IndicatorError):
    """
    Raised when computation fails during indicator calculation.

    Examples:
        - NaN overflow during calculation
        - Division by zero that cannot be handled
        - Numerical instability in complex calculations
        - Matrix operations that fail (for advanced indicators)

    This error indicates something went wrong during the actual computation,
    not during parameter validation.
    """
    pass


class InsufficientDataError(IndicatorError):
    """
    Raised when there are not enough data points for the calculation.

    Examples:
        - SMA(period=20) called on data with only 15 rows
        - MACD called on data with fewer rows than slow_period
        - Rolling calculations without minimum required window

    The error message should specify how many rows were needed vs. provided.
    """
    pass


class MissingFieldError(IndicatorError):
    """
    Raised when a required column/field is not found in the input data.

    Examples:
        - Indicator requires 'close' column but data only has 'price'
        - Multi-field indicators (ATR) missing 'high', 'low', or 'close'
        - Dependent indicators missing intermediate calculation columns

    The error message should specify which field was missing.
    """
    pass


class UnsupportedBackendError(IndicatorError):
    """
    Raised when the requested backend is not available or not installed.

    Examples:
        - Requesting 'polars' engine but polars is not installed
        - Requesting 'arrow' engine but pyarrow is not installed
        - Invalid backend name provided to EngineFactory

    The error message should indicate which backend was requested and
    how to install the required dependency.
    """
    pass


class EngineCompatibilityError(IndicatorError):
    """
    Raised when data type is incompatible with the selected engine.

    Examples:
        - Passing Polars DataFrame to PandasEngine
        - Passing Pandas DataFrame to PolarsEngine without conversion
        - Arrow Table passed to wrong engine

    The error message should specify the expected and actual data types.
    """
    pass


class IndicatorNotFoundError(IndicatorError):
    """
    Raised when attempting to retrieve an indicator from the registry that doesn't exist.

    Examples:
        - IndicatorRegistry.get('NonExistentIndicator')
        - IndicatorRegistry.create('invalid_name', ...)

    The error message should specify which indicator was requested and
    optionally list available indicators.
    """
    pass
