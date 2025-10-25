"""
Volatility indicators for measuring price variability.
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


class ATR(Indicator):
    """
    Average True Range.

    True Range = max(high - low, abs(high - prev_close), abs(low - prev_close))
    ATR = EMA(True Range, period)

    Args:
        period: Averaging period (default: 14)
        high_field: High price column (default: 'high')
        low_field: Low price column (default: 'low')
        close_field: Close price column (default: 'close')
    """

    def __init__(
        self,
        period: int = 14,
        high_field: str = 'high',
        low_field: str = 'low',
        close_field: str = 'close'
    ):
        if period <= 0:
            raise IndicatorValidationError(
                f"Period must be positive, got {period}"
            )
        self.period = period
        self.high_field = high_field
        self.low_field = low_field
        self.close_field = close_field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"ATR_{self.period}",
            indicator_type=IndicatorType.VOLATILITY,
            params={
                "period": self.period,
                "high_field": self.high_field,
                "low_field": self.low_field,
                "close_field": self.close_field
            },
            input_fields=[self.high_field, self.low_field, self.close_field],
            output_fields=[f"atr_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate fields exist
        engine.validate_fields(data, [self.high_field, self.low_field, self.close_field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.period + 1:
            raise InsufficientDataError(
                f"ATR requires at least {self.period + 1} rows, got {data_len}"
            )

        try:
            # Get prev_close
            prev_close = engine.shift(data, self.close_field, periods=1)
            data_temp = engine.add_column(data, "_prev_close", prev_close)

            # Compute high - low
            high_low = engine.subtract_columns(data_temp, self.high_field, self.low_field)
            data_temp = engine.add_column(data_temp, "_high_low", high_low)

            # Compute high - prev_close
            high_prev = engine.subtract_columns(data_temp, self.high_field, "_prev_close")
            high_prev_abs = engine.abs_column(
                engine.add_column(data_temp, "_high_prev", high_prev),
                "_high_prev"
            )
            data_temp = engine.add_column(data_temp, "_high_prev_abs", high_prev_abs)

            # Compute low - prev_close
            low_prev = engine.subtract_columns(data_temp, self.low_field, "_prev_close")
            low_prev_abs = engine.abs_column(
                engine.add_column(data_temp, "_low_prev", low_prev),
                "_low_prev"
            )
            data_temp = engine.add_column(data_temp, "_low_prev_abs", low_prev_abs)

            # Get all three ranges as numpy arrays and compute max
            hl_values = engine.get_column(data_temp, "_high_low")
            hp_values = engine.get_column(data_temp, "_high_prev_abs")
            lp_values = engine.get_column(data_temp, "_low_prev_abs")

            # Convert to numpy
            hl_np = np.asarray(hl_values)
            hp_np = np.asarray(hp_values)
            lp_np = np.asarray(lp_values)

            # Compute true range as max of the three
            true_range = np.maximum(hl_np, np.maximum(hp_np, lp_np))

            # Add true range as column
            data_temp = engine.add_column(data_temp, "_true_range", true_range)

            # Compute ATR as EMA of true range
            return engine.ewm_mean(data_temp, "_true_range", self.period)

        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute ATR: {str(e)}"
            ) from e


class BollingerBandUpper(Indicator):
    """
    Bollinger Band Upper.

    Upper Band = MA + (num_std * StdDev)

    Args:
        period: Period for MA and StdDev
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
            name=f"BB_Upper_{self.period}_{self.num_std}",
            indicator_type=IndicatorType.VOLATILITY,
            params={"period": self.period, "num_std": self.num_std, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"bb_upper_{self.period}"]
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
                f"Bollinger Bands require at least {self.period} rows, got {data_len}"
            )

        try:
            # Compute MA
            ma = engine.rolling_mean(data, self.field, self.period)
            data_temp = engine.add_column(data, "_ma", ma)

            # Compute StdDev
            std = engine.rolling_std(data_temp, self.field, self.period)
            data_temp = engine.add_column(data_temp, "_std", std)

            # Compute num_std * StdDev
            std_mult = engine.multiply_scalar(data_temp, "_std", self.num_std)
            data_temp = engine.add_column(data_temp, "_std_mult", std_mult)

            # Compute MA + num_std * StdDev
            return engine.add_columns(data_temp, "_ma", "_std_mult")

        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute Bollinger Band Upper: {str(e)}"
            ) from e


class BollingerBandLower(Indicator):
    """
    Bollinger Band Lower.

    Lower Band = MA - (num_std * StdDev)

    Args:
        period: Period for MA and StdDev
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
            name=f"BB_Lower_{self.period}_{self.num_std}",
            indicator_type=IndicatorType.VOLATILITY,
            params={"period": self.period, "num_std": self.num_std, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"bb_lower_{self.period}"]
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
                f"Bollinger Bands require at least {self.period} rows, got {data_len}"
            )

        try:
            # Compute MA
            ma = engine.rolling_mean(data, self.field, self.period)
            data_temp = engine.add_column(data, "_ma", ma)

            # Compute StdDev
            std = engine.rolling_std(data_temp, self.field, self.period)
            data_temp = engine.add_column(data_temp, "_std", std)

            # Compute num_std * StdDev
            std_mult = engine.multiply_scalar(data_temp, "_std", self.num_std)
            data_temp = engine.add_column(data_temp, "_std_mult", std_mult)

            # Compute MA - num_std * StdDev
            return engine.subtract_columns(data_temp, "_ma", "_std_mult")

        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute Bollinger Band Lower: {str(e)}"
            ) from e


class Volatility(Indicator):
    """
    Historical Volatility (annualized).

    Volatility = StdDev(log_returns) * sqrt(periods_per_year)

    Args:
        period: Window for standard deviation
        periods_per_year: Number of periods in a year (252 for daily, 12 for monthly, etc.)
        field: Input column name (default: 'close')
    """

    def __init__(self, period: int, periods_per_year: int = 252, field: str = 'close'):
        if period <= 0:
            raise IndicatorValidationError(
                f"Period must be positive, got {period}"
            )
        if periods_per_year <= 0:
            raise IndicatorValidationError(
                f"Periods per year must be positive, got {periods_per_year}"
            )
        self.period = period
        self.periods_per_year = periods_per_year
        self.field = field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"Volatility_{self.period}",
            indicator_type=IndicatorType.VOLATILITY,
            params={
                "period": self.period,
                "periods_per_year": self.periods_per_year,
                "field": self.field
            },
            input_fields=[self.field],
            output_fields=[f"volatility_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        if self.periods_per_year <= 0:
            errors.append(f"Periods per year must be positive, got {self.periods_per_year}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.period + 1:
            raise InsufficientDataError(
                f"Volatility requires at least {self.period + 1} rows, got {data_len}"
            )

        try:
            # Compute log returns
            # log_return = log(price_t / price_t-1) = log(price_t) - log(price_t-1)
            price_values = engine.get_column(data, self.field)

            # Convert to numpy for log computation
            price_np = np.asarray(price_values)

            # Check for non-positive prices (can't take log)
            if np.any(price_np <= 0):
                raise IndicatorComputationError(
                    "Cannot compute volatility: price values must be positive"
                )

            # Compute log returns
            log_prices = np.log(price_np)
            log_returns = np.diff(log_prices, prepend=np.nan)

            # Add log returns as column
            data_temp = engine.add_column(data, "_log_returns", log_returns)

            # Compute rolling std of log returns
            std_log_returns = engine.rolling_std(data_temp, "_log_returns", self.period)

            # Convert to annualized volatility
            # Add std as column
            data_temp = engine.add_column(data_temp, "_std", std_log_returns)

            # Multiply by sqrt(periods_per_year)
            annualization_factor = np.sqrt(self.periods_per_year)
            return engine.multiply_scalar(data_temp, "_std", annualization_factor)

        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute Volatility: {str(e)}"
            ) from e
