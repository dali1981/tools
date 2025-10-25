"""
Abstract base class for sampling engines.

Each engine implements the same interface but uses a different backend
(pandas, polars, or pyarrow) for computation.
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class SamplingEngine(ABC):
    """
    Abstract interface for sampling engines.

    Each concrete engine (PandasSamplingEngine, PolarsSamplingEngine, ArrowSamplingEngine)
    implements these methods using its native backend operations. This allows samplers
    to be backend-agnostic - they call engine methods without knowing which backend
    is actually performing the computation.

    All methods should raise appropriate exceptions from the exceptions module
    rather than silently failing.
    """

    # ===== Data Validation =====

    @abstractmethod
    def get_length(self, data: Any) -> int:
        """
        Get the number of rows in the data.

        Args:
            data: Input data (format depends on backend)

        Returns:
            Number of rows

        Raises:
            EngineCompatibilityError: If data format is incompatible
        """
        pass

    @abstractmethod
    def validate_fields(self, data: Any, fields: List[str]) -> None:
        """
        Validate that all required fields exist in the data.

        Args:
            data: Input data
            fields: List of required field names

        Raises:
            MissingFieldError: If any field is missing
        """
        pass

    @abstractmethod
    def get_column(self, data: Any, field: str) -> Any:
        """
        Extract a single column from the data.

        Args:
            data: Input data
            field: Column name

        Returns:
            Column data (format depends on backend)

        Raises:
            MissingFieldError: If field doesn't exist
        """
        pass

    # ===== Information-Driven Bars =====

    @abstractmethod
    def accumulate_information_bars(
        self,
        data: Any,
        price_field: str,
        volume_field: str,
        threshold: float,
        bar_type: str,
    ) -> Any:
        """
        Create information-driven bars by accumulating until threshold is reached.

        Args:
            data: Tick data with at least price and volume
            price_field: Name of price column
            volume_field: Name of volume column
            threshold: Threshold for bar creation
            bar_type: Type of bar ('dollar_volume', 'volume', or 'tick')

        Returns:
            OHLCV bars (format depends on backend)

        Raises:
            MissingFieldError: If required fields don't exist
            InsufficientDataError: If not enough data to form bars
            SamplingComputationError: If computation fails
        """
        pass

    @abstractmethod
    def compute_ohlcv(
        self,
        data: Any,
        price_field: str,
        volume_field: str,
        group_ids: Any,
        timestamp_field: Optional[str] = None,
        additional_aggs: Optional[Dict[str, str]] = None,
    ) -> Any:
        """
        Compute OHLCV aggregation for grouped data.

        Args:
            data: Input data
            price_field: Name of price column
            volume_field: Name of volume column
            group_ids: Group identifiers (bar assignments)
            timestamp_field: Optional timestamp field (will use first/last in bar)
            additional_aggs: Optional dict of {field: agg_method} for extra aggregations

        Returns:
            Aggregated OHLCV data

        Raises:
            MissingFieldError: If required fields don't exist
            SamplingComputationError: If aggregation fails
        """
        pass

    # ===== Time-Based Resampling =====

    @abstractmethod
    def resample_time_based(
        self,
        data: Any,
        timestamp_field: str,
        frequency: str,
        aggregation_map: Dict[str, str],
    ) -> Any:
        """
        Resample data to a fixed time frequency.

        Args:
            data: Input data with timestamps
            timestamp_field: Name of timestamp column
            frequency: Time frequency (e.g., '1D', '1H', '15T')
            aggregation_map: Dict mapping field names to aggregation methods
                           (e.g., {'price': 'last', 'volume': 'sum'})

        Returns:
            Resampled data (format depends on backend)

        Raises:
            MissingFieldError: If timestamp field doesn't exist
            SamplingValidationError: If frequency is invalid
            SamplingComputationError: If resampling fails
        """
        pass

    @abstractmethod
    def aggregate_grouped(
        self,
        data: Any,
        group_field: str,
        aggregation_map: Dict[str, str],
    ) -> Any:
        """
        Aggregate data by groups using specified methods.

        Args:
            data: Input data
            group_field: Name of field to group by
            aggregation_map: Dict mapping field names to aggregation methods

        Returns:
            Aggregated data

        Raises:
            MissingFieldError: If group field doesn't exist
            SamplingValidationError: If aggregation method is invalid
            SamplingComputationError: If aggregation fails
        """
        pass

    # ===== Aggregation Functions =====

    @abstractmethod
    def aggregate_first(self, data: Any, field: str, groups: Any) -> Any:
        """Get first value in each group."""
        pass

    @abstractmethod
    def aggregate_last(self, data: Any, field: str, groups: Any) -> Any:
        """Get last value in each group."""
        pass

    @abstractmethod
    def aggregate_max(self, data: Any, field: str, groups: Any) -> Any:
        """Get maximum value in each group."""
        pass

    @abstractmethod
    def aggregate_min(self, data: Any, field: str, groups: Any) -> Any:
        """Get minimum value in each group."""
        pass

    @abstractmethod
    def aggregate_sum(self, data: Any, field: str, groups: Any) -> Any:
        """Get sum of values in each group."""
        pass

    @abstractmethod
    def aggregate_mean(self, data: Any, field: str, groups: Any) -> Any:
        """Get mean of values in each group."""
        pass

    @abstractmethod
    def aggregate_std(self, data: Any, field: str, groups: Any) -> Any:
        """Get standard deviation in each group."""
        pass

    @abstractmethod
    def aggregate_count(self, data: Any, field: str, groups: Any) -> Any:
        """Get count of values in each group."""
        pass

    @abstractmethod
    def aggregate_vwap(
        self,
        data: Any,
        price_field: str,
        volume_field: str,
        groups: Any,
    ) -> Any:
        """
        Compute volume-weighted average price for each group.

        Args:
            data: Input data
            price_field: Name of price column
            volume_field: Name of volume column
            groups: Group identifiers

        Returns:
            VWAP for each group
        """
        pass

    # ===== Utility Functions =====

    @abstractmethod
    def add_column(self, data: Any, name: str, values: Any) -> Any:
        """
        Add a new column to the data.

        Args:
            data: Input data
            name: Name for the new column
            values: Values for the new column

        Returns:
            Data with new column added

        Raises:
            SamplingComputationError: If adding column fails
        """
        pass

    @abstractmethod
    def sort_by_field(self, data: Any, field: str, ascending: bool = True) -> Any:
        """
        Sort data by a field.

        Args:
            data: Input data
            field: Field to sort by
            ascending: Sort ascending if True, descending if False

        Returns:
            Sorted data

        Raises:
            MissingFieldError: If field doesn't exist
        """
        pass

    @abstractmethod
    def filter_rows(self, data: Any, mask: Any) -> Any:
        """
        Filter rows using a boolean mask.

        Args:
            data: Input data
            mask: Boolean mask

        Returns:
            Filtered data
        """
        pass

    @abstractmethod
    def compute_grouped_zscore(
        self,
        data: Any,
        fields: List[str],
        timestamp_field: str,
        lookback_window: str,
        grouping_freq: str,
        min_periods: Optional[int] = None,
    ) -> Any:
        """
        Compute z-scores using rolling historical window with no look-ahead bias.

        For each group (e.g., day), compute mean/std from the lookback window
        of previous groups, then apply z-score normalization to all rows in
        the current group.

        Args:
            data: Input data with timestamps
            fields: List of fields to normalize
            timestamp_field: Name of timestamp column
            lookback_window: Time window for stats (e.g., '5D', '30D')
            grouping_freq: Grouping frequency (e.g., '1D')
            min_periods: Minimum periods required (None = use full window)

        Returns:
            Data with {field}_zscore columns added

        Raises:
            MissingFieldError: If required fields don't exist
            SamplingComputationError: If computation fails

        Behavior:
            - Day 1-N: Returns NaN (insufficient history)
            - Day N+1: Uses stats from Days 1-N
            - All bars in Day N+1 share the same mean/std
        """
        pass
