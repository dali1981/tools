"""
Portfolio construction from factor signals.

Converts factor values from strategies into portfolio weights using
cross-sectional ranking.
"""
from datetime import datetime
from typing import Dict
import polars as pl

from tools.core.models import StrategyResult, PortfolioWeights


class PortfolioConstructor:
    """
    Convert strategy factors to portfolio weights using cross-sectional ranking.

    Strategy: Top 50% factors → long, bottom 50% → short
    Equal-weight allocation within each group.

    This is the factors module's responsibility, NOT the strategy's responsibility.

    Example:
        >>> constructor = PortfolioConstructor()
        >>> strategy_result = strategy.generate_signals(executor)
        >>> weights = constructor.construct_portfolio(strategy_result)
        >>> print(weights.weights)  # {"BTCUSDT": 0.5, "ETHUSDT": -0.5}
    """

    def __init__(self):
        """Initialize portfolio constructor."""
        pass

    def construct_portfolio(self, strategy_result: StrategyResult) -> PortfolioWeights:
        """
        Construct portfolio weights from strategy signals using cross-sectional ranking.

        Algorithm:
        1. Rank symbols by factor value (high to low)
        2. Top 50% → long positions (equal weight)
        3. Bottom 50% → short positions (equal weight)
        4. Sum(weights) = 0, Sum(abs(weights)) = 1

        Args:
            strategy_result: Complete strategy output with factor signals

        Returns:
            PortfolioWeights with equal-weight long/short allocation

        Example:
            Input factors:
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

        # Split into top 50% and bottom 50%
        n_symbols = len(ranked_symbols)
        n_long = n_symbols // 2
        n_short = n_symbols - n_long

        # Equal weight within each group
        # Long group gets positive weight, short group gets negative weight
        weights: Dict[str, float] = {}

        # Top 50% → long
        for i in range(n_long):
            symbol = ranked_symbols[i][0]
            weights[symbol] = 0.5 / n_long if n_long > 0 else 0.0

        # Bottom 50% → short
        for i in range(n_long, n_symbols):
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
            Top 50% factors → positive weights (long)
            Bottom 50% factors → negative weights (short)

        Example:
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
        """
        # Rank within each timestamp group (high factor value → rank 1)
        # Use Polars over() for windowed operations
        weights_df = indicator_df.with_columns([
            pl.col("indicator_value")
              .rank(method="ordinal", descending=True)
              .over("timestamp")  # Rank within each timestamp group
              .alias("rank")
        ])

        # Count symbols per timestamp
        weights_df = weights_df.with_columns([
            pl.col("symbol")
              .count()
              .over("timestamp")
              .alias("n_symbols")
        ])

        # Calculate median rank (top 50% threshold)
        weights_df = weights_df.with_columns([
            (pl.col("n_symbols") / 2.0).alias("median_rank")
        ])

        # Assign weights based on rank
        # Top 50% (rank <= median) → long (+0.5 / n_long)
        # Bottom 50% (rank > median) → short (-0.5 / n_short)
        weights_df = weights_df.with_columns([
            pl.when(pl.col("rank") <= pl.col("median_rank"))
              .then(0.5 / pl.col("median_rank"))  # Long weight
              .otherwise(-0.5 / (pl.col("n_symbols") - pl.col("median_rank")))  # Short weight
              .alias("weight")
        ])

        # Select final columns
        return weights_df.select(["timestamp", "symbol", "weight"])
