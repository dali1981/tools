"""
Abstract base class for computation engines.

Each engine implements the same interface but uses a different backend
(pandas, polars, or pyarrow) for computation.
"""
from abc import ABC, abstractmethod
from typing import Any, List


class ComputeEngine(ABC):
    """
    Abstract interface for computation engines.

    Each concrete engine (PandasEngine, PolarsEngine, ArrowEngine) implements
    these methods using its native backend operations. This allows indicators
    to be backend-agnostic - they call engine methods without knowing which
    backend is actually performing the computation.

    All methods should raise appropriate exceptions from the exceptions module
    rather than silently failing or returning NaN values.
    """

    @abstractmethod
    def get_length(self, data: Any) -> int:
        """
        Get the number of rows in the data.

        Args:
            data: Input data (format depends on backend)

        Returns:
            Number of rows

        Raises:
            EngineCompatibilityError: If data format is incompatible
        """
        pass

    @abstractmethod
    def validate_fields(self, data: Any, fields: List[str]) -> None:
        """
        Validate that all required fields exist in the data.

        Args:
            data: Input data
            fields: List of required field names

        Raises:
            MissingFieldError: If any field is missing
        """
        pass

    @abstractmethod
    def get_column(self, data: Any, field: str) -> Any:
        """
        Extract a single column from the data.

        Args:
            data: Input data
            field: Column name

        Returns:
            Column data (format depends on backend)

        Raises:
            MissingFieldError: If field doesn't exist
        """
        pass

    @abstractmethod
    def add_column(self, data: Any, name: str, values: Any) -> Any:
        """
        Add a new column to the data.

        Args:
            data: Input data
            name: Name for the new column
            values: Values for the new column

        Returns:
            Data with new column added

        Raises:
            IndicatorComputationError: If adding column fails
        """
        pass

    # Rolling window operations

    @abstractmethod
    def rolling_mean(self, data: Any, field: str, window: int) -> Any:
        """
        Compute rolling mean over a window.

        Args:
            data: Input data
            field: Column to compute mean on
            window: Window size

        Returns:
            Rolling mean values

        Raises:
            MissingFieldError: If field doesn't exist
            IndicatorValidationError: If window <= 0
            IndicatorComputationError: If computation fails
        """
        pass

    @abstractmethod
    def rolling_std(self, data: Any, field: str, window: int, ddof: int = 1) -> Any:
        """
        Compute rolling standard deviation over a window.

        Args:
            data: Input data
            field: Column to compute std on
            window: Window size
            ddof: Delta degrees of freedom (default 1 for sample std)

        Returns:
            Rolling standard deviation values

        Raises:
            MissingFieldError: If field doesn't exist
            IndicatorValidationError: If window <= 0
            IndicatorComputationError: If computation fails
        """
        pass

    @abstractmethod
    def rolling_sum(self, data: Any, field: str, window: int) -> Any:
        """
        Compute rolling sum over a window.

        Args:
            data: Input data
            field: Column to compute sum on
            window: Window size

        Returns:
            Rolling sum values

        Raises:
            MissingFieldError: If field doesn't exist
            IndicatorValidationError: If window <= 0
            IndicatorComputationError: If computation fails
        """
        pass

    @abstractmethod
    def rolling_min(self, data: Any, field: str, window: int) -> Any:
        """
        Compute rolling minimum over a window.

        Args:
            data: Input data
            field: Column to compute min on
            window: Window size

        Returns:
            Rolling minimum values

        Raises:
            MissingFieldError: If field doesn't exist
            IndicatorValidationError: If window <= 0
        """
        pass

    @abstractmethod
    def rolling_max(self, data: Any, field: str, window: int) -> Any:
        """
        Compute rolling maximum over a window.

        Args:
            data: Input data
            field: Column to compute max on
            window: Window size

        Returns:
            Rolling maximum values

        Raises:
            MissingFieldError: If field doesn't exist
            IndicatorValidationError: If window <= 0
        """
        pass

    # Exponential weighted operations

    @abstractmethod
    def ewm_mean(self, data: Any, field: str, span: int) -> Any:
        """
        Compute exponential weighted moving average.

        Args:
            data: Input data
            field: Column to compute EMA on
            span: Span for EMA (related to alpha by alpha = 2/(span+1))

        Returns:
            EMA values

        Raises:
            MissingFieldError: If field doesn't exist
            IndicatorValidationError: If span <= 0
            IndicatorComputationError: If computation fails
        """
        pass

    # Difference and change operations

    @abstractmethod
    def diff(self, data: Any, field: str, periods: int = 1) -> Any:
        """
        Compute difference between current and prior value.

        Args:
            data: Input data
            field: Column to diff
            periods: Number of periods to shift (default 1)

        Returns:
            Differenced values

        Raises:
            MissingFieldError: If field doesn't exist
            IndicatorValidationError: If periods <= 0
        """
        pass

    @abstractmethod
    def pct_change(self, data: Any, field: str, periods: int = 1) -> Any:
        """
        Compute percentage change between current and prior value.

        Args:
            data: Input data
            field: Column to compute pct change on
            periods: Number of periods to shift (default 1)

        Returns:
            Percentage change values

        Raises:
            MissingFieldError: If field doesn't exist
            IndicatorValidationError: If periods <= 0
            IndicatorComputationError: If division by zero
        """
        pass

    @abstractmethod
    def log_return(self, data: Any, field: str, periods: int = 1) -> Any:
        """
        Compute log returns: log(price_t) - log(price_t-periods).

        Args:
            data: Input data
            field: Column to compute log returns on
            periods: Number of periods to look back (default 1)

        Returns:
            Log return values

        Raises:
            MissingFieldError: If field doesn't exist
            IndicatorValidationError: If periods <= 0
            IndicatorComputationError: If computation fails
        """
        pass

    @abstractmethod
    def shift(self, data: Any, field: str, periods: int) -> Any:
        """
        Shift values by a number of periods.

        Args:
            data: Input data
            field: Column to shift
            periods: Number of periods (positive = forward, negative = backward)

        Returns:
            Shifted values

        Raises:
            MissingFieldError: If field doesn't exist
        """
        pass

    # Statistical operations

    @abstractmethod
    def rank(self, data: Any, field: str, pct: bool = True) -> Any:
        """
        Compute rank of values (for cross-sectional ranking).

        Args:
            data: Input data
            field: Column to rank
            pct: If True, return percentile rank (0-1), else integer rank

        Returns:
            Ranked values

        Raises:
            MissingFieldError: If field doesn't exist
        """
        pass

    @abstractmethod
    def zscore(self, data: Any, field: str, window: int) -> Any:
        """
        Compute rolling z-score: (x - rolling_mean) / rolling_std.

        Args:
            data: Input data
            field: Column to compute z-score on
            window: Window size for rolling mean and std

        Returns:
            Z-score values

        Raises:
            MissingFieldError: If field doesn't exist
            IndicatorValidationError: If window <= 0
            IndicatorComputationError: If std is zero (division by zero)
        """
        pass

    # Arithmetic operations between columns

    @abstractmethod
    def add_columns(self, data: Any, field1: str, field2: str) -> Any:
        """
        Add two columns element-wise.

        Args:
            data: Input data
            field1: First column
            field2: Second column

        Returns:
            Sum of columns

        Raises:
            MissingFieldError: If either field doesn't exist
        """
        pass

    @abstractmethod
    def subtract_columns(self, data: Any, field1: str, field2: str) -> Any:
        """
        Subtract field2 from field1 element-wise.

        Args:
            data: Input data
            field1: Column to subtract from
            field2: Column to subtract

        Returns:
            Difference of columns

        Raises:
            MissingFieldError: If either field doesn't exist
        """
        pass

    @abstractmethod
    def multiply_columns(self, data: Any, field1: str, field2: str) -> Any:
        """
        Multiply two columns element-wise.

        Args:
            data: Input data
            field1: First column
            field2: Second column

        Returns:
            Product of columns

        Raises:
            MissingFieldError: If either field doesn't exist
        """
        pass

    @abstractmethod
    def divide_columns(self, data: Any, field1: str, field2: str) -> Any:
        """
        Divide field1 by field2 element-wise.

        Args:
            data: Input data
            field1: Numerator column
            field2: Denominator column

        Returns:
            Quotient of columns

        Raises:
            MissingFieldError: If either field doesn't exist
            IndicatorComputationError: If division by zero occurs
        """
        pass

    @abstractmethod
    def multiply_scalar(self, data: Any, field: str, scalar: float) -> Any:
        """
        Multiply a column by a scalar value.

        Args:
            data: Input data
            field: Column to multiply
            scalar: Scalar value

        Returns:
            Column multiplied by scalar

        Raises:
            MissingFieldError: If field doesn't exist
        """
        pass

    @abstractmethod
    def add_scalar(self, data: Any, field: str, scalar: float) -> Any:
        """
        Add a scalar value to a column.

        Args:
            data: Input data
            field: Column to add to
            scalar: Scalar value

        Returns:
            Column plus scalar

        Raises:
            MissingFieldError: If field doesn't exist
        """
        pass

    # Utility operations

    @abstractmethod
    def fillna(self, data: Any, field: str, value: float) -> Any:
        """
        Fill NaN values with a specified value.

        Args:
            data: Input data
            field: Column to fill
            value: Value to use for filling

        Returns:
            Column with NaN values filled

        Raises:
            MissingFieldError: If field doesn't exist
        """
        pass

    @abstractmethod
    def abs_column(self, data: Any, field: str) -> Any:
        """
        Compute absolute value of a column.

        Args:
            data: Input data
            field: Column to compute abs on

        Returns:
            Absolute values

        Raises:
            MissingFieldError: If field doesn't exist
        """
        pass

    @abstractmethod
    def clip(self, data: Any, field: str, lower: float = None, upper: float = None) -> Any:
        """
        Clip values to a range.

        Args:
            data: Input data
            field: Column to clip
            lower: Lower bound (None for no lower bound)
            upper: Upper bound (None for no upper bound)

        Returns:
            Clipped values

        Raises:
            MissingFieldError: If field doesn't exist
            IndicatorValidationError: If lower > upper
        """
        pass
