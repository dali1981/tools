"""
Advanced indicators for sophisticated analysis.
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


class FractionalDifferentiation(Indicator):
    """
    Fractional Differentiation (FFD - Fixed-width Window Fracdiff).

    Applies fractional differentiation to make a time series stationary while
    preserving as much memory as possible. Based on López de Prado's method.

    Args:
        d: Differencing order (0 < d < 1, typically 0.3-0.5)
        threshold: Weight threshold for truncation (default: 1e-4)
        field: Input column name (default: 'close')
    """

    def __init__(self, d: float, threshold: float = 1e-4, field: str = 'close'):
        if not (0 < d < 1):
            raise IndicatorValidationError(
                f"Differencing order d must be between 0 and 1, got {d}"
            )
        if threshold <= 0:
            raise IndicatorValidationError(
                f"Threshold must be positive, got {threshold}"
            )
        self.d = d
        self.threshold = threshold
        self.field = field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"FracDiff_{self.d}",
            indicator_type=IndicatorType.ADVANCED,
            params={"d": self.d, "threshold": self.threshold, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"fracdiff_{self.d}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if not (0 < self.d < 1):
            errors.append(f"Differencing order d must be between 0 and 1, got {self.d}")
        if self.threshold <= 0:
            errors.append(f"Threshold must be positive, got {self.threshold}")
        return errors

    def _get_weights_ffd(self, d: float, threshold: float) -> np.ndarray:
        """
        Compute weights for fixed-width window fractional differentiation.

        Returns weights that satisfy |weight| > threshold.
        """
        weights = [1.0]
        k = 1
        while True:
            weight = -weights[-1] * (d - k + 1) / k
            if abs(weight) < threshold:
                break
            weights.append(weight)
            k += 1

        return np.array(weights[::-1])  # Reverse to apply oldest to newest

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Get weights
        weights = self._get_weights_ffd(self.d, self.threshold)
        window_size = len(weights)

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < window_size:
            raise InsufficientDataError(
                f"FractionalDifferentiation requires at least {window_size} rows, got {data_len}"
            )

        try:
            # Get price values
            price_values = engine.get_column(data, self.field)

            # Convert to numpy
            price_np = np.asarray(price_values)

            # Apply fractional differentiation
            result = np.full(len(price_np), np.nan, dtype=np.float64)

            for i in range(window_size - 1, len(price_np)):
                window_values = price_np[i - window_size + 1:i + 1]
                result[i] = np.dot(window_values, weights)

            return result

        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute FractionalDifferentiation: {str(e)}"
            ) from e


class AR1Residual(Indicator):
    """
    AR(1) Residuals from Rolling OLS.

    Fits an AR(1) model (y_t = alpha + beta * y_{t-1} + epsilon_t) over a rolling window
    and returns the residuals (epsilon_t).

    Args:
        period: Window size for rolling regression
        field: Input column name (default: 'close')
    """

    def __init__(self, period: int, field: str = 'close'):
        if period <= 0:
            raise IndicatorValidationError(
                f"Period must be positive, got {period}"
            )
        if period < 3:
            raise IndicatorValidationError(
                f"Period too small for AR(1) regression, minimum is 3, got {period}"
            )
        self.period = period
        self.field = field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"AR1Residual_{self.period}",
            indicator_type=IndicatorType.ADVANCED,
            params={"period": self.period, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"ar1_residual_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        if self.period < 3:
            errors.append(f"Period too small for AR(1) regression, minimum is 3, got {self.period}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.period + 1:
            raise InsufficientDataError(
                f"AR1Residual requires at least {self.period + 1} rows, got {data_len}"
            )

        try:
            # Get values
            values = engine.get_column(data, self.field)

            # Convert to numpy
            values_np = np.asarray(values)

            # Compute rolling AR(1) residuals
            result = np.full(len(values_np), np.nan, dtype=np.float64)

            for i in range(self.period, len(values_np)):
                # Get window
                window = values_np[i - self.period:i + 1]

                # Prepare AR(1) regression: y_t = alpha + beta * y_{t-1}
                y = window[1:]  # y_t
                X = window[:-1]  # y_{t-1}

                # Add intercept
                X_with_intercept = np.column_stack([np.ones(len(X)), X])

                # Solve OLS: beta = (X'X)^(-1) X'y
                try:
                    beta = np.linalg.lstsq(X_with_intercept, y, rcond=None)[0]
                    # Predict
                    y_pred = X_with_intercept @ beta
                    # Residual at current point (last point in window)
                    result[i] = y[-1] - y_pred[-1]
                except np.linalg.LinAlgError:
                    # Singular matrix - skip this window
                    result[i] = np.nan

            return result

        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute AR1Residual: {str(e)}"
            ) from e


class BollingerBandPosition(Indicator):
    """
    Bollinger Band Position (normalized).

    Position = (price - lower_band) / (upper_band - lower_band)

    Returns value between 0 (at lower band) and 1 (at upper band).

    Args:
        period: Period for Bollinger Bands
        num_std: Number of standard deviations (default: 2.0)
        field: Input column name (default: 'close')
    """

    def __init__(self, period: int, num_std: float = 2.0, field: str = 'close'):
        if period <= 0:
            raise IndicatorValidationError(
                f"Period must be positive, got {period}"
            )
        if num_std <= 0:
            raise IndicatorValidationError(
                f"Number of std deviations must be positive, got {num_std}"
            )
        self.period = period
        self.num_std = num_std
        self.field = field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"BB_Position_{self.period}",
            indicator_type=IndicatorType.ADVANCED,
            params={"period": self.period, "num_std": self.num_std, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"bb_position_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        if self.num_std <= 0:
            errors.append(f"Number of std deviations must be positive, got {self.num_std}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.period:
            raise InsufficientDataError(
                f"BB Position requires at least {self.period} rows, got {data_len}"
            )

        try:
            # Compute MA and Std
            ma = engine.rolling_mean(data, self.field, self.period)
            std = engine.rolling_std(data, self.field, self.period)

            data_temp = engine.add_column(data, "_ma", ma)
            data_temp = engine.add_column(data_temp, "_std", std)

            # Compute upper and lower bands
            std_mult = engine.multiply_scalar(data_temp, "_std", self.num_std)
            data_temp = engine.add_column(data_temp, "_std_mult", std_mult)

            upper_band = engine.add_columns(data_temp, "_ma", "_std_mult")
            lower_band = engine.subtract_columns(data_temp, "_ma", "_std_mult")

            data_temp = engine.add_column(data_temp, "_upper", upper_band)
            data_temp = engine.add_column(data_temp, "_lower", lower_band)

            # Compute: (price - lower) / (upper - lower)
            numerator = engine.subtract_columns(data_temp, self.field, "_lower")
            denominator = engine.subtract_columns(data_temp, "_upper", "_lower")

            data_temp = engine.add_column(data_temp, "_numerator", numerator)
            data_temp = engine.add_column(data_temp, "_denominator", denominator)

            # Check for zero denominator
            denom_values = engine.get_column(data_temp, "_denominator")
            denom_np = np.asarray(denom_values)

            if np.any(denom_np == 0):
                raise IndicatorComputationError(
                    "Cannot compute BB Position: band width (upper-lower) is zero for some periods"
                )

            # Compute position
            position = engine.divide_columns(data_temp, "_numerator", "_denominator")

            # Clip to [0, 1] range (price can be outside bands)
            data_temp = engine.add_column(data_temp, "_position", position)
            return engine.clip(data_temp, "_position", lower=0.0, upper=1.0)

        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute BB Position: {str(e)}"
            ) from e
