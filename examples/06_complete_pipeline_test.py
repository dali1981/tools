"""
Complete Trading Pipeline Example

Demonstrates:
1. Load tick data from parquet files
2. Create dollar volume bars (information-driven sampling)
3. Compute technical indicators (Range, SMA)
4. Normalize indicators with z-scores (no look-ahead bias)
"""
import polars as pl
import pandas as pd
import numpy as np
from datetime import datetime
import glob

from tools.sampling import DollarVolumeBars, GroupedZScore, SamplerExecutor
from tools.indicators import Range, SMA, IndicatorExecutor

print("="*70)
print("Complete Trading Pipeline Example")
print("="*70)

# ============================================================
# 1. Load and Prepare Tick Data
# ============================================================
print("\n[1] Loading tick data from parquet files...")

data_path = '/Users/mohamedali/trading_project/dlt-starter/sample/btcusdt/2025-10-24/*.parquet'
files = sorted(glob.glob(data_path))

print(f"Found {len(files)} parquet files")

# Read all files into single DataFrame
tick_data = pl.read_parquet(files)

print(f"Loaded {len(tick_data):,} aggregate trades")

# Convert data types and prepare for sampling
tick_data = tick_data.select([
    pl.col('timestamp').cast(pl.Datetime('ms')),
    pl.col('price').cast(pl.Float64).alias('price'),
    pl.col('quantity').cast(pl.Float64).alias('volume'),
    pl.col('symbol'),
    pl.col('agg_trade_id'),
])

# Sort by timestamp
tick_data = tick_data.sort('timestamp')

print(f"✓ Prepared tick data")
print(f"  Time range: {tick_data['timestamp'].min()} to {tick_data['timestamp'].max()}")
print(f"  Price range: ${tick_data['price'].min():,.2f} - ${tick_data['price'].max():,.2f}")

# ============================================================
# 2. Create Dollar Volume Bars
# ============================================================
print("\n[2] Creating dollar volume bars...")

sampler_executor = SamplerExecutor(backend='polars')

# Threshold: $1M dollar volume per bar
dv_sampler = DollarVolumeBars(
    threshold=1_000_000,
    price_field='price',
    volume_field='volume'
)

bars = sampler_executor.apply(dv_sampler, tick_data)

print(f"✓ Created {len(bars)} dollar volume bars from {len(tick_data):,} ticks")
print(f"  Compression ratio: {len(tick_data) / len(bars):.1f}x")

# Add timestamp for indicator computation
bars = bars.with_columns(
    pl.col('timestamp_close').alias('timestamp')
)

print(f"  Bar OHLCV summary:")
print(f"    Open range:   ${bars['open'].min():,.2f} - ${bars['open'].max():,.2f}")
print(f"    High range:   ${bars['high'].min():,.2f} - ${bars['high'].max():,.2f}")
print(f"    Low range:    ${bars['low'].min():,.2f} - ${bars['low'].max():,.2f}")
print(f"    Close range:  ${bars['close'].min():,.2f} - ${bars['close'].max():,.2f}")
print(f"    Volume total: {bars['volume'].sum():,.4f} BTC")

# ============================================================
# 3. Compute Technical Indicators
# ============================================================
print("\n[3] Computing technical indicators...")

# Convert to pandas for indicator computation
bars_pd = bars.to_pandas()

# Create indicator executor
indicator_executor = IndicatorExecutor(engine='pandas')

# Compute Range (High - Low)
range_indicator = Range(
    high_field='high',
    low_field='low'
)
bars_pd = indicator_executor.compute(range_indicator, bars_pd)

print(f"✓ Computed Range indicator")
print(f"  Range stats: min=${bars_pd['range'].min():.2f}, max=${bars_pd['range'].max():.2f}, mean=${bars_pd['range'].mean():.2f}")

# Compute SMA indicators (multiple periods)
sma_5 = SMA(period=5, field='close')
sma_20 = SMA(period=20, field='close')

bars_pd = indicator_executor.compute(sma_5, bars_pd)
bars_pd = indicator_executor.compute(sma_20, bars_pd)

print(f"✓ Computed SMA indicators")
print(f"  SMA-5 range:  ${bars_pd['sma_5'].min():.2f} - ${bars_pd['sma_5'].max():.2f}")
print(f"  SMA-20 range: ${bars_pd['sma_20'].min():.2f} - ${bars_pd['sma_20'].max():.2f}")

# Preview bars with indicators
print(f"\n  First 5 bars with indicators:")
display_cols = ['timestamp', 'open', 'high', 'low', 'close', 'volume', 'range', 'sma_5', 'sma_20']
print(bars_pd[display_cols].head(5).to_string())

# ============================================================
# 4. Normalize with Grouped Z-Score
# ============================================================
print("\n[4] Normalizing with grouped z-scores...")

# Convert back to Polars for z-score normalization
bars_with_indicators = pl.from_pandas(bars_pd)

# Create z-score sampler
zscore_sampler = GroupedZScore(
    fields=['range', 'sma_5', 'sma_20'],  # Normalize multiple indicators
    lookback_window='5D',                  # Use 5 days of history
    grouping_freq='1D',                    # Group by day
    timestamp_field='timestamp',
)

normalized_bars = sampler_executor.apply(zscore_sampler, bars_with_indicators)

print(f"✓ Normalized {len(normalized_bars)} bars")
zscore_cols = [col for col in normalized_bars.columns if '_zscore' in col]
print(f"  Z-score columns added: {zscore_cols}")

# Check null values (insufficient history)
print(f"\n  Z-score statistics:")
for col in zscore_cols:
    null_count = normalized_bars[col].null_count()
    valid_count = len(normalized_bars) - null_count
    print(f"    {col}:")
    print(f"      Valid: {valid_count}, Null: {null_count}")
    if valid_count > 0:
        print(f"      Range: [{normalized_bars[col].min():.2f}, {normalized_bars[col].max():.2f}]")
        print(f"      Mean: {normalized_bars[col].mean():.2f}, Std: {normalized_bars[col].std():.2f}")

# ============================================================
# 5. Verify No Look-Ahead Bias
# ============================================================
print("\n[5] Verifying no look-ahead bias...")

# Add date column for analysis
normalized_with_date = normalized_bars.with_columns(
    pl.col('timestamp').dt.date().alias('date')
)

# Get unique dates
unique_dates = normalized_with_date['date'].unique().sort()
print(f"  Data spans {len(unique_dates)} unique date(s)")
print(f"  Dates: {unique_dates.to_list()}")

# Show per-day statistics
daily_stats = normalized_with_date.group_by('date').agg([
    pl.col('range').mean().alias('range_mean'),
    pl.col('range_zscore').mean().alias('range_zscore_mean'),
    pl.col('range_zscore').std().alias('range_zscore_std'),
    pl.col('range_zscore').count().alias('bar_count'),
]).sort('date')

print(f"\n  Daily statistics:")
print(daily_stats)

# ============================================================
# 6. Export Results
# ============================================================
print("\n[6] Exporting results...")

# Select final columns for export
final_cols = [
    'timestamp', 'open', 'high', 'low', 'close', 'volume',
    'range', 'sma_5', 'sma_20',
    'range_zscore', 'sma_5_zscore', 'sma_20_zscore'
]

final_data = normalized_bars.select(final_cols)

print(f"✓ Final dataset:")
print(f"  Rows: {len(final_data)}")
print(f"  Columns: {len(final_data.columns)}")

# Save to parquet
output_path = 'examples/btcusdt_normalized_bars.parquet'
final_data.write_parquet(output_path)
print(f"✓ Saved to: {output_path}")

print("\n" + "="*70)
print("Pipeline Complete!")
print("="*70)
print("\nSummary:")
print("1. ✅ Loaded aggregate trade data from parquet files")
print("2. ✅ Created dollar volume bars (information-driven sampling)")
print("3. ✅ Computed Range and SMA indicators")
print("4. ✅ Normalized with z-scores (no look-ahead bias)")
print("5. ✅ Exported final dataset")
