"""
Complete Cost Model Showcase
=============================

Demonstrates all available cost models from Phase 1 and Phase 2:

Phase 1 Models:
- ConstantSpread, TieredSpread
- ConstantSlippage
- KyleLambdaImpact, LinearImpact

Phase 2 Models:
- CustomSpread, PiecewiseSpread
- VolumeBasedSlippage
- AlmgrenChrissImpact

Shows:
1. Individual model behavior
2. Model composition
3. Backtest integration
4. Cost breakdown analysis
"""

import polars as pl
import numpy as np
from datetime import datetime, timedelta

from tools.factors.portfolio.backtest import PortfolioBacktest
from tools.core.models import RebalanceFrequency
from tools.trading_cost import (
    # Pydantic types
    Order,
    MarketState,
    CostBreakdown,
    # Spread models
    ConstantSpread,
    TieredSpread,
    CustomSpread,
    PiecewiseSpread,
    # Slippage models
    ConstantSlippage,
    VolumeBasedSlippage,
    # Impact models
    KyleLambdaImpact,
    LinearImpact,
    AlmgrenChrissImpact,
    # Composition
    TransactionCostModel,
)


def create_sample_data(n_periods=252):
    """Create one year of daily crypto data."""
    timestamps = [datetime(2024, 1, 1) + timedelta(days=i) for i in range(n_periods)]

    np.random.seed(42)

    # Simulate prices with realistic volatility
    btc_returns = np.random.normal(0.001, 0.03, n_periods)  # 0.1% drift, 3% vol
    eth_returns = np.random.normal(0.002, 0.04, n_periods)  # 0.2% drift, 4% vol

    btc_prices = np.cumprod(1 + btc_returns) * 50000
    eth_prices = np.cumprod(1 + eth_returns) * 3000

    prices = pl.DataFrame({
        'timestamp': timestamps,
        'BTCUSDT': btc_prices,
        'ETHUSDT': eth_prices,
    })

    # Simple equal-weight strategy
    weights = pl.DataFrame({
        'timestamp': timestamps,
        'BTCUSDT': [0.5] * n_periods,
        'ETHUSDT': [0.5] * n_periods,
    })

    # Volume data (daily USD volume)
    volumes = pl.DataFrame({
        'timestamp': timestamps,
        'BTCUSDT': [1_000_000_000.0] * n_periods,  # $1B daily
        'ETHUSDT': [500_000_000.0] * n_periods,    # $500M daily
    })

    return prices, weights, volumes


def demo_individual_models():
    """Demonstrate each cost model individually."""
    print("=" * 80)
    print("INDIVIDUAL MODEL DEMONSTRATIONS")
    print("=" * 80)

    # Create market state for testing
    market_state = MarketState(
        daily_volumes={'BTCUSDT': 1_000_000_000, 'ETHUSDT': 500_000_000},
        prices={'BTCUSDT': 50000, 'ETHUSDT': 3000},
        timestamp=datetime.now(),
        volatility={},
    )

    # Test order
    order_small = 10_000  # $10K (0.001% of BTC volume)
    order_medium = 10_000_000  # $10M (1% of BTC volume)
    order_large = 100_000_000  # $100M (10% of BTC volume)

    print("\n--- SPREAD MODELS ---")

    # ConstantSpread
    print("\n1. ConstantSpread (2.5 bps):")
    model = ConstantSpread(2.5)
    print(f"   Small order:  {model.estimate_spread('BTCUSDT', order_small, market_state):.2f} bps")
    print(f"   Medium order: {model.estimate_spread('BTCUSDT', order_medium, market_state):.2f} bps")
    print(f"   Large order:  {model.estimate_spread('BTCUSDT', order_large, market_state):.2f} bps")

    # TieredSpread
    print("\n2. TieredSpread (0.5/2.5/9.0 bps):")
    model = TieredSpread(small_order_bps=0.5, medium_order_bps=2.5, large_order_bps=9.0)
    print(f"   Small order:  {model.estimate_spread('BTCUSDT', order_small, market_state):.2f} bps")
    print(f"   Medium order: {model.estimate_spread('BTCUSDT', order_medium, market_state):.2f} bps")
    print(f"   Large order:  {model.estimate_spread('BTCUSDT', order_large, market_state):.2f} bps")

    # CustomSpread (formerly EffectiveSpread)
    print("\n3. CustomSpread (calibrated one-way costs):")
    # One-way costs from effective spread analysis (divide by 2)
    model = CustomSpread(spreads_oneway_bps={'BTCUSDT': 1.11, 'ETHUSDT': 2.52}, default_spread_bps=2.5)
    print(f"   BTCUSDT: {model.estimate_spread('BTCUSDT', order_medium, market_state):.2f} bps (one-way)")
    print(f"   ETHUSDT: {model.estimate_spread('ETHUSDT', order_medium, market_state):.2f} bps (one-way)")
    print(f"   SOLUSDT: {model.estimate_spread('SOLUSDT', order_medium, market_state):.2f} bps (default)")

    # PiecewiseSpread
    print("\n4. PiecewiseSpread (custom VPR ranges):")
    breakpoints = {
        (0.0, 0.001): 0.3,
        (0.001, 0.01): 0.5,
        (0.01, 0.05): 2.0,
        (0.05, 0.10): 5.0,
        (0.10, float('inf')): 15.0,
    }
    model = PiecewiseSpread(breakpoints)
    print(f"   Small order:  {model.estimate_spread('BTCUSDT', order_small, market_state):.2f} bps (0.001% VPR)")
    print(f"   Medium order: {model.estimate_spread('BTCUSDT', order_medium, market_state):.2f} bps (1% VPR)")
    print(f"   Large order:  {model.estimate_spread('BTCUSDT', order_large, market_state):.2f} bps (10% VPR)")

    print("\n--- SLIPPAGE MODELS ---")

    # ConstantSlippage
    print("\n5. ConstantSlippage (1.0 bps):")
    model = ConstantSlippage(1.0)
    print(f"   All orders: {model.estimate_slippage('BTCUSDT', order_medium, market_state):.2f} bps")

    # VolumeBasedSlippage
    print("\n6. VolumeBasedSlippage (base=0.5, alpha=10.0):")
    model = VolumeBasedSlippage(base_slippage_bps=0.5, alpha=10.0)
    print(f"   Small order:  {model.estimate_slippage('BTCUSDT', order_small, market_state):.2f} bps")
    print(f"   Medium order: {model.estimate_slippage('BTCUSDT', order_medium, market_state):.2f} bps")
    print(f"   Large order:  {model.estimate_slippage('BTCUSDT', order_large, market_state):.2f} bps")

    print("\n--- MARKET IMPACT MODELS ---")

    # KyleLambdaImpact
    print("\n7. KyleLambdaImpact (λ=0.00032 for BTC):")
    model = KyleLambdaImpact({'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045})
    print(f"   Small order:  {model.estimate_impact('BTCUSDT', order_small, market_state):.4f} bps")
    print(f"   Medium order: {model.estimate_impact('BTCUSDT', order_medium, market_state):.4f} bps")
    print(f"   Large order:  {model.estimate_impact('BTCUSDT', order_large, market_state):.4f} bps")

    # LinearImpact
    print("\n8. LinearImpact (α=0.5):")
    model = LinearImpact(alpha=0.5)
    print(f"   Small order:  {model.estimate_impact('BTCUSDT', order_small, market_state):.4f} bps")
    print(f"   Medium order: {model.estimate_impact('BTCUSDT', order_medium, market_state):.4f} bps")
    print(f"   Large order:  {model.estimate_impact('BTCUSDT', order_large, market_state):.4f} bps")

    # AlmgrenChrissImpact
    print("\n9. AlmgrenChrissImpact (η=0.1, γ=0.5, 1hr execution):")
    model = AlmgrenChrissImpact(eta=0.1, gamma=0.5, default_execution_time_hours=1.0)
    impact_small = model.estimate_impact('BTCUSDT', order_small, market_state)
    impact_medium = model.estimate_impact('BTCUSDT', order_medium, market_state)
    impact_large = model.estimate_impact('BTCUSDT', order_large, market_state)
    print(f"   Small order:  {impact_small:.4f} bps")
    print(f"   Medium order: {impact_medium:.4f} bps")
    print(f"   Large order:  {impact_large:.4f} bps")


def demo_cost_composition():
    """Demonstrate composing different cost models."""
    print("\n\n" + "=" * 80)
    print("COST MODEL COMPOSITION")
    print("=" * 80)

    # Create orders
    orders = [
        Order(symbol='BTCUSDT', size_usd=10_000_000, side='buy'),
        Order(symbol='ETHUSDT', size_usd=5_000_000, side='sell'),
    ]

    # Create market state
    market_state = MarketState(
        daily_volumes={'BTCUSDT': 1_000_000_000, 'ETHUSDT': 500_000_000},
        prices={'BTCUSDT': 50000, 'ETHUSDT': 3000},
        timestamp=datetime.now(),
        volatility={},
    )

    # Scenario 1: Zero costs (research baseline)
    print("\n1. Zero Costs (research baseline):")
    model = TransactionCostModel()
    result = model.estimate_cost(orders, market_state)
    print(f"   Total: {result.total_cost_bps:.2f} bps")

    # Scenario 2: Simple constant costs
    print("\n2. Simple Constant Costs:")
    model = TransactionCostModel(
        spread=ConstantSpread(2.5),
        slippage=ConstantSlippage(1.0),
    )
    result = model.estimate_cost(orders, market_state)
    print(f"   Spread:   {result.spread_cost_bps:.2f} bps")
    print(f"   Slippage: {result.slippage_cost_bps:.2f} bps")
    print(f"   Total:    {result.total_cost_bps:.2f} bps")

    # Scenario 3: Realistic calibrated model
    print("\n3. Realistic Calibrated Model:")
    model = TransactionCostModel(
        spread=CustomSpread(spreads_oneway_bps={'BTCUSDT': 1.11, 'ETHUSDT': 2.52}),  # One-way costs
        market_impact=KyleLambdaImpact({'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045}),
    )
    result = model.estimate_cost(orders, market_state)
    print(f"   Spread: {result.spread_cost_bps:.2f} bps")
    print(f"   Impact: {result.impact_cost_bps:.4f} bps")
    print(f"   Total:  {result.total_cost_bps:.2f} bps")
    print(f"\n   Per-order breakdown:")
    for symbol, cost in result.per_order_costs.items():
        print(f"     {symbol}: {cost:.2f} bps")

    # Scenario 4: Full composition (all components)
    print("\n4. Full Composition (all components):")
    model = TransactionCostModel(
        spread=TieredSpread(small_order_bps=0.5, medium_order_bps=2.5, large_order_bps=9.0),
        slippage=VolumeBasedSlippage(base_slippage_bps=0.5, alpha=10.0),
        market_impact=AlmgrenChrissImpact(eta=0.1, gamma=0.5),
    )
    result = model.estimate_cost(orders, market_state)
    print(f"   Spread:   {result.spread_cost_bps:.2f} bps")
    print(f"   Slippage: {result.slippage_cost_bps:.2f} bps")
    print(f"   Impact:   {result.impact_cost_bps:.2f} bps")
    print(f"   Total:    {result.total_cost_bps:.2f} bps")


def demo_backtest_integration():
    """Demonstrate backtest integration with various cost models."""
    print("\n\n" + "=" * 80)
    print("BACKTEST INTEGRATION")
    print("=" * 80)

    prices, weights, volumes = create_sample_data(n_periods=252)

    # Scenario 1: No costs (theoretical)
    print("\n1. No Costs (theoretical performance):")
    backtest = PortfolioBacktest(
        rebalancing_freq=RebalanceFrequency.DAILY,
        initial_capital=100_000,
    )
    results = backtest.run(prices, weights, volumes)
    print(f"   Total return: {results['summary']['total_return_pct']:.2f}%")
    print(f"   Sharpe ratio: {results['summary']['sharpe_ratio_annual']:.2f}")
    print(f"   Total costs:  ${results['summary']['total_transaction_costs']:.2f}")

    # Scenario 2: Simple constant costs
    print("\n2. Simple Constant Costs (2.5 bps spread):")
    backtest = PortfolioBacktest(
        rebalancing_freq=RebalanceFrequency.DAILY,
        cost_model=TransactionCostModel(spread=ConstantSpread(2.5)),
        initial_capital=100_000,
    )
    results = backtest.run(prices, weights, volumes)
    print(f"   Total return: {results['summary']['total_return_pct']:.2f}%")
    print(f"   Sharpe ratio: {results['summary']['sharpe_ratio_annual']:.2f}")
    print(f"   Total costs:  ${results['summary']['total_transaction_costs']:.2f}")
    print(f"   Cost drag:    {results['summary']['transaction_costs_pct']:.2f}%")

    # Scenario 3: Realistic calibrated model
    print("\n3. Realistic Calibrated Model (custom spread + Kyle's lambda):")
    backtest = PortfolioBacktest(
        rebalancing_freq=RebalanceFrequency.DAILY,
        cost_model=TransactionCostModel(
            spread=CustomSpread(spreads_oneway_bps={'BTCUSDT': 1.11, 'ETHUSDT': 2.52}),  # One-way costs
            market_impact=KyleLambdaImpact({'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045}),
        ),
        initial_capital=100_000,
    )
    results = backtest.run(prices, weights, volumes)
    print(f"   Total return: {results['summary']['total_return_pct']:.2f}%")
    print(f"   Sharpe ratio: {results['summary']['sharpe_ratio_annual']:.2f}")
    print(f"   Total costs:  ${results['summary']['total_transaction_costs']:.2f}")
    print(f"   Cost drag:    {results['summary']['transaction_costs_pct']:.2f}%")

    # Scenario 4: Full composition
    print("\n4. Full Composition (tiered spread + volume slippage + Almgren-Chriss):")
    backtest = PortfolioBacktest(
        rebalancing_freq=RebalanceFrequency.DAILY,
        cost_model=TransactionCostModel(
            spread=TieredSpread(),
            slippage=VolumeBasedSlippage(),
            market_impact=AlmgrenChrissImpact(),
        ),
        initial_capital=100_000,
    )
    results = backtest.run(prices, weights, volumes)
    print(f"   Total return: {results['summary']['total_return_pct']:.2f}%")
    print(f"   Sharpe ratio: {results['summary']['sharpe_ratio_annual']:.2f}")
    print(f"   Total costs:  ${results['summary']['total_transaction_costs']:.2f}")
    print(f"   Cost drag:    {results['summary']['transaction_costs_pct']:.2f}%")


if __name__ == "__main__":
    print("\n")
    print("╔" + "=" * 78 + "╗")
    print("║" + " " * 20 + "COMPLETE COST MODEL SHOWCASE" + " " * 30 + "║")
    print("╚" + "=" * 78 + "╝")

    demo_individual_models()
    demo_cost_composition()
    demo_backtest_integration()

    print("\n\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print("""
Available Models:

Spread Models:
  ✓ ConstantSpread       - Fixed spread for all orders
  ✓ TieredSpread         - Size-dependent (small/medium/large)
  ✓ CustomSpread         - Calibrated one-way costs from historical data
  ✓ PiecewiseSpread      - Custom VPR range breakpoints

Slippage Models:
  ✓ ConstantSlippage     - Fixed slippage for all orders
  ✓ VolumeBasedSlippage  - Linear scaling with VPR

Market Impact Models:
  ✓ KyleLambdaImpact     - Square-root impact (calibrated)
  ✓ LinearImpact         - Simple linear impact
  ✓ AlmgrenChrissImpact  - Permanent + temporary impact

All models can be composed via TransactionCostModel and integrated
seamlessly with PortfolioBacktest for realistic backtesting.
    """)
    print("=" * 80)
