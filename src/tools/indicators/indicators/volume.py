"""
Volume indicators for analyzing trading volume.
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


class OBV(Indicator):
    """
    On-Balance Volume.

    OBV accumulates volume on up days and subtracts volume on down days:
    - If close > prev_close: OBV = OBV_prev + volume
    - If close < prev_close: OBV = OBV_prev - volume
    - If close == prev_close: OBV = OBV_prev

    Args:
        close_field: Close price column (default: 'close')
        volume_field: Volume column (default: 'volume')
    """

    def __init__(self, close_field: str = 'close', volume_field: str = 'volume'):
        self.close_field = close_field
        self.volume_field = volume_field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name="OBV",
            indicator_type=IndicatorType.VOLUME,
            params={"close_field": self.close_field, "volume_field": self.volume_field},
            input_fields=[self.close_field, self.volume_field],
            output_fields=["obv"]
        )

    def validate_params(self) -> List[str]:
        # No parameters to validate
        return []

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate fields exist
        engine.validate_fields(data, [self.close_field, self.volume_field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < 2:
            raise InsufficientDataError(
                f"OBV requires at least 2 rows, got {data_len}"
            )

        try:
            # Get close prices and volume
            close_values = engine.get_column(data, self.close_field)
            volume_values = engine.get_column(data, self.volume_field)

            # Convert to numpy for computation
            close_np = np.asarray(close_values)
            volume_np = np.asarray(volume_values)

            # Compute price changes
            price_diff = np.diff(close_np, prepend=0)

            # Determine volume direction
            # +volume on up days, -volume on down days, 0 on unchanged days
            volume_signed = np.where(price_diff > 0, volume_np,
                                    np.where(price_diff < 0, -volume_np, 0))

            # Compute cumulative sum
            obv = np.cumsum(volume_signed)

            return obv

        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute OBV: {str(e)}"
            ) from e


class VolumeZScore(Indicator):
    """
    Z-Score of Volume.

    Measures how many standard deviations current volume is from the mean.

    Args:
        period: Window for mean and std calculation
        volume_field: Volume column (default: 'volume')
        use_log: Whether to use log(volume) (default: True)
    """

    def __init__(self, period: int, volume_field: str = 'volume', use_log: bool = True):
        if period <= 0:
            raise IndicatorValidationError(
                f"Period must be positive, got {period}"
            )
        self.period = period
        self.volume_field = volume_field
        self.use_log = use_log

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"VolumeZScore_{self.period}",
            indicator_type=IndicatorType.VOLUME,
            params={
                "period": self.period,
                "volume_field": self.volume_field,
                "use_log": self.use_log
            },
            input_fields=[self.volume_field],
            output_fields=[f"volume_zscore_{self.period}"]
        )

    def validate_params(self) -> List[str]:
        errors = []
        if self.period <= 0:
            errors.append(f"Period must be positive, got {self.period}")
        return errors

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        # Validate field exists
        engine.validate_fields(data, [self.volume_field])

        # Check sufficient data
        data_len = engine.get_length(data)
        if data_len < self.period:
            raise InsufficientDataError(
                f"VolumeZScore requires at least {self.period} rows, got {data_len}"
            )

        try:
            if self.use_log:
                # Get volume values
                volume_values = engine.get_column(data, self.volume_field)

                # Convert to numpy for log computation
                volume_np = np.asarray(volume_values)

                # Check for non-positive volume (can't take log)
                if np.any(volume_np <= 0):
                    raise IndicatorComputationError(
                        "Cannot compute log(volume): volume values must be positive"
                    )

                # Compute log volume
                log_volume = np.log(volume_np)

                # Add as temporary column
                data_temp = engine.add_column(data, "_log_volume", log_volume)

                # Compute z-score of log volume
                return engine.zscore(data_temp, "_log_volume", self.period)

            else:
                # Compute z-score of volume directly
                return engine.zscore(data, self.volume_field, self.period)

        except IndicatorComputationError:
            raise
        except Exception as e:
            raise IndicatorComputationError(
                f"Failed to compute VolumeZScore: {str(e)}"
            ) from e
