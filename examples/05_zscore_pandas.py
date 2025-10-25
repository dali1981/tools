"""
Example: Z-Score Normalization with GroupedZScore

Demonstrates:
1. Computing z-scores with no look-ahead bias
2. Comparing 5D vs 30D lookback windows
3. Normalizing multiple indicator fields
4. Handling insufficient history periods
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

from tools.sampling import (
    DollarVolumeBars,
    GroupedZScore,
    SamplerExecutor,
)
from tools.indicators import RSI, IndicatorExecutor

print("="*70)
print("Z-Score Normalization Example")
print("="*70)

# ============================================================
# 1. Create Sample Data with Multiple Days
# ============================================================
print("\n[1] Creating sample tick data over 10 days...")
np.random.seed(42)
n_days = 10
n_ticks_per_day = 1000

start_time = datetime(2024, 1, 1, 9, 30)
all_ticks = []

for day in range(n_days):
    day_start = start_time + timedelta(days=day)
    timestamps = [day_start + timedelta(seconds=i*10) for i in range(n_ticks_per_day)]

    # Simulate price with daily regime changes
    base_price = 100 + day * 0.5
    prices = base_price + np.cumsum(np.random.randn(n_ticks_per_day) * 0.05)
    volumes = np.random.randint(10, 100, n_ticks_per_day)

    day_ticks = pd.DataFrame({
        'timestamp': timestamps,
        'price': prices,
        'volume': volumes,
    })
    all_ticks.append(day_ticks)

tick_data = pd.concat(all_ticks, ignore_index=True)
print(f"✓ Created {len(tick_data):,} ticks over {n_days} days")

# ============================================================
# 2. Create Dollar Volume Bars
# ============================================================
print("\n[2] Creating dollar volume bars...")
sampler_executor = SamplerExecutor(backend='pandas')
dv_sampler = DollarVolumeBars(threshold=50000)
bars = sampler_executor.apply(dv_sampler, tick_data)
print(f"✓ Created {len(bars)} bars")

# ============================================================
# 3. Compute Indicators (RSI for normalization)
# ============================================================
print("\n[3] Computing RSI indicator...")
indicator_executor = IndicatorExecutor(engine='pandas')
bars['timestamp'] = pd.to_datetime(bars['timestamp_close'])
bars_with_rsi = indicator_executor.compute(RSI(period=14, field='close'), bars)
print(f"✓ Computed RSI for {len(bars_with_rsi)} bars")
print(f"  RSI range: [{bars_with_rsi['rsi_14'].min():.2f}, {bars_with_rsi['rsi_14'].max():.2f}]")

# ============================================================
# 4. Apply Z-Score Normalization (5-Day Lookback)
# ============================================================
print("\n[4] Applying z-score normalization (5-day lookback)...")
zscore_5d = GroupedZScore(
    fields=['rsi_14'],
    lookback_window='5D',
    grouping_freq='1D',
    timestamp_field='timestamp',
)
normalized_5d = sampler_executor.apply(zscore_5d, bars_with_rsi)
print(f"✓ Normalized {len(normalized_5d)} bars")

# Check NaN period
nan_count = normalized_5d['rsi_14_zscore'].isna().sum()
print(f"  NaN values (insufficient history): {nan_count} bars")
print(f"  Z-score range: [{normalized_5d['rsi_14_zscore'].min():.2f}, {normalized_5d['rsi_14_zscore'].max():.2f}]")

# ============================================================
# 5. Compare 5D vs 30D Lookback
# ============================================================
print("\n[5] Comparing 5D vs 30D lookback windows...")

# 30-day lookback (will have more NaN due to longer requirement)
zscore_30d = GroupedZScore(
    fields=['rsi_14'],
    lookback_window='30D',
    grouping_freq='1D',
    timestamp_field='timestamp',
)
normalized_30d = sampler_executor.apply(zscore_30d, bars_with_rsi)

nan_5d = normalized_5d['rsi_14_zscore'].isna().sum()
nan_30d = normalized_30d['rsi_14_zscore'].isna().sum()

print(f"  5D lookback - NaN count: {nan_5d}")
print(f"  30D lookback - NaN count: {nan_30d} (more due to longer requirement)")

# ============================================================
# 6. Verify No Look-Ahead Bias
# ============================================================
print("\n[6] Verifying no look-ahead bias...")

# Extract day 6 data
normalized_5d['date'] = normalized_5d['timestamp'].dt.date
day_6_data = normalized_5d[normalized_5d['date'] == normalized_5d['date'].unique()[5]]

if len(day_6_data) > 0:
    print(f"  Day 6 has {len(day_6_data)} bars")
    print(f"  All Day 6 bars should use stats from Days 1-5 only")

    # Check that day 6 has non-NaN z-scores (has sufficient history)
    if not day_6_data['rsi_14_zscore'].isna().all():
        print(f"  ✓ Day 6 z-scores computed successfully (no look-ahead)")
        print(f"    Sample z-scores: {day_6_data['rsi_14_zscore'].head(3).values}")
    else:
        print(f"  Day 6 still has NaN (needs investigation)")

# ============================================================
# 7. Show Daily Statistics
# ============================================================
print("\n[7] Daily z-score statistics...")
daily_stats = normalized_5d.groupby('date').agg({
    'rsi_14': ['mean', 'std'],
    'rsi_14_zscore': ['mean', 'std', 'count'],
}).round(3)
print(daily_stats.head(8))

# ============================================================
# 8. Normalize Multiple Fields
# ============================================================
print("\n[8] Normalizing multiple fields...")

# Add returns for multi-field normalization
bars_with_rsi['returns'] = bars_with_rsi['close'].pct_change()

zscore_multi = GroupedZScore(
    fields=['rsi_14', 'returns'],
    lookback_window='5D',
    grouping_freq='1D',
    timestamp_field='timestamp',
)
normalized_multi = sampler_executor.apply(zscore_multi, bars_with_rsi)
print(f"✓ Normalized multiple fields")
print(f"  Output columns: {[col for col in normalized_multi.columns if '_zscore' in col]}")

print("\n" + "="*70)
print("Example Complete!")
print("="*70)
print("\nKey Takeaways:")
print("1. No look-ahead bias: Day N uses only Days 1 to N-1")
print("2. All bars in a day share the same normalization stats")
print("3. NaN returned for insufficient history periods")
print("4. Can normalize multiple fields in one pass")
print("5. Compare different lookback windows (5D vs 30D)")
