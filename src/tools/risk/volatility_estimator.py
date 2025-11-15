"""
Volatility estimation for risk-adjusted position sizing.

This module provides multiple volatility estimators for computing asset volatility
from historical OHLCV data. Volatility estimates are used for volatility-targeted
position sizing in the risk management pipeline.

Architecture:
    - Separates volatility estimation (risk measure) from strategy signals
    - Pre-computation pattern: compute all volatilities upfront, store in DataFrame
    - Supports multiple estimation methods with different efficiency/accuracy tradeoffs

Estimation Methods:
    1. Simple (Close-to-Close): Standard deviation of log returns
       - Pros: Simple, widely used
       - Cons: Ignores intraday information, assumes no gaps

    2. EWMA (Exponentially Weighted): RiskMetrics approach
       - Pros: More responsive to recent volatility
       - Cons: Requires tuning of decay parameter (lambda)

    3. Parkinson (High-Low): Uses daily high-low range
       - Pros: 5x more efficient than close-to-close
       - Cons: Assumes continuous trading, no gaps (Brownian motion)

    4. Yang-Zhang (OHLC): Combines open, high, low, close
       - Pros: Most efficient, handles gaps and drift, best for crypto
       - Cons: More complex, requires all OHLC data

References:
    - Parkinson (1980): "The Extreme Value Method for Estimating the Variance of the Rate of Return"
    - Yang & Zhang (2000): "Drift-Independent Volatility Estimation Based on High, Low, Open, and Close Prices"
    - RiskMetrics (1996): "Technical Document", J.P. Morgan
"""

from enum import Enum
from typing import Dict, List, Optional

import polars as pl
import numpy as np
from pydantic import BaseModel, ConfigDict, Field


class VolatilityMethod(str, Enum):
    """Volatility estimation method."""

    SIMPLE = "simple"
    EWMA = "ewma"
    PARKINSON = "parkinson"
    YANG_ZHANG = "yang_zhang"


class VolatilityEstimates(BaseModel):
    """
    Pre-computed volatility estimates for backtesting.

    Attributes:
        estimates_df: DataFrame with columns [timestamp, symbol, volatility]
        method: Estimation method used
        window: Lookback window in bars
        annualization_factor: Factor to annualize volatility (e.g., sqrt(252) for daily)
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    estimates_df: pl.DataFrame
    method: VolatilityMethod
    window: int
    annualization_factor: float

    def get_at(self, timestamp: np.datetime64, symbol: str) -> Optional[float]:
        """
        Get volatility estimate for a specific timestamp and symbol.

        Args:
            timestamp: Timestamp to query
            symbol: Symbol to query

        Returns:
            Volatility estimate (annualized), or None if not available
        """
        result = self.estimates_df.filter(
            (pl.col("timestamp") == timestamp) & (pl.col("symbol") == symbol)
        )

        if result.height == 0:
            return None

        return result["volatility"][0]

    def get_latest(self, symbols: List[str]) -> Dict[str, float]:
        """
        Get latest volatility estimates for given symbols.

        Args:
            symbols: List of symbols to query

        Returns:
            Dictionary mapping symbol to latest volatility estimate
        """
        latest = (
            self.estimates_df
            .filter(pl.col("symbol").is_in(symbols))
            .sort("timestamp")
            .group_by("symbol")
            .last()
        )

        return dict(zip(latest["symbol"].to_list(), latest["volatility"].to_list()))


class VolatilityEstimator:
    """
    Estimates asset volatility using multiple methods.

    This class implements four volatility estimation methods:
    - Simple: Close-to-close returns
    - EWMA: Exponentially weighted moving average
    - Parkinson: High-low range
    - Yang-Zhang: Open-high-low-close

    Usage:
        estimator = VolatilityEstimator(window=20, annualization_factor=np.sqrt(252))

        # Pre-compute volatilities for backtest
        vol_estimates = estimator.compute_historical(
            prices_df=ohlcv_data,
            symbols=["BTCUSDT", "ETHUSDT"],
            method=VolatilityMethod.YANG_ZHANG
        )

        # Access during backtest
        btc_vol = vol_estimates.get_at(timestamp, "BTCUSDT")
    """

    def __init__(
        self,
        window: int = 20,
        annualization_factor: float = np.sqrt(252),
        ewma_lambda: float = 0.94,
        volatility_floor: float = 0.001,
    ):
        """
        Initialize volatility estimator.

        Args:
            window: Lookback window in bars for rolling calculations
            annualization_factor: Factor to annualize volatility
                - Daily: sqrt(252) ≈ 15.87
                - Hourly: sqrt(365 * 24) ≈ 93.27
                - 5-minute: sqrt(365 * 24 * 12) ≈ 322.75
            ewma_lambda: Decay parameter for EWMA (default: 0.94, RiskMetrics standard)
            volatility_floor: Minimum volatility to prevent division by zero
        """
        self.window = window
        self.annualization_factor = annualization_factor
        self.ewma_lambda = ewma_lambda
        self.volatility_floor = volatility_floor

    def compute_historical(
        self,
        prices_df: pl.DataFrame,
        symbols: List[str],
        method: VolatilityMethod = VolatilityMethod.YANG_ZHANG,
    ) -> VolatilityEstimates:
        """
        Pre-compute volatility estimates for all (timestamp, symbol) pairs.

        This method computes volatilities for the entire price history, enabling
        fast lookups during backtesting without recomputation.

        Args:
            prices_df: DataFrame with columns [timestamp, symbol, open, high, low, close, volume]
            symbols: List of symbols to compute volatilities for
            method: Estimation method to use

        Returns:
            VolatilityEstimates object containing pre-computed DataFrame

        Example:
            >>> prices_df = pl.DataFrame({
            ...     "timestamp": [...],
            ...     "symbol": ["BTCUSDT", "ETHUSDT", ...],
            ...     "open": [...],
            ...     "high": [...],
            ...     "low": [...],
            ...     "close": [...],
            ... })
            >>> estimator = VolatilityEstimator(window=20)
            >>> vol_estimates = estimator.compute_historical(prices_df, ["BTCUSDT"], method="yang_zhang")
            >>> vol_estimates.estimates_df.head()
            shape: (5, 3)
            ┌─────────────────────┬──────────┬────────────┐
            │ timestamp           │ symbol   │ volatility │
            ├─────────────────────┼──────────┼────────────┤
            │ 2024-01-01 00:00:00 │ BTCUSDT  │ 0.45       │
            │ 2024-01-02 00:00:00 │ BTCUSDT  │ 0.42       │
            │ ...                 │ ...      │ ...        │
            └─────────────────────┴──────────┴────────────┘
        """
        # Filter to requested symbols
        df = prices_df.filter(pl.col("symbol").is_in(symbols))

        # Route to appropriate method
        if method == VolatilityMethod.SIMPLE:
            vol_df = self._compute_simple(df)
        elif method == VolatilityMethod.EWMA:
            vol_df = self._compute_ewma(df)
        elif method == VolatilityMethod.PARKINSON:
            vol_df = self._compute_parkinson(df)
        elif method == VolatilityMethod.YANG_ZHANG:
            vol_df = self._compute_yang_zhang(df)
        else:
            raise ValueError(f"Unknown volatility method: {method}")

        # Apply volatility floor and annualize
        vol_df = vol_df.with_columns([
            (pl.col("volatility").clip(lower_bound=self.volatility_floor) * self.annualization_factor)
            .alias("volatility")
        ])

        return VolatilityEstimates(
            estimates_df=vol_df,
            method=method,
            window=self.window,
            annualization_factor=self.annualization_factor,
        )

    def _compute_simple(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Simple volatility: Standard deviation of close-to-close log returns.

        Formula:
            σ_simple = sqrt(1/(n-1) * Σ(log(C_t / C_{t-1}) - μ)^2)

        where:
            C_t = close price at time t
            μ = mean log return
            n = window size

        Args:
            df: DataFrame with columns [timestamp, symbol, close]

        Returns:
            DataFrame with columns [timestamp, symbol, volatility]
        """
        result = (
            df
            .sort(["symbol", "timestamp"])
            .with_columns([
                # Compute log returns
                (pl.col("close").log() - pl.col("close").shift(1).log())
                .over("symbol")
                .alias("log_return")
            ])
            .with_columns([
                # Rolling standard deviation of log returns
                pl.col("log_return")
                .rolling_std(window_size=self.window)
                .over("symbol")
                .alias("volatility")
            ])
            .select(["timestamp", "symbol", "volatility"])
        )

        return result

    def _compute_ewma(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        EWMA volatility: Exponentially weighted moving average (RiskMetrics).

        Formula:
            σ_t^2 = λ * σ_{t-1}^2 + (1 - λ) * r_t^2
            σ_EWMA = sqrt(σ_t^2)

        where:
            λ = decay parameter (default: 0.94, RiskMetrics standard)
            r_t = log return at time t

        The EWMA gives more weight to recent observations, making it more
        responsive to volatility regime changes.

        Args:
            df: DataFrame with columns [timestamp, symbol, close]

        Returns:
            DataFrame with columns [timestamp, symbol, volatility]
        """
        result = (
            df
            .sort(["symbol", "timestamp"])
            .with_columns([
                # Compute log returns
                (pl.col("close").log() - pl.col("close").shift(1).log())
                .over("symbol")
                .alias("log_return")
            ])
            .with_columns([
                # Squared returns
                (pl.col("log_return") ** 2).alias("squared_return")
            ])
            .with_columns([
                # EWMA of squared returns (variance)
                pl.col("squared_return")
                .ewm_mean(alpha=1 - self.ewma_lambda)
                .over("symbol")
                .alias("variance")
            ])
            .with_columns([
                # Volatility is square root of variance
                pl.col("variance").sqrt().alias("volatility")
            ])
            .select(["timestamp", "symbol", "volatility"])
        )

        return result

    def _compute_parkinson(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Parkinson volatility: High-low range estimator.

        Formula:
            σ_Parkinson = sqrt(1/(4*n*ln(2)) * Σ(ln(H_t / L_t))^2)

        where:
            H_t = high price at time t
            L_t = low price at time t
            n = window size

        The Parkinson estimator is about 5 times more efficient than the
        close-to-close estimator because it uses intraday range information.

        Assumptions:
            - Continuous trading (no gaps)
            - Geometric Brownian motion with zero drift

        Args:
            df: DataFrame with columns [timestamp, symbol, high, low]

        Returns:
            DataFrame with columns [timestamp, symbol, volatility]
        """
        # Parkinson constant: 1 / (4 * ln(2))
        parkinson_constant = 1.0 / (4.0 * np.log(2.0))

        result = (
            df
            .sort(["symbol", "timestamp"])
            .with_columns([
                # Squared log high-low ratio
                ((pl.col("high").log() - pl.col("low").log()) ** 2).alias("hl_squared")
            ])
            .with_columns([
                # Rolling mean of squared log ratios
                pl.col("hl_squared")
                .rolling_mean(window_size=self.window)
                .over("symbol")
                .alias("mean_hl_squared")
            ])
            .with_columns([
                # Parkinson volatility
                (pl.col("mean_hl_squared") * parkinson_constant).sqrt().alias("volatility")
            ])
            .select(["timestamp", "symbol", "volatility"])
        )

        return result

    def _compute_yang_zhang(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Yang-Zhang volatility: Open-high-low-close estimator.

        Formula:
            σ_YZ^2 = σ_o^2 + k*σ_c^2 + (1-k)*σ_rs^2

        where:
            σ_o^2 = Overnight volatility (close-to-open)
            σ_c^2 = Open-to-close volatility (Rogers-Satchell)
            σ_rs^2 = Rogers-Satchell volatility
            k = 0.34 / (1.34 + (n+1)/(n-1))

        Components:
            - Overnight: ln(O_t / C_{t-1})
            - Open-to-close: ln(C_t / O_t)
            - Rogers-Satchell: ln(H_t/C_t)*ln(H_t/O_t) + ln(L_t/C_t)*ln(L_t/O_t)

        The Yang-Zhang estimator is the most efficient OHLC estimator. It:
            - Handles opening gaps (accounts for overnight volatility)
            - Is independent of drift (no bias from trending prices)
            - Uses all OHLC information efficiently

        Best for: Crypto markets with 24/7 trading and frequent gaps.

        Args:
            df: DataFrame with columns [timestamp, symbol, open, high, low, close]

        Returns:
            DataFrame with columns [timestamp, symbol, volatility]
        """
        # Yang-Zhang constant k
        n = self.window
        k = 0.34 / (1.34 + (n + 1) / (n - 1))

        result = (
            df
            .sort(["symbol", "timestamp"])
            .with_columns([
                # Overnight volatility: close-to-open
                (pl.col("open").log() - pl.col("close").shift(1).log())
                .over("symbol")
                .alias("overnight_return"),

                # Open-to-close return
                (pl.col("close").log() - pl.col("open").log()).alias("oc_return"),

                # Rogers-Satchell components
                (
                    (pl.col("high").log() - pl.col("close").log()) *
                    (pl.col("high").log() - pl.col("open").log())
                ).alias("rs_high"),
                (
                    (pl.col("low").log() - pl.col("close").log()) *
                    (pl.col("low").log() - pl.col("open").log())
                ).alias("rs_low"),
            ])
            .with_columns([
                # Squared overnight returns
                (pl.col("overnight_return") ** 2).alias("overnight_squared"),

                # Squared open-to-close returns
                (pl.col("oc_return") ** 2).alias("oc_squared"),

                # Rogers-Satchell variance
                (pl.col("rs_high") + pl.col("rs_low")).alias("rs_variance"),
            ])
            .with_columns([
                # Rolling mean of each component
                pl.col("overnight_squared")
                .rolling_mean(window_size=self.window)
                .over("symbol")
                .alias("sigma_o_squared"),

                pl.col("oc_squared")
                .rolling_mean(window_size=self.window)
                .over("symbol")
                .alias("sigma_c_squared"),

                pl.col("rs_variance")
                .rolling_mean(window_size=self.window)
                .over("symbol")
                .alias("sigma_rs_squared"),
            ])
            .with_columns([
                # Yang-Zhang variance: combine components
                (
                    pl.col("sigma_o_squared") +
                    k * pl.col("sigma_c_squared") +
                    (1 - k) * pl.col("sigma_rs_squared")
                ).alias("yz_variance")
            ])
            .with_columns([
                # Yang-Zhang volatility
                pl.col("yz_variance").sqrt().alias("volatility")
            ])
            .select(["timestamp", "symbol", "volatility"])
        )

        return result
