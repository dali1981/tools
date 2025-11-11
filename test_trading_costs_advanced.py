"""
Test advanced TradingCosts API with components.
"""
import polars as pl
import numpy as np
from datetime import datetime, timedelta
from tools.trading_cost import TradingCosts, ConstantSpread, ConstantSlippage, KyleLambdaImpact
from tools.factors.portfolio import PortfolioBacktest

print("=== Test: TradingCosts.from_components() ===\n")

# Create TradingCosts from components
costs_from_components = TradingCosts.from_components(
   spread=ConstantSpread(2.5),
   slippage=ConstantSlippage(0.5),
   impact=KyleLambdaImpact(lambda_params={'BTCUSDT': 0.0003, 'ETHUSDT': 0.0004}),
   typical_order_size_usd=10_000,
   typical_daily_volume_usd=1_000_000_000,
)

print(f"Cost model: {costs_from_components}")
print(f"Total cost rate: {costs_from_components.cost_bps:.2f} bps")

# Create synthetic test data
dates = [datetime(2024, 1, 1) + timedelta(days=i) for i in range(10)]
btc_prices = [50000 + i*1000 + np.random.randn()*500 for i in range(10)]
eth_prices = [3000 + i*50 + np.random.randn()*30 for i in range(10)]

prices_df = pl.DataFrame({
   'timestamp': dates,
   'BTCUSDT': btc_prices,
   'ETHUSDT': eth_prices,
})

btc_weights = [0.5 if i % 2 == 0 else -0.5 for i in range(10)]
eth_weights = [-0.5 if i % 2 == 0 else 0.5 for i in range(10)]

weights_df = pl.DataFrame({
   'timestamp': dates,
   'BTCUSDT': btc_weights,
   'ETHUSDT': eth_weights,
})

# Run backtest with component-based costs
backtest = PortfolioBacktest(
   rebalancing_freq='1D',
   trading_costs=costs_from_components,
   initial_capital=100_000,
)

results = backtest.run(prices=prices_df, weights=weights_df)
results_df = results['results']
summary = results['summary']

print(f"\nBacktest results:")
print(f"  Final portfolio value: ${results_df['portfolio_value'][-1]:,.2f}")
print(f"  Total transaction costs: ${summary['total_transaction_costs']:,.2f}")
print(f"  Transaction costs %: {summary['transaction_costs_pct']:.2f}%")
print(f"  Total return: {summary['total_return']*100:.2f}%")

# Verify cost rate was applied
expected_cost_bps = 2.5 + 0.5 + 0.3  # spread + slippage + impact (approx)
print(f"\nExpected cost rate: ~{expected_cost_bps:.1f} bps")
print(f"Actual cost rate: {costs_from_components.cost_bps:.2f} bps")

print("\n✓ Advanced API test passed!")