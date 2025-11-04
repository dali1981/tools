"""
Rank transformation for cross-sectional factor analysis.

Converts factor values to ranks at each timestep, then normalizes.
"""
import polars as pl
import pandas as pd
import numpy as np
from typing import List


class RankTransform:
    """
    Transform factor values to rank-based weights across assets at each timestep.

    At each timestep:
    1. Rank assets by factor value (1 = lowest, N = highest)
    2. Transform: weight_raw = (rank - N/2) / N
    3. Result: weights centered around 0, range from -0.5 to 0.5

    This creates a linear rank-based signal that can then be standardized
    by PortfolioWeights (demean + normalize to L1=1).

    Example with 3 assets:
        Factor values: [10.0, 8.0, 6.0]
        Ranks:         [3, 2, 1]
        Transformed:   [0.333, 0.0, -0.333]
        (After PortfolioWeights normalization: [0.5, 0.0, -0.5])

    Args:
        ascending: If True, higher values get higher ranks (momentum-style).
                  If False, lower values get higher ranks (value-style).

    Example:
        from tools.factors.transforms import RankTransform

        # Create transform
        rank_transform = RankTransform(ascending=True)

        # Apply to wide DataFrame with factor columns
        ranked_data = rank_transform.apply(
            data=wide_data,
            factor_columns=['BTCUSDT_momentum', 'ETHUSDT_momentum', 'SOLUSDT_momentum'],
            symbols=['BTCUSDT', 'ETHUSDT', 'SOLUSDT']
        )

        # ranked_data now has rank-based values that can be used for weighting
    """

    def __init__(self, ascending: bool = True):
        """
        Initialize rank transform.

        Args:
            ascending: If True, higher factor values get higher ranks.
                      If False, lower factor values get higher ranks.
        """
        self.ascending = ascending

    def apply(
        self,
        data: pl.DataFrame,
        factor_columns: List[str],
        symbols: List[str],
        timestamp_column: str = "timestamp",
    ) -> pl.DataFrame:
        """
        Apply rank transformation to factor values.

        Args:
            data: Wide-format DataFrame with factor values
            factor_columns: List of factor columns to rank
                          (e.g., ['BTCUSDT_momentum', 'ETHUSDT_momentum', 'SOLUSDT_momentum'])
            symbols: List of symbols (e.g., ['BTCUSDT', 'ETHUSDT', 'SOLUSDT'])
            timestamp_column: Name of timestamp column

        Returns:
            DataFrame with same structure but factor values replaced by rank-based values
            Formula: (rank - N/2) / N where N = number of assets

        Example:
            Input factor values at t=0:  [10.0, 8.0, 6.0]
            Ranks (ascending=True):       [3, 2, 1]
            Output rank values:           [0.333, 0.0, -0.333]
        """
        # Validate
        if len(symbols) != len(factor_columns):
            raise ValueError(
                f"Number of symbols ({len(symbols)}) must match "
                f"number of factor columns ({len(factor_columns)})"
            )

        missing = [col for col in factor_columns if col not in data.columns]
        if missing:
            raise ValueError(f"Missing factor columns: {missing}")

        # Convert to pandas for row-wise operations
        df_pd = data.to_pandas()

        # Select columns to keep
        result_data = df_pd[[timestamp_column]].copy()

        # Transform row by row
        for idx, row in df_pd.iterrows():
            # Get factor values for this timestep
            factor_values = np.array([
                float(row[col]) if not pd.isna(row[col]) else np.nan
                for col in factor_columns
            ])

            # Check for NaN values
            valid_mask = ~np.isnan(factor_values)

            if not valid_mask.any():
                # All NaN - keep as NaN
                for col in factor_columns:
                    result_data.loc[idx, col] = np.nan
            else:
                # Get valid values and rank them
                valid_values = factor_values[valid_mask]
                valid_indices = np.where(valid_mask)[0]

                # Rank values
                # scipy.stats.rankdata uses 1-based indexing
                from scipy.stats import rankdata
                if self.ascending:
                    # Higher value = higher rank
                    ranks = rankdata(valid_values, method='average')
                else:
                    # Lower value = higher rank (negate for ranking)
                    ranks = rankdata(-valid_values, method='average')

                # Transform: (rank - N/2) / N
                # This centers ranks around 0 and scales to [-0.5, 0.5] range
                N = len(valid_values)
                transformed = (ranks - (N + 1) / 2) / N

                # Assign transformed values
                rank_values = np.full(len(symbols), np.nan)
                for i, valid_idx in enumerate(valid_indices):
                    rank_values[valid_idx] = transformed[i]

                # Add to result
                for col, rank_val in zip(factor_columns, rank_values):
                    result_data.loc[idx, col] = rank_val

        # Convert back to polars
        result = pl.from_pandas(result_data)

        # Cast timestamp to milliseconds for consistency
        if timestamp_column in result.columns:
            result = result.with_columns(
                pl.col(timestamp_column).cast(pl.Datetime("ms"))
            )

        # Add any other columns from original data (like price columns)
        other_cols = [col for col in data.columns if col not in result.columns]
        if other_cols:
            result = result.join(
                data.select([timestamp_column] + other_cols),
                on=timestamp_column,
                how='left'
            )

        return result
