"""
Pandas-based implementation of the sampling engine.
"""
from typing import Any, Dict, List, Optional
import pandas as pd
import numpy as np

from .base import SamplingEngine
from ..exceptions import (
    MissingFieldError,
    InsufficientDataError,
    SamplingComputationError,
    SamplingValidationError,
    EngineCompatibilityError,
)


class PandasSamplingEngine(SamplingEngine):
    """
    Pandas-native implementation of sampling operations.

    All operations use pandas native methods for optimal performance.
    """

    # ===== Data Validation =====

    def get_length(self, data: pd.DataFrame) -> int:
        """Get number of rows in DataFrame."""
        if not isinstance(data, pd.DataFrame):
            raise EngineCompatibilityError(
                f"Expected pandas DataFrame, got {type(data).__name__}"
            )
        return len(data)

    def validate_fields(self, data: pd.DataFrame, fields: List[str]) -> None:
        """Validate that all required fields exist in the DataFrame."""
        if not isinstance(data, pd.DataFrame):
            raise EngineCompatibilityError(
                f"Expected pandas DataFrame, got {type(data).__name__}"
            )

        missing_fields = [f for f in fields if f not in data.columns]
        if missing_fields:
            raise MissingFieldError(
                f"Missing required fields: {missing_fields}. "
                f"Available fields: {list(data.columns)}"
            )

    def get_column(self, data: pd.DataFrame, field: str) -> pd.Series:
        """Extract a single column from the DataFrame."""
        if field not in data.columns:
            raise MissingFieldError(
                f"Field '{field}' not found. Available fields: {list(data.columns)}"
            )
        return data[field]

    # ===== Information-Driven Bars =====

    def accumulate_information_bars(
        self,
        data: pd.DataFrame,
        price_field: str,
        volume_field: str,
        threshold: float,
        bar_type: str,
    ) -> pd.DataFrame:
        """
        Create information-driven bars by accumulating until threshold is reached.

        For dollar volume bars: accumulate price * volume
        For volume bars: accumulate volume
        For tick bars: accumulate ticks (count)
        """
        # Validate inputs
        self.validate_fields(data, [price_field, volume_field])

        if len(data) == 0:
            raise InsufficientDataError("Cannot create bars from empty data")

        if threshold <= 0:
            raise SamplingValidationError("Threshold must be positive")

        # Ensure data is sorted by time if timestamp exists
        if 'timestamp' in data.columns:
            data = data.sort_values('timestamp').reset_index(drop=True)

        # Compute the metric to accumulate based on bar type
        if bar_type == 'dollar_volume':
            metric = data[price_field] * data[volume_field]
        elif bar_type == 'volume':
            metric = data[volume_field]
        elif bar_type == 'tick':
            metric = pd.Series(np.ones(len(data)), index=data.index)
        else:
            raise SamplingValidationError(
                f"Unknown bar_type: {bar_type}. "
                f"Must be 'dollar_volume', 'volume', or 'tick'"
            )

        # Compute cumulative sum
        cumsum = metric.cumsum()

        # Assign bar IDs based on threshold crossings
        # bar_id = floor(cumsum / threshold)
        bar_ids = (cumsum / threshold).astype(int)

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
        data: pd.DataFrame,
        price_field: str,
        volume_field: str,
        group_ids: pd.Series,
        timestamp_field: Optional[str] = None,
        additional_aggs: Optional[Dict[str, str]] = None,
    ) -> pd.DataFrame:
        """
        Compute OHLCV aggregation for grouped data.
        """
        # Validate required fields
        self.validate_fields(data, [price_field, volume_field])

        # Add group_ids to data for grouping
        data_with_groups = data.copy()
        data_with_groups['_bar_id'] = group_ids

        # Define OHLCV aggregations
        agg_dict = {
            price_field: ['first', 'max', 'min', 'last'],
            volume_field: 'sum',
        }

        # Add timestamp if provided
        if timestamp_field and timestamp_field in data.columns:
            agg_dict[timestamp_field] = ['first', 'last']

        # Add additional aggregations if provided
        if additional_aggs:
            for field, agg_method in additional_aggs.items():
                if field in data.columns:
                    agg_dict[field] = agg_method

        try:
            # Group and aggregate
            grouped = data_with_groups.groupby('_bar_id').agg(agg_dict)

            # Flatten multi-level column names
            grouped.columns = [
                f"{col[0]}_{col[1]}" if isinstance(col, tuple) else col
                for col in grouped.columns
            ]

            # Rename to standard OHLCV names
            rename_map = {
                f'{price_field}_first': 'open',
                f'{price_field}_max': 'high',
                f'{price_field}_min': 'low',
                f'{price_field}_last': 'close',
                f'{volume_field}_sum': 'volume',
            }

            if timestamp_field and timestamp_field in data.columns:
                rename_map[f'{timestamp_field}_first'] = 'timestamp_open'
                rename_map[f'{timestamp_field}_last'] = 'timestamp_close'

            grouped = grouped.rename(columns=rename_map)

            # Reset index to make bar_id a column
            grouped = grouped.reset_index()
            grouped = grouped.rename(columns={'_bar_id': 'bar_id'})

            return grouped

        except Exception as e:
            raise SamplingComputationError(f"Failed to compute OHLCV: {str(e)}")

    # ===== Time-Based Resampling =====

    def resample_time_based(
        self,
        data: pd.DataFrame,
        timestamp_field: str,
        frequency: str,
        aggregation_map: Dict[str, str],
    ) -> pd.DataFrame:
        """
        Resample data to a fixed time frequency using pandas resample.
        """
        # Validate timestamp field
        self.validate_fields(data, [timestamp_field])

        # Validate all fields in aggregation map exist
        self.validate_fields(data, list(aggregation_map.keys()))

        try:
            # Set timestamp as index for resampling
            data_indexed = data.set_index(timestamp_field)

            # Convert aggregation_map to pandas agg format
            # Handle special cases like 'first', 'last'
            agg_dict = {}
            for field, method in aggregation_map.items():
                if method in ['first', 'last', 'sum', 'mean', 'min', 'max', 'std', 'count', 'median']:
                    agg_dict[field] = method
                elif method == 'vwap':
                    # VWAP requires special handling - skip for now, handle separately
                    continue
                else:
                    raise SamplingValidationError(
                        f"Unsupported aggregation method: {method}"
                    )

            # Perform resampling
            resampled = data_indexed.resample(frequency).agg(agg_dict)

            # Reset index to make timestamp a column again
            resampled = resampled.reset_index()

            return resampled

        except Exception as e:
            raise SamplingComputationError(
                f"Failed to resample data: {str(e)}"
            )

    def aggregate_grouped(
        self,
        data: pd.DataFrame,
        group_field: str,
        aggregation_map: Dict[str, str],
    ) -> pd.DataFrame:
        """
        Aggregate data by groups using specified methods.
        """
        # Validate group field
        self.validate_fields(data, [group_field])

        # Validate all fields in aggregation map exist
        self.validate_fields(data, list(aggregation_map.keys()))

        try:
            # Perform groupby aggregation
            grouped = data.groupby(group_field).agg(aggregation_map)

            # Reset index
            grouped = grouped.reset_index()

            return grouped

        except Exception as e:
            raise SamplingComputationError(
                f"Failed to aggregate grouped data: {str(e)}"
            )

    # ===== Aggregation Functions =====

    def aggregate_first(self, data: pd.DataFrame, field: str, groups: pd.Series) -> pd.Series:
        """Get first value in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.copy()
        data_with_groups['_group'] = groups
        return data_with_groups.groupby('_group')[field].first()

    def aggregate_last(self, data: pd.DataFrame, field: str, groups: pd.Series) -> pd.Series:
        """Get last value in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.copy()
        data_with_groups['_group'] = groups
        return data_with_groups.groupby('_group')[field].last()

    def aggregate_max(self, data: pd.DataFrame, field: str, groups: pd.Series) -> pd.Series:
        """Get maximum value in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.copy()
        data_with_groups['_group'] = groups
        return data_with_groups.groupby('_group')[field].max()

    def aggregate_min(self, data: pd.DataFrame, field: str, groups: pd.Series) -> pd.Series:
        """Get minimum value in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.copy()
        data_with_groups['_group'] = groups
        return data_with_groups.groupby('_group')[field].min()

    def aggregate_sum(self, data: pd.DataFrame, field: str, groups: pd.Series) -> pd.Series:
        """Get sum of values in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.copy()
        data_with_groups['_group'] = groups
        return data_with_groups.groupby('_group')[field].sum()

    def aggregate_mean(self, data: pd.DataFrame, field: str, groups: pd.Series) -> pd.Series:
        """Get mean of values in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.copy()
        data_with_groups['_group'] = groups
        return data_with_groups.groupby('_group')[field].mean()

    def aggregate_std(self, data: pd.DataFrame, field: str, groups: pd.Series) -> pd.Series:
        """Get standard deviation in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.copy()
        data_with_groups['_group'] = groups
        return data_with_groups.groupby('_group')[field].std()

    def aggregate_count(self, data: pd.DataFrame, field: str, groups: pd.Series) -> pd.Series:
        """Get count of values in each group."""
        self.validate_fields(data, [field])
        data_with_groups = data.copy()
        data_with_groups['_group'] = groups
        return data_with_groups.groupby('_group')[field].count()

    def aggregate_vwap(
        self,
        data: pd.DataFrame,
        price_field: str,
        volume_field: str,
        groups: pd.Series,
    ) -> pd.Series:
        """
        Compute volume-weighted average price for each group.
        VWAP = sum(price * volume) / sum(volume)
        """
        self.validate_fields(data, [price_field, volume_field])
        data_with_groups = data.copy()
        data_with_groups['_group'] = groups
        data_with_groups['_pv'] = data[price_field] * data[volume_field]

        grouped = data_with_groups.groupby('_group').agg({
            '_pv': 'sum',
            volume_field: 'sum',
        })

        return grouped['_pv'] / grouped[volume_field]

    # ===== Utility Functions =====

    def add_column(self, data: pd.DataFrame, name: str, values: Any) -> pd.DataFrame:
        """Add a new column to the DataFrame."""
        result = data.copy()
        result[name] = values
        return result

    def sort_by_field(self, data: pd.DataFrame, field: str, ascending: bool = True) -> pd.DataFrame:
        """Sort DataFrame by a field."""
        self.validate_fields(data, [field])
        return data.sort_values(field, ascending=ascending).reset_index(drop=True)

    def filter_rows(self, data: pd.DataFrame, mask: pd.Series) -> pd.DataFrame:
        """Filter rows using a boolean mask."""
        if not isinstance(mask, (pd.Series, pd.Index, np.ndarray)):
            raise SamplingComputationError(
                f"Mask must be pandas Series or numpy array, got {type(mask)}"
            )
        return data[mask].reset_index(drop=True)

    def compute_grouped_zscore(
        self,
        data: pd.DataFrame,
        fields: List[str],
        timestamp_field: str,
        lookback_window: str,
        grouping_freq: str,
        min_periods: Optional[int] = None,
    ) -> pd.DataFrame:
        """
        Compute z-scores using rolling historical window with no look-ahead bias.

        Implementation:
        1. Create group labels (e.g., date) for each row
        2. For each unique group:
           - Extract historical data from lookback window
           - Compute mean/std from history
           - Apply to all rows in current group
        3. Return NaN for insufficient history
        """
        # Validate inputs
        self.validate_fields(data, [timestamp_field] + fields)

        try:
            # Make a copy to avoid modifying original
            result = data.copy()

            # Ensure timestamp is datetime
            result[timestamp_field] = pd.to_datetime(result[timestamp_field])

            # Sort by timestamp
            result = result.sort_values(timestamp_field).reset_index(drop=True)

            # Create group labels based on grouping_freq
            result['_group'] = result[timestamp_field].dt.floor(grouping_freq)

            # Get unique groups in order
            unique_groups = result['_group'].unique()
            unique_groups = pd.Series(unique_groups).sort_values().values

            # Parse lookback window to determine min periods if not specified
            if min_periods is None:
                # Extract number from window string (e.g., '5D' -> 5)
                import re
                match = re.match(r'(\d+)([A-Za-z]+)', lookback_window)
                if match:
                    min_periods = int(match.group(1))
                else:
                    min_periods = 1

            # Initialize z-score columns with NaN
            for field in fields:
                result[f'{field}_zscore'] = np.nan

            # Process each group
            for i, current_group in enumerate(unique_groups):
                # Calculate lookback start
                lookback_start = current_group - pd.Timedelta(lookback_window)

                # Get historical data (everything before current group within window)
                hist_mask = (
                    (result['_group'] >= lookback_start) &
                    (result['_group'] < current_group)
                )
                historical_data = result[hist_mask]

                # Check if we have enough history
                num_hist_groups = historical_data['_group'].nunique()
                if num_hist_groups < min_periods:
                    # Not enough history - leave as NaN
                    continue

                # Compute mean and std from historical data
                for field in fields:
                    if len(historical_data) > 0:
                        hist_mean = historical_data[field].mean()
                        hist_std = historical_data[field].std()

                        # Apply z-score to all rows in current group
                        current_mask = result['_group'] == current_group

                        if hist_std > 0:  # Avoid division by zero
                            result.loc[current_mask, f'{field}_zscore'] = (
                                (result.loc[current_mask, field] - hist_mean) / hist_std
                            )
                        else:
                            # If std is 0, set zscore to 0 (no variation)
                            result.loc[current_mask, f'{field}_zscore'] = 0.0

            # Drop temporary group column
            result = result.drop(columns=['_group'])

            return result

        except Exception as e:
            raise SamplingComputationError(
                f"Failed to compute grouped z-scores: {str(e)}"
            )
