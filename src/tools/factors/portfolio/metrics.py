"""
Performance metrics and attribution analysis for portfolios.
"""
from typing import Dict, List, Optional
import polars as pl
import numpy as np


class PerformanceMetrics:
    """
    Compute comprehensive performance metrics for portfolio backtests.

    Provides risk-adjusted returns, drawdown analysis, factor attribution,
    and transaction cost analysis.

    Example:
        metrics = PerformanceMetrics()

        # Compute all metrics
        analysis = metrics.compute_all(
            results=backtest_results,
            frequency='1D',  # Data frequency for annualization
        )

        # Or compute individual metrics
        sharpe = metrics.sharpe_ratio(returns, frequency='1D')
        max_dd = metrics.max_drawdown(portfolio_values)
    """

    def __init__(self):
        # Annualization factors
        self.annualization_factors = {
            "1min": 252 * 24 * 60,
            "5min": 252 * 24 * 12,
            "1H": 252 * 24,
            "1D": 252,
            "1W": 52,
        }

    def compute_all(
        self,
        results: pl.DataFrame,
        frequency: str = "1D",
        risk_free_rate: float = 0.0,
    ) -> Dict:
        """
        Compute all performance metrics.

        Args:
            results: Backtest results DataFrame from PortfolioBacktest
            frequency: Data frequency for annualization ('1D', '1H', etc.)
            risk_free_rate: Annual risk-free rate (default: 0.0)

        Returns:
            Dictionary with all metrics
        """
        # Convert to numpy for computation
        returns = results["period_return"].to_numpy()
        returns = returns[returns != 0]  # Exclude zero returns

        portfolio_values = results["portfolio_value"].to_numpy()
        turnover = results["turnover"].to_numpy()
        transaction_costs = results["transaction_costs"].to_numpy()

        # Returns metrics
        returns_metrics = self._compute_returns_metrics(returns, frequency)

        # Risk metrics
        risk_metrics = self._compute_risk_metrics(
            returns, portfolio_values, frequency, risk_free_rate
        )

        # Drawdown metrics
        drawdown_metrics = self._compute_drawdown_metrics(portfolio_values)

        # Transaction metrics
        transaction_metrics = self._compute_transaction_metrics(
            turnover, transaction_costs, portfolio_values[0]
        )

        # Combine all metrics
        return {
            **returns_metrics,
            **risk_metrics,
            **drawdown_metrics,
            **transaction_metrics,
        }

    def _compute_returns_metrics(
        self, returns: np.ndarray, frequency: str
    ) -> Dict:
        """Compute return metrics."""
        if len(returns) == 0:
            return {
                "mean_return": 0.0,
                "median_return": 0.0,
                "std_return": 0.0,
                "total_return": 0.0,
                "annualized_return": 0.0,
            }

        mean_return = np.mean(returns)
        median_return = np.median(returns)
        std_return = np.std(returns, ddof=1)
        total_return = np.prod(1 + returns) - 1

        # Annualize
        annualization = self.annualization_factors.get(frequency, 252)
        annualized_return = (1 + mean_return) ** annualization - 1

        return {
            "mean_return": mean_return,
            "median_return": median_return,
            "std_return": std_return,
            "total_return": total_return,
            "total_return_pct": total_return * 100,
            "annualized_return": annualized_return,
            "annualized_return_pct": annualized_return * 100,
        }

    def _compute_risk_metrics(
        self,
        returns: np.ndarray,
        portfolio_values: np.ndarray,
        frequency: str,
        risk_free_rate: float,
    ) -> Dict:
        """Compute risk metrics."""
        if len(returns) == 0:
            return {
                "volatility": 0.0,
                "annualized_volatility": 0.0,
                "sharpe_ratio": 0.0,
                "sortino_ratio": 0.0,
                "calmar_ratio": 0.0,
            }

        # Volatility
        volatility = np.std(returns, ddof=1)
        annualization = self.annualization_factors.get(frequency, 252)
        annualized_volatility = volatility * np.sqrt(annualization)

        # Sharpe ratio
        mean_return = np.mean(returns)
        excess_return = mean_return - risk_free_rate / annualization
        sharpe_ratio = (
            (excess_return / volatility * np.sqrt(annualization))
            if volatility > 0
            else 0.0
        )

        # Sortino ratio (downside deviation)
        downside_returns = returns[returns < 0]
        downside_std = (
            np.std(downside_returns, ddof=1) if len(downside_returns) > 0 else 0.0
        )
        sortino_ratio = (
            (excess_return / downside_std * np.sqrt(annualization))
            if downside_std > 0
            else 0.0
        )

        # Calmar ratio (return / max drawdown)
        cumulative_values = portfolio_values
        running_max = np.maximum.accumulate(cumulative_values)
        drawdowns = (cumulative_values - running_max) / running_max
        max_drawdown = abs(np.min(drawdowns))

        annualized_return = (1 + mean_return) ** annualization - 1
        calmar_ratio = annualized_return / max_drawdown if max_drawdown > 0 else 0.0

        return {
            "volatility": volatility,
            "annualized_volatility": annualized_volatility,
            "annualized_volatility_pct": annualized_volatility * 100,
            "sharpe_ratio": sharpe_ratio,
            "sortino_ratio": sortino_ratio,
            "calmar_ratio": calmar_ratio,
        }

    def _compute_drawdown_metrics(self, portfolio_values: np.ndarray) -> Dict:
        """Compute drawdown metrics."""
        if len(portfolio_values) == 0:
            return {
                "max_drawdown": 0.0,
                "avg_drawdown": 0.0,
                "max_drawdown_duration": 0,
            }

        # Compute drawdowns
        running_max = np.maximum.accumulate(portfolio_values)
        drawdowns = (portfolio_values - running_max) / running_max

        max_drawdown = abs(np.min(drawdowns))
        avg_drawdown = abs(np.mean(drawdowns[drawdowns < 0])) if np.any(drawdowns < 0) else 0.0

        # Compute max drawdown duration (number of periods underwater)
        underwater = drawdowns < 0
        if not np.any(underwater):
            max_duration = 0
        else:
            # Find contiguous underwater periods
            underwater_changes = np.diff(np.concatenate([[0], underwater.astype(int), [0]]))
            starts = np.where(underwater_changes == 1)[0]
            ends = np.where(underwater_changes == -1)[0]
            durations = ends - starts
            max_duration = np.max(durations) if len(durations) > 0 else 0

        return {
            "max_drawdown": max_drawdown,
            "max_drawdown_pct": max_drawdown * 100,
            "avg_drawdown": avg_drawdown,
            "avg_drawdown_pct": avg_drawdown * 100,
            "max_drawdown_duration": int(max_duration),
        }

    def _compute_transaction_metrics(
        self,
        turnover: np.ndarray,
        transaction_costs: np.ndarray,
        initial_capital: float,
    ) -> Dict:
        """Compute transaction cost metrics."""
        total_turnover = np.sum(turnover)
        total_costs = np.sum(transaction_costs)
        avg_turnover = np.mean(turnover[turnover > 0]) if np.any(turnover > 0) else 0.0

        return {
            "total_turnover": total_turnover,
            "avg_turnover_per_rebalance": avg_turnover,
            "total_transaction_costs": total_costs,
            "transaction_costs_pct": (total_costs / initial_capital * 100),
            "num_rebalances": np.sum(turnover > 0),
        }

    def factor_attribution(
        self,
        results: pl.DataFrame,
        symbols: List[str],
        prices: Optional[pl.DataFrame] = None,
    ) -> Dict:
        """
        Compute factor attribution analysis.

        Shows which assets contributed most to portfolio returns.

        Args:
            results: Backtest results with position data
            symbols: List of asset symbols
            prices: Optional price data for computing asset returns

        Returns:
            Dictionary with attribution metrics per asset
        """
        attribution = {}

        for symbol in symbols:
            position_col = f"{symbol}_position"

            if position_col not in results.columns:
                continue

            positions = results[position_col].to_numpy()

            # Compute average position size
            avg_position = np.mean(positions[positions != 0]) if np.any(positions != 0) else 0.0

            # Compute position weight over time
            total_positions = sum(
                results[f"{s}_position"].to_numpy()
                for s in symbols
                if f"{s}_position" in results.columns
            )

            position_weights = (
                positions / total_positions if np.any(total_positions != 0) else positions * 0
            )
            avg_weight = np.mean(position_weights)

            attribution[symbol] = {
                "avg_position": avg_position,
                "avg_weight": avg_weight,
                "avg_weight_pct": avg_weight * 100,
            }

        return attribution

    def compute_drawdown_series(self, portfolio_values: np.ndarray) -> np.ndarray:
        """
        Compute drawdown series for plotting.

        Args:
            portfolio_values: Array of portfolio values over time

        Returns:
            Array of drawdown values (negative or zero)
        """
        running_max = np.maximum.accumulate(portfolio_values)
        drawdowns = (portfolio_values - running_max) / running_max
        return drawdowns
