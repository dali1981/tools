"""
Transform data from long format to wide format for cross-sectional analysis.
"""
from typing import List, Optional
import polars as pl

from ..exceptions import TransformError


class PivotTransform:
    """
    Transform long-format multi-asset data to wide format.

    Converts data from:
        [timestamp, symbol, close, volume, ...]
    To:
        [timestamp, BTC_close, ETH_close, ..., BTC_volume, ETH_volume, ...]

    This enables vectorized cross-sectional operations and makes it easy
    to compute indicators per asset and rank them at each timestep.

    Args:
        value_columns: List of columns to pivot (e.g., ['close', 'volume', 'open'])
        index_column: Timestamp column for indexing (default: 'timestamp')
        symbol_column: Symbol identifier column (default: 'symbol')
        fill_strategy: How to handle missing values ('forward', 'none', 'drop')

    Example:
        # Transform tick data to wide format
        transform = PivotTransform(
            value_columns=['close', 'volume'],
            fill_strategy='forward'
        )
        wide_data = transform.apply(long_data)

        # Result columns: [timestamp, BTC_close, ETH_close, BTC_volume, ETH_volume]
    """

    def __init__(
        self,
        value_columns: List[str],
        index_column: str = "timestamp",
        symbol_column: str = "symbol",
        fill_strategy: str = "forward",
    ):
        self.value_columns = value_columns
        self.index_column = index_column
        self.symbol_column = symbol_column
        self.fill_strategy = fill_strategy

        # Validate
        if fill_strategy not in ["forward", "none", "drop"]:
            raise TransformError(
                f"Invalid fill_strategy '{fill_strategy}'. "
                "Must be one of: forward, none, drop"
            )

    def apply(self, data: pl.DataFrame) -> pl.DataFrame:
        """
        Apply pivot transformation.

        Args:
            data: Long-format DataFrame with columns:
                  [timestamp, symbol, close, volume, ...]

        Returns:
            Wide-format DataFrame with columns:
            [timestamp, SYMBOL1_col1, SYMBOL2_col1, ..., SYMBOL1_col2, ...]

        Raises:
            TransformError: If transformation fails
        """
        try:
            # Validate required columns exist
            required = [self.index_column, self.symbol_column] + self.value_columns
            missing = [col for col in required if col not in data.columns]
            if missing:
                raise TransformError(
                    f"Missing required columns: {missing}. "
                    f"Available columns: {data.columns}"
                )

            # Get unique symbols (sorted for consistent ordering)
            symbols = sorted(data[self.symbol_column].unique().to_list())

            if len(symbols) == 0:
                raise TransformError("No symbols found in data")

            # Pivot each value column
            pivoted_dfs = []

            for col in self.value_columns:
                # Pivot this column
                pivoted = data.pivot(
                    index=self.index_column,
                    columns=self.symbol_column,
                    values=col,
                )

                # Rename columns to SYMBOL_column format
                rename_map = {
                    symbol: f"{symbol}_{col}" for symbol in symbols if symbol in pivoted.columns
                }
                pivoted = pivoted.rename(rename_map)

                pivoted_dfs.append(pivoted)

            # Join all pivoted dataframes on timestamp
            result = pivoted_dfs[0]
            for df in pivoted_dfs[1:]:
                result = result.join(df, on=self.index_column, how="outer", coalesce=True)

            # Sort by timestamp
            result = result.sort(self.index_column)

            # Handle missing values
            if self.fill_strategy == "forward":
                # Forward fill missing values
                for col in result.columns:
                    if col != self.index_column:
                        result = result.with_columns(
                            pl.col(col).forward_fill().alias(col)
                        )
            elif self.fill_strategy == "drop":
                # Drop rows with any missing values
                result = result.drop_nulls()
            # else: fill_strategy == 'none', keep NaN values

            return result

        except TransformError:
            raise
        except Exception as e:
            raise TransformError(
                f"Failed to pivot data: {str(e)}"
            ) from e

    def get_column_names(
        self, symbols: List[str], value_columns: Optional[List[str]] = None
    ) -> List[str]:
        """
        Get the expected column names after pivoting.

        Args:
            symbols: List of symbols
            value_columns: List of value columns (uses self.value_columns if None)

        Returns:
            List of column names in format: [SYMBOL1_col1, SYMBOL2_col1, ...]
        """
        if value_columns is None:
            value_columns = self.value_columns

        columns = [self.index_column]
        for col in value_columns:
            for symbol in sorted(symbols):
                columns.append(f"{symbol}_{col}")

        return columns

    def inverse_transform(self, wide_data: pl.DataFrame, symbols: List[str]) -> pl.DataFrame:
        """
        Transform wide-format data back to long format.

        Args:
            wide_data: Wide-format DataFrame
            symbols: List of symbols used in pivot

        Returns:
            Long-format DataFrame

        Raises:
            TransformError: If inverse transformation fails
        """
        try:
            # Build list of unpivot operations
            long_dfs = []

            for col in self.value_columns:
                # Get columns for this value (e.g., BTC_close, ETH_close)
                col_names = [f"{symbol}_{col}" for symbol in symbols]

                # Verify columns exist
                missing = [c for c in col_names if c not in wide_data.columns]
                if missing:
                    raise TransformError(f"Missing columns for unpivot: {missing}")

                # Unpivot (melt) this set of columns
                unpivoted = wide_data.select(
                    [self.index_column] + col_names
                ).unpivot(
                    index=self.index_column,
                    variable_name=self.symbol_column,
                    value_name=col,
                )

                # Remove suffix from symbol names (BTC_close -> BTC)
                unpivoted = unpivoted.with_columns(
                    pl.col(self.symbol_column).str.replace(f"_{col}$", "")
                )

                long_dfs.append(unpivoted)

            # Join all unpivoted dataframes
            result = long_dfs[0]
            for df in long_dfs[1:]:
                result = result.join(
                    df, on=[self.index_column, self.symbol_column], how="outer"
                )

            # Sort by timestamp and symbol
            result = result.sort([self.index_column, self.symbol_column])

            return result

        except TransformError:
            raise
        except Exception as e:
            raise TransformError(
                f"Failed to unpivot data: {str(e)}"
            ) from e
