"""
End-to-end pipeline for multi-asset factor analysis.
"""
from typing import List, Optional, Dict, Any
import polars as pl
import pandas as pd

from .core.base import DataLoader
from .portfolio.weights import PortfolioWeights
from .exceptions import BacktestError

from ..indicators import Indicator, IndicatorExecutor


class FactorPipeline:
    """
    End-to-end pipeline for multi-asset factor analysis.

    Orchestrates the complete workflow:
    1. Load multi-asset data per symbol
    2. Compute indicators per asset
    3. Join to wide format
    4. Compute portfolio weights from factors using cross-sectional standardization

    Args:
        data_loader: DataLoader instance for fetching data
        indicators: List of indicators to compute as factors

    Example:
        from tools.factors import FactorPipeline
        from tools.factors.loaders import S3Loader  # DEPRECATED
        from tools.indicators import Momentum

        # DEPRECATED: S3Loader is deprecated, use DeltaLakeMarketDataProvider
        # This example is kept for backward compatibility
        pipeline = FactorPipeline(
            data_loader=S3Loader(
                table_path='s3://binance-data/warehouse/liquid_100_5m',
                symbols=['BTCUSDT', 'ETHUSDT', 'SOLUSDT'],
                start_date='2025-10-01',
                end_date='2025-10-31',
                endpoint_url='http://localhost:9000',
            ),
            indicators=[Momentum(period=10)],
        )

        # Run pipeline
        results = pipeline.run()

        # Access results
        print(results['summary'])
        print(results['weights'].head())
        print(results['wide_data'].head())
    """

    def __init__(
        self,
        data_loader: DataLoader,
        indicators: List[Indicator],
    ):
        self.data_loader = data_loader
        self.indicators = indicators

    def run(self) -> Dict[str, Any]:
        """
        Run the complete pipeline.

        Returns:
            Dictionary with:
            {
                'symbol_data': Dict[str, DataFrame] with indicators per symbol,
                'wide_data': Wide format DataFrame with all symbols,
                'weights': Portfolio weights over time,
                'summary': High-level summary
            }
        """
        # Step 1: Load data (returns Dict[str, DataFrame])
        print("Loading data...")
        symbol_data = self.data_loader.load()
        symbols = list(symbol_data.keys())
        total_rows = sum(len(df) for df in symbol_data.values())
        print(f"✓ Loaded {total_rows:,} rows for {len(symbols)} symbols")

        # Step 2: Compute indicators per symbol (stays as dict)
        print(f"Computing {len(self.indicators)} indicator(s) per symbol...")
        symbol_data_with_indicators = self._compute_indicators_per_symbol(symbol_data)
        # Update symbols list after filtering empty DataFrames
        symbols = list(symbol_data_with_indicators.keys())
        print(f"✓ Computed indicators for {len(symbols)} symbols")

        # Step 3: Join to wide format
        print("Joining to wide format...")
        wide_data = self._join_to_wide(symbol_data_with_indicators)
        print(f"✓ Wide format: {len(wide_data)} rows x {len(wide_data.columns)} columns")

        # Step 4: Compute weights
        print("Computing portfolio weights...")
        weights = self._compute_weights(wide_data, symbols)
        print(f"✓ Computed weights for {len(weights)} timesteps")

        # Step 5: Extract clean prices (symbol names as columns)
        clean_prices = self._extract_clean_prices(wide_data, symbols)

        # Create summary
        summary = {
            "num_symbols": len(symbols),
            "num_periods": len(wide_data),
            "num_indicators": len(self.indicators),
        }

        return {
            "symbol_data": symbol_data_with_indicators,
            "wide_data": wide_data,  # Keep for backward compatibility
            "prices": clean_prices,  # NEW: Clean prices for backtest/returns
            "weights": weights,
            "symbols": symbols,  # Actual processed symbols (after filtering)
            "summary": summary,
        }

    def _join_to_wide(
        self, symbol_data: Dict[str, pl.DataFrame]
    ) -> pl.DataFrame:
        """Join per-symbol DataFrames horizontally to create wide format."""
        if not symbol_data:
            raise BacktestError("No symbol data to join")

        # Start with first symbol's data
        first_symbol = list(symbol_data.keys())[0]
        result = symbol_data[first_symbol].select(['timestamp'])

        # Join each symbol's data
        for symbol, df in symbol_data.items():
            # Get all columns except timestamp
            value_cols = [col for col in df.columns if col != 'timestamp']

            # Rename columns to include symbol prefix
            renamed_df = df.select(
                ['timestamp'] + [
                    pl.col(col).alias(f"{symbol}_{col}") for col in value_cols
                ]
            )

            # Join with result
            result = result.join(renamed_df, on='timestamp', how='outer', coalesce=True)

        # Sort by timestamp and forward fill nulls
        result = result.sort('timestamp')
        for col in result.columns:
            if col != 'timestamp':
                result = result.with_columns(pl.col(col).forward_fill())

        return result

    def _extract_clean_prices(
        self, wide_data: pl.DataFrame, symbols: List[str]
    ) -> pl.DataFrame:
        """
        Extract clean price DataFrame with symbol names as columns.

        Converts from wide_data format (BTCUSDT_close, ETHUSDT_close, ...)
        to clean format (BTCUSDT, ETHUSDT, ...) containing close prices.
        Also includes volume data as {SYMBOL}_volume columns.

        Args:
            wide_data: Wide format DataFrame with {symbol}_{field} columns
            symbols: List of symbol names

        Returns:
            DataFrame with columns: [timestamp, SYMBOL1, SYMBOL2, ..., SYMBOL1_volume, ...]
            where SYMBOL columns contain close prices and SYMBOL_volume contain volume data
        """
        # Select timestamp, close price, and volume columns
        price_columns = [f"{symbol}_close" for symbol in symbols]
        volume_columns = [f"{symbol}_volume" for symbol in symbols]

        available_cols = ['timestamp'] + [
            col for col in price_columns if col in wide_data.columns
        ] + [
            col for col in volume_columns if col in wide_data.columns
        ]

        clean_prices = wide_data.select(available_cols)

        # Rename: BTCUSDT_close → BTCUSDT
        # Keep volume as BTCUSDT_volume (to avoid collision with price)
        rename_map = {
            f"{symbol}_close": symbol
            for symbol in symbols
            if f"{symbol}_close" in wide_data.columns
        }

        return clean_prices.rename(rename_map)

    def _compute_indicators_per_symbol(
        self, symbol_data: Dict[str, pl.DataFrame]
    ) -> Dict[str, pl.DataFrame]:
        """Compute indicators on each symbol's data separately."""
        if len(self.indicators) == 0:
            return symbol_data

        # Use polars executor for indicator computation (no conversion needed)
        executor = IndicatorExecutor(engine='polars')

        result = {}
        for symbol, df in symbol_data.items():
            # Skip empty DataFrames
            if len(df) == 0:
                continue

            # Compute each indicator (stays in polars)
            for indicator in self.indicators:
                df = executor.compute(indicator, df)

            result[symbol] = df

        return result

    def _compute_weights(
        self, data: pl.DataFrame, symbols: List[str]
    ) -> pl.DataFrame:
        """Compute portfolio weights from factor values using cross-sectional standardization."""
        # Determine which columns to use for weighting
        # Use the first indicator's output by default
        if len(self.indicators) > 0:
            indicator_name = self.indicators[0].spec.output_fields[0]
            factor_columns = [f"{symbol}_{indicator_name}" for symbol in symbols]
        else:
            # Fallback to close prices
            factor_columns = [f"{symbol}_close" for symbol in symbols]

        # Filter to only existing columns
        factor_columns = [col for col in factor_columns if col in data.columns]

        weights_calc = PortfolioWeights()

        return weights_calc.compute(data, factor_columns, symbols)

