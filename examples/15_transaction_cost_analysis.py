"""
Example: Transaction Cost Analysis for Portfolio Management

This example demonstrates portfolio management-specific metrics that focus on:
1. Turnover efficiency (returns per unit turnover)
2. Cost drag analysis (how costs erode returns)
3. Gross vs net performance attribution
4. Breakeven analysis

Key insight: PM is continuous rebalancing, not discrete trades.
Metrics focus on turnover and cost efficiency, not win/loss rates.
"""
import polars as pl
from datetime import datetime

from tools.factors import FactorPipeline, S3Loader, get_liquid_100_symbols, config
from tools.factors.portfolio import PerformanceMetrics
from tools.indicators import RSI, Momentum
from tools.core.models import RebalanceFrequency


def print_section(title):
    """Print a formatted section header"""
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def format_metric(name, value, unit="", decimals=4):
    """Format a metric for display"""
    if isinstance(value, float):
        formatted = f"{value:.{decimals}f}"
    else:
        formatted = str(value)
    return f"  {name:40s} {formatted:>15s} {unit}"


def main():
    print_section("Transaction Cost Analysis for Portfolio Management")

    # ============================================================
    # 1. Setup: Run backtest with simple RSI factor
    # ============================================================
    print("\n1. Running factor backtest...")

    symbols = get_liquid_100_symbols(5)  # Use 5 symbols for quick demo
    data_loader = S3Loader(
        table_path=config.DEFAULT_TABLE_PATH,
        symbols=symbols,
        start_date='2025-10-01',
        end_date='2025-10-31',
        endpoint_url=config.DEFAULT_ENDPOINT_URL,
        access_key=config.DEFAULT_ACCESS_KEY,
        secret_key=config.DEFAULT_SECRET_KEY,
    )

    # Simple RSI factor
    indicators = [RSI(period=14, field='close')]

    pipeline = FactorPipeline(
        data_loader=data_loader,
        indicators=indicators,
    )

    results = pipeline.run()
    print(f"✓ Backtest completed: {len(results['weights'])} periods")

    # ============================================================
    # 2. Compute Performance Metrics (with new PM metrics)
    # ============================================================
    print("\n2. Computing performance metrics...")

    # Note: Using asset_class='crypto' for correct annualization (365 days)
    metrics = PerformanceMetrics(asset_class='crypto')

    # We need to create a results DataFrame from the pipeline output
    # The pipeline returns separate weights and wide_data
    # We need to reconstruct the backtest results format
    # For this demo, we'll run the actual backtest

    from tools.factors.portfolio import PortfolioBacktest

    backtest = PortfolioBacktest(
        rebalancing_freq=RebalanceFrequency.MIN_5,  # Rebalance every 5 minutes
        transaction_cost_bps=10,  # 10 bps per trade
        initial_capital=100_000,
    )

    backtest_results = backtest.run(
        prices=results['wide_data'],
        weights=results['weights'],
    )
    print(f"✓ Backtest results ready: {len(backtest_results['results'])} periods")

    # Compute all metrics
    all_metrics = metrics.compute_all(
        results=backtest_results['results'],
        frequency='5min',  # 5-minute bars
        risk_free_rate=0.0,
    )

    # ============================================================
    # 3. Display Basic Performance Metrics
    # ============================================================
    print_section("3. Basic Performance Metrics")

    returns = all_metrics['returns']
    print("\nReturns:")
    print(format_metric("Total Return", returns['total_return_pct'], "%", 2))
    print(format_metric("Annualized Return", returns['annualized_return_pct'], "%", 2))
    print(format_metric("Mean Period Return", returns['mean_return'] * 100, "%", 4))
    print(format_metric("Std Period Return", returns['std_return'] * 100, "%", 4))

    risk = all_metrics['risk']
    print("\nRisk-Adjusted:")
    print(format_metric("Sharpe Ratio", risk['sharpe_ratio'], "", 2))
    print(format_metric("Sortino Ratio", risk['sortino_ratio'], "", 2))
    print(format_metric("Calmar Ratio", risk['calmar_ratio'], "", 2))
    print(format_metric("Annualized Volatility", risk['annualized_volatility_pct'], "%", 2))

    drawdown = all_metrics['drawdown']
    print("\nDrawdown:")
    print(format_metric("Max Drawdown", drawdown['max_drawdown_pct'], "%", 2))
    print(format_metric("Avg Drawdown", drawdown['avg_drawdown_pct'], "%", 2))
    print(format_metric("Max DD Duration", drawdown['max_drawdown_duration'], "periods", 0))

    # ============================================================
    # 4. Transaction Cost Metrics (Basic)
    # ============================================================
    print_section("4. Transaction Cost Metrics (Basic)")

    tc = all_metrics['transaction_costs']
    print("\nTurnover:")
    print(format_metric("Total Turnover", tc['total_turnover'], "", 2))
    print(format_metric("Avg Turnover per Rebalance", tc['avg_turnover_per_rebalance'], "", 2))
    print(format_metric("Number of Rebalances", tc['num_rebalances'], "", 0))

    print("\nCosts:")
    print(format_metric("Total Transaction Costs", tc['total_transaction_costs'], "$", 2))
    print(format_metric("Costs as % of Capital", tc['transaction_costs_pct'], "%", 2))

    # ============================================================
    # 5. Cost Efficiency Metrics (NEW - PM-Specific)
    # ============================================================
    print_section("5. Cost Efficiency Metrics (NEW)")

    cost_eff = all_metrics['cost_efficiency']

    print("\nTurnover Efficiency:")
    print(format_metric("Net Return per Unit Turnover", cost_eff['turnover_efficiency'], "", 4))
    print(format_metric("Gross Return per Unit Turnover", cost_eff['gross_turnover_efficiency'], "", 4))
    print("  → Higher is better: more return generated per $ traded")

    print("\nCost per Turnover:")
    print(format_metric("Cost per Turnover", cost_eff['cost_per_turnover_bps'], "bps", 2))
    print("  → Measures cost efficiency of rebalancing")

    print("\nBreakeven Analysis:")
    print(format_metric("Avg Cost per Rebalance", cost_eff['avg_cost_per_rebalance'], "$", 4))
    print(format_metric("Required Return to Breakeven", cost_eff['required_return_to_breakeven_pct'], "%", 4))
    print("  → Min return needed per rebalance to cover costs")

    print("\nCost Drag:")
    print(format_metric("Cost Drag", cost_eff['cost_drag_pct'], "% of gross", 2))
    print(format_metric("Cost Drag", cost_eff['cost_drag_bps'], "bps", 1))
    print(format_metric("Annualized Cost Drag", cost_eff['annualized_cost_drag_pct'], "%", 2))
    print("  → How much costs erode gross returns")

    # ============================================================
    # 6. Gross vs Net Performance (NEW - PM-Specific)
    # ============================================================
    print_section("6. Gross vs Net Performance Attribution (NEW)")

    gvn = all_metrics['gross_vs_net']

    print("\nTotal Returns:")
    print(format_metric("Gross Total Return", gvn['gross_total_return_pct'], "%", 2))
    print(format_metric("Net Total Return", gvn['net_total_return_pct'], "%", 2))
    print(format_metric("Difference (cost drag)", gvn['gross_total_return_pct'] - gvn['net_total_return_pct'], "%", 2))

    print("\nAnnualized Returns:")
    print(format_metric("Gross Annualized Return", gvn['gross_annualized_return_pct'], "%", 2))
    print(format_metric("Net Annualized Return", gvn['net_annualized_return_pct'], "%", 2))
    print(format_metric("Difference", gvn['gross_annualized_return_pct'] - gvn['net_annualized_return_pct'], "%", 2))

    print("\nSharpe Ratio (Gross vs Net):")
    print(format_metric("Gross Sharpe", gvn['gross_sharpe'], "", 3))
    print(format_metric("Net Sharpe", gvn['net_sharpe'], "", 3))
    print(format_metric("Sharpe Cost Drag", gvn['sharpe_cost_drag'], "", 3))
    print("  → Sharpe ratio lost due to transaction costs")

    print("\nCalmar Ratio (Gross vs Net):")
    print(format_metric("Gross Calmar", gvn['gross_calmar'], "", 3))
    print(format_metric("Net Calmar", gvn['net_calmar'], "", 3))
    print(format_metric("Calmar Cost Drag", gvn['calmar_cost_drag'], "", 3))

    # ============================================================
    # 7. Interpretation and Key Insights
    # ============================================================
    print_section("7. Key Insights")

    print("\n📊 Portfolio Management Metrics Interpretation:\n")

    # Turnover efficiency
    te = cost_eff['turnover_efficiency']
    print(f"1. Turnover Efficiency: {te:.4f}")
    if te > 0.01:
        print("   ✓ Good: Generating decent returns relative to turnover")
    elif te > 0:
        print("   ⚠ Low: Returns barely justify the turnover")
    else:
        print("   ✗ Negative: Losing money despite (or due to) rebalancing")

    # Cost drag
    cd_pct = cost_eff['cost_drag_pct']
    print(f"\n2. Cost Drag: {cd_pct:.2f}% of gross returns")
    if cd_pct < 10:
        print("   ✓ Excellent: Costs are < 10% of gross returns")
    elif cd_pct < 25:
        print("   ⚠ Moderate: Costs eating 10-25% of gross returns")
    else:
        print("   ✗ High: Costs consuming > 25% of gross returns")

    # Sharpe cost drag
    sharpe_drag = gvn['sharpe_cost_drag']
    print(f"\n3. Sharpe Cost Drag: {sharpe_drag:.3f}")
    if abs(sharpe_drag) < 0.1:
        print("   ✓ Minimal: Costs barely affect risk-adjusted returns")
    elif abs(sharpe_drag) < 0.3:
        print("   ⚠ Moderate: Noticeable impact on risk-adjusted returns")
    else:
        print("   ✗ Significant: Costs heavily degrade risk-adjusted performance")

    # Required return to breakeven
    breakeven_pct = cost_eff['required_return_to_breakeven_pct']
    mean_return_pct = returns['mean_return'] * 100
    print(f"\n4. Breakeven Analysis:")
    print(f"   Required return per rebalance: {breakeven_pct:.4f}%")
    print(f"   Actual mean return per period: {mean_return_pct:.4f}%")
    if mean_return_pct > breakeven_pct * 2:
        print("   ✓ Good: Easily beating breakeven threshold")
    elif mean_return_pct > breakeven_pct:
        print("   ⚠ Marginal: Just above breakeven")
    else:
        print("   ✗ Below breakeven: Not covering transaction costs")

    print("\n" + "=" * 70)
    print("Analysis Complete!")
    print("=" * 70)

    print("\n💡 Remember: Portfolio management is NOT trading!")
    print("   - No discrete trades → focus on turnover efficiency")
    print("   - No win/loss rates → focus on cost drag and breakeven")
    print("   - Continuous rebalancing → compare gross vs net performance")


if __name__ == "__main__":
    main()
