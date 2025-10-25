"""
PyArrow-based computation engine.

All operations use pyarrow.compute where possible. For operations not natively supported
(like rolling windows), we convert to NumPy, compute, and convert back to Arrow.
"""
import pyarrow as pa
import pyarrow.compute as pc
import numpy as np
from typing import Any, List

from .base import ComputeEngine
from ..exceptions import (
    MissingFieldError,
    IndicatorValidationError,
    IndicatorComputationError,
    EngineCompatibilityError,
)


class ArrowEngine(ComputeEngine):
    """
    Computation engine using PyArrow Table/Array operations.

    This engine expects data to be a pyarrow Table and returns
    pyarrow Arrays for most operations.

    Note: PyArrow doesn't have native rolling window operations, so those
    are implemented using NumPy arrays for computation.
    """

    def _ensure_table(self, data: Any) -> pa.Table:
        """Validate that data is a pyarrow Table."""
        if not isinstance(data, pa.Table):
            raise EngineCompatibilityError(
                f"ArrowEngine requires pyarrow Table, got {type(data).__name__}"
            )
        return data

    def get_length(self, data: Any) -> int:
        """Get the number of rows in the Table."""
        table = self._ensure_table(data)
        return table.num_rows

    def validate_fields(self, data: Any, fields: List[str]) -> None:
        """Validate that all required fields exist in the Table."""
        table = self._ensure_table(data)
        missing = [f for f in fields if f not in table.column_names]
        if missing:
            raise MissingFieldError(
                f"Missing required fields: {missing}. "
                f"Available fields: {table.column_names}"
            )

    def get_column(self, data: Any, field: str) -> pa.Array:
        """Extract a single column from the Table."""
        table = self._ensure_table(data)
        self.validate_fields(data, [field])
        return table[field]

    def add_column(self, data: Any, name: str, values: Any) -> pa.Table:
        """Add a new column to the Table."""
        table = self._ensure_table(data)
        try:
            # Convert values to pyarrow Array if needed
            if not isinstance(values, pa.Array):
                values = pa.array(values)

            # Add column to table
            return table.append_column(name, values)
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to add column '{name}': {str(e)}"
            ) from e

    def _rolling_operation(self, data: Any, field: str, window: int, operation: str, **kwargs) -> pa.Array:
        """
        Generic rolling window operation using NumPy.

        Since PyArrow doesn't have native rolling operations, we convert to NumPy,
        compute, and convert back.
        """
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            # Convert to numpy for computation
            values = table[field].to_numpy(zero_copy_only=False)
            result = np.full(len(values), np.nan, dtype=np.float64)

            # Perform rolling operation
            for i in range(window - 1, len(values)):
                window_values = values[i - window + 1:i + 1]

                if operation == 'mean':
                    result[i] = np.mean(window_values)
                elif operation == 'std':
                    ddof = kwargs.get('ddof', 1)
                    result[i] = np.std(window_values, ddof=ddof)
                elif operation == 'sum':
                    result[i] = np.sum(window_values)
                elif operation == 'min':
                    result[i] = np.min(window_values)
                elif operation == 'max':
                    result[i] = np.max(window_values)
                else:
                    raise ValueError(f"Unknown operation: {operation}")

            # Convert back to Arrow
            return pa.array(result, type=pa.float64())
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rolling {operation}: {str(e)}"
            ) from e

    # Rolling window operations

    def rolling_mean(self, data: Any, field: str, window: int) -> pa.Array:
        """Compute rolling mean using NumPy."""
        return self._rolling_operation(data, field, window, 'mean')

    def rolling_std(self, data: Any, field: str, window: int, ddof: int = 1) -> pa.Array:
        """Compute rolling standard deviation using NumPy."""
        return self._rolling_operation(data, field, window, 'std', ddof=ddof)

    def rolling_sum(self, data: Any, field: str, window: int) -> pa.Array:
        """Compute rolling sum using NumPy."""
        return self._rolling_operation(data, field, window, 'sum')

    def rolling_min(self, data: Any, field: str, window: int) -> pa.Array:
        """Compute rolling minimum using NumPy."""
        return self._rolling_operation(data, field, window, 'min')

    def rolling_max(self, data: Any, field: str, window: int) -> pa.Array:
        """Compute rolling maximum using NumPy."""
        return self._rolling_operation(data, field, window, 'max')

    # Exponential weighted operations

    def ewm_mean(self, data: Any, field: str, span: int) -> pa.Array:
        """Compute EMA using NumPy."""
        if span <= 0:
            raise IndicatorValidationError(
                f"Span must be positive, got {span}"
            )

        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            values = table[field].to_numpy(zero_copy_only=False)
            alpha = 2.0 / (span + 1)

            result = np.full(len(values), np.nan, dtype=np.float64)
            result[0] = values[0]

            for i in range(1, len(values)):
                result[i] = alpha * values[i] + (1 - alpha) * result[i - 1]

            return pa.array(result, type=pa.float64())
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute EWM mean: {str(e)}"
            ) from e

    # Difference and change operations

    def diff(self, data: Any, field: str, periods: int = 1) -> pa.Array:
        """Compute difference using NumPy."""
        if periods <= 0:
            raise IndicatorValidationError(
                f"Periods must be positive, got {periods}"
            )

        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            values = table[field].to_numpy(zero_copy_only=False)
            result = np.full(len(values), np.nan, dtype=np.float64)
            result[periods:] = values[periods:] - values[:-periods]

            return pa.array(result, type=pa.float64())
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute diff: {str(e)}"
            ) from e

    def pct_change(self, data: Any, field: str, periods: int = 1) -> pa.Array:
        """Compute percentage change using NumPy."""
        if periods <= 0:
            raise IndicatorValidationError(
                f"Periods must be positive, got {periods}"
            )

        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            values = table[field].to_numpy(zero_copy_only=False)

            # Check for division by zero
            if np.any(values[:-periods] == 0):
                raise IndicatorComputationError(
                    "Division by zero occurred in pct_change computation"
                )

            result = np.full(len(values), np.nan, dtype=np.float64)
            result[periods:] = (values[periods:] - values[:-periods]) / values[:-periods]

            # Check for infinity
            if np.any(np.isinf(result)):
                raise IndicatorComputationError(
                    "Division by zero occurred in pct_change computation"
                )

            return pa.array(result, type=pa.float64())
        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute pct_change: {str(e)}"
            ) from e

    def shift(self, data: Any, field: str, periods: int) -> pa.Array:
        """Shift values using NumPy."""
        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            values = table[field].to_numpy(zero_copy_only=False)
            result = np.full(len(values), np.nan, dtype=np.float64)

            if periods > 0:
                result[periods:] = values[:-periods]
            elif periods < 0:
                result[:periods] = values[-periods:]
            else:
                result = values.copy()

            return pa.array(result, type=pa.float64())
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to shift: {str(e)}"
            ) from e

    # Statistical operations

    def rank(self, data: Any, field: str, pct: bool = True) -> pa.Array:
        """Compute rank using NumPy."""
        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            values = table[field].to_numpy(zero_copy_only=False)

            # Compute ranks (uses 1-based ranking)
            ranks = np.empty(len(values), dtype=np.float64)
            sorted_indices = np.argsort(values)
            ranks[sorted_indices] = np.arange(1, len(values) + 1)

            if pct:
                ranks = ranks / len(values)

            return pa.array(ranks, type=pa.float64())
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rank: {str(e)}"
            ) from e

    def zscore(self, data: Any, field: str, window: int) -> pa.Array:
        """Compute rolling z-score."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            values = table[field].to_numpy(zero_copy_only=False)
            result = np.full(len(values), np.nan, dtype=np.float64)

            for i in range(window - 1, len(values)):
                window_values = values[i - window + 1:i + 1]
                mean = np.mean(window_values)
                std = np.std(window_values, ddof=1)

                if std == 0:
                    raise IndicatorComputationError(
                        f"Cannot compute z-score: standard deviation is zero at index {i}"
                    )

                result[i] = (values[i] - mean) / std

            return pa.array(result, type=pa.float64())
        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute z-score: {str(e)}"
            ) from e

    # Arithmetic operations between columns

    def add_columns(self, data: Any, field1: str, field2: str) -> pa.Array:
        """Add two columns using pyarrow.compute."""
        table = self._ensure_table(data)
        self.validate_fields(data, [field1, field2])

        try:
            return pc.add(table[field1], table[field2])
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to add columns: {str(e)}"
            ) from e

    def subtract_columns(self, data: Any, field1: str, field2: str) -> pa.Array:
        """Subtract field2 from field1 using pyarrow.compute."""
        table = self._ensure_table(data)
        self.validate_fields(data, [field1, field2])

        try:
            return pc.subtract(table[field1], table[field2])
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to subtract columns: {str(e)}"
            ) from e

    def multiply_columns(self, data: Any, field1: str, field2: str) -> pa.Array:
        """Multiply two columns using pyarrow.compute."""
        table = self._ensure_table(data)
        self.validate_fields(data, [field1, field2])

        try:
            return pc.multiply(table[field1], table[field2])
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to multiply columns: {str(e)}"
            ) from e

    def divide_columns(self, data: Any, field1: str, field2: str) -> pa.Array:
        """Divide field1 by field2 using pyarrow.compute."""
        table = self._ensure_table(data)
        self.validate_fields(data, [field1, field2])

        try:
            # Check for division by zero
            zeros = pc.equal(table[field2], 0)
            if pc.any(zeros).as_py():
                raise IndicatorComputationError(
                    f"Division by zero: column '{field2}' contains zero values"
                )

            return pc.divide(table[field1], table[field2])
        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to divide columns: {str(e)}"
            ) from e

    def multiply_scalar(self, data: Any, field: str, scalar: float) -> pa.Array:
        """Multiply a column by a scalar using pyarrow.compute."""
        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            return pc.multiply(table[field], scalar)
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to multiply by scalar: {str(e)}"
            ) from e

    def add_scalar(self, data: Any, field: str, scalar: float) -> pa.Array:
        """Add a scalar to a column using pyarrow.compute."""
        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            return pc.add(table[field], scalar)
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to add scalar: {str(e)}"
            ) from e

    # Utility operations

    def fillna(self, data: Any, field: str, value: float) -> pa.Array:
        """Fill NaN values using pyarrow.compute."""
        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            return pc.fill_null(table[field], value)
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to fill NA values: {str(e)}"
            ) from e

    def abs_column(self, data: Any, field: str) -> pa.Array:
        """Compute absolute value using pyarrow.compute."""
        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            return pc.abs(table[field])
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute absolute value: {str(e)}"
            ) from e

    def clip(self, data: Any, field: str, lower: float = None, upper: float = None) -> pa.Array:
        """Clip values to a range using NumPy."""
        if lower is not None and upper is not None and lower > upper:
            raise IndicatorValidationError(
                f"Lower bound ({lower}) cannot be greater than upper bound ({upper})"
            )

        table = self._ensure_table(data)
        self.validate_fields(data, [field])

        try:
            values = table[field].to_numpy(zero_copy_only=False)
            clipped = np.clip(values, lower, upper)
            return pa.array(clipped, type=pa.float64())
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to clip values: {str(e)}"
            ) from e
