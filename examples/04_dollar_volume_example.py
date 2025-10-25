"""
Example: Dollar Volume Bars and Daily Statistics

This example demonstrates how to:
1. Create dollar volume bars from tick data
2. Compute daily statistics (mean, std) for z-scores
3. Use different backends (pandas, polars, arrow)
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

from tools.sampling import (
    DollarVolumeBars,
    VolumeBars,
    TickBars,
    TimeAggregator,
    SamplerExecutor,
)

# ============================================================
# 1. Create Sample Tick Data
# ============================================================
print("Creating sample tick data...")
np.random.seed(42)
n_days = 5
n_ticks_per_day = 5000

# Generate timestamps spanning multiple days
start_time = datetime(2024, 1, 1, 9, 30)  # Market open
all_ticks = []

for day in range(n_days):
    day_start = start_time + timedelta(days=day)

    # Generate intraday ticks (e.g., 6.5 hours of trading)
    timestamps = [day_start + timedelta(seconds=i) for i in range(n_ticks_per_day)]
    prices = 100 + np.cumsum(np.random.randn(n_ticks_per_day) * 0.1)
    volumes = np.random.randint(10, 100, n_ticks_per_day)

    day_ticks = pd.DataFrame({
        'timestamp': timestamps,
        'price': prices,
        'volume': volumes,
    })
    all_ticks.append(day_ticks)

tick_data = pd.concat(all_ticks, ignore_index=True)
print(f"✓ Created {len(tick_data):,} ticks over {n_days} days")
print(f"  Date range: {tick_data['timestamp'].min()} to {tick_data['timestamp'].max()}")

# ============================================================
# 2. Create Dollar Volume Bars
# ============================================================
print("\n" + "="*60)
print("Creating Dollar Volume Bars...")
print("="*60)

executor = SamplerExecutor(backend='pandas')

# Sample when $100,000 of volume is reached
dv_sampler = DollarVolumeBars(threshold=100_000)
dv_bars = executor.apply(dv_sampler, tick_data)

print(f"✓ Created {len(dv_bars):,} dollar volume bars")
print(f"  Compression: {len(tick_data) / len(dv_bars):.2f}x")
print("\nFirst few bars:")
print(dv_bars[['bar_id', 'open', 'high', 'low', 'close', 'volume']].head())

# ============================================================
# 3. Compute Returns for Z-Score Calculation
# ============================================================
print("\n" + "="*60)
print("Computing Returns...")
print("="*60)

# Add returns column
dv_bars['returns'] = dv_bars['close'].pct_change()
dv_bars['timestamp'] = pd.to_datetime(dv_bars['timestamp_close'])
dv_bars = dv_bars.dropna()

print(f"✓ Computed returns for {len(dv_bars)} bars")

# ============================================================
# 4. Compute Daily Statistics for Z-Scores
# ============================================================
print("\n" + "="*60)
print("Computing Daily Statistics...")
print("="*60)

# Aggregate to daily level with mean and std
daily_stats_sampler = TimeAggregator(
    frequency='1D',
    aggregation_map={
        'returns': 'mean',  # Daily mean return
        'close': 'last',    # End of day price
        'volume': 'sum',    # Total daily volume
    },
    timestamp_field='timestamp',
)

daily_stats = executor.apply(daily_stats_sampler, dv_bars)
print(f"✓ Computed daily statistics for {len(daily_stats)} days")
print("\nDaily Statistics:")
print(daily_stats)

# Compute rolling std for z-scores at daily level
print("\nComputing rolling standard deviation...")
daily_stats['returns_std'] = daily_stats['returns'].rolling(window=2, min_periods=1).std()
print(daily_stats[['timestamp', 'returns', 'returns_std']])

# ============================================================
# 5. Compare Different Bar Types
# ============================================================
print("\n" + "="*60)
print("Comparing Different Bar Types...")
print("="*60)

samplers = {
    'Dollar Volume ($100k)': DollarVolumeBars(threshold=100000),
    'Volume (5000)': VolumeBars(threshold=5000),
    'Tick (1000)': TickBars(threshold=1000),
}

comparison = []
for name, sampler in samplers.items():
    bars = executor.apply(sampler, tick_data)
    comparison.append({
        'Bar Type': name,
        'Num Bars': len(bars),
        'Compression': f"{len(tick_data) / len(bars):.2f}x",
        'Avg Volume per Bar': bars['volume'].mean(),
    })

comparison_df = pd.DataFrame(comparison)
print(comparison_df.to_string(index=False))

# ============================================================
# 6. Multi-Stage Pipeline: Bars → Daily Aggregation
# ============================================================
print("\n" + "="*60)
print("Multi-Stage Pipeline: Tick → Bars → Daily...")
print("="*60)

pipeline = [
    # Stage 1: Create dollar volume bars
    DollarVolumeBars(threshold=100000),
]

# Apply first stage
bars_stage1 = executor.apply_chain(pipeline, tick_data)
print(f"✓ Stage 1: {len(tick_data):,} ticks → {len(bars_stage1):,} bars")

# Prepare for daily aggregation
bars_stage1['timestamp'] = pd.to_datetime(bars_stage1['timestamp_close'])
bars_stage1 = bars_stage1.dropna()

# Stage 2: Aggregate to daily
daily_sampler = TimeAggregator(
    frequency='1D',
    aggregation_map={
        'open': 'first',
        'high': 'max',
        'low': 'min',
        'close': 'last',
        'volume': 'sum',
    },
    timestamp_field='timestamp',
)

daily_bars = executor.apply(daily_sampler, bars_stage1)
print(f"✓ Stage 2: {len(bars_stage1):,} bars → {len(daily_bars):,} daily bars")
print("\nDaily OHLCV Bars:")
print(daily_bars)

# ============================================================
# 7. Using Different Backends
# ============================================================
print("\n" + "="*60)
print("Testing Different Backends...")
print("="*60)

try:
    # Test with Polars
    import polars as pl
    print("\n✓ Polars is available")

    # Convert to polars
    tick_data_pl = pl.from_pandas(tick_data)

    # Create executor with polars backend
    executor_pl = SamplerExecutor(backend='polars')
    dv_bars_pl = executor_pl.sample(dv_sampler, tick_data_pl)

    print(f"  Polars: Created {len(dv_bars_pl)} bars")

except ImportError:
    print("\n✗ Polars not available (skipping)")

try:
    # Test with PyArrow
    import pyarrow as pa
    print("✓ PyArrow is available")

    # Convert to arrow
    tick_data_arrow = pa.Table.from_pandas(tick_data)

    # Create executor with arrow backend
    executor_arrow = SamplerExecutor(backend='arrow')
    dv_bars_arrow = executor_arrow.sample(dv_sampler, tick_data_arrow)

    print(f"  Arrow: Created {len(dv_bars_arrow)} bars")

except ImportError:
    print("✗ PyArrow not available (skipping)")

print("\n" + "="*60)
print("Example Complete! ✓")
print("="*60)
print("\nKey Features Demonstrated:")
print("1. Dollar volume, volume, and tick bars")
print("2. Daily statistics aggregation (for z-scores)")
print("3. Multi-stage sampling pipelines")
print("4. Backend flexibility (pandas/polars/arrow)")
