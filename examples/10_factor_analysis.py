"""
Multi-Asset Factor Analysis Example

Demonstrates:
1. Load multi-symbol data from S3/MinIO Delta Lake
2. Compute technical indicators as factors
3. Build rank-based portfolio
4. Backtest with realistic transaction costs
5. Analyze performance metrics

NOTE: This example uses MinIO default credentials (minioadmin/minioadmin).
      For production use, change these credentials or use environment variables:
      AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY
"""
import pandas as pd
from datetime import datetime

from tools.factors import FactorPipeline, S3Loader, PortfolioReturns
from tools.indicators import SMA, RSI, Momentum, ATR

print("=" * 70)
print("Multi-Asset Factor Analysis Example")
print("=" * 70)

# ============================================================
# 1. Configure Data Loader
# ============================================================
print("\n[1] Configuring data loader...")

# Load data from S3/MinIO Delta Lake
data_loader = S3Loader(
    table_path='s3://binance-data/warehouse/liquid_100_5m',
    symbols=[
        'BTCUSDT',   # Bitcoin
        'ETHUSDT',   # Ethereum
        'SOLUSDT',   # Solana
        'BNBUSDT',   # BNB
        'XRPUSDT',   # Ripple
    ],
    start_date='2025-10-01',
    end_date='2025-10-31',
    endpoint_url='http://localhost:9000',
    # MinIO default credentials (change for production!)
    access_key='minioadmin',
    secret_key='minioadmin',
)

print(f"✓ Configured S3Loader")
print(f"  Symbols: {data_loader.symbols}")
print(f"  Period: {data_loader.start_date} to {data_loader.end_date}")

# ============================================================
# 2. Define Factor Indicators
# ============================================================
print("\n[2] Defining factor indicators...")

# Create multiple indicators to use as factors
# Keep it simple: factor = indicator
indicators = [
    # Momentum factor
    Momentum(period=10, field='close'),   # 10-period momentum
]

print(f"✓ Created {len(indicators)} factor indicators:")
for ind in indicators:
    print(f"  - {ind.spec.name}")

# ============================================================
# 3. Create Factor Pipeline
# ============================================================
print("\n[3] Creating factor pipeline...")

pipeline = FactorPipeline(
    data_loader=data_loader,
    indicators=indicators,
)

print(f"✓ Created FactorPipeline")
print(f"  Weighting: Cross-sectional standardization (mean=0, sum(abs)=1)")

# ============================================================
# 4. Run Pipeline
# ============================================================
print("\n[4] Running factor pipeline...")
print("  (This may take a few moments...)")

try:
    results = pipeline.run()

    print(f"✓ Pipeline completed successfully")

except Exception as e:
    print(f"✗ Error running pipeline: {e}")
    print("\nNote: Make sure MinIO is running and data is available at:")
    print(f"  {data_loader.table_path}")
    print(f"\nYou can start MinIO with: docker run -p 9000:9000 minio/minio server /data")
    exit(1)

# ============================================================
# 5. Analyze Results
# ============================================================
print("\n[5] Analyzing results...")

# Summary
print("\n" + "=" * 70)
print("SUMMARY")
print("=" * 70)

summary = results['summary']

print(f"\nNumber of Symbols:    {summary['num_symbols']}")
print(f"Number of Periods:    {summary['num_periods']}")
print(f"Number of Indicators: {summary['num_indicators']}")
print(f"Weighting Scheme:     {summary['weighting_scheme']}")

# Portfolio Weights Over Time
print("\n" + "=" * 70)
print("PORTFOLIO WEIGHTS (rows 15-25, after momentum warmup period)")
print("=" * 70)

weights = results['weights']
print(weights[15:25])

# Wide Data Sample
print("\n" + "=" * 70)
print("WIDE FORMAT DATA (first 5 rows, showing close prices and momentum)")
print("=" * 70)

wide_data = results['wide_data']
# Show timestamp + close prices + momentum columns
cols_to_show = ['timestamp']
for symbol in data_loader.symbols:
    if f'{symbol}_close' in wide_data.columns:
        cols_to_show.append(f'{symbol}_close')
    if f'{symbol}_momentum_10' in wide_data.columns:
        cols_to_show.append(f'{symbol}_momentum_10')

print(wide_data.select(cols_to_show).head(5))

# ============================================================
# 6. Compute Portfolio Returns
# ============================================================
print("\n[6] Computing portfolio returns...")

returns_calc = PortfolioReturns(initial_capital=100_000)
portfolio = returns_calc.compute(
    prices=wide_data,
    weights=weights,
    symbols=data_loader.symbols
)

print(f"✓ Computed portfolio returns for {len(portfolio)} periods")

# Show portfolio performance
print("\n" + "=" * 70)
print("PORTFOLIO PERFORMANCE (rows 15-25)")
print("=" * 70)
print(portfolio.select([
    'timestamp',
    'portfolio_value',
    'portfolio_return',
    'cumulative_return'
])[15:25])

# Compute summary statistics
perf_summary = returns_calc.compute_summary(portfolio)

print("\n" + "=" * 70)
print("PERFORMANCE METRICS")
print("=" * 70)
print(f"\nInitial Capital:      ${perf_summary['initial_capital']:,.2f}")
print(f"Final Value:          ${perf_summary['final_value']:,.2f}")
print(f"Total Return:         {perf_summary['total_return_pct']:.2f}%")
print(f"Mean Period Return:   {perf_summary['mean_return_pct']:.4f}%")
print(f"Std Period Return:    {perf_summary['std_return_pct']:.4f}%")
print(f"Sharpe Ratio:         {perf_summary['sharpe_ratio']:.2f}")
print(f"Max Drawdown:         {perf_summary['max_drawdown_pct']:.2f}%")

# ============================================================
# 7. Export Results
# ============================================================
print("\n[7] Exporting results...")

# Save weights
weights.write_csv('examples/factor_portfolio_weights.csv')
print(f"✓ Saved portfolio weights: examples/factor_portfolio_weights.csv")

# Save wide data
wide_data.write_csv('examples/factor_wide_data.csv')
print(f"✓ Saved wide data: examples/factor_wide_data.csv")

# Save portfolio returns
portfolio.write_csv('examples/factor_portfolio_returns.csv')
print(f"✓ Saved portfolio returns: examples/factor_portfolio_returns.csv")

print("\n" + "=" * 70)
print("Analysis Complete!")
print("=" * 70)

print("\nNext Steps:")
print("1. Try different weighting schemes: 'rank', 'value', 'equal'")
print("2. Test different factor indicators: RSI, SMA, Bollinger Bands, etc.")
print("3. Visualize portfolio returns and drawdowns with matplotlib/plotly")
print("4. Add multiple factors and compare their performance")
print("5. Analyze position-level returns and contributions")

print("\n" + "=" * 70)
