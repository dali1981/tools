"""
Portfolio backtesting engine with configurable rebalancing.
"""
from typing import List, Optional
import polars as pl
import pandas as pd
import numpy as np

from ..core.types import RebalanceFrequency
from ..exceptions import BacktestError


class PortfolioBacktest:
    """
    Backtest a factor-based portfolio strategy.

    Takes price data and portfolio weights over time, simulates trading
    with realistic constraints (transaction costs, rebalancing frequency),
    and computes portfolio returns.

    Args:
        rebalancing_freq: How often to rebalance ('bar', '1H', '1D', '1W')
        transaction_cost_bps: Transaction cost in basis points (default: 10 = 0.1%)
        initial_capital: Starting portfolio value (default: 100,000)
        timestamp_column: Name of timestamp column (default: 'timestamp')

    Example:
        # Backtest with daily rebalancing
        backtest = PortfolioBacktest(
            rebalancing_freq='1D',
            transaction_cost_bps=10,  # 0.1% per trade
            initial_capital=100_000,
        )

        results = backtest.run(
            prices=price_data,  # Wide format: [timestamp, BTC_close, ETH_close, ...]
            weights=weight_data,  # Wide format: [timestamp, BTC_weight, ETH_weight, ...]
        )

        # Results include:
        # - portfolio_value: Portfolio value over time
        # - period_returns: Returns for each period
        # - cumulative_returns: Cumulative returns
        # - turnover: Turnover at each rebalance
        # - transaction_costs: Costs incurred
    """

    def __init__(
        self,
        rebalancing_freq: str = "1D",
        transaction_cost_bps: float = 10.0,
        initial_capital: float = 100_000.0,
        timestamp_column: str = "timestamp",
    ):
        self.rebalancing_freq = rebalancing_freq
        self.transaction_cost_bps = transaction_cost_bps
        self.initial_capital = initial_capital
        self.timestamp_column = timestamp_column

        # Validate
        if transaction_cost_bps < 0:
            raise BacktestError("transaction_cost_bps cannot be negative")
        if initial_capital <= 0:
            raise BacktestError("initial_capital must be positive")

    def run(
        self,
        prices: pl.DataFrame,
        weights: pl.DataFrame,
        price_columns: Optional[List[str]] = None,
        weight_columns: Optional[List[str]] = None,
    ) -> dict:
        """
        Run the backtest.

        Args:
            prices: Wide-format price data [timestamp, SYMBOL1_close, SYMBOL2_close, ...]
            weights: Wide-format weights [timestamp, SYMBOL1_weight, SYMBOL2_weight, ...]
            price_columns: List of price columns (auto-detected if None)
            weight_columns: List of weight columns (auto-detected if None)

        Returns:
            Dictionary with backtest results:
            {
                'portfolio_value': Series of portfolio values over time,
                'period_returns': Returns for each period,
                'cumulative_returns': Cumulative returns,
                'turnover': Turnover at each rebalance,
                'transaction_costs': Transaction costs incurred,
                'positions': Position sizes over time,
                'summary': Summary statistics dict
            }

        Raises:
            BacktestError: If backtest fails
        """
        try:
            # Auto-detect columns if not provided
            if price_columns is None:
                price_columns = [
                    col for col in prices.columns if col != self.timestamp_column
                ]

            if weight_columns is None:
                weight_columns = [
                    col for col in weights.columns if col != self.timestamp_column
                ]

            # Validate columns
            self._validate_columns(prices, weights, price_columns, weight_columns)

            # Join prices and weights on timestamp
            combined = prices.join(weights, on=self.timestamp_column, how="inner")

            if len(combined) == 0:
                raise BacktestError("No overlapping timestamps between prices and weights")

            # Sort by timestamp
            combined = combined.sort(self.timestamp_column)

            # Convert to pandas for easier computation
            df = combined.to_pandas()

            # Extract symbols from column names
            symbols = [col.replace("_close", "").replace("_weight", "")
                      for col in price_columns]
            symbols = list(set(symbols))  # Remove duplicates

            # Determine rebalancing points
            rebalance_mask = self._get_rebalance_mask(df)

            # Initialize tracking variables
            portfolio_value = self.initial_capital
            positions = {symbol: 0.0 for symbol in symbols}  # Number of units held
            previous_weights = {symbol: 0.0 for symbol in symbols}

            # Results storage
            results_list = []

            # Iterate through each timestep
            for idx in range(len(df)):
                row = df.iloc[idx]
                timestamp = row[self.timestamp_column]
                is_rebalance = rebalance_mask[idx]

                # Get current prices
                current_prices = {
                    symbol: row.get(f"{symbol}_close", np.nan) for symbol in symbols
                }

                # Check for valid prices
                valid_symbols = [
                    s for s in symbols if not np.isnan(current_prices[s])
                ]

                if len(valid_symbols) == 0:
                    # Skip this timestep if no valid prices
                    continue

                # Compute current portfolio value from positions
                current_value = sum(
                    positions[symbol] * current_prices[symbol]
                    for symbol in valid_symbols
                )

                # Update portfolio value if we have positions
                if current_value > 0:
                    portfolio_value = current_value

                period_return = 0.0
                turnover = 0.0
                transaction_costs = 0.0

                # Rebalance if needed
                if is_rebalance or idx == 0:  # Always rebalance on first step
                    # Get target weights
                    target_weights = {
                        symbol: row.get(f"{symbol}_weight", 0.0) for symbol in symbols
                    }

                    # Compute turnover (sum of absolute weight changes)
                    turnover = sum(
                        abs(target_weights[symbol] - previous_weights.get(symbol, 0.0))
                        for symbol in valid_symbols
                    )

                    # Compute transaction costs
                    transaction_costs = (
                        turnover * self.transaction_cost_bps / 10000.0 * portfolio_value
                    )

                    # Deduct transaction costs from portfolio value
                    portfolio_value -= transaction_costs

                    # Rebalance positions
                    for symbol in valid_symbols:
                        target_weight = target_weights[symbol]
                        target_value = portfolio_value * target_weight
                        positions[symbol] = target_value / current_prices[symbol]

                    # Update previous weights
                    previous_weights = target_weights.copy()

                else:
                    # No rebalance, just mark-to-market
                    # Portfolio value already updated from positions
                    pass

                # Compute period return
                if idx > 0:
                    prev_value = results_list[-1]["portfolio_value"]
                    period_return = (portfolio_value - prev_value) / prev_value

                # Store results
                results_list.append(
                    {
                        self.timestamp_column: timestamp,
                        "portfolio_value": portfolio_value,
                        "period_return": period_return,
                        "turnover": turnover,
                        "transaction_costs": transaction_costs,
                        "is_rebalance": is_rebalance,
                        **{f"{symbol}_position": positions[symbol] for symbol in symbols},
                    }
                )

            # Convert results to DataFrame
            results_df = pl.DataFrame(results_list)

            # Compute cumulative returns
            results_df = results_df.with_columns(
                ((pl.col("portfolio_value") / self.initial_capital) - 1.0).alias(
                    "cumulative_return"
                )
            )

            # Compute summary statistics
            summary = self._compute_summary(results_df)

            return {
                "results": results_df,
                "summary": summary,
            }

        except BacktestError:
            raise
        except Exception as e:
            raise BacktestError(f"Backtest failed: {str(e)}") from e

    def _validate_columns(
        self,
        prices: pl.DataFrame,
        weights: pl.DataFrame,
        price_columns: List[str],
        weight_columns: List[str],
    ):
        """Validate that required columns exist."""
        # Check timestamp column
        if self.timestamp_column not in prices.columns:
            raise BacktestError(
                f"Timestamp column '{self.timestamp_column}' not in prices"
            )
        if self.timestamp_column not in weights.columns:
            raise BacktestError(
                f"Timestamp column '{self.timestamp_column}' not in weights"
            )

        # Check price columns
        missing_prices = [col for col in price_columns if col not in prices.columns]
        if missing_prices:
            raise BacktestError(f"Missing price columns: {missing_prices}")

        # Check weight columns
        missing_weights = [col for col in weight_columns if col not in weights.columns]
        if missing_weights:
            raise BacktestError(f"Missing weight columns: {missing_weights}")

    def _get_rebalance_mask(self, df: pd.DataFrame) -> np.ndarray:
        """
        Determine which rows should trigger rebalancing.

        Returns:
            Boolean array indicating rebalance points
        """
        if self.rebalancing_freq == "bar":
            # Rebalance every bar
            return np.ones(len(df), dtype=bool)

        # For time-based rebalancing, resample to target frequency
        df_time = df.set_index(self.timestamp_column)

        # Resample to target frequency and mark first occurrence
        resampled = df_time.resample(self.rebalancing_freq).first()
        rebalance_timestamps = set(resampled.index)

        # Create mask
        mask = df[self.timestamp_column].isin(rebalance_timestamps).values

        return mask

    def _compute_summary(self, results_df: pl.DataFrame) -> dict:
        """Compute summary statistics."""
        total_return = results_df["cumulative_return"][-1]
        final_value = results_df["portfolio_value"][-1]

        # Convert to pandas for easier stats
        returns = results_df["period_return"].to_numpy()
        returns = returns[returns != 0]  # Exclude zero returns

        if len(returns) > 0:
            mean_return = np.mean(returns)
            std_return = np.std(returns, ddof=1)
            sharpe = mean_return / std_return if std_return > 0 else 0.0

            # Annualize (assuming daily data for now)
            sharpe_annual = sharpe * np.sqrt(252)
        else:
            mean_return = 0.0
            std_return = 0.0
            sharpe_annual = 0.0

        # Compute drawdown
        cumulative_values = results_df["portfolio_value"].to_numpy()
        running_max = np.maximum.accumulate(cumulative_values)
        drawdowns = (cumulative_values - running_max) / running_max
        max_drawdown = np.min(drawdowns)

        # Total turnover and costs
        total_turnover = results_df["turnover"].sum()
        total_transaction_costs = results_df["transaction_costs"].sum()

        return {
            "initial_capital": self.initial_capital,
            "final_value": final_value,
            "total_return": total_return,
            "total_return_pct": total_return * 100,
            "mean_period_return": mean_return,
            "std_period_return": std_return,
            "sharpe_ratio_annual": sharpe_annual,
            "max_drawdown": max_drawdown,
            "max_drawdown_pct": max_drawdown * 100,
            "total_turnover": total_turnover,
            "total_transaction_costs": total_transaction_costs,
            "transaction_costs_pct": (
                total_transaction_costs / self.initial_capital * 100
            ),
            "num_rebalances": results_df["is_rebalance"].sum(),
            "num_periods": len(results_df),
        }
