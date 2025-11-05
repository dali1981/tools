"""
Bid-Ask Spread Analysis Module

This module provides tools for analyzing bid-ask spreads from order book data.
Spreads are a critical component of transaction costs and represent the minimum
cost of executing a round-trip trade.

Key Metrics:
- Absolute spread: bid_price - ask_price (in quote currency)
- Relative spread: (ask - bid) / mid_price (in basis points)
- Effective spread: actual execution cost vs mid-price

References:
- Harris, L. (2003). Trading and Exchanges: Market Microstructure for Practitioners
- Hasbrouck, J. (2007). Empirical Market Microstructure
"""

from typing import Dict, List, Optional, Tuple

import polars as pl
import numpy as np


class SpreadAnalyzer:
    """
    Analyzes bid-ask spreads from order book data.

    This class computes various spread metrics and provides statistical analysis
    of spread behavior over time. Spreads are reported in basis points (bps) where
    1 bps = 0.01%.

    Attributes:
        data: Polars DataFrame with columns [timestamp, bid_price, ask_price]

    Example:
        >>> analyzer = SpreadAnalyzer()
        >>> spreads = analyzer.compute_spreads(orderbook_data)
        >>> stats = analyzer.get_spread_statistics(spreads)
        >>> print(f"Average spread: {stats['mean_spread_bps']:.2f} bps")
    """

    def __init__(self):
        """Initialize the SpreadAnalyzer."""
        pass

    def compute_spreads(
        self,
        orderbook: pl.DataFrame,
        bid_col: str = "bid_price",
        ask_col: str = "ask_price",
        timestamp_col: str = "timestamp",
    ) -> pl.DataFrame:
        """
        Compute bid-ask spreads from order book data.

        Args:
            orderbook: DataFrame with bid/ask prices
            bid_col: Name of the bid price column
            ask_col: Name of the ask price column
            timestamp_col: Name of the timestamp column

        Returns:
            DataFrame with columns:
                - timestamp: Original timestamp
                - bid_price: Best bid price
                - ask_price: Best ask price
                - mid_price: (bid + ask) / 2
                - spread_absolute: ask - bid (in quote currency)
                - spread_bps: (ask - bid) / mid * 10000 (basis points)

        Example:
            >>> spreads = analyzer.compute_spreads(orderbook_data)
            >>> print(spreads.select(['timestamp', 'spread_bps']).head())
        """
        # Ensure required columns exist
        required_cols = [timestamp_col, bid_col, ask_col]
        missing_cols = [col for col in required_cols if col not in orderbook.columns]
        if missing_cols:
            raise ValueError(f"Missing required columns: {missing_cols}")

        # Compute spread metrics
        result = orderbook.select([
            pl.col(timestamp_col).alias("timestamp"),
            pl.col(bid_col).alias("bid_price"),
            pl.col(ask_col).alias("ask_price"),
        ]).with_columns([
            # Mid-price
            ((pl.col("bid_price") + pl.col("ask_price")) / 2).alias("mid_price"),
        ]).with_columns([
            # Absolute spread
            (pl.col("ask_price") - pl.col("bid_price")).alias("spread_absolute"),
        ]).with_columns([
            # Relative spread in basis points
            ((pl.col("spread_absolute") / pl.col("mid_price")) * 10000).alias("spread_bps"),
        ])

        return result

    def get_spread_statistics(
        self,
        spreads: pl.DataFrame,
    ) -> Dict[str, float]:
        """
        Compute statistical summary of spreads.

        Args:
            spreads: DataFrame from compute_spreads()

        Returns:
            Dictionary with statistics:
                - mean_spread_bps: Average spread in basis points
                - median_spread_bps: Median spread in basis points
                - std_spread_bps: Standard deviation of spread
                - min_spread_bps: Minimum spread observed
                - max_spread_bps: Maximum spread observed
                - p25_spread_bps: 25th percentile
                - p75_spread_bps: 75th percentile
                - p95_spread_bps: 95th percentile
                - p99_spread_bps: 99th percentile

        Example:
            >>> stats = analyzer.get_spread_statistics(spreads)
            >>> print(f"Median spread: {stats['median_spread_bps']:.2f} bps")
        """
        if "spread_bps" not in spreads.columns:
            raise ValueError("Input DataFrame must have 'spread_bps' column. Run compute_spreads() first.")

        # Compute percentiles and statistics
        spread_values = spreads["spread_bps"].to_numpy()

        stats = {
            "mean_spread_bps": float(np.mean(spread_values)),
            "median_spread_bps": float(np.median(spread_values)),
            "std_spread_bps": float(np.std(spread_values)),
            "min_spread_bps": float(np.min(spread_values)),
            "max_spread_bps": float(np.max(spread_values)),
            "p25_spread_bps": float(np.percentile(spread_values, 25)),
            "p75_spread_bps": float(np.percentile(spread_values, 75)),
            "p95_spread_bps": float(np.percentile(spread_values, 95)),
            "p99_spread_bps": float(np.percentile(spread_values, 99)),
        }

        return stats

    def compute_time_weighted_spread(
        self,
        spreads: pl.DataFrame,
        timestamp_col: str = "timestamp",
    ) -> float:
        """
        Compute time-weighted average spread.

        This is more accurate than simple average when data points are not
        evenly spaced in time, as it weights each spread by the duration
        it was in effect.

        Args:
            spreads: DataFrame from compute_spreads()
            timestamp_col: Name of timestamp column

        Returns:
            Time-weighted average spread in basis points

        Example:
            >>> twa_spread = analyzer.compute_time_weighted_spread(spreads)
            >>> print(f"Time-weighted average spread: {twa_spread:.2f} bps")
        """
        if "spread_bps" not in spreads.columns:
            raise ValueError("Input DataFrame must have 'spread_bps' column.")

        # Sort by timestamp
        sorted_spreads = spreads.sort(timestamp_col)

        # Convert timestamps to seconds (assuming datetime type)
        df_with_duration = sorted_spreads.with_columns([
            pl.col(timestamp_col).cast(pl.Datetime).alias("ts_datetime")
        ]).with_columns([
            (pl.col("ts_datetime").diff().dt.total_seconds().fill_null(0)).alias("duration_seconds")
        ])

        # Compute time-weighted average
        total_duration = df_with_duration["duration_seconds"].sum()
        if total_duration == 0:
            # Fallback to simple average if all same timestamp
            return float(df_with_duration["spread_bps"].mean())

        weighted_sum = (df_with_duration["spread_bps"] * df_with_duration["duration_seconds"]).sum()
        time_weighted_avg = weighted_sum / total_duration

        return float(time_weighted_avg)

    def compute_rolling_spread(
        self,
        spreads: pl.DataFrame,
        window: str = "1h",
        timestamp_col: str = "timestamp",
    ) -> pl.DataFrame:
        """
        Compute rolling statistics of spreads over time windows.

        Args:
            spreads: DataFrame from compute_spreads()
            window: Time window for rolling calculation (e.g., '1h', '30m', '1d')
            timestamp_col: Name of timestamp column

        Returns:
            DataFrame with rolling statistics:
                - timestamp: Window end timestamp
                - spread_mean: Mean spread in window
                - spread_median: Median spread in window
                - spread_std: Standard deviation in window
                - spread_min: Minimum spread in window
                - spread_max: Maximum spread in window

        Example:
            >>> rolling = analyzer.compute_rolling_spread(spreads, window='1h')
            >>> print(rolling.head())
        """
        if "spread_bps" not in spreads.columns:
            raise ValueError("Input DataFrame must have 'spread_bps' column.")

        # Ensure timestamp is datetime type
        df = spreads.with_columns([
            pl.col(timestamp_col).cast(pl.Datetime).alias("timestamp")
        ])

        # Sort by timestamp
        df = df.sort("timestamp")

        # Compute rolling statistics using group_by_dynamic
        rolling_stats = df.group_by_dynamic(
            "timestamp",
            every=window,
            period=window,
        ).agg([
            pl.col("spread_bps").mean().alias("spread_mean"),
            pl.col("spread_bps").median().alias("spread_median"),
            pl.col("spread_bps").std().alias("spread_std"),
            pl.col("spread_bps").min().alias("spread_min"),
            pl.col("spread_bps").max().alias("spread_max"),
            pl.col("spread_bps").count().alias("sample_count"),
        ])

        return rolling_stats

    def analyze_spread_distribution(
        self,
        spreads: pl.DataFrame,
        n_bins: int = 50,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Analyze the distribution of spreads.

        Args:
            spreads: DataFrame from compute_spreads()
            n_bins: Number of bins for histogram

        Returns:
            Tuple of (bin_edges, counts) for histogram plotting

        Example:
            >>> edges, counts = analyzer.analyze_spread_distribution(spreads)
            >>> import matplotlib.pyplot as plt
            >>> plt.hist(edges[:-1], edges, weights=counts)
        """
        if "spread_bps" not in spreads.columns:
            raise ValueError("Input DataFrame must have 'spread_bps' column.")

        spread_values = spreads["spread_bps"].to_numpy()
        counts, bin_edges = np.histogram(spread_values, bins=n_bins)

        return bin_edges, counts

    def compute_effective_spread(
        self,
        trades: pl.DataFrame,
        orderbook: pl.DataFrame,
        trade_price_col: str = "price",
        trade_side_col: str = "side",
        timestamp_col: str = "timestamp",
    ) -> pl.DataFrame:
        """
        Compute effective spreads from actual trade executions.

        Effective spread measures the actual cost paid relative to the mid-price
        at the time of execution. This can differ from quoted spread due to:
        - Price improvement (trading inside the spread)
        - Adverse selection (trading at worse prices during volatility)

        Args:
            trades: DataFrame with executed trades
            orderbook: DataFrame with bid/ask quotes
            trade_price_col: Column name for trade price
            trade_side_col: Column name for trade side ('buy' or 'sell')
            timestamp_col: Column name for timestamp

        Returns:
            DataFrame with effective spreads:
                - timestamp: Trade timestamp
                - trade_price: Execution price
                - mid_price: Mid-price at execution time
                - side: Trade side
                - effective_spread_bps: (|trade_price - mid_price| / mid_price) * 2 * 10000

        Example:
            >>> effective_spreads = analyzer.compute_effective_spread(trades, orderbook)
            >>> avg_effective = effective_spreads['effective_spread_bps'].mean()
        """
        # First compute mid-prices from orderbook
        orderbook_with_mid = orderbook.with_columns([
            ((pl.col("bid_price") + pl.col("ask_price")) / 2).alias("mid_price")
        ]).select([timestamp_col, "mid_price"])

        # Join trades with orderbook (use asof join for closest timestamp)
        trades_with_mid = trades.sort(timestamp_col).join_asof(
            orderbook_with_mid.sort(timestamp_col),
            on=timestamp_col,
            strategy="backward"
        )

        # Compute effective spread
        # Formula: 2 * |price - mid| / mid * 10000
        # The factor of 2 makes it comparable to quoted spread (round-trip cost)
        result = trades_with_mid.with_columns([
            (2 * (pl.col(trade_price_col) - pl.col("mid_price")).abs() / pl.col("mid_price") * 10000)
            .alias("effective_spread_bps")
        ]).select([
            pl.col(timestamp_col).alias("timestamp"),
            pl.col(trade_price_col).alias("trade_price"),
            pl.col("mid_price"),
            pl.col(trade_side_col).alias("side"),
            pl.col("effective_spread_bps"),
        ])

        return result
