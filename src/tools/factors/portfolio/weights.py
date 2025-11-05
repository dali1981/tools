"""
Portfolio weighting schemes for factor-based strategies.
"""
from typing import List
import polars as pl
import pandas as pd
import numpy as np

from ..exceptions import WeightingError


class PortfolioWeights:
    """
    Compute portfolio weights from factor values using cross-sectional standardization.

    At each timestep, factor values across assets are:
    1. Demeaned: weights = values - mean(values)
    2. Normalized: weights = weights / sum(abs(weights))

    Result: sum(weights) = 0, sum(abs(weights)) = 1

    This creates a market-neutral portfolio where the weights represent
    relative factor exposures.

    Example:
        weights_calc = PortfolioWeights()
        weights = weights_calc.compute(
            data=wide_data,
            factor_columns=['BTCUSDT_momentum', 'ETHUSDT_momentum', 'SOLUSDT_momentum'],
            symbols=['BTCUSDT', 'ETHUSDT', 'SOLUSDT']
        )
    """

    def __init__(self):
        """Initialize portfolio weights calculator."""
        pass

    def compute(
        self,
        data: pl.DataFrame,
        factor_columns: List[str],
        symbols: List[str],
        timestamp_column: str = "timestamp",
    ) -> pl.DataFrame:
        """
        Compute portfolio weights for each timestep using cross-sectional standardization.

        Args:
            data: Wide-format DataFrame with factor values
            factor_columns: List of factor columns to use for weighting
                           (e.g., ['BTCUSDT_momentum', 'ETHUSDT_momentum', 'SOLUSDT_momentum'])
            symbols: List of symbols (e.g., ['BTCUSDT', 'ETHUSDT', 'SOLUSDT'])
            timestamp_column: Name of timestamp column

        Returns:
            DataFrame with columns:
            [timestamp, BTCUSDT_weight, ETHUSDT_weight, SOLUSDT_weight, ...]
            where sum(weights) = 0 and sum(abs(weights)) = 1 at each timestep

        Raises:
            WeightingError: If weight computation fails
        """
        try:
            # Validate columns exist
            missing = [col for col in factor_columns if col not in data.columns]
            if missing:
                raise WeightingError(f"Missing factor columns: {missing}")

            if timestamp_column not in data.columns:
                raise WeightingError(f"Missing timestamp column: {timestamp_column}")

            # Validate symbols count matches factor columns
            if len(symbols) != len(factor_columns):
                raise WeightingError(
                    f"Number of symbols ({len(symbols)}) must match "
                    f"number of factor columns ({len(factor_columns)})"
                )

            # Select relevant columns
            factor_data = data.select([timestamp_column] + factor_columns)

            # Compute standardized weights
            weights_df = self._compute_standardized_weights(
                factor_data, factor_columns, symbols, timestamp_column
            )

            return weights_df

        except WeightingError:
            raise
        except Exception as e:
            raise WeightingError(f"Failed to compute weights: {str(e)}") from e

    def _compute_standardized_weights(
        self,
        data: pl.DataFrame,
        factor_columns: List[str],
        symbols: List[str],
        timestamp_column: str,
    ) -> pl.DataFrame:
        """
        Compute standardized weights using cross-sectional standardization.

        For each timestep:
        1. Demean: weights = factor_values - mean(factor_values)
        2. Normalize: weights = weights / sum(abs(weights))

        Result: sum(weights) = 0, sum(abs(weights)) = 1
        """
        # Convert to pandas for row-wise operations
        df_pd = data.to_pandas()

        weight_rows = []

        for idx, row in df_pd.iterrows():
            timestamp = row[timestamp_column]

            # Ensure timestamp is a datetime object, not pandas Timestamp
            if hasattr(timestamp, 'to_pydatetime'):
                timestamp = timestamp.to_pydatetime()

            # Get factor values for this timestep
            # Use pd.isna to handle pandas NaT/NA types, then convert to float
            factor_values = np.array([
                float(row[col]) if not pd.isna(row[col]) else np.nan
                for col in factor_columns
            ])

            # Check for NaN values
            valid_mask = ~np.isnan(factor_values)

            if not valid_mask.any():
                # All values are NaN - set all weights to 0
                weights = {symbol: 0.0 for symbol in symbols}
            else:
                # Get valid values and their indices
                valid_values = factor_values[valid_mask]
                valid_indices = np.where(valid_mask)[0]

                # Step 1: Demean (cross-sectional)
                demeaned = valid_values - valid_values.mean()

                # Step 2: Normalize by L1 norm
                l1_norm = np.abs(demeaned).sum()

                if l1_norm > 1e-10:  # Avoid division by zero
                    normalized = demeaned / l1_norm
                else:
                    # All values are the same - set equal weights that sum to 0
                    # This is edge case where factor has no cross-sectional variation
                    normalized = np.zeros_like(demeaned)

                # Create weight dict (use symbol names directly, no _weight suffix)
                weights = {symbol: 0.0 for symbol in symbols}
                for i, valid_idx in enumerate(valid_indices):
                    symbol = symbols[valid_idx]
                    weights[symbol] = float(normalized[i])

            # Add timestamp
            weights[timestamp_column] = timestamp
            weight_rows.append(weights)

        # Convert to DataFrame
        result = pl.from_dicts(weight_rows)

        # Cast timestamp to milliseconds for consistency
        if timestamp_column in result.columns:
            result = result.with_columns(
                pl.col(timestamp_column).cast(pl.Datetime("ms"))
            )

        # Ensure timestamp column is first
        cols = [timestamp_column] + [col for col in result.columns if col != timestamp_column]
        result = result.select(cols)

        return result
