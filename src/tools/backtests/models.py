"""
Pydantic models for backtesting results and performance metrics.

All models are immutable (frozen) and fully type-safe, replacing dict-based outputs
with structured data models that provide IDE autocomplete and validation.
"""
from pydantic import BaseModel, ConfigDict, Field
from typing import Optional
import polars as pl


# ============================================================================
# Backtest Simulation Results
# ============================================================================


class BacktestSummary(BaseModel):
    """
    Summary statistics from portfolio backtest simulation.

    Provides high-level performance metrics computed from the full backtest
    time series, including returns, risk, costs, and trading activity.
    """

    model_config = ConfigDict(frozen=True)

    # Portfolio performance
    initial_capital: float = Field(description="Starting capital")
    final_value: float = Field(description="Final portfolio value")
    total_return: float = Field(description="Total return (decimal)")
    total_return_pct: float = Field(description="Total return (percentage)")

    # Period returns
    mean_period_return: float = Field(description="Mean period return")
    std_period_return: float = Field(description="Std dev of period returns")

    # Risk metrics
    sharpe_ratio_annual: float = Field(description="Annualized Sharpe ratio")
    max_drawdown: float = Field(description="Maximum drawdown (decimal)")
    max_drawdown_pct: float = Field(description="Maximum drawdown (percentage)")

    # Trading activity
    total_turnover: float = Field(description="Total portfolio turnover")
    num_rebalances: int = Field(description="Number of rebalancing events")
    num_periods: int = Field(description="Number of time periods")

    # Transaction costs
    total_transaction_costs: float = Field(description="Total transaction costs (USD)")
    transaction_costs_pct: float = Field(
        description="Transaction costs as % of initial capital"
    )

    # Volume metrics
    total_volume_traded: float = Field(description="Total dollar volume traded")
    avg_volume_per_rebalance: float = Field(
        description="Average volume per rebalance"
    )
    avg_daily_volume_traded: float = Field(description="Average daily volume traded")
    volume_to_portfolio_ratio: float = Field(
        description="Total volume / avg portfolio value"
    )
    volume_traded_30d_avg: float = Field(description="30-day average volume traded")


class BacktestResult(BaseModel):
    """
    Complete backtest result including time series and summary statistics.

    The time_series DataFrame contains period-by-period results with columns:
    - timestamp: Time index
    - portfolio_value: Portfolio value over time
    - period_return: Returns per period (net of costs)
    - cumulative_return: Cumulative returns
    - turnover: Portfolio turnover per period
    - transaction_costs: Transaction costs per period
    - volume_traded: Dollar volume traded per period
    - is_rebalance: Boolean flag for rebalance periods
    """

    time_series: pl.DataFrame = Field(
        description="Period-by-period backtest results (Polars DataFrame)"
    )
    summary: BacktestSummary = Field(description="Summary statistics")

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)


# ============================================================================
# Performance Metrics (Comprehensive Analysis)
# ============================================================================


class ReturnMetrics(BaseModel):
    """Basic return statistics."""

    model_config = ConfigDict(frozen=True)

    mean_return: float = Field(description="Mean period return")
    median_return: float = Field(description="Median period return")
    std_return: float = Field(description="Standard deviation of returns")
    total_return: float = Field(description="Total return (decimal)")
    total_return_pct: float = Field(description="Total return (percentage)")
    annualized_return: float = Field(
        description="Annualized return using geometric mean (decimal)"
    )
    annualized_return_pct: float = Field(
        description="Annualized return using geometric mean (percentage)"
    )


class RiskMetrics(BaseModel):
    """Volatility and risk-adjusted performance ratios."""

    model_config = ConfigDict(frozen=True)

    volatility: float = Field(description="Period volatility (std dev)")
    annualized_volatility: float = Field(description="Annualized volatility (decimal)")
    annualized_volatility_pct: float = Field(
        description="Annualized volatility (percentage)"
    )
    sharpe_ratio: float = Field(
        description="Sharpe ratio (excess return / volatility)"
    )
    sortino_ratio: float = Field(
        description="Sortino ratio (excess return / downside deviation)"
    )
    calmar_ratio: float = Field(
        description="Calmar ratio (annualized return / max drawdown)"
    )


class DrawdownMetrics(BaseModel):
    """Drawdown analysis and underwater periods."""

    model_config = ConfigDict(frozen=True)

    max_drawdown: float = Field(description="Maximum drawdown (decimal)")
    max_drawdown_pct: float = Field(description="Maximum drawdown (percentage)")
    avg_drawdown: float = Field(description="Average drawdown (decimal)")
    avg_drawdown_pct: float = Field(description="Average drawdown (percentage)")
    max_drawdown_duration: int = Field(
        description="Maximum drawdown duration (number of periods)"
    )


class TransactionCostMetrics(BaseModel):
    """Basic transaction cost and turnover metrics."""

    model_config = ConfigDict(frozen=True)

    total_turnover: float = Field(description="Total portfolio turnover")
    avg_turnover_per_rebalance: float = Field(
        description="Average turnover per rebalance"
    )
    total_transaction_costs: float = Field(description="Total transaction costs (USD)")
    transaction_costs_pct: float = Field(
        description="Transaction costs as % of initial capital"
    )
    num_rebalances: int = Field(description="Number of rebalancing events")


class CostEfficiencyMetrics(BaseModel):
    """
    Transaction cost efficiency from portfolio management perspective.

    Analyzes returns per unit of turnover, cost drag on performance, and
    breakeven requirements for profitable rebalancing.
    """

    model_config = ConfigDict(frozen=True)

    turnover_efficiency: float = Field(
        description="Net return per unit of turnover"
    )
    gross_turnover_efficiency: float = Field(
        description="Gross return per unit of turnover"
    )
    cost_per_turnover_bps: float = Field(
        description="Transaction cost per unit of turnover (basis points)"
    )
    avg_cost_per_rebalance: float = Field(
        description="Average transaction cost per rebalance (USD)"
    )
    required_return_to_breakeven: float = Field(
        description="Required return per rebalance to break even on costs (decimal)"
    )
    required_return_to_breakeven_pct: float = Field(
        description="Required return per rebalance to break even on costs (percentage)"
    )
    cost_drag_pct: float = Field(
        description="Cost drag as % of gross returns"
    )
    cost_drag_bps: float = Field(
        description="Cost drag in basis points"
    )
    annualized_cost_drag: float = Field(
        description="Annualized cost drag (decimal)"
    )
    annualized_cost_drag_pct: float = Field(
        description="Annualized cost drag (percentage)"
    )


class GrossVsNetMetrics(BaseModel):
    """
    Gross vs net performance attribution.

    Shows how transaction costs erode returns and risk-adjusted metrics by
    comparing performance before and after costs.
    """

    model_config = ConfigDict(frozen=True)

    # Total returns
    gross_total_return: float = Field(description="Gross total return (decimal)")
    gross_total_return_pct: float = Field(description="Gross total return (percentage)")
    net_total_return: float = Field(description="Net total return (decimal)")
    net_total_return_pct: float = Field(description="Net total return (percentage)")

    # Annualized returns
    gross_annualized_return: float = Field(
        description="Gross annualized return (decimal)"
    )
    gross_annualized_return_pct: float = Field(
        description="Gross annualized return (percentage)"
    )
    net_annualized_return: float = Field(
        description="Net annualized return (decimal)"
    )
    net_annualized_return_pct: float = Field(
        description="Net annualized return (percentage)"
    )

    # Risk-adjusted metrics
    gross_sharpe: float = Field(description="Gross Sharpe ratio")
    net_sharpe: float = Field(description="Net Sharpe ratio")
    sharpe_cost_drag: float = Field(description="Sharpe ratio degradation from costs")
    gross_calmar: float = Field(description="Gross Calmar ratio")
    net_calmar: float = Field(description="Net Calmar ratio")
    calmar_cost_drag: float = Field(description="Calmar ratio degradation from costs")


class VolumeMetrics(BaseModel):
    """
    Trading volume analysis and market comparison.

    Tracks dollar volume traded and compares strategy volume to market volume
    (if market data provided).
    """

    model_config = ConfigDict(frozen=True)

    total_volume_traded: float = Field(description="Total dollar volume traded")
    avg_volume_per_rebalance: float = Field(
        description="Average volume per rebalance"
    )
    cumulative_volume_traded: float = Field(description="Final cumulative volume")
    volume_to_portfolio_ratio: float = Field(
        description="Total volume / avg portfolio value"
    )

    # Optional market comparison metrics
    market_volume_total: Optional[float] = Field(
        default=None, description="Total market volume (if prices provided)"
    )
    strategy_to_market_volume_ratio: Optional[float] = Field(
        default=None, description="Strategy volume / market volume"
    )


class BacktestPerformanceMetrics(BaseModel):
    """
    Comprehensive performance metrics for backtest analysis.

    Aggregates all performance metrics categories into a single type-safe model.
    Replaces the nested dictionary returned by PerformanceMetrics.compute_all().
    """

    model_config = ConfigDict(frozen=True)

    returns: ReturnMetrics = Field(description="Return statistics")
    risk: RiskMetrics = Field(description="Risk and risk-adjusted metrics")
    drawdown: DrawdownMetrics = Field(description="Drawdown analysis")
    transaction_costs: TransactionCostMetrics = Field(
        description="Transaction cost metrics"
    )
    cost_efficiency: CostEfficiencyMetrics = Field(
        description="Cost efficiency analysis"
    )
    gross_vs_net: GrossVsNetMetrics = Field(
        description="Gross vs net performance attribution"
    )
    volume: VolumeMetrics = Field(description="Volume analysis")
