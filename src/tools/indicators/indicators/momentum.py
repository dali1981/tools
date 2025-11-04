"""
Momentum indicators for measuring rate of price change.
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


class RSI(Indicator):
    """
    Relative Strength Index.

    RSI = 100 - (100 / (1 + RS))
    where RS = Average Gain / Average Loss over period

    Args:
        period: Lookback period (default: 14)
        field: Input column name (default: 'close')
    """

    def __init__(self, period: int = 14, field: str = 'close'):
        if period <= 0:
            raise IndicatorValidationError(
                f"Period must be positive, got {period}"
            )
        self.period = period
        self.field = field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"RSI_{self.period}",
            indicator_type=IndicatorType.MOMENTUM,
            params={"period": self.period, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"rsi_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        if self.period < 2:
            errors.append(f"Period too small for meaningful RSI: {self.period}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.period + 1:
            raise InsufficientDataError(
                f"RSI requires at least {self.period + 1} rows, got {data_len}"
            )

        try:
            # Compute price changes
            delta = engine.diff(data, self.field, periods=1)

            # Add delta as temporary column
            data_with_delta = engine.add_column(data, "_delta", delta)

            # Separate gains and losses using engine-specific operations
            # For PolarsEngine: uses when/then/otherwise which handles null correctly
            # For PandasEngine: uses np.where which also handles NaN
            if hasattr(engine, 'name') and engine.name == 'polars':
                import polars as pl
                # Use Polars expressions to handle null → 0.0 conversion properly
                gains = data_with_delta.select(
                    pl.when(pl.col("_delta") > 0)
                    .then(pl.col("_delta"))
                    .otherwise(0.0)
                    .alias("_gains_temp")
                ).to_series()

                losses = data_with_delta.select(
                    pl.when(pl.col("_delta") < 0)
                    .then(-pl.col("_delta"))
                    .otherwise(0.0)
                    .alias("_losses_temp")
                ).to_series()
            else:
                # Pandas/other engines: use numpy (original logic)
                delta_values = engine.get_column(data_with_delta, "_delta")
                delta_np = np.asarray(delta_values)
                gains = np.where(np.isnan(delta_np), np.nan,
                                 np.where(delta_np > 0, delta_np, 0.0))
                losses = np.where(np.isnan(delta_np), np.nan,
                                  np.where(delta_np < 0, -delta_np, 0.0))

            # Add as columns
            data_temp = engine.add_column(data, "_gains", gains)
            data_temp = engine.add_column(data_temp, "_losses", losses)

            # Compute average gains and losses using EMA
            avg_gain = engine.ewm_mean(data_temp, "_gains", self.period)
            avg_loss = engine.ewm_mean(data_temp, "_losses", self.period)

            # Add as columns
            data_temp = engine.add_column(data_temp, "_avg_gain", avg_gain)
            data_temp = engine.add_column(data_temp, "_avg_loss", avg_loss)

            # Compute RS = avg_gain / avg_loss
            # Need to handle division by zero
            avg_loss_values = engine.get_column(data_temp, "_avg_loss")
            avg_loss_np = np.asarray(avg_loss_values)

            avg_gain_values = engine.get_column(data_temp, "_avg_gain")
            avg_gain_np = np.asarray(avg_gain_values)

            # Compute RSI - let the math work naturally
            rs = avg_gain_np / avg_loss_np
            rsi = 100.0 - (100.0 / (1.0 + rs))

            return rsi

        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute RSI: {str(e)}"
            ) from e


class ROC(Indicator):
    """
    Rate of Change.

    ROC = ((current_price - price_n_periods_ago) / price_n_periods_ago) * 100

    Args:
        period: Number of periods to look back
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
            name=f"ROC_{self.period}",
            indicator_type=IndicatorType.MOMENTUM,
            params={"period": self.period, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"roc_{self.period}"]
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
        if data_len < self.period + 1:
            raise InsufficientDataError(
                f"ROC requires at least {self.period + 1} rows, got {data_len}"
            )

        try:
            # Compute percentage change and multiply by 100
            pct_change = engine.pct_change(data, self.field, periods=self.period)

            # Add as temporary column
            data_temp = engine.add_column(data, "_pct_change", pct_change)

            # Multiply by 100
            return engine.multiply_scalar(data_temp, "_pct_change", 100.0)

        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute ROC: {str(e)}"
            ) from e


class Momentum(Indicator):
    """
    Momentum.

    Momentum = current_price - price_n_periods_ago

    Args:
        period: Number of periods to look back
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
            name=f"Momentum_{self.period}",
            indicator_type=IndicatorType.MOMENTUM,
            params={"period": self.period, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"momentum_{self.period}"]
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
        if data_len < self.period + 1:
            raise InsufficientDataError(
                f"Momentum requires at least {self.period + 1} rows, got {data_len}"
            )

        # Compute difference
        return engine.diff(data, self.field, periods=self.period)


class Stochastic(Indicator):
    """
    Stochastic Oscillator (%K).

    %K = ((current_close - lowest_low) / (highest_high - lowest_low)) * 100

    where:
    - lowest_low = lowest low over the period
    - highest_high = highest high over the period

    Args:
        period: Lookback period (default: 14)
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
            name=f"Stochastic_{self.period}",
            indicator_type=IndicatorType.MOMENTUM,
            params={
                "period": self.period,
                "high_field": self.high_field,
                "low_field": self.low_field,
                "close_field": self.close_field
            },
            input_fields=[self.high_field, self.low_field, self.close_field],
            output_fields=[f"stochastic_{self.period}"]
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
        if data_len < self.period:
            raise InsufficientDataError(
                f"Stochastic requires at least {self.period} rows, got {data_len}"
            )

        try:
            # Compute rolling min of low
            lowest_low = engine.rolling_min(data, self.low_field, self.period)

            # Compute rolling max of high
            highest_high = engine.rolling_max(data, self.high_field, self.period)

            # Add as temporary columns
            data_temp = engine.add_column(data, "_lowest_low", lowest_low)
            data_temp = engine.add_column(data_temp, "_highest_high", highest_high)

            # Compute: current_close - lowest_low
            numerator = engine.subtract_columns(data_temp, self.close_field, "_lowest_low")
            data_temp = engine.add_column(data_temp, "_numerator", numerator)

            # Compute: highest_high - lowest_low
            denominator = engine.subtract_columns(data_temp, "_highest_high", "_lowest_low")
            data_temp = engine.add_column(data_temp, "_denominator", denominator)

            # Check for zero denominator (would cause division by zero)
            denom_values = engine.get_column(data_temp, "_denominator")
            denom_np = np.asarray(denom_values)

            if np.any(denom_np == 0):
                raise IndicatorComputationError(
                    "Cannot compute Stochastic: range (high-low) is zero for some periods"
                )

            # Compute: numerator / denominator
            ratio = engine.divide_columns(data_temp, "_numerator", "_denominator")
            data_temp = engine.add_column(data_temp, "_ratio", ratio)

            # Multiply by 100
            return engine.multiply_scalar(data_temp, "_ratio", 100.0)

        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute Stochastic: {str(e)}"
            ) from e
