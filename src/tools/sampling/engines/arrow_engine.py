"""
PyArrow-based implementation of the sampling engine.
"""
from typing import Any, Dict, List, Optional
import pyarrow as pa
import pyarrow.compute as pc
import numpy as np

from .base import SamplingEngine
from ..exceptions import (
    MissingFieldError,
    InsufficientDataError,
    SamplingComputationError,
    SamplingValidationError,
    EngineCompatibilityError,
)


class ArrowSamplingEngine(SamplingEngine):
    """
    PyArrow-native implementation of sampling operations.

    All operations use pyarrow native methods for optimal performance.
    """

    # ===== Data Validation =====

    def get_length(self, data: pa.Table) -> int:
        """Get number of rows in Table."""
        if not isinstance(data, pa.Table):
            raise EngineCompatibilityError(
                f"Expected pyarrow Table, got {type(data).__name__}"
            )
        return len(data)

    def validate_fields(self, data: pa.Table, fields: List[str]) -> None:
        """Validate that all required fields exist in the Table."""
        if not isinstance(data, pa.Table):
            raise EngineCompatibilityError(
                f"Expected pyarrow Table, got {type(data).__name__}"
            )

        missing_fields = [f for f in fields if f not in data.column_names]
        if missing_fields:
            raise MissingFieldError(
                f"Missing required fields: {missing_fields}. "
                f"Available fields: {data.column_names}"
            )

    def get_column(self, data: pa.Table, field: str) -> pa.Array:
        """Extract a single column from the Table."""
        if field not in data.column_names:
            raise MissingFieldError(
                f"Field '{field}' not found. Available fields: {data.column_names}"
            )
        return data[field]

    # ===== Information-Driven Bars =====

    def accumulate_information_bars(
        self,
        data: pa.Table,
        price_field: str,
        volume_field: str,
        threshold: float,
        bar_type: str,
    ) -> pa.Table:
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
        if 'timestamp' in data.column_names:
            indices = pc.sort_indices(data['timestamp'])
            data = pc.take(data, indices)

        # Compute the metric to accumulate based on bar type
        if bar_type == 'dollar_volume':
            metric = pc.multiply(data[price_field], data[volume_field])
        elif bar_type == 'volume':
            metric = data[volume_field]
        elif bar_type == 'tick':
            metric = pa.array(np.ones(len(data)))
        else:
            raise SamplingValidationError(
                f"Unknown bar_type: {bar_type}. "
                f"Must be 'dollar_volume', 'volume', or 'tick'"
            )

        # Compute cumulative sum
        cumsum = pc.cumulative_sum(metric)

        # Assign bar IDs based on threshold crossings
        bar_ids = pc.divide(cumsum, pa.scalar(threshold))
        bar_ids = pc.floor(bar_ids).cast(pa.int64())

        # Compute OHLCV for each bar
        result = self.compute_ohlcv(
            data=data,
            price_field=price_field,
            volume_field=volume_field,
            group_ids=bar_ids,
            timestamp_field='timestamp' if 'timestamp' in data.column_names else None,
        )

        return result

    def compute_ohlcv(
        self,
        data: pa.Table,
        price_field: str,
        volume_field: str,
        group_ids: pa.Array,
        timestamp_field: Optional[str] = None,
        additional_aggs: Optional[Dict[str, str]] = None,
    ) -> pa.Table:
        """
        Compute OHLCV aggregation for grouped data.

        Note: PyArrow doesn't have built-in groupby, so we convert to pandas,
        aggregate, then convert back to arrow.
        """
        # Validate required fields
        self.validate_fields(data, [price_field, volume_field])

        try:
            # Convert to pandas for groupby operations
            import pandas as pd
            df = data.to_pandas()
            df['_bar_id'] = group_ids.to_pandas()

            # Define OHLCV aggregations
            agg_dict = {
                price_field: ['first', 'max', 'min', 'last'],
                volume_field: 'sum',
            }

            # Add timestamp if provided
            if timestamp_field and timestamp_field in df.columns:
                agg_dict[timestamp_field] = ['first', 'last']

            # Add additional aggregations if provided
            if additional_aggs:
                for field, agg_method in additional_aggs.items():
                    if field in df.columns:
                        agg_dict[field] = agg_method

            # Group and aggregate
            grouped = df.groupby('_bar_id').agg(agg_dict)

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

            if timestamp_field and timestamp_field in df.columns:
                rename_map[f'{timestamp_field}_first'] = 'timestamp_open'
                rename_map[f'{timestamp_field}_last'] = 'timestamp_close'

            grouped = grouped.rename(columns=rename_map)

            # Reset index to make bar_id a column
            grouped = grouped.reset_index()
            grouped = grouped.rename(columns={'_bar_id': 'bar_id'})

            # Convert back to arrow
            return pa.Table.from_pandas(grouped)

        except Exception as e:
            raise SamplingComputationError(f"Failed to compute OHLCV: {str(e)}")

    # ===== Time-Based Resampling =====

    def resample_time_based(
        self,
        data: pa.Table,
        timestamp_field: str,
        frequency: str,
        aggregation_map: Dict[str, str],
    ) -> pa.Table:
        """
        Resample data to a fixed time frequency.

        Note: PyArrow doesn't have built-in resampling, so we convert to pandas,
        resample, then convert back to arrow.
        """
        # Validate timestamp field
        self.validate_fields(data, [timestamp_field])

        # Validate all fields in aggregation map exist
        self.validate_fields(data, list(aggregation_map.keys()))

        try:
            # Convert to pandas for resampling
            import pandas as pd
            df = data.to_pandas()

            # Set timestamp as index
            df = df.set_index(timestamp_field)

            # Convert aggregation_map to pandas agg format
            agg_dict = {}
            for field, method in aggregation_map.items():
                if method in ['first', 'last', 'sum', 'mean', 'min', 'max', 'std', 'count', 'median']:
                    agg_dict[field] = method
                else:
                    raise SamplingValidationError(
                        f"Unsupported aggregation method: {method}"
                    )

            # Perform resampling
            resampled = df.resample(frequency).agg(agg_dict)

            # Reset index
            resampled = resampled.reset_index()

            # Convert back to arrow
            return pa.Table.from_pandas(resampled)

        except Exception as e:
            raise SamplingComputationError(
                f"Failed to resample data: {str(e)}"
            )

    def aggregate_grouped(
        self,
        data: pa.Table,
        group_field: str,
        aggregation_map: Dict[str, str],
    ) -> pa.Table:
        """
        Aggregate data by groups using specified methods.

        Note: PyArrow doesn't have built-in groupby with flexible aggregations,
        so we convert to pandas, aggregate, then convert back.
        """
        # Validate group field
        self.validate_fields(data, [group_field])

        # Validate all fields in aggregation map exist
        self.validate_fields(data, list(aggregation_map.keys()))

        try:
            # Convert to pandas for groupby
            import pandas as pd
            df = data.to_pandas()

            # Perform groupby aggregation
            grouped = df.groupby(group_field).agg(aggregation_map)

            # Reset index
            grouped = grouped.reset_index()

            # Convert back to arrow
            return pa.Table.from_pandas(grouped)

        except Exception as e:
            raise SamplingComputationError(
                f"Failed to aggregate grouped data: {str(e)}"
            )

    # ===== Aggregation Functions =====

    def aggregate_first(self, data: pa.Table, field: str, groups: pa.Array) -> pa.Array:
        """Get first value in each group."""
        # Use pandas for groupby operations
        import pandas as pd
        df = data.to_pandas()
        df['_group'] = groups.to_pandas()
        result = df.groupby('_group')[field].first()
        return pa.array(result)

    def aggregate_last(self, data: pa.Table, field: str, groups: pa.Array) -> pa.Array:
        """Get last value in each group."""
        import pandas as pd
        df = data.to_pandas()
        df['_group'] = groups.to_pandas()
        result = df.groupby('_group')[field].last()
        return pa.array(result)

    def aggregate_max(self, data: pa.Table, field: str, groups: pa.Array) -> pa.Array:
        """Get maximum value in each group."""
        import pandas as pd
        df = data.to_pandas()
        df['_group'] = groups.to_pandas()
        result = df.groupby('_group')[field].max()
        return pa.array(result)

    def aggregate_min(self, data: pa.Table, field: str, groups: pa.Array) -> pa.Array:
        """Get minimum value in each group."""
        import pandas as pd
        df = data.to_pandas()
        df['_group'] = groups.to_pandas()
        result = df.groupby('_group')[field].min()
        return pa.array(result)

    def aggregate_sum(self, data: pa.Table, field: str, groups: pa.Array) -> pa.Array:
        """Get sum of values in each group."""
        import pandas as pd
        df = data.to_pandas()
        df['_group'] = groups.to_pandas()
        result = df.groupby('_group')[field].sum()
        return pa.array(result)

    def aggregate_mean(self, data: pa.Table, field: str, groups: pa.Array) -> pa.Array:
        """Get mean of values in each group."""
        import pandas as pd
        df = data.to_pandas()
        df['_group'] = groups.to_pandas()
        result = df.groupby('_group')[field].mean()
        return pa.array(result)

    def aggregate_std(self, data: pa.Table, field: str, groups: pa.Array) -> pa.Array:
        """Get standard deviation in each group."""
        import pandas as pd
        df = data.to_pandas()
        df['_group'] = groups.to_pandas()
        result = df.groupby('_group')[field].std()
        return pa.array(result)

    def aggregate_count(self, data: pa.Table, field: str, groups: pa.Array) -> pa.Array:
        """Get count of values in each group."""
        import pandas as pd
        df = data.to_pandas()
        df['_group'] = groups.to_pandas()
        result = df.groupby('_group')[field].count()
        return pa.array(result)

    def aggregate_vwap(
        self,
        data: pa.Table,
        price_field: str,
        volume_field: str,
        groups: pa.Array,
    ) -> pa.Array:
        """
        Compute volume-weighted average price for each group.
        """
        import pandas as pd
        df = data.to_pandas()
        df['_group'] = groups.to_pandas()
        df['_pv'] = df[price_field] * df[volume_field]

        grouped = df.groupby('_group').agg({
            '_pv': 'sum',
            volume_field: 'sum',
        })

        result = grouped['_pv'] / grouped[volume_field]
        return pa.array(result)

    # ===== Utility Functions =====

    def add_column(self, data: pa.Table, name: str, values: Any) -> pa.Table:
        """Add a new column to the Table."""
        if isinstance(values, (list, np.ndarray)):
            values = pa.array(values)
        elif not isinstance(values, pa.Array):
            values = pa.array([values] * len(data))

        return data.append_column(name, values)

    def sort_by_field(self, data: pa.Table, field: str, ascending: bool = True) -> pa.Table:
        """Sort Table by a field."""
        self.validate_fields(data, [field])
        indices = pc.sort_indices(data[field])
        if not ascending:
            # Reverse indices for descending order
            indices = pc.subtract(pa.scalar(len(data) - 1), indices)
            indices = indices.cast(pa.int64())
        return pc.take(data, indices)

    def filter_rows(self, data: pa.Table, mask: pa.Array) -> pa.Table:
        """Filter rows using a boolean mask."""
        if not isinstance(mask, (pa.Array, pa.ChunkedArray)):
            raise SamplingComputationError(
                f"Mask must be pyarrow Array, got {type(mask)}"
            )
        return pc.filter(data, mask)

    def compute_grouped_zscore(
        self,
        data: pa.Table,
        fields: List[str],
        timestamp_field: str,
        lookback_window: str,
        grouping_freq: str,
        min_periods: Optional[int] = None,
    ) -> pa.Table:
        """
        Compute z-scores using rolling historical window with no look-ahead bias.

        PyArrow implementation: Convert to pandas, use pandas implementation,
        convert back to arrow. PyArrow has limited groupby capabilities.
        """
        # Validate inputs
        self.validate_fields(data, [timestamp_field] + fields)

        try:
            # Convert to pandas
            import pandas as pd
            df = data.to_pandas()

            # Use pandas implementation for the computation
            from .pandas_engine import PandasSamplingEngine
            pandas_engine = PandasSamplingEngine()

            result_df = pandas_engine.compute_grouped_zscore(
                data=df,
                fields=fields,
                timestamp_field=timestamp_field,
                lookback_window=lookback_window,
                grouping_freq=grouping_freq,
                min_periods=min_periods,
            )

            # Convert back to arrow
            return pa.Table.from_pandas(result_df)

        except Exception as e:
            raise SamplingComputationError(
                f"Failed to compute grouped z-scores: {str(e)}"
            )
