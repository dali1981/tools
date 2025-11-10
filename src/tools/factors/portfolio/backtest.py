"""
Portfolio backtesting engine with configurable rebalancing.

⚠️ DEPRECATED: This module is maintained for backward compatibility with existing
research notebooks. For new code, use:

    from tools.backtests import PortfolioBacktest

The new implementation provides:
- Type-safe Pydantic models (BacktestResult instead of dict)
- Better documentation and error messages
- More consistent API with other tools

This legacy version will continue to work but may not receive new features.
"""
import warnings
from typing import List, Optional
from datetime import datetime
import polars as pl
import pandas as pd
import numpy as np

from tools.core.models import RebalanceFrequency
from ..exceptions import BacktestError
from ...indicators.engines import EngineFactory
from ...indicators.engines.base import ComputeEngine
from tools.trading_cost import TransactionCostModel, TradingCosts, Order, MarketState

# Show deprecation warning when imported
warnings.warn(
    "tools.factors.portfolio.PortfolioBacktest is deprecated. "
    "Use 'from tools.backtests import PortfolioBacktest' instead. "
    "This legacy version is maintained for backward compatibility but may not receive new features.",
    DeprecationWarning,
    stacklevel=2
)


class PortfolioBacktest:
    """
    Backtest a factor-based portfolio strategy.

    Takes price data and portfolio weights over time, simulates trading
    with realistic constraints (transaction costs, rebalancing frequency),
    and computes portfolio returns.

    Args:
        rebalancing_freq: How often to rebalance (RebalanceFrequency enum)
        transaction_cost_bps: Transaction cost in basis points (legacy, use trading_costs instead)
        cost_model: TransactionCostModel with component models (legacy, use trading_costs instead)
        trading_costs: TradingCosts object for simple cost modeling (recommended)
        initial_capital: Starting portfolio value (default: 100,000)
        timestamp_column: Name of timestamp column (default: 'timestamp')
        backend: Compute engine backend ('polars', 'pandas', 'pyarrow')

    Example (Simple - Recommended):
        from tools.trading_cost import TradingCosts
        from tools.core.models import RebalanceFrequency

        # Simple cost rate
        costs = TradingCosts(cost_bps=10.0)  # 10 bps = 0.1%

        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            trading_costs=costs,
            initial_capital=100_000,
        )

        results = backtest.run(
            prices=price_data,  # Wide format: [timestamp, BTC_close, ETH_close, ...]
            weights=weight_data,  # Wide format: [timestamp, BTC_weight, ETH_weight, ...]
        )

    Example (Legacy - Backward Compatible):
        # Old API still works
        backtest = PortfolioBacktest(
            rebalancing_freq=RebalanceFrequency.DAILY,
            transaction_cost_bps=10,  # Converted to TradingCosts internally
            initial_capital=100_000,
        )

    Results include:
        - portfolio_value: Portfolio value over time
        - period_returns: Returns for each period
        - cumulative_returns: Cumulative returns
        - turnover: Turnover at each rebalance
        - transaction_costs: Costs incurred
    """

    def __init__(
        self,
        rebalancing_freq: RebalanceFrequency = RebalanceFrequency.DAILY,
        transaction_cost_bps: Optional[float] = None,
        cost_model: Optional[TransactionCostModel] = None,
        trading_costs: Optional[TradingCosts] = None,
        initial_capital: float = 100_000.0,
        timestamp_column: str = "timestamp",
        backend: str = "polars",
    ):
        self.rebalancing_freq = rebalancing_freq
        self.initial_capital = initial_capital
        self.timestamp_column = timestamp_column

        # Set up cost model
        # Priority: trading_costs > cost_model > transaction_cost_bps > zero costs
        if trading_costs is not None:
            # Recommended: TradingCosts interface
            self.trading_costs = trading_costs
            self.cost_model = None
            self.transaction_cost_bps = None
        elif cost_model is not None:
            # Legacy: TransactionCostModel (complex components)
            self.cost_model = cost_model
            self.trading_costs = None
            self.transaction_cost_bps = None
        elif transaction_cost_bps is not None:
            # Legacy: simple cost rate
            # Convert to TradingCosts for consistency
            self.trading_costs = TradingCosts(cost_bps=transaction_cost_bps)
            self.cost_model = None
            self.transaction_cost_bps = transaction_cost_bps  # Keep for backward compat
        else:
            # New default: zero costs
            self.trading_costs = TradingCosts(cost_bps=0.0)
            self.cost_model = None
            self.transaction_cost_bps = 0.0

        # Create compute engine
        self.engine = EngineFactory.create(backend)

        # Validate
        if initial_capital <= 0:
            raise BacktestError("initial_capital must be positive")

    def run(
        self,
        prices: pl.DataFrame,
        weights: pl.DataFrame,
        volumes: Optional[pl.DataFrame] = None,
        symbols: Optional[List[str]] = None,
        price_columns: Optional[List[str]] = None,
        weight_columns: Optional[List[str]] = None,
    ) -> dict:
        """
        Run the backtest.

        Args:
            prices: Wide-format price data [timestamp, SYMBOL1, SYMBOL2, ...] (close prices)
            weights: Wide-format weights [timestamp, SYMBOL1, SYMBOL2, ...] (portfolio weights)
            volumes: Optional wide-format daily volume data [timestamp, SYMBOL1, SYMBOL2, ...]
                     Used by market impact models to assess liquidity
            symbols: List of symbols to trade (auto-detected if None)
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

            # Rename weight columns to avoid conflict during join
            # (both prices and weights now have symbol names as columns)
            weights_renamed = weights.rename({
                col: f"{col}_weight"
                for col in weight_columns
                if col != self.timestamp_column
            })

            # Join prices and weights on timestamp
            combined = prices.join(weights_renamed, on=self.timestamp_column, how="inner")

            if len(combined) == 0:
                raise BacktestError("No overlapping timestamps between prices and weights")

            # Sort by timestamp
            combined = combined.sort(self.timestamp_column)

            # Convert to pandas for easier computation
            df = combined.to_pandas()

            # Extract or validate symbols
            if symbols is None:
                # Auto-detect symbols from price columns (columns are already symbol names)
                symbols = [col for col in price_columns if col != self.timestamp_column]

            # Validate that we have symbols
            if not symbols:
                raise BacktestError("No symbols found. Provide explicit symbols list or ensure DataFrame has symbol columns")

            # Determine rebalancing points
            rebalance_mask = self._get_rebalance_mask(df)

            # Extract data to numpy arrays for fast iteration
            timestamps = df[self.timestamp_column].values
            prices_np = {
                symbol: df[symbol].values if symbol in df.columns
                else np.full(len(df), np.nan)
                for symbol in symbols
            }
            weights_np = {
                symbol: df[f"{symbol}_weight"].values if f"{symbol}_weight" in df.columns
                else np.full(len(df), 0.0)
                for symbol in symbols
            }

            # Extract volume data if available (for market volume comparison)
            volumes_np = {}
            has_volume_data = False
            if volumes is not None:
                # Join volume data
                volumes_renamed = volumes.rename({
                    col: f"{col}_volume"
                    for col in volumes.columns
                    if col != self.timestamp_column
                })
                df_with_volumes = pd.merge(
                    df,
                    volumes_renamed.to_pandas(),
                    on=self.timestamp_column,
                    how='left'
                )
                volumes_np = {
                    symbol: df_with_volumes[f"{symbol}_volume"].values if f"{symbol}_volume" in df_with_volumes.columns
                    else np.full(len(df), np.nan)
                    for symbol in symbols
                }
                has_volume_data = True
                df = df_with_volumes  # Update df to include volume columns
            else:
                volumes_np = {
                    symbol: np.full(len(df), np.nan)
                    for symbol in symbols
                }

            # Initialize tracking variables
            # For long-short portfolios: Portfolio Value = Cash + Sum(Position Market Values)
            cash = self.initial_capital  # Cash balance (increases with shorts, decreases with longs)
            positions = {symbol: 0.0 for symbol in symbols}  # Number of units held (can be negative for shorts)
            previous_weights = {symbol: 0.0 for symbol in symbols}

            # Volume tracking
            cumulative_volume_traded = 0.0  # Running total of $ volume traded

            # Results storage (pre-allocate for performance)
            n_periods = len(df)
            results_list = []

            # Iterate through each timestep
            for idx in range(n_periods):
                timestamp = timestamps[idx]
                is_rebalance = rebalance_mask[idx]

                # Get current prices (from numpy arrays)
                current_prices = {
                    symbol: prices_np[symbol][idx] for symbol in symbols
                }

                # Check for valid prices
                valid_symbols = [
                    s for s in symbols if not np.isnan(current_prices[s])
                ]

                if len(valid_symbols) == 0:
                    # Skip this timestep if no valid prices
                    continue

                # Compute current portfolio value from cash + position market values
                # For long-short portfolios, this is: Cash + Sum(Positions * Prices)
                position_values_sum = sum(
                    positions[symbol] * current_prices[symbol]
                    for symbol in valid_symbols
                )
                portfolio_value = cash + position_values_sum

                period_return = 0.0
                turnover = 0.0
                transaction_costs = 0.0
                volume_traded = 0.0  # Dollar volume traded at this step

                # Rebalance if needed
                if is_rebalance or idx == 0:  # Always rebalance on first step
                    # Get target weights (from numpy arrays)
                    target_weights = {
                        symbol: weights_np[symbol][idx] for symbol in symbols
                    }

                    # Compute turnover (sum of absolute weight changes / 2)
                    # Divide by 2 because buying and selling the same amount is one turnover, not two
                    turnover = sum(
                        abs(target_weights[symbol] - previous_weights.get(symbol, 0.0))
                        for symbol in valid_symbols
                    ) / 2.0

                    # Compute transaction costs
                    if self.trading_costs is not None:
                        # Recommended: Simple TradingCosts API
                        # Calculate order sizes and apply cost rate
                        order_sizes_usd = []
                        for symbol in valid_symbols:
                            weight_change = abs(target_weights[symbol] - previous_weights.get(symbol, 0.0))
                            if weight_change > 0:
                                order_size_usd = weight_change * portfolio_value
                                order_sizes_usd.append(order_size_usd)

                        transaction_costs = self.trading_costs.calculate_cost_batch(order_sizes_usd)

                    elif self.cost_model is not None:
                        # Legacy: TransactionCostModel (complex components)
                        # Build orders list for cost estimation (using Pydantic Order objects)
                        orders = []
                        for symbol in valid_symbols:
                            weight_change = abs(target_weights[symbol] - previous_weights.get(symbol, 0.0))
                            if weight_change > 0:
                                order_size_usd = weight_change * portfolio_value
                                side = 'buy' if target_weights[symbol] > previous_weights.get(symbol, 0.0) else 'sell'
                                orders.append(Order(
                                    symbol=symbol,
                                    size_usd=order_size_usd,
                                    side=side,
                                ))

                        # Build market state for cost estimation (using Pydantic MarketState)
                        # Get daily volumes from volumes_np if available
                        daily_volumes_dict = {}
                        if has_volume_data:
                            for symbol in valid_symbols:
                                vol = volumes_np[symbol][idx]
                                if not np.isnan(vol):
                                    daily_volumes_dict[symbol] = float(vol)

                        market_state = MarketState(
                            daily_volumes=daily_volumes_dict,
                            prices=current_prices,
                            timestamp=pd.Timestamp(timestamp),
                            volatility={},  # Not used yet
                        )

                        # Estimate costs (fixed: apply cost per order, not to sum of all orders)
                        if orders:
                            cost_breakdown = self.cost_model.estimate_cost(orders, market_state)
                            # Apply cost to each order individually
                            transaction_costs = sum(
                                cost_breakdown.per_order_costs.get(o.symbol, 0.0) / 10000.0 * o.size_usd
                                for o in orders
                            )
                        else:
                            transaction_costs = 0.0
                    else:
                        # No costs
                        transaction_costs = 0.0

                    # Deduct transaction costs from cash
                    cash -= transaction_costs

                    # Recompute portfolio value after costs
                    portfolio_value = cash + position_values_sum

                    # Rebalance positions and update cash
                    # First, compute old position values
                    old_position_values = {
                        symbol: positions[symbol] * current_prices[symbol]
                        for symbol in valid_symbols
                    }

                    # Liquidate all positions (add to cash)
                    cash += sum(old_position_values.values())

                    # Establish new positions (subtract from cash)
                    new_position_values = {}
                    for symbol in valid_symbols:
                        target_weight = target_weights[symbol]
                        target_value = portfolio_value * target_weight
                        positions[symbol] = target_value / current_prices[symbol]
                        cash -= target_value
                        new_position_values[symbol] = target_value

                    # Calculate volume traded (sum of absolute position changes in dollar terms)
                    for symbol in valid_symbols:
                        old_value = old_position_values.get(symbol, 0.0)
                        new_value = new_position_values.get(symbol, 0.0)
                        volume_traded += abs(new_value - old_value)

                    # Update cumulative volume
                    cumulative_volume_traded += volume_traded

                    # Update previous weights
                    previous_weights = target_weights.copy()

                else:
                    # No rebalance, just mark-to-market
                    # Portfolio value is already updated from cash + positions
                    pass

                # Compute period return
                if idx > 0:
                    prev_value = results_list[-1]["portfolio_value"]
                    period_return = (portfolio_value - prev_value) / prev_value

                # Calculate volume as % of portfolio
                volume_pct_portfolio = (volume_traded / portfolio_value * 100) if portfolio_value > 0 else 0.0

                # Store results
                results_list.append(
                    {
                        self.timestamp_column: timestamp,
                        "portfolio_value": portfolio_value,
                        "period_return": period_return,
                        "turnover": turnover,
                        "transaction_costs": transaction_costs,
                        "volume_traded": volume_traded,
                        "cumulative_volume_traded": cumulative_volume_traded,
                        "volume_pct_portfolio": volume_pct_portfolio,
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
        if self.rebalancing_freq == RebalanceFrequency.BAR:
            # Rebalance every bar
            return np.ones(len(df), dtype=bool)

        # For time-based rebalancing, resample to target frequency
        df_time = df.set_index(self.timestamp_column)

        # Resample to target frequency and mark first occurrence
        # Use enum.value to get pandas-compatible frequency string
        resampled = df_time.resample(self.rebalancing_freq.value).first()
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

        # Volume metrics
        total_volume_traded = results_df["volume_traded"].sum()
        num_rebalances = results_df["is_rebalance"].sum()
        avg_volume_per_rebalance = total_volume_traded / num_rebalances if num_rebalances > 0 else 0.0

        # Calculate number of days (assuming timestamp column is datetime)
        timestamps = results_df[self.timestamp_column].to_numpy()
        if len(timestamps) > 1:
            time_range_days = (timestamps[-1] - timestamps[0]) / np.timedelta64(1, 'D')
            avg_daily_volume_traded = total_volume_traded / time_range_days if time_range_days > 0 else 0.0
        else:
            avg_daily_volume_traded = 0.0

        # Average portfolio value for ratio calculation
        avg_portfolio_value = results_df["portfolio_value"].mean()
        volume_to_portfolio_ratio = total_volume_traded / avg_portfolio_value if avg_portfolio_value > 0 else 0.0

        # 30-day rolling average (if we have enough data)
        if len(results_df) > 0:
            # Get rebalance rows only
            rebalance_df = results_df.filter(pl.col("is_rebalance") == True)
            if len(rebalance_df) > 0:
                # Calculate average daily volume over the period
                # This is already captured in avg_daily_volume_traded
                volume_traded_30d_avg = avg_daily_volume_traded
            else:
                volume_traded_30d_avg = 0.0
        else:
            volume_traded_30d_avg = 0.0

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
            "num_rebalances": num_rebalances,
            "num_periods": len(results_df),
            # Volume metrics
            "total_volume_traded": total_volume_traded,
            "avg_volume_per_rebalance": avg_volume_per_rebalance,
            "avg_daily_volume_traded": avg_daily_volume_traded,
            "volume_to_portfolio_ratio": volume_to_portfolio_ratio,
            "volume_traded_30d_avg": volume_traded_30d_avg,
        }
