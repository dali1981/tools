"""
Polars-based computation engine.

All operations are implemented using native polars expressions for maximum performance.
"""
import polars as pl
from typing import Any, List

from .base import ComputeEngine
from ..exceptions import (
    MissingFieldError,
    IndicatorValidationError,
    IndicatorComputationError,
    EngineCompatibilityError,
)


class PolarsEngine(ComputeEngine):
    """
    Computation engine using polars DataFrame operations.

    This engine expects data to be a polars DataFrame and returns
    polars Series/expressions for most operations.
    """

    name = 'polars'

    def _ensure_dataframe(self, data: Any) -> pl.DataFrame:
        """Validate that data is a polars DataFrame."""
        if not isinstance(data, pl.DataFrame):
            raise EngineCompatibilityError(
                f"PolarsEngine requires polars DataFrame, got {type(data).__name__}"
            )
        return data

    def get_length(self, data: Any) -> int:
        """Get the number of rows in the DataFrame."""
        df = self._ensure_dataframe(data)
        return len(df)

    def validate_fields(self, data: Any, fields: List[str]) -> None:
        """Validate that all required fields exist in the DataFrame."""
        df = self._ensure_dataframe(data)
        missing = [f for f in fields if f not in df.columns]
        if missing:
            raise MissingFieldError(
                f"Missing required fields: {missing}. "
                f"Available fields: {df.columns}"
            )

    def get_column(self, data: Any, field: str) -> pl.Series:
        """Extract a single column from the DataFrame."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])
        return df[field]

    def add_column(self, data: Any, name: str, values: Any) -> pl.DataFrame:
        """Add a new column to the DataFrame."""
        df = self._ensure_dataframe(data)
        try:
            # Convert values to polars Series if needed
            if isinstance(values, pl.Series):
                return df.with_columns(values.alias(name))
            else:
                return df.with_columns(pl.Series(name=name, values=values))
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to add column '{name}': {str(e)}"
            ) from e

    # Rolling window operations

    def rolling_mean(self, data: Any, field: str, window: int) -> pl.Series:
        """Compute rolling mean using polars rolling_mean()."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field).rolling_mean(window_size=window, min_periods=window)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rolling mean: {str(e)}"
            ) from e

    def rolling_std(self, data: Any, field: str, window: int, ddof: int = 1) -> pl.Series:
        """Compute rolling standard deviation using polars rolling_std()."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field).rolling_std(window_size=window, min_periods=window, ddof=ddof)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rolling std: {str(e)}"
            ) from e

    def rolling_sum(self, data: Any, field: str, window: int) -> pl.Series:
        """Compute rolling sum using polars rolling_sum()."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field).rolling_sum(window_size=window, min_periods=window)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rolling sum: {str(e)}"
            ) from e

    def rolling_min(self, data: Any, field: str, window: int) -> pl.Series:
        """Compute rolling minimum using polars rolling_min()."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field).rolling_min(window_size=window, min_periods=window)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rolling min: {str(e)}"
            ) from e

    def rolling_max(self, data: Any, field: str, window: int) -> pl.Series:
        """Compute rolling maximum using polars rolling_max()."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field).rolling_max(window_size=window, min_periods=window)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rolling max: {str(e)}"
            ) from e

    # Exponential weighted operations

    def ewm_mean(self, data: Any, field: str, span: int) -> pl.Series:
        """Compute EMA using polars ewm_mean()."""
        if span <= 0:
            raise IndicatorValidationError(
                f"Span must be positive, got {span}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            # Polars uses alpha instead of span
            # alpha = 2 / (span + 1)
            alpha = 2.0 / (span + 1)
            return df.select(
                pl.col(field).ewm_mean(alpha=alpha, adjust=False)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute EWM mean: {str(e)}"
            ) from e

    # Difference and change operations

    def diff(self, data: Any, field: str, periods: int = 1) -> pl.Series:
        """Compute difference using polars diff()."""
        if periods <= 0:
            raise IndicatorValidationError(
                f"Periods must be positive, got {periods}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field).diff(n=periods)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute diff: {str(e)}"
            ) from e

    def pct_change(self, data: Any, field: str, periods: int = 1) -> pl.Series:
        """Compute percentage change using polars pct_change()."""
        if periods <= 0:
            raise IndicatorValidationError(
                f"Periods must be positive, got {periods}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            result = df.select(
                pl.col(field).pct_change(n=periods)
            ).to_series()

            # Check for infinity values (division by zero)
            if result.is_infinite().any():
                raise IndicatorComputationError(
                    "Division by zero occurred in pct_change computation"
                )
            return result
        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute pct_change: {str(e)}"
            ) from e

    def log_return(self, data: Any, field: str, periods: int = 1) -> pl.Series:
        """Compute log returns efficiently using polars operations."""
        if periods <= 0:
            raise IndicatorValidationError(f"Periods must be positive, got {periods}")

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            # log_return = log(price_t) - log(price_t-periods) = diff(log(price), periods)
            # Polars handles NaN automatically, negative/zero prices produce NaN
            result = df.select(
                pl.col(field).log().diff(n=periods)
            ).to_series()
            return result
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute log_return: {str(e)}"
            ) from e

    def shift(self, data: Any, field: str, periods: int) -> pl.Series:
        """Shift values using polars shift()."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field).shift(n=periods)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to shift: {str(e)}"
            ) from e

    # Statistical operations

    def rank(self, data: Any, field: str, pct: bool = True) -> pl.Series:
        """Compute rank using polars rank()."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            if pct:
                # For percentile rank, normalize by length
                length = len(df)
                return df.select(
                    pl.col(field).rank() / length
                ).to_series()
            else:
                return df.select(
                    pl.col(field).rank()
                ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rank: {str(e)}"
            ) from e

    def zscore(self, data: Any, field: str, window: int) -> pl.Series:
        """Compute rolling z-score."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            # Compute rolling mean and std
            rolling_mean_series = df.select(
                pl.col(field).rolling_mean(window_size=window, min_periods=window)
            ).to_series()

            rolling_std_series = df.select(
                pl.col(field).rolling_std(window_size=window, min_periods=window, ddof=1)
            ).to_series()

            # Check for zero std
            if (rolling_std_series == 0).any():
                raise IndicatorComputationError(
                    "Cannot compute z-score: standard deviation is zero for some windows"
                )

            # Compute z-score
            values = df[field]
            zscore_values = (values - rolling_mean_series) / rolling_std_series

            return zscore_values
        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute z-score: {str(e)}"
            ) from e

    # Arithmetic operations between columns

    def add_columns(self, data: Any, field1: str, field2: str) -> pl.Series:
        """Add two columns element-wise."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field1, field2])

        try:
            return df.select(
                pl.col(field1) + pl.col(field2)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to add columns: {str(e)}"
            ) from e

    def subtract_columns(self, data: Any, field1: str, field2: str) -> pl.Series:
        """Subtract field2 from field1."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field1, field2])

        try:
            return df.select(
                pl.col(field1) - pl.col(field2)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to subtract columns: {str(e)}"
            ) from e

    def multiply_columns(self, data: Any, field1: str, field2: str) -> pl.Series:
        """Multiply two columns element-wise."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field1, field2])

        try:
            return df.select(
                pl.col(field1) * pl.col(field2)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to multiply columns: {str(e)}"
            ) from e

    def divide_columns(self, data: Any, field1: str, field2: str) -> pl.Series:
        """Divide field1 by field2."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field1, field2])

        try:
            # Check for division by zero
            if (df[field2] == 0).any():
                raise IndicatorComputationError(
                    f"Division by zero: column '{field2}' contains zero values"
                )
            return df.select(
                pl.col(field1) / pl.col(field2)
            ).to_series()
        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to divide columns: {str(e)}"
            ) from e

    def multiply_scalar(self, data: Any, field: str, scalar: float) -> pl.Series:
        """Multiply a column by a scalar."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field) * scalar
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to multiply by scalar: {str(e)}"
            ) from e

    def add_scalar(self, data: Any, field: str, scalar: float) -> pl.Series:
        """Add a scalar to a column."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field) + scalar
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to add scalar: {str(e)}"
            ) from e

    # Utility operations

    def fillna(self, data: Any, field: str, value: float) -> pl.Series:
        """Fill NaN values with a specified value."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field).fill_nan(value)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to fill NA values: {str(e)}"
            ) from e

    def abs_column(self, data: Any, field: str) -> pl.Series:
        """Compute absolute value of a column."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field).abs()
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute absolute value: {str(e)}"
            ) from e

    def clip(self, data: Any, field: str, lower: float = None, upper: float = None) -> pl.Series:
        """Clip values to a range."""
        if lower is not None and upper is not None and lower > upper:
            raise IndicatorValidationError(
                f"Lower bound ({lower}) cannot be greater than upper bound ({upper})"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df.select(
                pl.col(field).clip(lower_bound=lower, upper_bound=upper)
            ).to_series()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to clip values: {str(e)}"
            ) from e
