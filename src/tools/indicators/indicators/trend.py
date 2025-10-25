"""
Trend indicators for identifying market direction.
"""
from typing import Any, List, TYPE_CHECKING

from ..core.base import Indicator, IndicatorSpec
from ..core.types import IndicatorType
from ..exceptions import (
    IndicatorValidationError,
    InsufficientDataError,
)

if TYPE_CHECKING:
    from ..engines.base import ComputeEngine


class SMA(Indicator):
    """
    Simple Moving Average.

    Computes the arithmetic mean over a rolling window. This is the most basic
    trend-following indicator.

    Args:
        period: Window size for the moving average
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
            name=f"SMA_{self.period}",
            indicator_type=IndicatorType.TREND,
            params={"period": self.period, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"sma_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        if self.period > 10000:
            errors.append(f"Period is unreasonably large: {self.period}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.period:
            raise InsufficientDataError(
                f"SMA requires at least {self.period} rows, got {data_len}"
            )

        # Compute using engine
        return engine.rolling_mean(data, self.field, self.period)


class EMA(Indicator):
    """
    Exponential Moving Average.

    Computes exponentially weighted moving average, giving more weight to recent values.
    Alpha = 2 / (span + 1).

    Args:
        period: Span for the EMA (related to alpha)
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
            name=f"EMA_{self.period}",
            indicator_type=IndicatorType.TREND,
            params={"period": self.period, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"ema_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        if self.period > 10000:
            errors.append(f"Period is unreasonably large: {self.period}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.period:
            raise InsufficientDataError(
                f"EMA requires at least {self.period} rows, got {data_len}"
            )

        # Compute using engine
        return engine.ewm_mean(data, self.field, self.period)


class WMA(Indicator):
    """
    Weighted Moving Average.

    Computes linearly weighted moving average where more recent values have higher weights.
    Weight for position i from end is: (i + 1) / sum(1..period).

    Args:
        period: Window size for the weighted average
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
            name=f"WMA_{self.period}",
            indicator_type=IndicatorType.TREND,
            params={"period": self.period, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"wma_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        if self.period > 10000:
            errors.append(f"Period is unreasonably large: {self.period}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        """
        WMA doesn't have native engine support, so we implement it using
        basic operations. This is less efficient but maintains backend-agnosticism.
        """
        from ..exceptions import IndicatorComputationError

        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.period:
            raise InsufficientDataError(
                f"WMA requires at least {self.period} rows, got {data_len}"
            )

        try:
            # For WMA, we need to implement using NumPy since it's not a standard engine operation
            # Get the column as native array
            import numpy as np

            # Get column - this will be backend-specific format
            col = engine.get_column(data, self.field)

            # Convert to numpy for computation
            values = np.asarray(col)

            # Compute WMA
            weights = np.arange(1, self.period + 1)
            weights_sum = weights.sum()

            result = np.full(len(values), np.nan, dtype=np.float64)
            for i in range(self.period - 1, len(values)):
                window = values[i - self.period + 1:i + 1]
                result[i] = np.dot(window, weights) / weights_sum

            return result

        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute WMA: {str(e)}"
            ) from e


class DEMA(Indicator):
    """
    Double Exponential Moving Average.

    DEMA = 2 * EMA(period) - EMA(EMA(period))

    This is more responsive to price changes than a simple EMA.

    Args:
        period: Span for the EMA calculation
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
            name=f"DEMA_{self.period}",
            indicator_type=IndicatorType.TREND,
            params={"period": self.period, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"dema_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        if self.period > 10000:
            errors.append(f"Period is unreasonably large: {self.period}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        from ..exceptions import IndicatorComputationError

        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data (needs 2x period for EMA of EMA)
        data_len = engine.get_length(data)
        if data_len < self.period * 2:
            raise InsufficientDataError(
                f"DEMA requires at least {self.period * 2} rows, got {data_len}"
            )

        try:
            # Compute EMA
            ema1 = engine.ewm_mean(data, self.field, self.period)

            # Add EMA as temporary column
            data_with_ema = engine.add_column(data, "_temp_ema", ema1)

            # Compute EMA of EMA
            ema2 = engine.ewm_mean(data_with_ema, "_temp_ema", self.period)

            # Compute DEMA: 2 * EMA - EMA(EMA)
            ema1_times_2 = engine.multiply_scalar(data, self.field, 2.0)

            # We need to convert ema1 and ema2 to columns
            # This is a bit tricky - we'll add them as temp columns
            data_temp = engine.add_column(data, "_ema1", ema1)
            data_temp = engine.add_column(data_temp, "_ema2", ema2)

            # Now compute: 2 * ema1 - ema2
            ema1_doubled = engine.multiply_scalar(data_temp, "_ema1", 2.0)
            data_temp = engine.add_column(data_temp, "_ema1_doubled", ema1_doubled)

            result = engine.subtract_columns(data_temp, "_ema1_doubled", "_ema2")

            return result

        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute DEMA: {str(e)}"
            ) from e


class MACDLine(Indicator):
    """
    MACD Line.

    MACD = EMA(fast_period) - EMA(slow_period)

    Args:
        fast_period: Period for fast EMA (default: 12)
        slow_period: Period for slow EMA (default: 26)
        field: Input column name (default: 'close')
    """

    def __init__(self, fast_period: int = 12, slow_period: int = 26, field: str = 'close'):
        if fast_period <= 0 or slow_period <= 0:
            raise IndicatorValidationError(
                "Periods must be positive"
            )
        if fast_period >= slow_period:
            raise IndicatorValidationError(
                f"Fast period ({fast_period}) must be less than slow period ({slow_period})"
            )
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.field = field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"MACD_{self.fast_period}_{self.slow_period}",
            indicator_type=IndicatorType.TREND,
            params={
                "fast_period": self.fast_period,
                "slow_period": self.slow_period,
                "field": self.field
            },
            input_fields=[self.field],
            output_fields=[f"macd_{self.fast_period}_{self.slow_period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.fast_period <= 0:
            errors.append(f"Fast period must be positive, got {self.fast_period}")
        if self.slow_period <= 0:
            errors.append(f"Slow period must be positive, got {self.slow_period}")
        if self.fast_period >= self.slow_period:
            errors.append(
                f"Fast period ({self.fast_period}) must be less than slow period ({self.slow_period})"
            )
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.slow_period:
            raise InsufficientDataError(
                f"MACD requires at least {self.slow_period} rows, got {data_len}"
            )

        # Compute fast and slow EMAs
        ema_fast = engine.ewm_mean(data, self.field, self.fast_period)
        ema_slow = engine.ewm_mean(data, self.field, self.slow_period)

        # Add as temporary columns and compute difference
        data_temp = engine.add_column(data, "_ema_fast", ema_fast)
        data_temp = engine.add_column(data_temp, "_ema_slow", ema_slow)

        return engine.subtract_columns(data_temp, "_ema_fast", "_ema_slow")


class MACDSignal(Indicator):
    """
    MACD Signal Line.

    Signal = EMA(MACD, signal_period)

    Requires MACD line to be already computed.

    Args:
        macd_field: Column containing MACD line values
        signal_period: Period for signal EMA (default: 9)
    """

    def __init__(self, macd_field: str, signal_period: int = 9):
        if signal_period <= 0:
            raise IndicatorValidationError(
                f"Signal period must be positive, got {signal_period}"
            )
        self.macd_field = macd_field
        self.signal_period = signal_period

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"MACD_Signal_{self.signal_period}",
            indicator_type=IndicatorType.TREND,
            params={
                "macd_field": self.macd_field,
                "signal_period": self.signal_period
            },
            input_fields=[self.macd_field],
            output_fields=[f"macd_signal_{self.signal_period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.signal_period <= 0:
            errors.append(f"Signal period must be positive, got {self.signal_period}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate MACD field exists
        engine.validate_fields(data, [self.macd_field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.signal_period:
            raise InsufficientDataError(
                f"MACD Signal requires at least {self.signal_period} rows, got {data_len}"
            )

        # Compute EMA of MACD line
        return engine.ewm_mean(data, self.macd_field, self.signal_period)


class MACDHistogram(Indicator):
    """
    MACD Histogram.

    Histogram = MACD Line - Signal Line

    Requires both MACD line and signal line to be already computed.

    Args:
        macd_field: Column containing MACD line values
        signal_field: Column containing signal line values
    """

    def __init__(self, macd_field: str, signal_field: str):
        self.macd_field = macd_field
        self.signal_field = signal_field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name="MACD_Histogram",
            indicator_type=IndicatorType.TREND,
            params={
                "macd_field": self.macd_field,
                "signal_field": self.signal_field
            },
            input_fields=[self.macd_field, self.signal_field],
            output_fields=["macd_histogram"]
        )

    def validate_params(self) -> List[str]:
        # No parameters to validate
        return []

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate fields exist
        engine.validate_fields(data, [self.macd_field, self.signal_field])

        # Compute histogram as difference
        return engine.subtract_columns(data, self.macd_field, self.signal_field)
