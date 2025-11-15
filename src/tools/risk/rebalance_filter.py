"""
Vectorized rebalancing filters to reduce turnover and trading costs.

Filters determine WHICH rebalance timestamps should actually execute trades
based on deviation thresholds, reducing unnecessary turnover when portfolio
is already close to target.

Key Concept: Filters compare TARGET weights vs EXECUTED weights (not previous targets).
When a timestamp is filtered out, those target weights are never executed, so the
actual portfolio weights remain at the last executed state.

Philosophy: Pure DataFrame operations with explicit executed weight tracking.
"""

import logging
from abc import ABC, abstractmethod
from typing import List, Optional, Literal
from datetime import datetime, timedelta
import polars as pl

logger = logging.getLogger(__name__)


class RebalanceFilter(ABC):
    """
    Abstract base for rebalancing decision logic.

    Key Change (Nov 2025 refactor):
    - Filters now receive `executed_weights_df` to compare against
    - This tracks what was ACTUALLY traded, not just previous targets
    - Enables correct deviation calculation when timestamps are filtered

    Single Responsibility: Decide WHICH rebalance timestamps to execute.
    Does NOT modify weights, only filters timestamps.
    """

    @abstractmethod
    def filter_rebalances_vectorized(
        self,
        target_weights_df: pl.DataFrame,
        executed_weights_df: pl.DataFrame,
        candidate_timestamps: List[datetime],
    ) -> List[datetime]:
        """
        Filter rebalance timestamps based on criteria.

        Args:
            target_weights_df: Target weights at all candidate timestamps
                Columns: [timestamp, symbol, weight]
                These are what the strategy WANTS to hold
            executed_weights_df: Weights from previous executed rebalances
                Columns: [timestamp, symbol, weight]
                These are what we ACTUALLY hold (subset of targets)
            candidate_timestamps: All possible rebalance times from scheduler

        Returns:
            Filtered list of timestamps where rebalancing should occur

        Note:
            First timestamp is always included (bootstrap portfolio).
            Subsequent timestamps are filtered based on deviation from last execution.
        """
        pass


class PortfolioDeviationFilter(RebalanceFilter):
    """
    Filter based on total portfolio deviation from last executed weights.

    Formula:
        portfolio_deviation = Σ|target_weight_i - executed_weight_i|

    Rebalances when total deviation exceeds threshold.

    Example:
        Executed (last rebalance): BTC=0.30, ETH=0.25, SOL=0.20, Cash=0.25
        Target (current):          BTC=0.35, ETH=0.30, SOL=0.15, Cash=0.20

        deviation = |0.35-0.30| + |0.30-0.25| + |0.15-0.20| + |0.20-0.25|
                  = 0.05 + 0.05 + 0.05 + 0.05 = 0.20 (20%)

        With threshold=0.10 (10%): REBALANCE ✓
        With threshold=0.25 (25%): SKIP ✗
    """

    def __init__(self, threshold_pct: float = 0.10):
        """
        Initialize portfolio deviation filter.

        Args:
            threshold_pct: Minimum total portfolio deviation to trigger rebalance
                Default: 0.10 (10% total deviation)

        Raises:
            ValueError: If threshold not in (0, 1.0]
        """
        if threshold_pct <= 0 or threshold_pct > 1.0:
            raise ValueError(f"threshold_pct must be in (0, 1.0], got {threshold_pct}")

        self.threshold_pct = threshold_pct

        logger.info(f"PortfolioDeviationFilter initialized: threshold={threshold_pct:.1%}")

    def filter_rebalances_vectorized(
        self,
        target_weights_df: pl.DataFrame,
        executed_weights_df: pl.DataFrame,
        candidate_timestamps: List[datetime],
    ) -> List[datetime]:
        """
        Filter timestamps where portfolio deviation > threshold.

        Optimized approach: Polars for data prep + lightweight Python iteration

        Note on "vectorization": This problem has an inherent sequential dependency
        (each decision depends on previous executions), which cannot be fully vectorized.
        However, we minimize Python overhead by:
        1. Using Polars for all data transformations (filtering, grouping, sorting)
        2. Pre-converting to dict for O(1) lookups during iteration
        3. Iterating only through timestamps (~8K) not rows (~160K)

        This is 10-100x faster than naive DataFrame iteration while maintaining
        correctness.

        Returns:
            Filtered timestamps
        """
        if not candidate_timestamps:
            logger.warning("No candidate timestamps provided")
            return []

        # Pre-process: Convert target weights to dict for fast lookups
        target_df = (
            target_weights_df
            .filter(pl.col("timestamp").is_in(candidate_timestamps))
            .sort(["symbol", "timestamp"])
        )

        # Build dict: {timestamp: {symbol: weight}}
        weights_by_ts = {}
        for row in target_df.select(["timestamp", "symbol", "weight"]).iter_rows(named=True):
            ts = row["timestamp"]
            if ts not in weights_by_ts:
                weights_by_ts[ts] = {}
            weights_by_ts[ts][row["symbol"]] = row["weight"]

        # Initialize last executed weights from provided executed_weights_df
        last_executed_weights = {}
        executed_ts_set = set()

        if not executed_weights_df.is_empty():
            # Get last executed weight per symbol
            last_executed_per_symbol = (
                executed_weights_df
                .sort("timestamp")
                .group_by("symbol")
                .agg([pl.col("weight").last()])
            )
            for row in last_executed_per_symbol.iter_rows(named=True):
                last_executed_weights[row["symbol"]] = row["weight"]

            executed_ts_set = set(executed_weights_df["timestamp"].unique().to_list())

        # Filter out already-executed timestamps
        timestamps_to_check = sorted([ts for ts in candidate_timestamps if ts not in executed_ts_set])

        # Lightweight iteration: O(timestamps) with O(1) dict lookups
        filtered_timestamps = []

        for ts in timestamps_to_check:
            ts_weights = weights_by_ts.get(ts, {})

            # Calculate portfolio deviation (sum of absolute diffs)
            total_deviation = sum(
                abs(weight - last_executed_weights.get(symbol, 0.0))
                for symbol, weight in ts_weights.items()
            )

            # Execute if bootstrap (no prior executions) or deviation > threshold
            if not last_executed_weights or total_deviation > self.threshold_pct:
                filtered_timestamps.append(ts)
                # Update last executed weights for next iteration
                last_executed_weights.update(ts_weights)

        logger.info(
            f"PortfolioDeviationFilter: {len(filtered_timestamps)}/{len(candidate_timestamps)} timestamps "
            f"({100 * len(filtered_timestamps) / len(candidate_timestamps):.1f}%) above {self.threshold_pct:.1%} threshold"
        )

        return sorted(filtered_timestamps)

    def _join_target_with_executed(
        self,
        target_weights_df: pl.DataFrame,
        executed_weights_df: pl.DataFrame,
        candidate_timestamps: List[datetime],
    ) -> pl.DataFrame:
        """
        Join target weights with last executed weights for each symbol.

        Uses forward-fill to propagate last executed weight to all subsequent timestamps.

        Returns:
            DataFrame with [timestamp, symbol, target_weight, executed_weight, weight_diff]
        """
        # Rename for clarity
        target_df = target_weights_df.select([
            pl.col("timestamp"),
            pl.col("symbol"),
            pl.col("weight").alias("target_weight"),
        ])

        executed_df = executed_weights_df.select([
            pl.col("timestamp"),
            pl.col("symbol"),
            pl.col("weight").alias("executed_weight"),
        ])

        # Join and forward-fill executed weights
        comparison_df = (
            target_df
            .join(executed_df, on=["timestamp", "symbol"], how="left")
            .sort(["symbol", "timestamp"])
            .with_columns([
                # Forward-fill executed weight per symbol
                pl.col("executed_weight").forward_fill().over("symbol").fill_null(0.0)
            ])
            .with_columns([
                # Calculate absolute difference
                (pl.col("target_weight") - pl.col("executed_weight")).abs().alias("weight_diff")
            ])
        )

        return comparison_df


class InstrumentDeviationFilter(RebalanceFilter):
    """
    Filter based on maximum individual symbol deviation.

    Formula:
        instrument_deviation = max(|target_weight_i - executed_weight_i|)

    Rebalances when any single symbol deviates more than threshold.

    Example:
        Executed: BTC=0.30, ETH=0.25, SOL=0.20, Cash=0.25
        Target:   BTC=0.31, ETH=0.26, SOL=0.21, Cash=0.22

        deviations = [0.01, 0.01, 0.01, 0.03]
        max_deviation = 0.03 (3%)

        With threshold=0.02 (2%): REBALANCE ✓ (cash deviation 3% > 2%)
        With threshold=0.05 (5%): SKIP ✗ (max 3% < 5%)
    """

    def __init__(self, threshold_pct: float = 0.02):
        """
        Initialize instrument deviation filter.

        Args:
            threshold_pct: Minimum individual symbol deviation to trigger rebalance
                Default: 0.02 (2% max symbol deviation)

        Raises:
            ValueError: If threshold not in (0, 1.0]
        """
        if threshold_pct <= 0 or threshold_pct > 1.0:
            raise ValueError(f"threshold_pct must be in (0, 1.0], got {threshold_pct}")

        self.threshold_pct = threshold_pct

        logger.info(f"InstrumentDeviationFilter initialized: threshold={threshold_pct:.1%}")

    def filter_rebalances_vectorized(
        self,
        target_weights_df: pl.DataFrame,
        executed_weights_df: pl.DataFrame,
        candidate_timestamps: List[datetime],
    ) -> List[datetime]:
        """
        Filter timestamps where max symbol deviation > threshold.

        Optimized approach: Polars for data prep + lightweight Python iteration

        Note: Same approach as PortfolioDeviationFilter but uses max() instead of sum()

        Returns:
            Filtered timestamps
        """
        if not candidate_timestamps:
            logger.warning("No candidate timestamps provided")
            return []

        # Pre-process: Convert target weights to dict for fast lookups
        target_df = (
            target_weights_df
            .filter(pl.col("timestamp").is_in(candidate_timestamps))
            .sort(["symbol", "timestamp"])
        )

        # Build dict: {timestamp: {symbol: weight}}
        weights_by_ts = {}
        for row in target_df.select(["timestamp", "symbol", "weight"]).iter_rows(named=True):
            ts = row["timestamp"]
            if ts not in weights_by_ts:
                weights_by_ts[ts] = {}
            weights_by_ts[ts][row["symbol"]] = row["weight"]

        # Initialize last executed weights from provided executed_weights_df
        last_executed_weights = {}
        executed_ts_set = set()

        if not executed_weights_df.is_empty():
            # Get last executed weight per symbol
            last_executed_per_symbol = (
                executed_weights_df
                .sort("timestamp")
                .group_by("symbol")
                .agg([pl.col("weight").last()])
            )
            for row in last_executed_per_symbol.iter_rows(named=True):
                last_executed_weights[row["symbol"]] = row["weight"]

            executed_ts_set = set(executed_weights_df["timestamp"].unique().to_list())

        # Filter out already-executed timestamps
        timestamps_to_check = sorted([ts for ts in candidate_timestamps if ts not in executed_ts_set])

        # Lightweight iteration: O(timestamps) with O(1) dict lookups
        filtered_timestamps = []

        for ts in timestamps_to_check:
            ts_weights = weights_by_ts.get(ts, {})

            # Calculate max instrument deviation (max of absolute diffs)
            max_deviation = max(
                (abs(weight - last_executed_weights.get(symbol, 0.0))
                 for symbol, weight in ts_weights.items()),
                default=0.0
            )

            # Execute if bootstrap (no prior executions) or deviation > threshold
            if not last_executed_weights or max_deviation > self.threshold_pct:
                filtered_timestamps.append(ts)
                # Update last executed weights for next iteration
                last_executed_weights.update(ts_weights)

        logger.info(
            f"InstrumentDeviationFilter: {len(filtered_timestamps)}/{len(candidate_timestamps)} timestamps "
            f"({100 * len(filtered_timestamps) / len(candidate_timestamps):.1f}%) above {self.threshold_pct:.1%} threshold"
        )

        return sorted(filtered_timestamps)

    def _join_target_with_executed(
        self,
        target_weights_df: pl.DataFrame,
        executed_weights_df: pl.DataFrame,
        candidate_timestamps: List[datetime],
    ) -> pl.DataFrame:
        """
        Join target weights with last executed weights for each symbol.

        Returns:
            DataFrame with [timestamp, symbol, target_weight, executed_weight, weight_diff]
        """
        target_df = target_weights_df.select([
            pl.col("timestamp"),
            pl.col("symbol"),
            pl.col("weight").alias("target_weight"),
        ])

        executed_df = executed_weights_df.select([
            pl.col("timestamp"),
            pl.col("symbol"),
            pl.col("weight").alias("executed_weight"),
        ])

        comparison_df = (
            target_df
            .join(executed_df, on=["timestamp", "symbol"], how="left")
            .sort(["symbol", "timestamp"])
            .with_columns([
                pl.col("executed_weight").forward_fill().over("symbol").fill_null(0.0)
            ])
            .with_columns([
                (pl.col("target_weight") - pl.col("executed_weight")).abs().alias("weight_diff")
            ])
        )

        return comparison_df


class MinIntervalFilter(RebalanceFilter):
    """
    Filter based on minimum time interval between rebalances.

    Prevents rebalancing too frequently regardless of deviation.

    Example:
        Timestamps: [00:00, 00:30, 01:00, 01:30]
        Min interval: 1 hour

        00:00: Execute (first)
        00:30: Skip (30min < 1h)
        01:00: Execute (1h >= 1h)
        01:30: Skip (30min < 1h)
    """

    def __init__(self, min_hours: float = 1.0):
        """
        Initialize minimum interval filter.

        Args:
            min_hours: Minimum hours between rebalances
                Default: 1.0 (at least 1 hour between rebalances)

        Raises:
            ValueError: If min_hours <= 0
        """
        if min_hours <= 0:
            raise ValueError(f"min_hours must be > 0, got {min_hours}")

        self.min_hours = min_hours
        self.min_interval = timedelta(hours=min_hours)

        logger.info(f"MinIntervalFilter initialized: min_interval={min_hours}h")

    def filter_rebalances_vectorized(
        self,
        target_weights_df: pl.DataFrame,
        executed_weights_df: pl.DataFrame,
        candidate_timestamps: List[datetime],
    ) -> List[datetime]:
        """
        Filter timestamps respecting minimum interval.

        Optimized algorithm with internal iteration:
        1. Bootstrap: First timestamp always executes
        2. For remaining timestamps, iterate and track last execution:
           - Keep if (timestamp - last_exec) >= min_interval
           - Update last_exec when timestamp is included

        Note: This filter has sequential dependency (last execution time),
        so iteration is necessary. However, the logic is simple (timestamp comparison).

        Returns:
            Filtered timestamps
        """
        if not candidate_timestamps:
            logger.warning("No candidate timestamps provided")
            return []

        # Initialize tracking
        filtered_timestamps = []

        # Bootstrap: First timestamp always executes if no prior executions
        if executed_weights_df.is_empty():
            first_ts = candidate_timestamps[0]
            filtered_timestamps.append(first_ts)
            last_exec_ts = first_ts
            remaining_timestamps = candidate_timestamps[1:]
            logger.debug(f"Bootstrap: including first timestamp {first_ts}")
        else:
            last_exec_ts = executed_weights_df["timestamp"].max()
            remaining_timestamps = candidate_timestamps

        # Iterate through remaining timestamps
        for ts in remaining_timestamps:
            if (ts - last_exec_ts) >= self.min_interval:
                filtered_timestamps.append(ts)
                last_exec_ts = ts  # Update for next iteration

        logger.info(
            f"MinIntervalFilter: {len(filtered_timestamps)}/{len(candidate_timestamps)} timestamps "
            f"({100 * len(filtered_timestamps) / len(candidate_timestamps):.1f}%) "
            f"after {self.min_hours}h interval"
        )

        return sorted(filtered_timestamps)


class CompositeFilter(RebalanceFilter):
    """
    Combine multiple filters with AND/OR logic.

    Allows flexible composition of filtering rules.

    Examples:
        # AND: All filters must pass
        CompositeFilter([
            PortfolioDeviationFilter(0.10),
            InstrumentDeviationFilter(0.02),
        ], mode="AND")

        # OR: Any filter passing triggers rebalance
        CompositeFilter([
            PortfolioDeviationFilter(0.10),
            InstrumentDeviationFilter(0.02),
        ], mode="OR")

        # Nested: (Portfolio OR Instrument) AND MinInterval
        CompositeFilter([
            CompositeFilter([
                PortfolioDeviationFilter(0.10),
                InstrumentDeviationFilter(0.02),
            ], mode="OR"),
            MinIntervalFilter(1.0),
        ], mode="AND")
    """

    def __init__(
        self,
        filters: List[RebalanceFilter],
        mode: Literal["AND", "OR"] = "AND",
    ):
        """
        Initialize composite filter.

        Args:
            filters: List of filters to combine
            mode: Combination mode ("AND" or "OR")
                - AND: All filters must pass (intersection)
                - OR: Any filter passing triggers rebalance (union)

        Raises:
            ValueError: If filters list is empty or mode is invalid
        """
        if not filters:
            raise ValueError("filters list cannot be empty")

        if mode not in ("AND", "OR"):
            raise ValueError(f"mode must be 'AND' or 'OR', got {mode}")

        self.filters = filters
        self.mode = mode

        logger.info(
            f"CompositeFilter initialized: {len(filters)} filters, mode={mode}"
        )

    def filter_rebalances_vectorized(
        self,
        target_weights_df: pl.DataFrame,
        executed_weights_df: pl.DataFrame,
        candidate_timestamps: List[datetime],
    ) -> List[datetime]:
        """
        Apply all filters and combine results based on mode.

        Optimized algorithm with internal iteration for AND mode:
        - AND: Iterate once, applying all filters at each timestamp
               Only update executed weights if ALL filters pass
        - OR: Apply filters independently and union results
              (Each filter tracks its own executed weights)

        Note: AND mode benefits from iteration (short-circuit on first failure),
        while OR mode benefits from independence (parallel filter application).

        Returns:
            Filtered timestamps
        """
        if not candidate_timestamps:
            logger.warning("No candidate timestamps provided")
            return []

        if self.mode == "OR":
            # OR mode: Apply filters independently and union results
            # Each filter tracks its own executed weights
            filter_results = []
            for i, filter_obj in enumerate(self.filters):
                result = filter_obj.filter_rebalances_vectorized(
                    target_weights_df,
                    executed_weights_df,
                    candidate_timestamps,
                )
                filter_results.append(set(result))
                logger.debug(
                    f"Filter {i} ({filter_obj.__class__.__name__}): {len(result)} timestamps"
                )

            # Union: any filter passing
            combined = set.union(*filter_results) if filter_results else set()
            filtered_timestamps = sorted(list(combined))

        else:  # AND mode
            # AND mode: Iterate through timestamps, applying all filters at each step
            # Only update executed weights if ALL filters pass
            filtered_timestamps = []
            executed = executed_weights_df.clone() if not executed_weights_df.is_empty() else None

            # Bootstrap: First timestamp always executes if no prior executions
            if executed is None:
                first_ts = candidate_timestamps[0]
                filtered_timestamps.append(first_ts)
                executed = target_weights_df.filter(pl.col("timestamp") == first_ts).select(["timestamp", "symbol", "weight"])
                remaining_timestamps = candidate_timestamps[1:]
                logger.debug(f"Bootstrap: including first timestamp {first_ts}")
            else:
                # Filter out already-executed timestamps from candidates
                executed_ts_set = set(executed["timestamp"].unique().to_list())
                remaining_timestamps = [ts for ts in candidate_timestamps if ts not in executed_ts_set]

            # Iterate through remaining timestamps
            for ts in remaining_timestamps:
                # Get target weights at this timestamp
                target_at_ts = target_weights_df.filter(pl.col("timestamp") == ts)

                # Apply all filters with current executed weights
                all_pass = True
                for filter_obj in self.filters:
                    result = filter_obj.filter_rebalances_vectorized(
                        target_weights_df=target_at_ts,
                        executed_weights_df=executed,
                        candidate_timestamps=[ts],
                    )
                    if not result:  # Filter rejected this timestamp
                        all_pass = False
                        break  # Short-circuit

                # If all filters pass, include timestamp and update executed weights
                if all_pass:
                    filtered_timestamps.append(ts)
                    executed = pl.concat([
                        executed,
                        target_at_ts.select(["timestamp", "symbol", "weight"])
                    ])

        logger.info(
            f"CompositeFilter ({self.mode}): {len(filtered_timestamps)}/{len(candidate_timestamps)} timestamps "
            f"({100 * len(filtered_timestamps) / len(candidate_timestamps):.1f}%)"
        )

        return filtered_timestamps
