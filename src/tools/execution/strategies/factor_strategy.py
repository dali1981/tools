"""
Factor-based trading strategy.

Implements cross-sectional ranking strategy using inverted RSI as factor.
Matches the strategy from examples/10_multi_asset_factor_backtest.ipynb.
"""

import polars as pl
import pandas as pd
from typing import TYPE_CHECKING

from tools.indicators import RSI, ScalarMultiply, IndicatorExecutor

if TYPE_CHECKING:
    from tools.execution import BinanceExecutor


class FactorStrategy:
    """
    Cross-sectional factor strategy using inverted RSI.

    Strategy:
    1. Compute RSI(14) for each symbol
    2. Invert RSI values (factor = -1 * RSI)
    3. Rank symbols by factor value (higher = better)
    4. Long top half, short bottom half with equal weights

    This is a mean-reversion strategy:
    - High RSI (overbought) → Low inverted RSI → Short
    - Low RSI (oversold) → High inverted RSI → Long

    Example:
        >>> strategy = FactorStrategy(symbols=["BTCUSDT", "ETHUSDT"])
        >>> df = strategy.fetch_data(executor, lookback_bars=100)
        >>> factors = strategy.compute_factor(df)
        >>> weights = strategy.rank_and_weight(factors)
        >>> # weights = {"BTCUSDT": 0.5, "ETHUSDT": -0.5}
    """

    def __init__(
        self,
        symbols: list[str],
        rsi_period: int = 14,
        max_leverage: float = 1.0,
        allow_short: bool = False,
    ):
        """
        Initialize factor strategy.

        Args:
            symbols: List of trading symbols
            rsi_period: RSI lookback period (default 14)
            max_leverage: Maximum gross leverage (sum of absolute weights).
                         Default 1.0 for spot trading (no leverage).
                         Set > 1.0 for futures/margin trading.
            allow_short: Allow short positions (negative weights).
                        Default False for spot trading (can't short).
                        Set True for futures/margin trading.
        """
        self.symbols = symbols
        self.rsi_period = rsi_period
        self.max_leverage = max_leverage
        self.allow_short = allow_short

        # Create indicator: ScalarMultiply(RSI(14), -1.0)
        self.indicator = ScalarMultiply(
            RSI(period=rsi_period, field='close'),
            -1.0
        )
        self.executor = IndicatorExecutor()

    def fetch_data(
        self,
        executor: 'BinanceExecutor',
        lookback_bars: int = 100
    ) -> pl.DataFrame:
        """
        Fetch market data from Binance.

        Args:
            executor: BinanceExecutor instance
            lookback_bars: Number of 1h bars to fetch

        Returns:
            Polars DataFrame with OHLCV data for all symbols
        """
        data = []
        for symbol in self.symbols:
            try:
                klines = executor.client.get_klines(
                    symbol=symbol,
                    interval="1h",
                    limit=lookback_bars
                )

                for kline in klines:
                    data.append({
                        "symbol": symbol,
                        "timestamp": pd.to_datetime(kline[0], unit='ms'),
                        "open": float(kline[1]),
                        "high": float(kline[2]),
                        "low": float(kline[3]),
                        "close": float(kline[4]),
                        "volume": float(kline[5]),
                    })

            except Exception as e:
                raise RuntimeError(f"Failed to fetch data for {symbol}: {e}")

        if not data:
            raise RuntimeError("No data fetched for any symbol")

        return pl.DataFrame(data)

    def compute_factor(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Compute factor values for each symbol.

        Factor = -1 * RSI(14)

        Args:
            df: Market data (OHLCV) for all symbols

        Returns:
            DataFrame with columns: symbol, factor_value
        """
        factors = []

        for symbol in df["symbol"].unique():
            symbol_df = df.filter(pl.col("symbol") == symbol).sort("timestamp")
            pd_df = symbol_df.to_pandas()

            # Compute inverted RSI
            result = self.executor.compute(self.indicator, pd_df)

            # Get latest factor value using validated output_field property
            latest_factor = result[self.indicator.output_field].iloc[-1]

            factors.append({
                "symbol": symbol,
                "factor_value": latest_factor if not pd.isna(latest_factor) else 0.0,
            })

        return pl.DataFrame(factors)

    def rank_and_weight(self, factors: pl.DataFrame) -> dict[str, float]:
        """
        Generate portfolio weights via cross-sectional ranking.

        Strategy:
        - Rank symbols by factor value (higher = better)
        - Top 50% → Equal-weight long positions (total 50% of portfolio)
        - Bottom 50% → Equal-weight short positions (total -50% of portfolio)
        - Apply leverage and shorting constraints based on configuration

        Args:
            factors: DataFrame with columns: symbol, factor_value

        Returns:
            Dict mapping symbol to target weight

        Note:
            - If allow_short=False: Shorts are filtered out, longs are renormalized
            - If sum(|weights|) > max_leverage: All weights are scaled down
        """
        import logging
        logger = logging.getLogger(__name__)

        # Sort by factor value (descending)
        ranked = factors.sort("factor_value", descending=True)

        n_symbols = len(ranked)
        n_long = n_symbols // 2

        weights = {}

        # Top half: long positions
        long_symbols = ranked[:n_long]["symbol"].to_list()
        if long_symbols:
            long_weight = 0.5 / len(long_symbols)
            for symbol in long_symbols:
                weights[symbol] = long_weight

        # Bottom half: short positions (if allowed)
        short_symbols = ranked[n_long:]["symbol"].to_list()
        if short_symbols and self.allow_short:
            short_weight = -0.5 / len(short_symbols)
            for symbol in short_symbols:
                weights[symbol] = short_weight
        elif short_symbols and not self.allow_short:
            # Filter out shorts, set to 0
            for symbol in short_symbols:
                weights[symbol] = 0.0
            logger.debug(f"Filtered out {len(short_symbols)} short positions (allow_short=False)")

        # Calculate gross leverage (sum of absolute weights)
        gross_leverage = sum(abs(w) for w in weights.values())

        # Normalize weights if exceeding max leverage
        if gross_leverage > self.max_leverage:
            scale_factor = self.max_leverage / gross_leverage
            original_weights = weights.copy()
            weights = {sym: w * scale_factor for sym, w in weights.items()}
            logger.info(
                f"Scaled weights: gross_leverage {gross_leverage:.2f} > "
                f"max_leverage {self.max_leverage:.2f}, "
                f"scale_factor={scale_factor:.4f}"
            )
            logger.debug(f"Original weights: {original_weights}")
            logger.debug(f"Scaled weights: {weights}")

        return weights
