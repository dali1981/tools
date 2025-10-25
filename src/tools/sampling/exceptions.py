"""
Exception hierarchy for the sampling library.

All exceptions inherit from SamplingError to allow catching all sampling-related errors.
NO SILENT FAILURES - all errors are explicit and should be handled by the caller.
"""


class SamplingError(Exception):
    """
    Base exception for all sampling-related errors.

    All custom exceptions in this library inherit from this class,
    allowing users to catch all sampling errors with a single except clause.
    """
    pass


class SamplingValidationError(SamplingError):
    """
    Raised when sampler parameters are invalid.

    Examples:
        - Negative or zero threshold values
        - Invalid time frequency strings
        - Missing required aggregation mappings
        - Invalid aggregation method names

    This error is typically raised in the sampler's __init__ method
    before any computation takes place.
    """
    pass


class SamplingComputationError(SamplingError):
    """
    Raised when computation fails during sampling operation.

    Examples:
        - Unable to compute OHLCV from tick data
        - Timestamp parsing failures
        - Grouping/aggregation operations that fail
        - Memory errors during large resampling operations

    This error indicates something went wrong during the actual sampling,
    not during parameter validation.
    """
    pass


class InsufficientDataError(SamplingError):
    """
    Raised when there are not enough data points for sampling.

    Examples:
        - Empty input data
        - Single row when multiple rows required
        - Insufficient ticks to form a single bar

    The error message should specify what the issue is.
    """
    pass


class MissingFieldError(SamplingError):
    """
    Raised when a required column/field is not found in the input data.

    Examples:
        - DollarVolumeBars requires 'price' and 'volume' columns
        - TimeAggregator missing timestamp column
        - OHLCV aggregation missing required fields

    The error message should specify which field was missing.
    """
    pass


class UnsupportedBackendError(SamplingError):
    """
    Raised when the requested backend is not available or not installed.

    Examples:
        - Requesting 'polars' engine but polars is not installed
        - Requesting 'arrow' engine but pyarrow is not installed
        - Invalid backend name provided to SamplingEngineFactory

    The error message should indicate which backend was requested and
    how to install the required dependency.
    """
    pass


class EngineCompatibilityError(SamplingError):
    """
    Raised when data type is incompatible with the selected engine.

    Examples:
        - Passing Polars DataFrame to PandasSamplingEngine
        - Passing Pandas DataFrame to PolarsSamplingEngine without conversion
        - Arrow Table passed to wrong engine

    The error message should specify the expected and actual data types.
    """
    pass


class SamplerNotFoundError(SamplingError):
    """
    Raised when attempting to retrieve a sampler that doesn't exist.

    Examples:
        - Requesting a sampler type that hasn't been implemented
        - Invalid sampler name in configuration

    The error message should specify which sampler was requested.
    """
    pass
