"""
Polars-based implementation of the sampling engine.
"""
from typing import Any, Dict, List, Optional
import polars as pl

from .base import SamplingEngine
from ..exceptions import (
    MissingFieldError,
    InsufficientDataError,
    SamplingComputationError,
    SamplingValidationError,
    EngineCompatibilityError,
)


class PolarsSamplingEngine(SamplingEngine):
    """
    Polars-native implementation of sampling operations.

    All operations use polars native methods for optimal performance.
    """

    @staticmethod
    def _convert_freq_to_polars(freq: str) -> str:
        """
        Convert pandas-style frequency string to polars format.

        Pandas uses uppercase (D, H, W, T), Polars uses lowercase (d, h, w, m).

        Args:
            freq: Pandas-style frequency (e.g., '5D', '1H', '30T')

        Returns:
            Polars-style frequency (e.g., '5d', '1h', '30m')
        """
        import re

        # Match number and unit
        match = re.match(r'(\d+)([A-Za-z]+)', freq)
        if not match:
            return freq.lower()

        amount = match.group(1)
        unit = match.group(2)

        # Convert pandas units to polars units
        unit_map = {
            'D': 'd',      # days
            'H': 'h',      # hours
            'W': 'w',      # weeks
            'T': 'm',      # minutes (T is pandas shorthand)
            'Min': 'm',    # minutes
            'S': 's',      # seconds
            'MS': 'ms',    # milliseconds
            'US': 'us',    # microseconds
            'NS': 'ns',    # nanoseconds
            'M': 'mo',     # months (M is ambiguous, using 'mo' for polars)
            'Y': 'y',      # years
            'Q': 'q',      # quarters
        }

        # Convert unit
        polars_unit = unit_map.get(unit, unit.lower())

        return f'{amount}{polars_unit}'

    # ===== Data Validation =====

    def get_length(self, data: pl.DataFrame) -> int:
        """Get number of rows in DataFrame."""
        if not isinstance(data, pl.DataFrame):
            raise EngineCompatibilityError(
                f"Expected polars DataFrame, got {type(data).__name__}"
            )
        return len(data)

    def validate_fields(self, data: pl.DataFrame, fields: List[str]) -> None:
        """Validate that all required fields exist in the DataFrame."""
        if not isinstance(data, pl.DataFrame):
            raise EngineCompatibilityError(
                f"Expected polars DataFrame, got {type(data).__name__}"
            )

        missing_fields = [f for f in fields if f not in data.columns]
        if missing_fields:
            raise MissingFieldError(
                f"Missing required fields: {missing_fields}. "
                f"Available fields: {list(data.columns)}"
            )

    def get_column(self, data: pl.DataFrame, field: str) -> pl.Series:
        """Extract a single column from the DataFrame."""
        if field not in data.columns:
            raise MissingFieldError(
                f"Field '{field}' not found. Available fields: {list(data.columns)}"
            )
        return data[field]

    # ===== Information-Driven Bars =====

    def accumulate_information_bars(
        self,
        data: pl.DataFrame,
        price_field: str,
        volume_field: str,
        threshold: float,
        bar_type: str,
    ) -> pl.DataFrame:
        """
        Create information-driven bars by accumulating until threshold is reached.
        """
        # Validate inputs
        self.validate_fields(data, [price_field, volume_field])

        if len(data) == 0:
            raise InsufficientDataError("Cannot create bars from empty data")

        if threshold <= 0:
            raise SamplingValidationError("Threshold must be positive")

        # Ensure data is sorted by time if timestamp exists
        if 'timestamp' in data.columns:
            data = data.sort('timestamp')

        # Compute the metric to accumulate based on bar type
        if bar_type == 'dollar_volume':
            data = data.with_columns(
                (pl.col(price_field) * pl.col(volume_field)).alias('_metric')
            )
        elif bar_type == 'volume':
            data = data.with_columns(
                pl.col(volume_field).alias('_metric')
            )
        elif bar_type == 'tick':
            data = data.with_columns(
                pl.lit(1).alias('_metric')
            )
        else:
            raise SamplingValidationError(
                f"Unknown bar_type: {bar_type}. "
                f"Must be 'dollar_volume', 'volume', or 'tick'"
            )

        # Compute cumulative sum and assign bar IDs
        data = data.with_columns(
            pl.col('_metric').cum_sum().alias('_cumsum')
        ).with_columns(
            (pl.col('_cumsum') / threshold).cast(pl.Int64).alias('_bar_id')
        )

        # Extract bar_ids as a Series
        bar_ids = data['_bar_id']

        # Compute OHLCV for each bar
        result = self.compute_ohlcv(
            data=data,
            price_field=price_field,
            volume_field=volume_field,
            group_ids=bar_ids,
            timestamp_field='timestamp' if 'timestamp' in data.columns else None,
        )

        return result

    def compute_ohlcv(
        self,
        data: pl.DataFrame,
        price_field: str,
        volume_field: str,
        group_ids: pl.Series,
        timestamp_field: Optional[str] = None,
        additional_aggs: Optional[Dict[str, str]] = None,
    ) -> pl.DataFrame:
        """
        Compute OHLCV aggregation for grouped data.
        """
        # Validate required fields
        self.validate_fields(data, [price_field, volume_field])

        # Add group_ids to data for grouping
        data_with_groups = data.with_columns(group_ids.alias('_bar_id'))

        try:
            # Build aggregation expressions
            agg_exprs = [
                pl.col(price_field).first().alias('open'),
                pl.col(price_field).max().alias('high'),
                pl.col(price_field).min().alias('low'),
                pl.col(price_field).last().alias('close'),
                pl.col(volume_field).sum().alias('volume'),
            ]

            # Add timestamp aggregations if provided
            if timestamp_field and timestamp_field in data.columns:
                agg_exprs.extend([
                    pl.col(timestamp_field).first().alias('timestamp_open'),
                    pl.col(timestamp_field).last().alias('timestamp_close'),
                ])

            # Add additional aggregations if provided
            if additional_aggs:
                for field, agg_method in additional_aggs.items():
                    if field in data.columns:
                        if agg_method == 'first':
                            agg_exprs.append(pl.col(field).first().alias(f'{field}_{agg_method}'))
                        elif agg_method == 'last':
                            agg_exprs.append(pl.col(field).last().alias(f'{field}_{agg_method}'))
                        elif agg_method == 'sum':
                            agg_exprs.append(pl.col(field).sum().alias(f'{field}_{agg_method}'))
                        elif agg_method == 'mean':
                            agg_exprs.append(pl.col(field).mean().alias(f'{field}_{agg_method}'))
                        elif agg_method == 'std':
                            agg_exprs.append(pl.col(field).std().alias(f'{field}_{agg_method}'))

            # Group and aggregate
            grouped = data_with_groups.group_by('_bar_id').agg(agg_exprs)

            # Rename bar_id column
            grouped = grouped.rename({'_bar_id': 'bar_id'})

            return grouped

        except Exception as e:
            raise SamplingComputationError(f"Failed to compute OHLCV: {str(e)}")

    # ===== Time-Based Resampling =====

    def resample_time_based(
        self,
        data: pl.DataFrame,
        timestamp_field: str,
        frequency: str,
        aggregation_map: Dict[str, str],
    ) -> pl.DataFrame:
        """
        Resample data to a fixed time frequency using polars group_by_dynamic.
        """
        # Validate timestamp field
        self.validate_fields(data, [timestamp_field])

        # Validate all fields in aggregation map exist
        self.validate_fields(data, list(aggregation_map.keys()))

        try:
            # Ensure data is sorted by timestamp
            data = data.sort(timestamp_field)

            # Convert frequency to polars format
            polars_frequency = self._convert_freq_to_polars(frequency)

            # Build aggregation expressions
            agg_exprs = []
            for field, method in aggregation_map.items():
                if method == 'first':
                    agg_exprs.append(pl.col(field).first().alias(field))
                elif method == 'last':
                    agg_exprs.append(pl.col(field).last().alias(field))
                elif method == 'sum':
                    agg_exprs.append(pl.col(field).sum().alias(field))
                elif method == 'mean':
                    agg_exprs.append(pl.col(field).mean().alias(field))
                elif method == 'min':
                    agg_exprs.append(pl.col(field).min().alias(field))
                elif method == 'max':
                    agg_exprs.append(pl.col(field).max().alias(field))
                elif method == 'std':
                    agg_exprs.append(pl.col(field).std().alias(field))
                elif method == 'count':
                    agg_exprs.append(pl.col(field).count().alias(field))
                elif method == 'median':
                    agg_exprs.append(pl.col(field).median().alias(field))
                else:
                    raise SamplingValidationError(
                        f"Unsupported aggregation method: {method}"
                    )

            # Perform resampling using group_by_dynamic with polars frequency
            resampled = data.group_by_dynamic(
                index_column=timestamp_field,
                every=polars_frequency,
            ).agg(agg_exprs)

            return resampled

        except Exception as e:
            raise SamplingComputationError(
                f"Failed to resample data: {str(e)}"
            )

    def aggregate_grouped(
        self,
        data: pl.DataFrame,
        group_field: str,
        aggregation_map: Dict[str, str],
    ) -> pl.DataFrame:
        """
        Aggregate data by groups using specified methods.
        """
        # Validate group field
        self.validate_fields(data, [group_field])

        # Validate all fields in aggregation map exist
        self.validate_fields(data, list(aggregation_map.keys()))

        try:
            # Build aggregation expressions
            agg_exprs = []
            for field, method in aggregation_map.items():
                if method == 'first':
                    agg_exprs.append(pl.col(field).first().alias(field))
                elif method == 'last':
                    agg_exprs.append(pl.col(field).last().alias(field))
                elif method == 'sum':
                    agg_exprs.append(pl.col(field).sum().alias(field))
                elif method == 'mean':
                    agg_exprs.append(pl.col(field).mean().alias(field))
                elif method == 'std':
                    agg_exprs.append(pl.col(field).std().alias(field))
                else:
                    raise SamplingValidationError(
                        f"Unsupported aggregation method: {method}"
                    )

            # Perform groupby aggregation
            grouped = data.group_by(group_field).agg(agg_exprs)

            return grouped

        except Exception as e:
            raise SamplingComputationError(
                f"Failed to aggregate grouped data: {str(e)}"
            )

    # ===== Aggregation Functions =====

    def aggregate_first(self, data: pl.DataFrame, field: str, groups: pl.Series) -> pl.Series:
        """Get first value in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.with_columns(groups.alias('_group'))
        return data_with_groups.group_by('_group').agg(pl.col(field).first())['first']

    def aggregate_last(self, data: pl.DataFrame, field: str, groups: pl.Series) -> pl.Series:
        """Get last value in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.with_columns(groups.alias('_group'))
        return data_with_groups.group_by('_group').agg(pl.col(field).last())['last']

    def aggregate_max(self, data: pl.DataFrame, field: str, groups: pl.Series) -> pl.Series:
        """Get maximum value in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.with_columns(groups.alias('_group'))
        return data_with_groups.group_by('_group').agg(pl.col(field).max())['max']

    def aggregate_min(self, data: pl.DataFrame, field: str, groups: pl.Series) -> pl.Series:
        """Get minimum value in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.with_columns(groups.alias('_group'))
        return data_with_groups.group_by('_group').agg(pl.col(field).min())['min']

    def aggregate_sum(self, data: pl.DataFrame, field: str, groups: pl.Series) -> pl.Series:
        """Get sum of values in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.with_columns(groups.alias('_group'))
        return data_with_groups.group_by('_group').agg(pl.col(field).sum())['sum']

    def aggregate_mean(self, data: pl.DataFrame, field: str, groups: pl.Series) -> pl.Series:
        """Get mean of values in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.with_columns(groups.alias('_group'))
        return data_with_groups.group_by('_group').agg(pl.col(field).mean())['mean']

    def aggregate_std(self, data: pl.DataFrame, field: str, groups: pl.Series) -> pl.Series:
        """Get standard deviation in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.with_columns(groups.alias('_group'))
        return data_with_groups.group_by('_group').agg(pl.col(field).std())['std']

    def aggregate_count(self, data: pl.DataFrame, field: str, groups: pl.Series) -> pl.Series:
        """Get count of values in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.with_columns(groups.alias('_group'))
        return data_with_groups.group_by('_group').agg(pl.col(field).count())['count']

    def aggregate_vwap(
        self,
        data: pl.DataFrame,
        price_field: str,
        volume_field: str,
        groups: pl.Series,
    ) -> pl.Series:
        """
        Compute volume-weighted average price for each group.
        """
        self.validate_fields(data, [price_field, volume_field])
        data_with_groups = data.with_columns(groups.alias('_group'))
        data_with_groups = data_with_groups.with_columns(
            (pl.col(price_field) * pl.col(volume_field)).alias('_pv')
        )

        grouped = data_with_groups.group_by('_group').agg([
            pl.col('_pv').sum().alias('_pv_sum'),
            pl.col(volume_field).sum().alias('_vol_sum'),
        ])

        return (grouped['_pv_sum'] / grouped['_vol_sum'])

    # ===== Utility Functions =====

    def add_column(self, data: pl.DataFrame, name: str, values: Any) -> pl.DataFrame:
        """Add a new column to the DataFrame."""
        if isinstance(values, pl.Series):
            return data.with_columns(values.alias(name))
        else:
            return data.with_columns(pl.lit(values).alias(name))

    def sort_by_field(self, data: pl.DataFrame, field: str, ascending: bool = True) -> pl.DataFrame:
        """Sort DataFrame by a field."""
        self.validate_fields(data, [field])
        return data.sort(field, descending=not ascending)

    def filter_rows(self, data: pl.DataFrame, mask: pl.Series) -> pl.DataFrame:
        """Filter rows using a boolean mask."""
        if not isinstance(mask, pl.Series):
            raise SamplingComputationError(
                f"Mask must be polars Series, got {type(mask)}"
            )
        return data.filter(mask)

    def compute_grouped_zscore(
        self,
        data: pl.DataFrame,
        fields: List[str],
        timestamp_field: str,
        lookback_window: str,
        grouping_freq: str,
        min_periods: Optional[int] = None,
    ) -> pl.DataFrame:
        """
        Compute z-scores using rolling historical window with no look-ahead bias.

        Polars-native implementation using efficient operations.
        """
        # Validate inputs
        self.validate_fields(data, [timestamp_field] + fields)

        try:
            # Make a copy to avoid modifying original
            result = data.clone()

            # Ensure timestamp is datetime
            result = result.with_columns(
                pl.col(timestamp_field).cast(pl.Datetime).alias(timestamp_field)
            )

            # Sort by timestamp
            result = result.sort(timestamp_field)

            # Convert frequency to polars format
            polars_grouping_freq = self._convert_freq_to_polars(grouping_freq)
            polars_lookback_window = self._convert_freq_to_polars(lookback_window)

            # Create group labels based on grouping_freq
            result = result.with_columns(
                pl.col(timestamp_field).dt.truncate(polars_grouping_freq).alias('_group')
            )

            # Get unique groups in order
            unique_groups = result.select('_group').unique().sort('_group')['_group'].to_list()

            # Parse lookback window to determine min periods if not specified
            if min_periods is None:
                import re
                match = re.match(r'(\d+)([A-Za-z]+)', lookback_window)
                if match:
                    min_periods = int(match.group(1))
                else:
                    min_periods = 1

            # Initialize z-score columns with null
            for field in fields:
                result = result.with_columns(
                    pl.lit(None).cast(pl.Float64).alias(f'{field}_zscore')
                )

            # Process each group
            for i, current_group in enumerate(unique_groups):
                # Calculate lookback start using converted frequency
                import re
                match = re.match(r'(\d+)([A-Za-z]+)', polars_lookback_window)
                if match:
                    amount = int(match.group(1))
                    unit = match.group(2).lower()  # Already converted to polars format

                    # Convert to timedelta using polars units
                    if unit == 'd':
                        lookback_start = current_group - pl.duration(days=amount)
                    elif unit == 'h':
                        lookback_start = current_group - pl.duration(hours=amount)
                    elif unit == 'w':
                        lookback_start = current_group - pl.duration(weeks=amount)
                    elif unit == 'm':
                        lookback_start = current_group - pl.duration(minutes=amount)
                    elif unit == 's':
                        lookback_start = current_group - pl.duration(seconds=amount)
                    elif unit == 'ms':
                        lookback_start = current_group - pl.duration(milliseconds=amount)
                    elif unit == 'us':
                        lookback_start = current_group - pl.duration(microseconds=amount)
                    else:
                        # Default to days
                        lookback_start = current_group - pl.duration(days=amount)
                else:
                    lookback_start = current_group - pl.duration(days=5)

                # Get historical data (everything before current group within window)
                historical_data = result.filter(
                    (pl.col('_group') >= lookback_start) &
                    (pl.col('_group') < current_group)
                )

                # Check if we have enough history
                num_hist_groups = historical_data.select('_group').n_unique()
                if num_hist_groups < min_periods:
                    # Not enough history - leave as null
                    continue

                # Compute mean and std from historical data
                for field in fields:
                    if len(historical_data) > 0:
                        hist_mean = historical_data[field].mean()
                        hist_std = historical_data[field].std()

                        # Apply z-score to all rows in current group
                        if hist_std is not None and hist_std > 0:
                            # Update z-score for current group
                            result = result.with_columns(
                                pl.when(pl.col('_group') == current_group)
                                .then((pl.col(field) - hist_mean) / hist_std)
                                .otherwise(pl.col(f'{field}_zscore'))
                                .alias(f'{field}_zscore')
                            )
                        else:
                            # If std is 0, set zscore to 0 (no variation)
                            result = result.with_columns(
                                pl.when(pl.col('_group') == current_group)
                                .then(0.0)
                                .otherwise(pl.col(f'{field}_zscore'))
                                .alias(f'{field}_zscore')
                            )

            # Drop temporary group column
            result = result.drop('_group')

            return result

        except Exception as e:
            raise SamplingComputationError(
                f"Failed to compute grouped z-scores: {str(e)}"
            )
