"""
Pandas-based computation engine.

All operations are implemented using native pandas methods for maximum compatibility.
"""
import pandas as pd
from typing import Any, List

from .base import ComputeEngine
from ..exceptions import (
    MissingFieldError,
    IndicatorValidationError,
    IndicatorComputationError,
    EngineCompatibilityError,
)


class PandasEngine(ComputeEngine):
    """
    Computation engine using pandas DataFrame operations.

    This engine expects data to be a pandas DataFrame and returns
    pandas Series for most operations.
    """

    name = 'pandas'

    def _ensure_dataframe(self, data: Any) -> pd.DataFrame:
        """Validate that data is a pandas DataFrame."""
        if not isinstance(data, pd.DataFrame):
            raise EngineCompatibilityError(
                f"PandasEngine requires pandas DataFrame, got {type(data).__name__}"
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
                f"Available fields: {list(df.columns)}"
            )

    def get_column(self, data: Any, field: str) -> pd.Series:
        """Extract a single column from the DataFrame."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])
        return df[field]

    def add_column(self, data: Any, name: str, values: Any) -> pd.DataFrame:
        """Add a new column to the DataFrame."""
        df = self._ensure_dataframe(data)
        try:
            result = df.copy()
            result[name] = values
            return result
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to add column '{name}': {str(e)}"
            ) from e

    # Rolling window operations

    def rolling_mean(self, data: Any, field: str, window: int) -> pd.Series:
        """Compute rolling mean using pandas.rolling()."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].rolling(window=window, min_periods=window).mean()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rolling mean: {str(e)}"
            ) from e

    def rolling_std(self, data: Any, field: str, window: int, ddof: int = 1) -> pd.Series:
        """Compute rolling standard deviation using pandas.rolling()."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].rolling(window=window, min_periods=window).std(ddof=ddof)
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rolling std: {str(e)}"
            ) from e

    def rolling_sum(self, data: Any, field: str, window: int) -> pd.Series:
        """Compute rolling sum using pandas.rolling()."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].rolling(window=window, min_periods=window).sum()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rolling sum: {str(e)}"
            ) from e

    def rolling_min(self, data: Any, field: str, window: int) -> pd.Series:
        """Compute rolling minimum using pandas.rolling()."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].rolling(window=window, min_periods=window).min()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rolling min: {str(e)}"
            ) from e

    def rolling_max(self, data: Any, field: str, window: int) -> pd.Series:
        """Compute rolling maximum using pandas.rolling()."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].rolling(window=window, min_periods=window).max()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rolling max: {str(e)}"
            ) from e

    # Exponential weighted operations

    def ewm_mean(self, data: Any, field: str, span: int) -> pd.Series:
        """Compute EMA using pandas.ewm()."""
        if span <= 0:
            raise IndicatorValidationError(
                f"Span must be positive, got {span}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].ewm(span=span, adjust=False, min_periods=span).mean()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute EWM mean: {str(e)}"
            ) from e

    # Difference and change operations

    def diff(self, data: Any, field: str, periods: int = 1) -> pd.Series:
        """Compute difference using pandas.diff()."""
        if periods <= 0:
            raise IndicatorValidationError(
                f"Periods must be positive, got {periods}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].diff(periods=periods)
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute diff: {str(e)}"
            ) from e

    def pct_change(self, data: Any, field: str, periods: int = 1) -> pd.Series:
        """Compute percentage change using pandas.pct_change()."""
        if periods <= 0:
            raise IndicatorValidationError(
                f"Periods must be positive, got {periods}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            result = df[field].pct_change(periods=periods)
            # Check for division by zero (inf values)
            if result.isin([float('inf'), float('-inf')]).any():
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

    def log_return(self, data: Any, field: str, periods: int = 1) -> pd.Series:
        """Compute log returns efficiently using pandas operations."""
        import numpy as np

        if periods <= 0:
            raise IndicatorValidationError(f"Periods must be positive, got {periods}")

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            # log_return = log(price_t) - log(price_t-periods) = diff(log(price), periods)
            # Pandas handles NaN automatically, negative/zero prices produce NaN
            return np.log(df[field]).diff(periods=periods)
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute log_return: {str(e)}"
            ) from e

    def shift(self, data: Any, field: str, periods: int) -> pd.Series:
        """Shift values using pandas.shift()."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].shift(periods=periods)
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to shift: {str(e)}"
            ) from e

    # Statistical operations

    def rank(self, data: Any, field: str, pct: bool = True) -> pd.Series:
        """Compute rank using pandas.rank()."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].rank(pct=pct)
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute rank: {str(e)}"
            ) from e

    def zscore(self, data: Any, field: str, window: int) -> pd.Series:
        """Compute rolling z-score."""
        if window <= 0:
            raise IndicatorValidationError(
                f"Window must be positive, got {window}"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            rolling_mean = df[field].rolling(window=window, min_periods=window).mean()
            rolling_std = df[field].rolling(window=window, min_periods=window).std(ddof=1)

            # Check for zero std (would cause division by zero)
            if (rolling_std == 0).any():
                raise IndicatorComputationError(
                    "Cannot compute z-score: standard deviation is zero for some windows"
                )

            return (df[field] - rolling_mean) / rolling_std
        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute z-score: {str(e)}"
            ) from e

    # Arithmetic operations between columns

    def add_columns(self, data: Any, field1: str, field2: str) -> pd.Series:
        """Add two columns element-wise."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field1, field2])

        try:
            return df[field1] + df[field2]
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to add columns: {str(e)}"
            ) from e

    def subtract_columns(self, data: Any, field1: str, field2: str) -> pd.Series:
        """Subtract field2 from field1."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field1, field2])

        try:
            return df[field1] - df[field2]
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to subtract columns: {str(e)}"
            ) from e

    def multiply_columns(self, data: Any, field1: str, field2: str) -> pd.Series:
        """Multiply two columns element-wise."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field1, field2])

        try:
            return df[field1] * df[field2]
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to multiply columns: {str(e)}"
            ) from e

    def divide_columns(self, data: Any, field1: str, field2: str) -> pd.Series:
        """Divide field1 by field2."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field1, field2])

        try:
            # Check for division by zero
            if (df[field2] == 0).any():
                raise IndicatorComputationError(
                    f"Division by zero: column '{field2}' contains zero values"
                )
            return df[field1] / df[field2]
        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to divide columns: {str(e)}"
            ) from e

    def multiply_scalar(self, data: Any, field: str, scalar: float) -> pd.Series:
        """Multiply a column by a scalar."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field] * scalar
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to multiply by scalar: {str(e)}"
            ) from e

    def add_scalar(self, data: Any, field: str, scalar: float) -> pd.Series:
        """Add a scalar to a column."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field] + scalar
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to add scalar: {str(e)}"
            ) from e

    # Utility operations

    def fillna(self, data: Any, field: str, value: float) -> pd.Series:
        """Fill NaN values with a specified value."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].fillna(value)
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to fill NA values: {str(e)}"
            ) from e

    def abs_column(self, data: Any, field: str) -> pd.Series:
        """Compute absolute value of a column."""
        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].abs()
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute absolute value: {str(e)}"
            ) from e

    def clip(self, data: Any, field: str, lower: float = None, upper: float = None) -> pd.Series:
        """Clip values to a range."""
        if lower is not None and upper is not None and lower > upper:
            raise IndicatorValidationError(
                f"Lower bound ({lower}) cannot be greater than upper bound ({upper})"
            )

        df = self._ensure_dataframe(data)
        self.validate_fields(data, [field])

        try:
            return df[field].clip(lower=lower, upper=upper)
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to clip values: {str(e)}"
            ) from e
