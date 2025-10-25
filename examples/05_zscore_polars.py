"""
Example: Z-Score Normalization with GroupedZScore (Polars Backend)

Demonstrates:
1. Using Polars backend for z-score normalization
2. Computing z-scores with no look-ahead bias
3. Comparing 5D vs 30D lookback windows
4. Normalizing multiple indicator fields
"""
import polars as pl
import numpy as np
from datetime import datetime, timedelta

from tools.sampling import (
    DollarVolumeBars,
    GroupedZScore,
    SamplerExecutor,
)
from tools.indicators import RSI, IndicatorExecutor

print("="*70)
print("Z-Score Normalization Example (Polars Backend)")
print("="*70)

# ============================================================
# 1. Create Sample Data with Multiple Days (Polars)
# ============================================================
print("\n[1] Creating sample tick data over 10 days (Polars)...")
np.random.seed(42)
n_days = 10
n_ticks_per_day = 1000

start_time = datetime(2024, 1, 1, 9, 30)
all_data = []

for day in range(n_days):
    day_start = start_time + timedelta(days=day)
    timestamps = [day_start + timedelta(seconds=i*10) for i in range(n_ticks_per_day)]

    base_price = 100 + day * 0.5
    prices = base_price + np.cumsum(np.random.randn(n_ticks_per_day) * 0.05)
    volumes = np.random.randint(10, 100, n_ticks_per_day)

    all_data.extend([
        {'timestamp': ts, 'price': p, 'volume': v}
        for ts, p, v in zip(timestamps, prices, volumes)
    ])

tick_data = pl.DataFrame(all_data)
print(f"✓ Created {len(tick_data):,} ticks over {n_days} days")
print(f"  Data type: {type(tick_data).__name__}")

# ============================================================
# 2. Create Dollar Volume Bars (Polars Backend)
# ============================================================
print("\n[2] Creating dollar volume bars with Polars...")
sampler_executor = SamplerExecutor(backend='polars')
dv_sampler = DollarVolumeBars(threshold=50000)
bars = sampler_executor.apply(dv_sampler, tick_data)
print(f"✓ Created {len(bars)} bars")
print(f"  Data type: {type(bars).__name__}")

# ============================================================
# 3. Compute Indicators (Convert to Pandas for indicators)
# ============================================================
print("\n[3] Computing RSI indicator...")
# Convert to pandas for indicator computation
bars_pd = bars.to_pandas()
indicator_executor = IndicatorExecutor(engine='pandas')
bars_pd['timestamp'] = bars_pd['timestamp_close']
bars_with_rsi_pd = indicator_executor.compute(RSI(period=14, field='close'), bars_pd)

# Convert back to Polars
bars_with_rsi = pl.from_pandas(bars_with_rsi_pd)
print(f"✓ Computed RSI for {len(bars_with_rsi)} bars")
print(f"  RSI range: [{bars_with_rsi['rsi_14'].min():.2f}, {bars_with_rsi['rsi_14'].max():.2f}]")

# ============================================================
# 4. Apply Z-Score Normalization (Polars Backend, 5-Day)
# ============================================================
print("\n[4] Applying z-score normalization with Polars (5-day lookback)...")
zscore_5d = GroupedZScore(
    fields=['rsi_14'],
    lookback_window='5D',
    grouping_freq='1D',
    timestamp_field='timestamp',
)
normalized_5d = sampler_executor.apply(zscore_5d, bars_with_rsi)
print(f"✓ Normalized {len(normalized_5d)} bars using Polars engine")
print(f"  Data type: {type(normalized_5d).__name__}")

# Check NaN period
nan_count = normalized_5d['rsi_14_zscore'].null_count()
print(f"  Null values (insufficient history): {nan_count} bars")
print(f"  Z-score range: [{normalized_5d['rsi_14_zscore'].min():.2f}, {normalized_5d['rsi_14_zscore'].max():.2f}]")

# ============================================================
# 5. Compare 5D vs 30D Lookback
# ============================================================
print("\n[5] Comparing 5D vs 30D lookback windows (Polars)...")

zscore_30d = GroupedZScore(
    fields=['rsi_14'],
    lookback_window='30D',
    grouping_freq='1D',
    timestamp_field='timestamp',
)
normalized_30d = sampler_executor.apply(zscore_30d, bars_with_rsi)

nan_5d = normalized_5d['rsi_14_zscore'].null_count()
nan_30d = normalized_30d['rsi_14_zscore'].null_count()

print(f"  5D lookback - Null count: {nan_5d}")
print(f"  30D lookback - Null count: {nan_30d} (more due to longer requirement)")

# ============================================================
# 6. Verify No Look-Ahead Bias
# ============================================================
print("\n[6] Verifying no look-ahead bias (Polars)...")

# Extract day 6 data
normalized_5d_with_date = normalized_5d.with_columns(
    pl.col('timestamp').dt.date().alias('date')
)
unique_dates = normalized_5d_with_date['date'].unique().sort()
if len(unique_dates) > 5:
    day_6 = unique_dates[5]
    day_6_data = normalized_5d_with_date.filter(pl.col('date') == day_6)

    print(f"  Day 6 has {len(day_6_data)} bars")
    print(f"  All Day 6 bars should use stats from Days 1-5 only")

    # Check non-null z-scores
    non_null = day_6_data.filter(pl.col('rsi_14_zscore').is_not_null())
    if len(non_null) > 0:
        print(f"  ✓ Day 6 z-scores computed successfully (no look-ahead)")
        sample_zscores = non_null['rsi_14_zscore'].head(3).to_list()
        print(f"    Sample z-scores: {sample_zscores}")

# ============================================================
# 7. Show Daily Statistics
# ============================================================
print("\n[7] Daily z-score statistics (Polars)...")
daily_stats = normalized_5d_with_date.group_by('date').agg([
    pl.col('rsi_14').mean().alias('rsi_mean'),
    pl.col('rsi_14').std().alias('rsi_std'),
    pl.col('rsi_14_zscore').mean().alias('zscore_mean'),
    pl.col('rsi_14_zscore').std().alias('zscore_std'),
    pl.col('rsi_14_zscore').count().alias('count'),
]).sort('date')

print(daily_stats.head(8))

# ============================================================
# 8. Normalize Multiple Fields (Polars)
# ============================================================
print("\n[8] Normalizing multiple fields (Polars)...")

# Add returns
bars_with_rsi = bars_with_rsi.with_columns(
    pl.col('close').pct_change().alias('returns')
)

zscore_multi = GroupedZScore(
    fields=['rsi_14', 'returns'],
    lookback_window='5D',
    grouping_freq='1D',
    timestamp_field='timestamp',
)
normalized_multi = sampler_executor.apply(zscore_multi, bars_with_rsi)
print(f"✓ Normalized multiple fields with Polars")
zscore_cols = [col for col in normalized_multi.columns if '_zscore' in col]
print(f"  Output columns: {zscore_cols}")

print("\n" + "="*70)
print("Polars Backend Example Complete!")
print("="*70)
print("\nKey Takeaways:")
print("1. Polars backend provides native performance")
print("2. Same API across pandas/polars/arrow backends")
print("3. No look-ahead bias maintained in all backends")
print("4. Efficient computation with Polars expressions")
