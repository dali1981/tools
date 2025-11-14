"""
Portfolio construction from factor signals.

Converts factor values from strategies into portfolio weights using
cross-sectional ranking.
"""
from datetime import datetime
from typing import Dict, Optional
import polars as pl
import logging

from tools.core.models import StrategyResult, PortfolioWeights

logger = logging.getLogger(__name__)


class PortfolioConstructor:
    """
    Convert strategy factors to portfolio weights using cross-sectional ranking.

    Strategy: Top K factors → long, bottom K → short (or top/bottom 50% if K not specified)
    Equal-weight allocation within each group.

    This is the factors module's responsibility, NOT the strategy's responsibility.

    Args:
        top_k: Number of top/bottom symbols to select. If None, uses 50% split.

    Example:
        >>> # Default: 50% split
        >>> constructor = PortfolioConstructor()
        >>> weights = constructor.construct_portfolio(strategy_result)

        >>> # Top 3 longs + bottom 3 shorts
        >>> constructor = PortfolioConstructor(top_k=3)
        >>> weights = constructor.construct_portfolio(strategy_result)
    """

    def __init__(self, top_k: Optional[int] = None):
        """
        Initialize portfolio constructor.

        Args:
            top_k: Number of top/bottom symbols to select for long/short positions.
                   If None, uses default 50% split. Must be > 0 if specified.

        Raises:
            ValueError: If top_k <= 0
        """
        if top_k is not None and top_k <= 0:
            raise ValueError(f"top_k must be > 0, got {top_k}")
        self.top_k = top_k

    def construct_portfolio(self, strategy_result: StrategyResult) -> PortfolioWeights:
        """
        Construct portfolio weights from strategy signals using cross-sectional ranking.

        Algorithm:
        1. Rank symbols by factor value (high to low)
        2. Select top K (or top 50% if K not specified) → long positions (equal weight)
        3. Select bottom K (or bottom 50% if K not specified) → short positions (equal weight)
        4. Sum(weights) = 0, Sum(abs(weights)) = 1

        Args:
            strategy_result: Complete strategy output with factor signals

        Returns:
            PortfolioWeights with equal-weight long/short allocation

        Example (default behavior, top_k=None):
            Input factors (4 symbols):
                BTCUSDT: -85 (inverted RSI, high → bullish)
                ETHUSDT: -45
                BNBUSDT: -25
                SOLUSDT: -15 (inverted RSI, low → bearish)

            Ranking: BTC > ETH > BNB > SOL
            Top 50%: BTC, ETH (long)
            Bottom 50%: BNB, SOL (short)

            Output weights:
                BTCUSDT: +0.50
                ETHUSDT: +0.50
                BNBUSDT: -0.50
                SOLUSDT: -0.50

        Example (top_k=2):
            Input factors (10 symbols ranked):
                Top 2: BTC, ETH (long)
                Bottom 2: SOL, DOGE (short)
                Middle 6: ignored

            Output weights:
                BTCUSDT: +0.25 (2 longs, each gets 0.5/2)
                ETHUSDT: +0.25
                SOLUSDT: -0.25 (2 shorts, each gets -0.5/2)
                DOGEUSDT: -0.25
        """
        signals = strategy_result.signals

        if not signals:
            return PortfolioWeights(
                weights={},
                timestamp=strategy_result.timestamp,
                method="cross_sectional_ranking",
                metadata={"num_symbols": 0}
            )

        # Sort symbols by factor value (descending)
        ranked_symbols = sorted(
            signals.items(),
            key=lambda x: x[1].factor_value,
            reverse=True
        )

        n_symbols = len(ranked_symbols)

        # Determine number of longs and shorts
        if self.top_k is None:
            # Default: 50% split
            n_long = n_symbols // 2
            n_short = n_symbols - n_long
        else:
            # top_k specified: select top k longs and bottom k shorts
            n_long = min(self.top_k, n_symbols)
            n_short = min(self.top_k, n_symbols - n_long)

            # Warn if we can't get k longs and k shorts
            if n_long < self.top_k or n_short < self.top_k:
                logger.warning(
                    f"top_k={self.top_k} but only {n_symbols} symbols available. "
                    f"Using {n_long} longs and {n_short} shorts."
                )

        # Equal weight within each group
        # Long group gets positive weight, short group gets negative weight
        weights: Dict[str, float] = {}

        # Top k (or top 50%) → long
        for i in range(n_long):
            symbol = ranked_symbols[i][0]
            weights[symbol] = 0.5 / n_long if n_long > 0 else 0.0

        # Bottom k (or bottom 50%) → short
        # Select from the END of the ranked list
        for i in range(n_symbols - n_short, n_symbols):
            symbol = ranked_symbols[i][0]
            weights[symbol] = -0.5 / n_short if n_short > 0 else 0.0

        return PortfolioWeights(
            weights=weights,
            timestamp=datetime.now(),
            method="cross_sectional_ranking",
            metadata={
                "num_symbols": n_symbols,
                "num_long": n_long,
                "num_short": n_short,
                "strategy": strategy_result.metadata.get("strategy", "unknown"),
            }
        )

    def construct_all_vectorized(
        self,
        indicator_df: pl.DataFrame,
    ) -> pl.DataFrame:
        """
        Construct portfolio weights for ALL timestamps at once using table operations.

        True vectorized portfolio construction: rank within timestamp groups using
        Polars group_by operations instead of looping.

        Args:
            indicator_df: DataFrame with columns (timestamp, symbol, indicator_value)
                Contains pre-computed indicator values for all timestamps

        Returns:
            DataFrame with columns (timestamp, symbol, weight)
            Top K (or 50%) factors → positive weights (long)
            Bottom K (or 50%) factors → negative weights (short)

        Example (default, top_k=None):
            Input (indicator_df):
                timestamp            symbol    indicator_value
                2025-10-01 00:00:00  BTCUSDT   -85
                2025-10-01 00:00:00  ETHUSDT   -45
                2025-10-01 00:00:00  BNBUSDT   -25
                2025-10-01 00:00:00  SOLUSDT   -15
                2025-10-02 00:00:00  BTCUSDT   -90
                ...

            Output (weights_df):
                timestamp            symbol    weight
                2025-10-01 00:00:00  BTCUSDT   +0.50  (top 50%)
                2025-10-01 00:00:00  ETHUSDT   +0.50
                2025-10-01 00:00:00  BNBUSDT   -0.50  (bottom 50%)
                2025-10-01 00:00:00  SOLUSDT   -0.50
                2025-10-02 00:00:00  BTCUSDT   +0.50
                ...

        Example (top_k=2):
            Input: 10 symbols per timestamp
            Output: Top 2 longs (each +0.25), bottom 2 shorts (each -0.25), middle 6 filtered
        """
        # Rank within each timestamp group (high factor value → rank 1)
        base_df = indicator_df.with_columns([
            pl.col("indicator_value")
              .rank(method="ordinal", descending=True)
              .over("timestamp")
              .alias("rank"),
            pl.col("symbol").count().over("timestamp").alias("n_symbols"),
        ])

        if self.top_k is None:
            # Default: 50% split
            return (
                base_df
                .with_columns([
                    (pl.col("n_symbols") / 2.0).alias("median_rank")
                ])
                .with_columns([
                    pl.when(pl.col("rank") <= pl.col("median_rank"))
                      .then(0.5 / pl.col("median_rank"))
                      .otherwise(-0.5 / (pl.col("n_symbols") - pl.col("median_rank")))
                      .alias("weight")
                ])
                .select(["timestamp", "symbol", "weight"])
                .sort(["timestamp", "symbol"])
            )
        else:
            # top_k specified: select top k longs and bottom k shorts
            return (
                base_df
                .with_columns([
                    pl.min_horizontal(pl.lit(self.top_k), pl.col("n_symbols")).alias("n_long"),
                ])
                .with_columns([
                    pl.min_horizontal(
                        pl.lit(self.top_k),
                        pl.max_horizontal(pl.lit(0), pl.col("n_symbols") - pl.col("n_long"))
                    ).alias("n_short"),
                ])
                .with_columns([
                    (pl.col("n_symbols") - pl.col("n_short")).alias("short_cutoff")
                ])
                .with_columns([
                    pl.when(pl.col("rank") <= pl.col("n_long"))
                      .then(
                          pl.when(pl.col("n_long") > 0)
                            .then(0.5 / pl.col("n_long"))
                            .otherwise(0.0)
                      )
                      .when(pl.col("rank") > pl.col("short_cutoff"))
                      .then(
                          pl.when(pl.col("n_short") > 0)
                            .then(-0.5 / pl.col("n_short"))
                            .otherwise(0.0)
                      )
                      .otherwise(None)
                      .alias("weight")
                ])
                .filter(pl.col("weight").is_not_null())
                .select(["timestamp", "symbol", "weight"])
                .sort(["timestamp", "symbol"])
            )
