"""
Statistical indicators for data analysis and normalization.
"""
from typing import Any, List, TYPE_CHECKING
import numpy as np

from ..core.base import Indicator, IndicatorSpec
from ..core.types import IndicatorType
from ..exceptions import (
    IndicatorValidationError,
    InsufficientDataError,
    IndicatorComputationError,
)

if TYPE_CHECKING:
    from ..engines.base import ComputeEngine


class RollingZScore(Indicator):
    """
    Rolling Z-Score.

    Z-Score = (value - rolling_mean) / rolling_std

    Args:
        period: Window for mean and std calculation
        field: Input column name (default: 'close')
    """

    def __init__(self, period: int, field: str = 'close'):
        if period <= 0:
            raise IndicatorValidationError(
                f"Period must be positive, got {period}"
            )
        self.period = period
        self.field = field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"ZScore_{self.period}",
            indicator_type=IndicatorType.STATISTICAL,
            params={"period": self.period, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"zscore_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.period:
            raise InsufficientDataError(
                f"ZScore requires at least {self.period} rows, got {data_len}"
            )

        # Use engine's zscore method
        return engine.zscore(data, self.field, self.period)


class Rank(Indicator):
    """
    Cross-sectional Rank (Percentile).

    Computes percentile rank of values (0 to 1).

    Args:
        field: Input column name (default: 'close')
        pct: If True, return percentile rank (0-1), else integer rank
    """

    def __init__(self, field: str = 'close', pct: bool = True):
        self.field = field
        self.pct = pct

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"Rank_{self.field}",
            indicator_type=IndicatorType.STATISTICAL,
            params={"field": self.field, "pct": self.pct},
            input_fields=[self.field],
            output_fields=[f"rank_{self.field}"]
        )

    def validate_params(self) -> List[str]:
        # No parameters to validate
        return []

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Use engine's rank method
        return engine.rank(data, self.field, self.pct)


class Ratio(Indicator):
    """
    Ratio of two fields.

    Ratio = numerator / denominator

    Args:
        numerator_field: Numerator column name
        denominator_field: Denominator column name
    """

    def __init__(self, numerator_field: str, denominator_field: str):
        self.numerator_field = numerator_field
        self.denominator_field = denominator_field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"Ratio_{self.numerator_field}_{self.denominator_field}",
            indicator_type=IndicatorType.STATISTICAL,
            params={
                "numerator_field": self.numerator_field,
                "denominator_field": self.denominator_field
            },
            input_fields=[self.numerator_field, self.denominator_field],
            output_fields=[f"ratio_{self.numerator_field}_{self.denominator_field}"]
        )

    def validate_params(self) -> List[str]:
        # No parameters to validate
        return []

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate fields exist
        engine.validate_fields(data, [self.numerator_field, self.denominator_field])

        # Use engine's divide method
        return engine.divide_columns(data, self.numerator_field, self.denominator_field)


class Range(Indicator):
    """
    Range (High - Low).

    Args:
        high_field: High price column (default: 'high')
        low_field: Low price column (default: 'low')
    """

    def __init__(self, high_field: str = 'high', low_field: str = 'low'):
        self.high_field = high_field
        self.low_field = low_field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name="Range",
            indicator_type=IndicatorType.STATISTICAL,
            params={"high_field": self.high_field, "low_field": self.low_field},
            input_fields=[self.high_field, self.low_field],
            output_fields=["range"]
        )

    def validate_params(self) -> List[str]:
        # No parameters to validate
        return []

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate fields exist
        engine.validate_fields(data, [self.high_field, self.low_field])

        # Compute high - low
        return engine.subtract_columns(data, self.high_field, self.low_field)


class LogReturn(Indicator):
    """
    Log Return.

    log_return = log(price_t / price_t-1) = log(price_t) - log(price_t-1)

    Args:
        field: Input column name (default: 'close')
    """

    def __init__(self, field: str = 'close'):
        self.field = field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name="LogReturn",
            indicator_type=IndicatorType.STATISTICAL,
            params={"field": self.field},
            input_fields=[self.field],
            output_fields=["log_return"]
        )

    def validate_params(self) -> List[str]:
        # No parameters to validate
        return []

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < 2:
            raise InsufficientDataError(
                f"LogReturn requires at least 2 rows, got {data_len}"
            )

        try:
            # Get price values
            price_values = engine.get_column(data, self.field)

            # Convert to numpy
            price_np = np.asarray(price_values)

            # Check for non-positive prices
            if np.any(price_np <= 0):
                raise IndicatorComputationError(
                    "Cannot compute log return: price values must be positive"
                )

            # Compute log returns
            log_prices = np.log(price_np)
            log_returns = np.diff(log_prices, prepend=np.nan)

            return log_returns

        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute LogReturn: {str(e)}"
            ) from e


class StandardDeviation(Indicator):
    """
    Rolling Standard Deviation.

    Args:
        period: Window size
        field: Input column name (default: 'close')
        ddof: Delta degrees of freedom (default: 1)
    """

    def __init__(self, period: int, field: str = 'close', ddof: int = 1):
        if period <= 0:
            raise IndicatorValidationError(
                f"Period must be positive, got {period}"
            )
        self.period = period
        self.field = field
        self.ddof = ddof

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"Std_{self.period}",
            indicator_type=IndicatorType.STATISTICAL,
            params={"period": self.period, "field": self.field, "ddof": self.ddof},
            input_fields=[self.field],
            output_fields=[f"std_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.period:
            raise InsufficientDataError(
                f"StandardDeviation requires at least {self.period} rows, got {data_len}"
            )

        # Use engine's rolling_std method
        return engine.rolling_std(data, self.field, self.period, self.ddof)
