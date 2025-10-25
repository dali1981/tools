"""
Time-based aggregation sampler.

This provides flexible time-based resampling with custom aggregation functions,
useful for computing daily statistics, downsampling to lower frequencies, etc.
"""
from typing import Any, Dict, List

from ..core.base import Sampler, SamplerSpec
from ..core.types import SamplerType, AggregationMethod
from ..engines.base import SamplingEngine
from ..exceptions import SamplingValidationError


class TimeAggregator(Sampler):
    """
    Flexible time-based aggregation sampler.

    Resamples data to a fixed time frequency with custom aggregation functions
    for each field. This is useful for:
    - Computing daily statistics (mean, std) for z-scores
    - Downsampling from high frequency to lower frequency
    - Creating custom time-based features

    Args:
        frequency: Time frequency string (pandas/polars format)
                  Examples: '1D' (daily), '1H' (hourly), '15T' (15 minutes)
        aggregation_map: Dict mapping field names to aggregation methods
                        Example: {'close': 'last', 'volume': 'sum', 'returns': 'std'}
        timestamp_field: Name of timestamp column (default: 'timestamp')

    Example:
        # Compute daily statistics
        sampler = TimeAggregator(
            frequency='1D',
            aggregation_map={
                'close': 'last',
                'volume': 'sum',
                'returns': 'mean',
                'returns_std': 'std',
            }
        )
        daily_stats = executor.sample(sampler, intraday_data)

        # Downsample to hourly bars
        sampler = TimeAggregator(
            frequency='1H',
            aggregation_map={
                'open': 'first',
                'high': 'max',
                'low': 'min',
                'close': 'last',
                'volume': 'sum',
            }
        )
        hourly_bars = executor.sample(sampler, minute_bars)
    """

    # Valid aggregation methods
    VALID_METHODS = {
        'first', 'last', 'sum', 'mean', 'min', 'max',
        'std', 'count', 'median', 'vwap'
    }

    def __init__(
        self,
        frequency: str,
        aggregation_map: Dict[str, str],
        timestamp_field: str = 'timestamp',
    ):
        self.frequency = frequency
        self.aggregation_map = aggregation_map
        self.timestamp_field = timestamp_field

        # Validate parameters on initialization
        errors = self.validate_params()
        if errors:
            raise SamplingValidationError(
                f"Invalid parameters for TimeAggregator: {'; '.join(errors)}"
            )

    @property
    def spec(self) -> SamplerSpec:
        """Return the specification for this sampler."""
        return SamplerSpec(
            name=f"TimeAggregator_{self.frequency}",
            sampler_type=SamplerType.TIME_BASED,
            params={
                "frequency": self.frequency,
                "aggregation_map": self.aggregation_map,
                "timestamp_field": self.timestamp_field,
            },
            required_fields=[self.timestamp_field] + list(self.aggregation_map.keys()),
            output_fields=[self.timestamp_field] + list(self.aggregation_map.keys()),
            aggregation_map=self.aggregation_map,
        )

    def validate_params(self) -> List[str]:
        """Validate sampler parameters."""
        errors = []

        if not self.frequency:
            errors.append("Frequency cannot be empty")

        if not self.aggregation_map:
            errors.append("Aggregation map cannot be empty")

        # Validate aggregation methods
        for field, method in self.aggregation_map.items():
            if method not in self.VALID_METHODS:
                errors.append(
                    f"Invalid aggregation method '{method}' for field '{field}'. "
                    f"Valid methods: {sorted(self.VALID_METHODS)}"
                )

        if not self.timestamp_field:
            errors.append("Timestamp field cannot be empty")

        return errors

    def apply(self, data: Any, engine: SamplingEngine) -> Any:
        """
        Apply time-based resampling using the provided engine.

        Args:
            data: Input data with timestamps
            engine: SamplingEngine to use for computation

        Returns:
            Resampled data at the specified frequency
        """
        # Validate required fields exist
        required_fields = [self.timestamp_field] + list(self.aggregation_map.keys())
        engine.validate_fields(data, required_fields)

        # Check for sufficient data
        if engine.get_length(data) == 0:
            from ..exceptions import InsufficientDataError
            raise InsufficientDataError("Cannot apply sampler to empty data")

        # Delegate to engine for backend-specific implementation
        return engine.resample_time_based(
            data=data,
            timestamp_field=self.timestamp_field,
            frequency=self.frequency,
            aggregation_map=self.aggregation_map,
        )


class GroupedAggregator(Sampler):
    """
    Flexible grouped aggregation sampler.

    Aggregates data by groups (e.g., by date, by symbol) with custom
    aggregation functions. This is similar to TimeAggregator but works
    with any grouping field, not just timestamps.

    Args:
        group_field: Name of field to group by
        aggregation_map: Dict mapping field names to aggregation methods
                        Example: {'close': 'last', 'volume': 'sum', 'returns': 'std'}

    Example:
        # Compute statistics per symbol
        sampler = GroupedAggregator(
            group_field='symbol',
            aggregation_map={
                'returns': 'mean',
                'returns_std': 'std',
                'volume': 'sum',
            }
        )
        symbol_stats = executor.sample(sampler, multi_symbol_data)

        # Compute daily statistics using date as group
        sampler = GroupedAggregator(
            group_field='date',
            aggregation_map={
                'returns': 'std',
                'volume': 'mean',
            }
        )
        daily_stats = executor.sample(sampler, data_with_dates)
    """

    # Valid aggregation methods
    VALID_METHODS = {
        'first', 'last', 'sum', 'mean', 'min', 'max',
        'std', 'count', 'median', 'vwap'
    }

    def __init__(
        self,
        group_field: str,
        aggregation_map: Dict[str, str],
    ):
        self.group_field = group_field
        self.aggregation_map = aggregation_map

        # Validate parameters on initialization
        errors = self.validate_params()
        if errors:
            raise SamplingValidationError(
                f"Invalid parameters for GroupedAggregator: {'; '.join(errors)}"
            )

    @property
    def spec(self) -> SamplerSpec:
        """Return the specification for this sampler."""
        return SamplerSpec(
            name=f"GroupedAggregator_{self.group_field}",
            sampler_type=SamplerType.TIME_BASED,  # Using TIME_BASED as it's similar
            params={
                "group_field": self.group_field,
                "aggregation_map": self.aggregation_map,
            },
            required_fields=[self.group_field] + list(self.aggregation_map.keys()),
            output_fields=[self.group_field] + list(self.aggregation_map.keys()),
            aggregation_map=self.aggregation_map,
        )

    def validate_params(self) -> List[str]:
        """Validate sampler parameters."""
        errors = []

        if not self.group_field:
            errors.append("Group field cannot be empty")

        if not self.aggregation_map:
            errors.append("Aggregation map cannot be empty")

        # Validate aggregation methods
        for field, method in self.aggregation_map.items():
            if method not in self.VALID_METHODS:
                errors.append(
                    f"Invalid aggregation method '{method}' for field '{field}'. "
                    f"Valid methods: {sorted(self.VALID_METHODS)}"
                )

        return errors

    def apply(self, data: Any, engine: SamplingEngine) -> Any:
        """
        Apply grouped aggregation using the provided engine.

        Args:
            data: Input data with group field
            engine: SamplingEngine to use for computation

        Returns:
            Aggregated data by groups
        """
        # Validate required fields exist
        required_fields = [self.group_field] + list(self.aggregation_map.keys())
        engine.validate_fields(data, required_fields)

        # Check for sufficient data
        if engine.get_length(data) == 0:
            from ..exceptions import InsufficientDataError
            raise InsufficientDataError("Cannot apply sampler to empty data")

        # Delegate to engine for backend-specific implementation
        return engine.aggregate_grouped(
            data=data,
            group_field=self.group_field,
            aggregation_map=self.aggregation_map,
        )


class GroupedZScore(Sampler):
    """
    Compute z-scores using rolling historical window with no look-ahead bias.

    This sampler normalizes values using statistics computed from a lookback window
    of historical data. All bars within a grouping period (e.g., a day) share the
    same normalization statistics, which are computed from previous periods only.

    Key features:
    - **No look-ahead bias**: Day N uses stats from days (N-window) to (N-1)
    - **Daily grouping**: All bars in a day use the same mean/std
    - **NaN handling**: Returns NaN for periods with insufficient history

    Args:
        fields: List of field names to normalize (e.g., ['rsi_14', 'macd_line'])
        lookback_window: Time window for computing stats (e.g., '5D', '30D')
        grouping_freq: Frequency for grouping (default: '1D' for daily)
        timestamp_field: Name of timestamp column (default: 'timestamp')
        min_periods: Minimum periods required (defaults to None, uses full window)

    Example:
        # Normalize RSI using last 5 days of data
        zscore_sampler = GroupedZScore(
            fields=['rsi_14', 'macd_line'],
            lookback_window='5D',
            grouping_freq='1D',
        )
        normalized = executor.apply(zscore_sampler, bars_with_indicators)
        # Output includes: rsi_14_zscore, macd_line_zscore columns

        # Compare 5-day vs 30-day lookback
        zscore_5d = GroupedZScore(fields=['returns'], lookback_window='5D')
        zscore_30d = GroupedZScore(fields=['returns'], lookback_window='30D')
    """

    def __init__(
        self,
        fields: List[str],
        lookback_window: str,
        grouping_freq: str = '1D',
        timestamp_field: str = 'timestamp',
        min_periods: int = None,
    ):
        self.fields = fields
        self.lookback_window = lookback_window
        self.grouping_freq = grouping_freq
        self.timestamp_field = timestamp_field
        self.min_periods = min_periods

        # Validate parameters on initialization
        errors = self.validate_params()
        if errors:
            raise SamplingValidationError(
                f"Invalid parameters for GroupedZScore: {'; '.join(errors)}"
            )

    @property
    def spec(self) -> SamplerSpec:
        """Return the specification for this sampler."""
        # Output fields are original fields + _zscore suffix
        output_fields = self.fields + [f"{field}_zscore" for field in self.fields]

        return SamplerSpec(
            name=f"GroupedZScore_{self.lookback_window}_{self.grouping_freq}",
            sampler_type=SamplerType.TIME_BASED,
            params={
                "fields": self.fields,
                "lookback_window": self.lookback_window,
                "grouping_freq": self.grouping_freq,
                "timestamp_field": self.timestamp_field,
                "min_periods": self.min_periods,
            },
            required_fields=[self.timestamp_field] + self.fields,
            output_fields=output_fields,
            aggregation_map={field: "zscore" for field in self.fields},
        )

    def validate_params(self) -> List[str]:
        """Validate sampler parameters."""
        errors = []

        if not self.fields:
            errors.append("Fields list cannot be empty")

        if not self.lookback_window:
            errors.append("Lookback window cannot be empty")

        if not self.grouping_freq:
            errors.append("Grouping frequency cannot be empty")

        if not self.timestamp_field:
            errors.append("Timestamp field cannot be empty")

        if self.min_periods is not None and self.min_periods <= 0:
            errors.append("min_periods must be positive if specified")

        return errors

    def apply(self, data: Any, engine: SamplingEngine) -> Any:
        """
        Apply z-score normalization using the provided engine.

        Args:
            data: Input data with timestamps and fields to normalize
            engine: SamplingEngine to use for computation

        Returns:
            Data with {field}_zscore columns added
        """
        # Validate required fields exist
        required_fields = [self.timestamp_field] + self.fields
        engine.validate_fields(data, required_fields)

        # Check for sufficient data
        if engine.get_length(data) == 0:
            from ..exceptions import InsufficientDataError
            raise InsufficientDataError("Cannot apply sampler to empty data")

        # Delegate to engine for backend-specific implementation
        return engine.compute_grouped_zscore(
            data=data,
            fields=self.fields,
            timestamp_field=self.timestamp_field,
            lookback_window=self.lookback_window,
            grouping_freq=self.grouping_freq,
            min_periods=self.min_periods,
        )
