"""
Rebalancing scheduler for backtests.

Determines when portfolio rebalancing should occur based on frequency.

Single Responsibility: Generate rebalancing timestamps.
"""

import logging
from typing import List
from datetime import datetime
import polars as pl

from tools.core.models import RebalanceFrequency

logger = logging.getLogger(__name__)


class RebalanceScheduler:
    """
    Determines rebalancing timestamps based on frequency.

    Single Responsibility: Schedule rebalancing events.

    Example:
        >>> from tools.core.models import RebalanceFrequency
        >>>
        >>> scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)
        >>> rebalance_ts = scheduler.generate_timestamps(prices_df)
        >>> is_rebalance = timestamp in set(rebalance_ts)
    """

    def __init__(self, frequency: RebalanceFrequency):
        """
        Initialize rebalance scheduler.

        Args:
            frequency: Rebalancing frequency (RebalanceFrequency enum)
        """
        self.frequency = frequency
        self.freq_delta = frequency.to_timedelta()

    def generate_timestamps(self, prices_df: pl.DataFrame) -> List[datetime]:
        """
        Generate rebalancing timestamps from price data.

        Args:
            prices_df: Historical price data with timestamp column

        Returns:
            List of timestamps where rebalancing should occur

        Example:
            For DAILY frequency and hourly data:
            - First timestamp is always a rebalance
            - Then every 24 hours (or closest timestamp after 24 hours)

        Algorithm:
            1. Start with first timestamp as first rebalance
            2. For each subsequent timestamp:
               - If (timestamp - last_rebalance) >= frequency_delta:
                 - Add to rebalance list
                 - Update last_rebalance
        """
        all_timestamps = sorted(prices_df["timestamp"].unique().to_list())

        if not all_timestamps:
            logger.warning("No timestamps found in price data")
            return []

        rebalance_timestamps = []
        last_rebalance = all_timestamps[0]
        rebalance_timestamps.append(last_rebalance)

        for ts in all_timestamps[1:]:
            if (ts - last_rebalance) >= self.freq_delta:
                rebalance_timestamps.append(ts)
                last_rebalance = ts

        logger.debug(
            f"Generated {len(rebalance_timestamps)} rebalancing timestamps "
            f"(frequency={self.frequency.value}, total_timestamps={len(all_timestamps)})"
        )

        return rebalance_timestamps

    def is_rebalance_point(
        self,
        timestamp: datetime,
        rebalance_timestamps: List[datetime],
    ) -> bool:
        """
        Check if timestamp is a rebalancing point.

        Args:
            timestamp: Timestamp to check
            rebalance_timestamps: List of rebalancing timestamps

        Returns:
            True if timestamp is a rebalance point
        """
        return timestamp in rebalance_timestamps
