"""
Portfolio returns calculation from weights and prices.
"""
from typing import List
import polars as pl
import numpy as np


class PortfolioReturns:
    """
    Compute portfolio values and returns from weights and prices.

    Args:
        initial_capital: Starting portfolio value (default: 100_000)

    Example:
        calculator = PortfolioReturns(initial_capital=100_000)
        portfolio = calculator.compute(
            prices=wide_data,
            weights=weights,
            symbols=['BTCUSDT', 'ETHUSDT', 'SOLUSDT']
        )

        # Access results
        print(portfolio['portfolio_value'])
        print(portfolio['portfolio_returns'])
        print(portfolio['cumulative_returns'])
    """

    def __init__(self, initial_capital: float = 100_000.0):
        self.initial_capital = initial_capital

    def compute(
        self,
        prices: pl.DataFrame,
        weights: pl.DataFrame,
        symbols: List[str],
    ) -> pl.DataFrame:
        """
        Compute portfolio values and returns.

        Args:
            prices: Wide format DataFrame with timestamp and {symbol}_close columns
            weights: DataFrame with timestamp and {symbol}_weight columns
            symbols: List of symbols

        Returns:
            DataFrame with columns:
            - timestamp
            - portfolio_value: Portfolio value at each timestep
            - portfolio_return: Period return (%)
            - cumulative_return: Cumulative return from start (%)
            - {symbol}_position_value: Value of each position
        """
        # Rename weight columns to avoid conflict during join
        # Prices: [timestamp, BTCUSDT, ETHUSDT, ...] (values are prices)
        # Weights: [timestamp, BTCUSDT, ETHUSDT, ...] (values are weights)
        # After rename: weights → [timestamp, BTCUSDT_weight, ETHUSDT_weight, ...]
        weights_renamed = weights.rename({
            s: f"{s}_weight" for s in symbols
            if s in weights.columns and s != 'timestamp'
        })

        # Merge prices and weights on timestamp
        result = prices.join(weights_renamed, on='timestamp', how='inner')

        # Sort by timestamp
        result = result.sort('timestamp')

        # Compute position values for each symbol
        position_cols = []
        for symbol in symbols:
            price_col = symbol  # Prices use symbol name directly
            weight_col = f"{symbol}_weight"  # Weights renamed to have _weight suffix
            position_col = f'{symbol}_position_value'

            if price_col in result.columns and weight_col in result.columns:
                # Position value = weight * portfolio_value
                # We'll compute this iteratively below
                position_cols.append((symbol, price_col, weight_col, position_col))

        # Convert to numpy for iterative calculation
        timestamps = result['timestamp'].to_numpy()

        # Initialize arrays
        n = len(result)
        portfolio_values = np.full(n, np.nan)
        portfolio_returns = np.full(n, np.nan)
        cumulative_returns = np.full(n, np.nan)

        # Position values for each symbol
        position_values = {symbol: np.full(n, np.nan) for symbol, _, _, _ in position_cols}

        # Get price and weight arrays
        prices_dict = {
            symbol: result[price_col].to_numpy()
            for symbol, price_col, _, _ in position_cols
        }
        weights_dict = {
            symbol: result[weight_col].to_numpy()
            for symbol, _, weight_col, _ in position_cols
        }

        # Initialize portfolio
        portfolio_values[0] = self.initial_capital
        cumulative_returns[0] = 0.0

        # First period: allocate based on weights
        for symbol, _, _, _ in position_cols:
            position_values[symbol][0] = portfolio_values[0] * weights_dict[symbol][0]

        # Iterate through time periods
        for i in range(1, n):
            # Compute returns for each position based on price change
            period_return = 0.0

            for symbol, _, _, _ in position_cols:
                prev_price = prices_dict[symbol][i-1]
                curr_price = prices_dict[symbol][i]
                prev_weight = weights_dict[symbol][i-1]

                # Skip if any value is NaN
                if np.isnan(prev_price) or np.isnan(curr_price) or np.isnan(prev_weight):
                    continue

                # Price return for this symbol
                if prev_price != 0:
                    price_return = (curr_price - prev_price) / prev_price
                    # Contribution to portfolio return = weight * price_return
                    period_return += prev_weight * price_return

            # Update portfolio value
            if not np.isnan(portfolio_values[i-1]):
                portfolio_values[i] = portfolio_values[i-1] * (1 + period_return)
                portfolio_returns[i] = period_return * 100  # Convert to percentage

                # Cumulative return
                cumulative_returns[i] = ((portfolio_values[i] - self.initial_capital) /
                                        self.initial_capital) * 100

                # Rebalance: allocate new portfolio value based on current weights
                for symbol, _, _, _ in position_cols:
                    curr_weight = weights_dict[symbol][i]
                    if not np.isnan(curr_weight):
                        position_values[symbol][i] = portfolio_values[i] * curr_weight

        # Add computed columns to result
        result = result.with_columns([
            pl.Series('portfolio_value', portfolio_values),
            pl.Series('portfolio_return', portfolio_returns),
            pl.Series('cumulative_return', cumulative_returns),
        ])

        # Add position values
        for symbol, _, _, position_col in position_cols:
            result = result.with_columns(
                pl.Series(position_col, position_values[symbol])
            )

        return result

    def compute_summary(self, portfolio: pl.DataFrame) -> dict:
        """
        Compute summary statistics from portfolio returns.

        Args:
            portfolio: DataFrame from compute() method

        Returns:
            Dictionary with summary metrics
        """
        returns = portfolio['portfolio_return'].drop_nulls()
        cumulative = portfolio['cumulative_return'].drop_nulls()
        values = portfolio['portfolio_value'].drop_nulls()

        if len(returns) == 0:
            return {
                'total_return_pct': 0.0,
                'mean_return_pct': 0.0,
                'std_return_pct': 0.0,
                'sharpe_ratio': 0.0,
                'max_drawdown_pct': 0.0,
                'final_value': self.initial_capital,
            }

        # Total return
        total_return = float(cumulative[-1]) if len(cumulative) > 0 else 0.0

        # Mean and std of returns (excluding NaN)
        returns_valid = returns.filter(~returns.is_nan())
        if len(returns_valid) == 0:
            mean_return = 0.0
            std_return = 0.0
        else:
            mean_return = float(returns_valid.mean())
            std_return = float(returns_valid.std())

        # Sharpe ratio (assuming 252 trading days per year for crypto 5min = 252*288)
        # For 5min bars: 288 bars per day, 252 trading days = ~72576 bars/year
        # Simplified: annualize using sqrt(number of periods per year)
        periods_per_year = 365 * 288  # 5-min bars per year
        sharpe_ratio = (mean_return / std_return * np.sqrt(periods_per_year)) if std_return != 0 else 0.0

        # Max drawdown
        values_np = values.to_numpy()
        cummax = np.maximum.accumulate(values_np)
        drawdown = (values_np - cummax) / cummax * 100
        max_drawdown = float(np.min(drawdown))

        # Final value
        final_value = float(values[-1])

        return {
            'initial_capital': self.initial_capital,
            'final_value': final_value,
            'total_return_pct': total_return,
            'mean_return_pct': mean_return,
            'std_return_pct': std_return,
            'sharpe_ratio': sharpe_ratio,
            'max_drawdown_pct': max_drawdown,
            'num_periods': len(portfolio),
        }
