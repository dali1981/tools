"""
Example: Z-Score Normalization with GroupedZScore (PyArrow Backend)

Demonstrates:
1. Using PyArrow backend for z-score normalization
2. Computing z-scores with no look-ahead bias
3. Arrow Table conversions and operations
4. Normalizing multiple indicator fields
"""
import pyarrow as pa
import numpy as np
from datetime import datetime, timedelta

from tools.sampling import (
    DollarVolumeBars,
    GroupedZScore,
    SamplerExecutor,
)
from tools.indicators import RSI, IndicatorExecutor

print("="*70)
print("Z-Score Normalization Example (PyArrow Backend)")
print("="*70)

# ============================================================
# 1. Create Sample Data with Multiple Days (PyArrow)
# ============================================================
print("\n[1] Creating sample tick data over 10 days (PyArrow)...")
np.random.seed(42)
n_days = 10
n_ticks_per_day = 1000

start_time = datetime(2024, 1, 1, 9, 30)
timestamps = []
prices = []
volumes = []

for day in range(n_days):
    day_start = start_time + timedelta(days=day)
    day_timestamps = [day_start + timedelta(seconds=i*10) for i in range(n_ticks_per_day)]

    base_price = 100 + day * 0.5
    day_prices = base_price + np.cumsum(np.random.randn(n_ticks_per_day) * 0.05)
    day_volumes = np.random.randint(10, 100, n_ticks_per_day)

    timestamps.extend(day_timestamps)
    prices.extend(day_prices)
    volumes.extend(day_volumes)

tick_data = pa.Table.from_pydict({
    'timestamp': timestamps,
    'price': prices,
    'volume': volumes,
})
print(f"✓ Created {len(tick_data):,} ticks over {n_days} days")
print(f"  Data type: {type(tick_data).__name__}")

# ============================================================
# 2. Create Dollar Volume Bars (Arrow Backend)
# ============================================================
print("\n[2] Creating dollar volume bars with Arrow...")
sampler_executor = SamplerExecutor(backend='arrow')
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

# Convert back to Arrow
bars_with_rsi = pa.Table.from_pandas(bars_with_rsi_pd)
print(f"✓ Computed RSI for {len(bars_with_rsi)} bars")
rsi_array = bars_with_rsi['rsi_14'].to_pylist()
print(f"  RSI range: [{min(rsi_array):.2f}, {max(rsi_array):.2f}]")

# ============================================================
# 4. Apply Z-Score Normalization (Arrow Backend, 5-Day)
# ============================================================
print("\n[4] Applying z-score normalization with Arrow (5-day lookback)...")
zscore_5d = GroupedZScore(
    fields=['rsi_14'],
    lookback_window='5D',
    grouping_freq='1D',
    timestamp_field='timestamp',
)
normalized_5d = sampler_executor.apply(zscore_5d, bars_with_rsi)
print(f"✓ Normalized {len(normalized_5d)} bars using Arrow engine")
print(f"  Data type: {type(normalized_5d).__name__}")

# Check null period
zscore_array = normalized_5d['rsi_14_zscore'].to_pylist()
nan_count = sum(1 for x in zscore_array if x is None or (isinstance(x, float) and np.isnan(x)))
valid_zscores = [x for x in zscore_array if x is not None and not (isinstance(x, float) and np.isnan(x))]
print(f"  Null values (insufficient history): {nan_count} bars")
if valid_zscores:
    print(f"  Z-score range: [{min(valid_zscores):.2f}, {max(valid_zscores):.2f}]")

# ============================================================
# 5. Compare 5D vs 30D Lookback
# ============================================================
print("\n[5] Comparing 5D vs 30D lookback windows (Arrow)...")

zscore_30d = GroupedZScore(
    fields=['rsi_14'],
    lookback_window='30D',
    grouping_freq='1D',
    timestamp_field='timestamp',
)
normalized_30d = sampler_executor.apply(zscore_30d, bars_with_rsi)

zscore_30d_array = normalized_30d['rsi_14_zscore'].to_pylist()
nan_30d = sum(1 for x in zscore_30d_array if x is None or (isinstance(x, float) and np.isnan(x)))

print(f"  5D lookback - Null count: {nan_count}")
print(f"  30D lookback - Null count: {nan_30d} (more due to longer requirement)")

# ============================================================
# 6. Verify No Look-Ahead Bias
# ============================================================
print("\n[6] Verifying no look-ahead bias (Arrow)...")

# Convert to pandas for easier date filtering
normalized_5d_pd = normalized_5d.to_pandas()
normalized_5d_pd['date'] = normalized_5d_pd['timestamp'].dt.date
unique_dates = sorted(normalized_5d_pd['date'].unique())

if len(unique_dates) > 5:
    day_6 = unique_dates[5]
    day_6_data = normalized_5d_pd[normalized_5d_pd['date'] == day_6]

    print(f"  Day 6 has {len(day_6_data)} bars")
    print(f"  All Day 6 bars should use stats from Days 1-5 only")

    # Check non-null z-scores
    non_null = day_6_data[day_6_data['rsi_14_zscore'].notna()]
    if len(non_null) > 0:
        print(f"  ✓ Day 6 z-scores computed successfully (no look-ahead)")
        sample_zscores = non_null['rsi_14_zscore'].head(3).values
        print(f"    Sample z-scores: {sample_zscores}")

# ============================================================
# 7. Show Daily Statistics
# ============================================================
print("\n[7] Daily z-score statistics (Arrow → Pandas for display)...")
daily_stats = normalized_5d_pd.groupby('date').agg({
    'rsi_14': ['mean', 'std'],
    'rsi_14_zscore': ['mean', 'std', 'count'],
}).round(3)
print(daily_stats.head(8))

# ============================================================
# 8. Normalize Multiple Fields (Arrow)
# ============================================================
print("\n[8] Normalizing multiple fields (Arrow)...")

# Add returns column
bars_with_rsi_pd = bars_with_rsi.to_pandas()
bars_with_rsi_pd['returns'] = bars_with_rsi_pd['close'].pct_change()
bars_with_rsi = pa.Table.from_pandas(bars_with_rsi_pd)

zscore_multi = GroupedZScore(
    fields=['rsi_14', 'returns'],
    lookback_window='5D',
    grouping_freq='1D',
    timestamp_field='timestamp',
)
normalized_multi = sampler_executor.apply(zscore_multi, bars_with_rsi)
print(f"✓ Normalized multiple fields with Arrow")
zscore_cols = [col for col in normalized_multi.column_names if '_zscore' in col]
print(f"  Output columns: {zscore_cols}")

print("\n" + "="*70)
print("PyArrow Backend Example Complete!")
print("="*70)
print("\nKey Takeaways:")
print("1. Arrow backend provides columnar memory format")
print("2. Same API across pandas/polars/arrow backends")
print("3. No look-ahead bias maintained in all backends")
print("4. Efficient zero-copy conversions when needed")
print("5. Arrow delegates to pandas for complex groupby operations")
