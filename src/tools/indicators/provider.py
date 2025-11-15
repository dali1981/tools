"""
Indicator providers for cross-sectional factor computation.

Separates indicator computation from factor logic following the Provider pattern.
Similar to MarketDataProvider, this abstraction allows strategies to focus on factor
logic while delegating indicator computation to specialized providers.

Architecture:
- IndicatorProvider (ABC): Interface for computing indicators across symbols
- SingleIndicatorProvider: Computes a single indicator for cross-section
- MockIndicatorProvider: Returns pre-defined values for testing

Example:
    >>> from tools.indicators import RSI, ScalarMultiply
    >>> from tools.indicators.provider import SingleIndicatorProvider
    >>> from tools.market_data import BinanceMarketDataProvider
    >>>
    >>> # Create provider with inverted RSI
    >>> indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
    >>> provider = SingleIndicatorProvider(indicator)
    >>>
    >>> # Get indicator values for cross-section
    >>> data_provider = BinanceMarketDataProvider(exchange)
    >>> values = provider.get_values(
    ...     symbols=["BTCUSDT", "ETHUSDT"],
    ...     data_provider=data_provider,
    ...     lookback_bars=100,
    ...     interval="1h"
    ... )
    >>> # values = {"BTCUSDT": -65.4, "ETHUSDT": -32.1}
"""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Union
import polars as pl
import pandas as pd

from tools.indicators import Indicator, IndicatorExecutor

if TYPE_CHECKING:
    from tools.market_data import LiveMarketDataProvider, HistoricalMarketDataProvider


class IndicatorProvider(ABC):
    """
    Abstract base class for providing indicator values across symbols.

    Separates indicator computation from strategy logic, enabling:
    - Testability: Mock providers for testing factor logic without computation
    - Reusability: Pre-compute indicators once, use in multiple strategies
    - Flexibility: Swap computation implementations (single, batch, cached, remote)

    Follows the Provider pattern used in MarketDataProvider.

    UPDATED: Now accepts Union[LiveMarketDataProvider, HistoricalMarketDataProvider]
    to support both live trading and backtesting.
    """

    @abstractmethod
    def get_values(
        self,
        symbols: list[str],
        data_provider: Union['LiveMarketDataProvider', 'HistoricalMarketDataProvider'],
        lookback_bars: int = 100,
        interval: str = "1h",
    ) -> dict[str, float]:
        """
        Compute indicator values for symbols at latest timestamp.

        Args:
            symbols: List of symbols to compute for
            data_provider: Either Live or Historical market data provider
                          Both support get_ohlcv_multi() for fetching data
            lookback_bars: Bars of history to fetch for indicator computation
            interval: Timeframe (e.g., "1h", "4h", "1d")

        Returns:
            Dictionary mapping symbol to indicator value at latest timestamp
            Example: {"BTCUSDT": 65.4, "ETHUSDT": 32.1}

        Raises:
            IndicatorComputationError: If computation fails
        """
        pass

    @abstractmethod
    def get_required_lookback(self) -> int:
        """
        Get the minimum lookback bars required by this provider's indicator(s).

        This method queries the underlying indicator(s) for their lookback
        requirements. Used by backtest systems to determine how much historical
        data to fetch before the first strategy execution.

        Returns:
            Number of bars required for valid indicator computation

        Example:
            >>> from tools.indicators import RSI, ScalarMultiply
            >>> indicator = ScalarMultiply(RSI(period=14), -1.0)
            >>> provider = SingleIndicatorProvider(indicator)
            >>> provider.get_required_lookback()
            14
        """
        pass


class SingleIndicatorProvider(IndicatorProvider):
    """
    Computes a single indicator for cross-section of symbols.

    This is the standard provider for most factor strategies. It:
    1. Fetches OHLCV data for all symbols
    2. Computes indicator for each symbol independently
    3. Extracts latest value (or other aggregation)

    Example:
        >>> from tools.indicators import RSI, ScalarMultiply
        >>> indicator = ScalarMultiply(RSI(period=14), -1.0)
        >>> provider = SingleIndicatorProvider(indicator)
        >>> values = provider.get_values(symbols, data_provider)
    """

    def __init__(
        self,
        indicator: Indicator,
        executor: IndicatorExecutor | None = None,
        extraction: str = "latest",
    ):
        """
        Initialize single indicator provider.

        Args:
            indicator: Indicator to compute (e.g., RSI, MACD, composite)
            executor: IndicatorExecutor instance (creates default if None)
            extraction: Method to extract value from indicator series
                - "latest": Use last value (default)
                - "mean": Use mean of series
                - "max": Use maximum value
                - "min": Use minimum value

        Note:
            The executor parameter allows dependency injection for testing
            and backend selection (pandas, polars, pyarrow).
        """
        self.indicator = indicator
        self.executor = executor or IndicatorExecutor()
        self.extraction = extraction

    def get_values(
        self,
        symbols: list[str],
        data_provider: 'MarketDataProvider',
        lookback_bars: int = 100,
        interval: str = "1h",
    ) -> dict[str, float]:
        """
        Compute indicator values for symbols at latest timestamp.

        Implementation:
        1. Fetch OHLCV data for all symbols
        2. For each symbol:
           a. Filter to symbol-specific data
           b. Convert to Pandas (required by current executor)
           c. Compute indicator
           d. Extract value using configured method
        3. Return dict of {symbol: value}

        Args:
            symbols: List of symbols to compute for
            data_provider: Source of historical OHLCV data
            lookback_bars: Bars of history to fetch
            interval: Timeframe (e.g., "1h", "4h", "1d")

        Returns:
            Dictionary mapping symbol to indicator value

        Example:
            >>> provider = SingleIndicatorProvider(RSI(period=14))
            >>> values = provider.get_values(["BTCUSDT", "ETHUSDT"], data_provider)
            >>> values
            {"BTCUSDT": 65.4, "ETHUSDT": 32.1}
        """
        # Fetch data for all symbols
        df = data_provider.get_ohlcv_multi(
            symbols=symbols,
            interval=interval,
            limit=lookback_bars,
        )

        results = {}
        for symbol in symbols:
            # Filter to symbol-specific data
            symbol_df = df.filter(pl.col("symbol") == symbol).sort("timestamp")

            # Convert to Pandas (required by current executor)
            pd_df = symbol_df.to_pandas()

            # Compute indicator
            computed = self.executor.compute(self.indicator, pd_df)

            # Extract value using configured method
            value = self._extract_value(computed[self.indicator.output_field])
            results[symbol] = value

        return results

    def _extract_value(self, series: pd.Series) -> float:
        """
        Extract a single value from indicator series.

        Args:
            series: Pandas series of indicator values

        Returns:
            Extracted value based on configured extraction method

        Raises:
            ValueError: If extraction method is unknown
        """
        if len(series) == 0:
            return 0.0

        if self.extraction == "latest":
            value = series.iloc[-1]
            return value if not pd.isna(value) else 0.0
        elif self.extraction == "mean":
            return float(series.mean())
        elif self.extraction == "max":
            return float(series.max())
        elif self.extraction == "min":
            return float(series.min())
        else:
            raise ValueError(f"Unknown extraction method: {self.extraction}")

    def get_required_lookback(self) -> int:
        """
        Return the lookback requirement of the wrapped indicator.

        Delegates to the indicator's get_lookback_bars() method.

        Returns:
            Number of bars required for indicator computation

        Example:
            >>> indicator = RSI(period=14)
            >>> provider = SingleIndicatorProvider(indicator)
            >>> provider.get_required_lookback()
            14
        """
        return self.indicator.get_lookback_bars()

    def compute_all_vectorized(
        self,
        prices_df: pl.DataFrame,
        symbols: list[str],
    ) -> pl.DataFrame:
        """
        Compute indicator for all (timestamp, symbol) pairs at once.

        This is the TRUE vectorized computation: compute indicators on the
        entire dataset in one pass, not per-timestamp.

        Args:
            prices_df: Full price data (timestamp, symbol, OHLCV) for entire backtest period
            symbols: List of symbols to compute for

        Returns:
            DataFrame with columns: timestamp, symbol, indicator_value
            One row per (timestamp, symbol) combination

        Example:
            >>> provider = SingleIndicatorProvider(RSI(period=14))
            >>> indicator_df = provider.compute_all_vectorized(prices_df, symbols)
            >>> indicator_df.head()
            shape: (5, 3)
            ┌─────────────────────┬──────────┬─────────────────┐
            │ timestamp           │ symbol   │ indicator_value │
            │ ---                 │ ---      │ ---             │
            │ datetime            │ str      │ f64             │
            ╞═════════════════════╪══════════╪═════════════════╡
            │ 2025-10-01 00:00:00 │ BTCUSDT  │ 65.4            │
            │ 2025-10-01 00:00:00 │ ETHUSDT  │ 32.1            │
            │ ...                 │ ...      │ ...             │
            └─────────────────────┴──────────┴─────────────────┘
        """
        results = []

        # Loop over symbols (small: 20-100), not timestamps (large: 10000+)
        for symbol in symbols:
            # Filter to symbol-specific data
            symbol_df = prices_df.filter(pl.col("symbol") == symbol).sort("timestamp")

            # Skip if no data
            if symbol_df.is_empty():
                continue

            # Convert to Pandas (required by current executor)
            pd_df = symbol_df.to_pandas()

            # Compute indicator on FULL time series for this symbol
            computed = self.executor.compute(self.indicator, pd_df)

            # Build result DataFrame with timestamp index
            # Cast timestamp to datetime[ms] for consistency with rebalance timestamps
            result_df = pl.DataFrame({
                "timestamp": symbol_df["timestamp"].to_list(),
                "symbol": [symbol] * len(symbol_df),
                "indicator_value": computed[self.indicator.output_field].tolist(),
            }).with_columns([
                pl.col("timestamp").cast(pl.Datetime("ms"))  # Millisecond precision
            ])

            results.append(result_df)

        if not results:
            # Return empty DataFrame with correct schema
            return pl.DataFrame(
                schema={
                    "timestamp": pl.Datetime,
                    "symbol": pl.Utf8,
                    "indicator_value": pl.Float64,
                }
            )

        # Concatenate all symbols
        return pl.concat(results)


class MockIndicatorProvider(IndicatorProvider):
    """
    Mock provider for testing factor logic without computation.

    Returns pre-defined indicator values, allowing strategies to be tested
    in isolation without data fetching or indicator computation.

    Example:
        >>> # Test factor strategy with known indicator values
        >>> provider = MockIndicatorProvider({
        ...     "BTCUSDT": 30.0,  # Oversold (low RSI)
        ...     "ETHUSDT": 70.0,  # Overbought (high RSI)
        ... })
        >>> strategy = FactorStrategy(["BTCUSDT", "ETHUSDT"], provider)
        >>> result = strategy.generate_signals(mock_data_provider)
    """

    def __init__(self, values: dict[str, float]):
        """
        Initialize mock provider with pre-defined values.

        Args:
            values: Dictionary mapping symbol to indicator value
                Example: {"BTCUSDT": 65.4, "ETHUSDT": 32.1}
        """
        self.values = values

    def get_values(
        self,
        symbols: list[str],
        data_provider: 'MarketDataProvider',
        lookback_bars: int = 100,
        interval: str = "1h",
    ) -> dict[str, float]:
        """
        Return pre-defined indicator values.

        Args:
            symbols: List of symbols to get values for
            data_provider: Used to determine current timestamp (for time-varying mocks)
            lookback_bars: Ignored (not used by mock)
            interval: Ignored (not used by mock)

        Returns:
            Dictionary with pre-defined values for requested symbols
            If a symbol is not in pre-defined values, returns 0.0

            Supports two value formats:
            1. Symbol-only: {"BTCUSDT": 65.4} - same value for all timestamps
            2. Timestamp-aware: {(timestamp, "BTCUSDT"): 65.4} - varies by timestamp

        Example:
            >>> # Symbol-only (constant values)
            >>> provider = MockIndicatorProvider({"BTCUSDT": 65.4})
            >>> provider.get_values(["BTCUSDT", "ETHUSDT"], None)
            {"BTCUSDT": 65.4, "ETHUSDT": 0.0}

            >>> # Timestamp-aware (time-varying values)
            >>> import polars as pl
            >>> from datetime import datetime
            >>> ts = datetime(2025, 1, 1)
            >>> provider = MockIndicatorProvider({(ts, "BTCUSDT"): 65.4})
            >>> # Fetch latest timestamp from data provider
            >>> provider.get_values(["BTCUSDT"], data_provider, interval="1h")
            {"BTCUSDT": 65.4}
        """
        # Try to determine current timestamp from data provider
        current_timestamp = None
        if data_provider is not None:
            try:
                # Fetch recent data to get latest timestamp
                df = data_provider.get_ohlcv_multi(
                    symbols=symbols,
                    interval=interval,
                    limit=1,  # Just need latest timestamp
                )
                if not df.is_empty():
                    current_timestamp = df["timestamp"].max()
            except Exception:
                pass  # If fetch fails, fall back to symbol-only lookup

        # Look up values with timestamp-aware keys first, fall back to symbol-only
        result = {}
        for symbol in symbols:
            if current_timestamp is not None:
                # Try (timestamp, symbol) tuple first
                value = self.values.get((current_timestamp, symbol))
                if value is not None:
                    result[symbol] = value
                    continue

            # Fall back to symbol-only lookup
            result[symbol] = self.values.get(symbol, 0.0)

        return result

    def get_required_lookback(self) -> int:
        """
        Return minimal lookback for mock provider.

        Mock providers don't need historical data since they return pre-defined
        values. Returns 1 as the minimum valid lookback.

        Returns:
            1 (minimal lookback for mocked indicators)
        """
        return 1

    def compute_all_vectorized(
        self,
        prices_df: 'pl.DataFrame',
        symbols: list[str],
    ) -> 'pl.DataFrame':
        """
        Return mock indicator values for all (timestamp, symbol) pairs.

        Args:
            prices_df: Historical price data with timestamp and symbol columns
            symbols: List of symbols to compute for

        Returns:
            DataFrame with columns (timestamp, symbol, indicator_value)
            If values dict contains (timestamp, symbol) tuples as keys, uses those.
            Otherwise uses symbol-only keys (same value for all timestamps).
        """
        import polars as pl

        # Get unique timestamps from price data
        timestamps = sorted(prices_df["timestamp"].unique().to_list())

        # Build result rows
        rows = []
        for ts in timestamps:
            for symbol in symbols:
                # Try (timestamp, symbol) tuple first, fall back to symbol only
                value = self.values.get((ts, symbol), self.values.get(symbol, 0.0))
                rows.append({
                    "timestamp": ts,
                    "symbol": symbol,
                    "indicator_value": value,
                })

        # Cast timestamp to datetime[ms] for consistency with rebalance timestamps
        result_df = pl.DataFrame(rows)
        if not result_df.is_empty():
            result_df = result_df.with_columns([
                pl.col("timestamp").cast(pl.Datetime("ms"))
            ])
        return result_df
