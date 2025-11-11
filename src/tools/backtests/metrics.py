"""
Performance metrics and attribution analysis for BACKTESTING/RESEARCH.

This module provides comprehensive metrics for portfolio backtests including:
- Risk-adjusted returns (Sharpe, Sortino, Calmar)
- Drawdown analysis
- Transaction cost analysis and efficiency metrics
- Gross vs net performance attribution
- Volume analysis

For simple live trading metrics, use tools.metrics.portfolio.PortfolioMetrics instead.

Moved from tools.factors.portfolio.metrics (Nov 2025).
Refactored to use shared CommonMetrics (Nov 2025) - eliminates code duplication.
"""
from typing import Dict, List, Optional
import polars as pl
import numpy as np

from tools.backtests.models import (
    BacktestPerformanceMetrics,
    ReturnMetrics,
    RiskMetrics,
    DrawdownMetrics,
    TransactionCostMetrics,
    CostEfficiencyMetrics,
    GrossVsNetMetrics,
    VolumeMetrics,
)
from tools.metrics.common import CommonMetrics, AnnualizationFactors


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

    def __init__(self, asset_class: str = 'crypto'):
        """
        Initialize performance metrics calculator.

        Args:
            asset_class: Type of asset for annualization ('crypto', 'equity', 'forex')
                - crypto: 365 days/year (24/7 trading)
                - equity: 252 days/year (traditional market hours)
                - forex: 260 days/year (weekday trading)
        """
        self.asset_class = asset_class

    def compute_all(
        self,
        results: pl.DataFrame,
        frequency: str = "1D",
        risk_free_rate: float = 0.0,
        prices: Optional[pl.DataFrame] = None,
        initial_capital: Optional[float] = None,
    ) -> BacktestPerformanceMetrics:
        """
        Compute all performance metrics.

        Args:
            results: Backtest results DataFrame from PortfolioBacktest with columns:
                - period_return: Net period returns (after transaction costs)
                - portfolio_value: Portfolio value over time
                - turnover: Portfolio turnover per period
                - transaction_costs: Transaction costs per period
                - volume_traded: Dollar volume traded per period (optional)
            frequency: Data frequency for annualization ('1D', '1H', '5min', etc.)
            risk_free_rate: Annual risk-free rate (default: 0.0)
            prices: Optional prices DataFrame with volume data for market comparison
            initial_capital: Initial capital used for the backtest (inferred from first portfolio value if not provided)

        Returns:
            BacktestPerformanceMetrics with typed sub-models for each category:
            - returns: ReturnMetrics (basic return statistics)
            - risk: RiskMetrics (volatility and risk-adjusted ratios)
            - drawdown: DrawdownMetrics (drawdown analysis)
            - transaction_costs: TransactionCostMetrics (basic transaction metrics)
            - cost_efficiency: CostEfficiencyMetrics (PM-specific efficiency)
            - gross_vs_net: GrossVsNetMetrics (gross/net performance attribution)
            - volume: VolumeMetrics (volume metrics and market comparison)
        """
        # Convert to numpy for computation
        returns = results["period_return"].to_numpy()
        portfolio_values = results["portfolio_value"].to_numpy()
        turnover = results["turnover"].to_numpy()
        transaction_costs = results["transaction_costs"].to_numpy()

        # Filter out rows with zero returns (if needed) - but keep arrays aligned
        # Actually, don't filter - zero returns are valid (e.g., no positions)
        # The old code filtered returns which broke array alignment

        # Use CommonMetrics for shared computation logic (eliminates duplication)
        returns_metrics = CommonMetrics.compute_return_metrics(
            returns=returns,
            frequency=frequency,
            asset_class=self.asset_class
        )

        risk_metrics = CommonMetrics.compute_risk_metrics(
            returns=returns,
            portfolio_values=portfolio_values,
            frequency=frequency,
            risk_free_rate=risk_free_rate,
            asset_class=self.asset_class
        )

        drawdown_metrics = CommonMetrics.compute_drawdown_metrics(
            portfolio_values=portfolio_values
        )

        # Transaction metrics (basic)
        # Use provided initial_capital or infer from first portfolio value
        if initial_capital is None:
            initial_capital = portfolio_values[0] if len(portfolio_values) > 0 else 100000
        transaction_metrics = self._compute_transaction_metrics(
            turnover, transaction_costs, initial_capital
        )

        # Cost efficiency metrics (NEW)
        cost_efficiency_metrics = self._compute_cost_efficiency_metrics(
            returns, turnover, transaction_costs, portfolio_values, frequency
        )

        # Gross vs net metrics (NEW)
        gross_vs_net_metrics = self._compute_gross_vs_net_metrics(
            returns, transaction_costs, portfolio_values, frequency, risk_free_rate
        )

        # Volume metrics (NEW)
        volume_metrics = self._compute_volume_metrics(results, prices)

        # Return typed Pydantic model instead of dict
        return BacktestPerformanceMetrics(
            returns=returns_metrics,
            risk=risk_metrics,
            drawdown=drawdown_metrics,
            transaction_costs=transaction_metrics,
            cost_efficiency=cost_efficiency_metrics,
            gross_vs_net=gross_vs_net_metrics,
            volume=volume_metrics,
        )

    # NOTE: _compute_returns_metrics, _compute_risk_metrics, and _compute_drawdown_metrics
    # have been removed. They now live in tools.metrics.common.CommonMetrics to eliminate
    # code duplication between live trading and backtesting metrics.

    def _compute_transaction_metrics(
        self,
        turnover: np.ndarray,
        transaction_costs: np.ndarray,
        initial_capital: float,
    ) -> TransactionCostMetrics:
        """Compute transaction cost metrics."""
        total_turnover = np.sum(turnover)
        total_costs = np.sum(transaction_costs)
        avg_turnover = np.mean(turnover[turnover > 0]) if np.any(turnover > 0) else 0.0

        return TransactionCostMetrics(
            total_turnover=total_turnover,
            avg_turnover_per_rebalance=avg_turnover,
            total_transaction_costs=total_costs,
            transaction_costs_pct=(total_costs / initial_capital * 100),
            num_rebalances=int(np.sum(turnover > 0)),
        )

    def _compute_cost_efficiency_metrics(
        self,
        returns: np.ndarray,
        turnover: np.ndarray,
        transaction_costs: np.ndarray,
        portfolio_values: np.ndarray,
        frequency: str,
    ) -> CostEfficiencyMetrics:
        """
        Compute transaction cost efficiency metrics.

        Focus on portfolio management perspective: returns per unit turnover,
        cost drag analysis, and breakeven calculations.

        Args:
            returns: Period returns (net, after costs)
            turnover: Turnover per period
            transaction_costs: Costs per period
            portfolio_values: Portfolio values over time
            frequency: Data frequency for annualization

        Returns:
            CostEfficiencyMetrics Pydantic model
        """
        if len(returns) == 0 or len(turnover) == 0:
            return CostEfficiencyMetrics(
                turnover_efficiency=0.0,
                gross_turnover_efficiency=0.0,
                cost_per_turnover_bps=0.0,
                avg_cost_per_rebalance=0.0,
                required_return_to_breakeven=0.0,
                required_return_to_breakeven_pct=0.0,
                cost_drag_pct=0.0,
                cost_drag_bps=0.0,
                annualized_cost_drag=0.0,
                annualized_cost_drag_pct=0.0,
            )

        # Basic totals
        total_turnover = np.sum(turnover)
        total_costs = np.sum(transaction_costs)
        num_rebalances = np.sum(turnover > 0)

        # Net and gross returns
        net_total_return = np.prod(1 + returns) - 1

        # Reconstruct gross returns by adding back costs as % of portfolio value
        # Match array lengths carefully
        n_returns = len(returns)
        n_values = len(portfolio_values)

        if n_values == n_returns:
            # Same length: use portfolio values directly
            gross_returns = returns + (transaction_costs / portfolio_values)
        elif n_values == n_returns + 1:
            # Portfolio values include initial value: use all but last
            gross_returns = returns + (transaction_costs / portfolio_values[:n_returns])
        else:
            # Fallback: use first n_returns values
            gross_returns = returns + (transaction_costs / portfolio_values[:n_returns])

        gross_total_return = np.prod(1 + gross_returns) - 1

        # Turnover efficiency: return per unit of turnover
        turnover_efficiency = net_total_return / total_turnover if total_turnover > 0 else 0.0
        gross_turnover_efficiency = gross_total_return / total_turnover if total_turnover > 0 else 0.0

        # Cost per turnover in basis points
        cost_per_turnover_bps = (total_costs / total_turnover) * 10000 if total_turnover > 0 else 0.0

        # Breakeven analysis
        avg_cost_per_rebalance = total_costs / num_rebalances if num_rebalances > 0 else 0.0
        initial_capital = portfolio_values[0]
        required_return_to_breakeven = avg_cost_per_rebalance / initial_capital if initial_capital > 0 else 0.0

        # Cost drag
        cost_drag = gross_total_return - net_total_return
        cost_drag_pct = (cost_drag / gross_total_return * 100) if gross_total_return != 0 else 0.0
        cost_drag_bps = cost_drag * 10000

        # Annualized cost drag
        annualization = AnnualizationFactors.get(self.asset_class, frequency)
        n_periods = len(returns)
        annualized_cost_drag = (1 + cost_drag) ** (annualization / n_periods) - 1 if n_periods > 0 else 0.0

        return CostEfficiencyMetrics(
            turnover_efficiency=turnover_efficiency,
            gross_turnover_efficiency=gross_turnover_efficiency,
            cost_per_turnover_bps=cost_per_turnover_bps,
            avg_cost_per_rebalance=avg_cost_per_rebalance,
            required_return_to_breakeven=required_return_to_breakeven,
            required_return_to_breakeven_pct=required_return_to_breakeven * 100,
            cost_drag_pct=cost_drag_pct,
            cost_drag_bps=cost_drag_bps,
            annualized_cost_drag=annualized_cost_drag,
            annualized_cost_drag_pct=annualized_cost_drag * 100,
        )

    def _compute_gross_vs_net_metrics(
        self,
        returns: np.ndarray,
        transaction_costs: np.ndarray,
        portfolio_values: np.ndarray,
        frequency: str,
        risk_free_rate: float,
    ) -> GrossVsNetMetrics:
        """
        Compute gross vs net performance attribution.

        Shows how transaction costs erode returns and risk-adjusted metrics.

        Args:
            returns: Period returns (net, after costs)
            transaction_costs: Costs per period
            portfolio_values: Portfolio values over time
            frequency: Data frequency for annualization
            risk_free_rate: Annual risk-free rate

        Returns:
            GrossVsNetMetrics Pydantic model
        """
        if len(returns) == 0:
            return GrossVsNetMetrics(
                gross_total_return=0.0,
                gross_total_return_pct=0.0,
                net_total_return=0.0,
                net_total_return_pct=0.0,
                gross_annualized_return=0.0,
                gross_annualized_return_pct=0.0,
                net_annualized_return=0.0,
                net_annualized_return_pct=0.0,
                gross_sharpe=0.0,
                net_sharpe=0.0,
                sharpe_cost_drag=0.0,
                gross_calmar=0.0,
                net_calmar=0.0,
                calmar_cost_drag=0.0,
            )

        # Reconstruct gross returns by adding back costs as % of portfolio value
        # Match array lengths carefully
        n_returns = len(returns)
        n_values = len(portfolio_values)

        if n_values == n_returns:
            # Same length: use portfolio values directly
            gross_returns = returns + (transaction_costs / portfolio_values)
        elif n_values == n_returns + 1:
            # Portfolio values include initial value: use all but last
            gross_returns = returns + (transaction_costs / portfolio_values[:n_returns])
        else:
            # Fallback: use first n_returns values
            gross_returns = returns + (transaction_costs / portfolio_values[:n_returns])

        # Total returns
        net_total_return = np.prod(1 + returns) - 1
        gross_total_return = np.prod(1 + gross_returns) - 1

        # Annualized returns
        annualization = AnnualizationFactors.get(self.asset_class, frequency)
        n_periods = len(returns)
        net_annualized_return = (1 + net_total_return) ** (annualization / n_periods) - 1
        gross_annualized_return = (1 + gross_total_return) ** (annualization / n_periods) - 1

        # Sharpe ratios
        net_mean_return = np.mean(returns)
        gross_mean_return = np.mean(gross_returns)
        net_volatility = np.std(returns, ddof=1)
        gross_volatility = np.std(gross_returns, ddof=1)

        net_excess_return = net_mean_return - risk_free_rate / annualization
        gross_excess_return = gross_mean_return - risk_free_rate / annualization

        net_sharpe = (net_excess_return / net_volatility * np.sqrt(annualization)) if net_volatility > 0 else 0.0
        gross_sharpe = (gross_excess_return / gross_volatility * np.sqrt(annualization)) if gross_volatility > 0 else 0.0
        sharpe_cost_drag = gross_sharpe - net_sharpe

        # Calmar ratios
        running_max = np.maximum.accumulate(portfolio_values)
        drawdowns = (portfolio_values - running_max) / running_max
        max_drawdown = abs(np.min(drawdowns))

        net_calmar = net_annualized_return / max_drawdown if max_drawdown > 0 else 0.0
        gross_calmar = gross_annualized_return / max_drawdown if max_drawdown > 0 else 0.0
        calmar_cost_drag = gross_calmar - net_calmar

        return GrossVsNetMetrics(
            gross_total_return=gross_total_return,
            gross_total_return_pct=gross_total_return * 100,
            net_total_return=net_total_return,
            net_total_return_pct=net_total_return * 100,
            gross_annualized_return=gross_annualized_return,
            gross_annualized_return_pct=gross_annualized_return * 100,
            net_annualized_return=net_annualized_return,
            net_annualized_return_pct=net_annualized_return * 100,
            gross_sharpe=gross_sharpe,
            net_sharpe=net_sharpe,
            sharpe_cost_drag=sharpe_cost_drag,
            gross_calmar=gross_calmar,
            net_calmar=net_calmar,
            calmar_cost_drag=calmar_cost_drag,
        )

    def _compute_volume_metrics(
        self,
        results: pl.DataFrame,
        prices: Optional[pl.DataFrame] = None,
    ) -> VolumeMetrics:
        """
        Compute volume-based metrics.

        Args:
            results: Backtest results DataFrame with volume_traded column
            prices: Optional prices DataFrame with volume data for market comparison

        Returns:
            VolumeMetrics Pydantic model with optional market comparison fields
        """
        # Check if volume columns exist
        if "volume_traded" not in results.columns:
            return VolumeMetrics(
                total_volume_traded=0.0,
                avg_volume_per_rebalance=0.0,
                cumulative_volume_traded=0.0,
                volume_to_portfolio_ratio=0.0,
            )

        # Extract volume data
        volume_traded = results["volume_traded"].to_numpy()
        portfolio_values = results["portfolio_value"].to_numpy()

        # Total and average volume
        total_volume_traded = np.sum(volume_traded)

        # Only count rebalances (where volume > 0)
        num_rebalances = np.sum(volume_traded > 0)
        avg_volume_per_rebalance = total_volume_traded / num_rebalances if num_rebalances > 0 else 0.0

        # Final cumulative volume
        if "cumulative_volume_traded" in results.columns:
            cumulative_volume_traded = float(results["cumulative_volume_traded"][-1])
        else:
            cumulative_volume_traded = total_volume_traded

        # Volume to portfolio ratio
        avg_portfolio_value = np.mean(portfolio_values)
        volume_to_portfolio_ratio = total_volume_traded / avg_portfolio_value if avg_portfolio_value > 0 else 0.0

        # Market volume comparison (if prices with volume data provided)
        market_volume_total: Optional[float] = None
        strategy_to_market_ratio: Optional[float] = None

        if prices is not None:
            try:
                # Extract volume columns from prices DataFrame
                volume_columns = [col for col in prices.columns if col.endswith('_volume')]

                if len(volume_columns) > 0:
                    # Sum market volume across all symbols
                    market_volume_total = 0.0
                    for vol_col in volume_columns:
                        market_vol = prices[vol_col].sum()
                        if not np.isnan(market_vol):
                            market_volume_total += float(market_vol)

                    # Strategy to market volume ratio
                    strategy_to_market_ratio = (
                        total_volume_traded / market_volume_total
                        if market_volume_total > 0 else 0.0
                    )
            except Exception:
                # If market volume extraction fails, just skip it
                pass

        return VolumeMetrics(
            total_volume_traded=float(total_volume_traded),
            avg_volume_per_rebalance=float(avg_volume_per_rebalance),
            cumulative_volume_traded=float(cumulative_volume_traded),
            volume_to_portfolio_ratio=float(volume_to_portfolio_ratio),
            market_volume_total=market_volume_total,
            strategy_to_market_volume_ratio=strategy_to_market_ratio,
        )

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
        return CommonMetrics.compute_drawdown_series(portfolio_values)
