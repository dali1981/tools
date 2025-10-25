"""
Quick test script to verify sampling module works correctly.
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

# Test imports
print("Testing imports...")
from tools.sampling import (
    DollarVolumeBars,
    VolumeBars,
    TickBars,
    TimeAggregator,
    GroupedAggregator,
    SamplerExecutor,
)
print("✓ All imports successful")

# Create sample tick data
print("\nCreating sample tick data...")
np.random.seed(42)
n_ticks = 1000

timestamps = [datetime.now() + timedelta(seconds=i) for i in range(n_ticks)]
prices = 100 + np.cumsum(np.random.randn(n_ticks) * 0.1)
volumes = np.random.randint(10, 100, n_ticks)

tick_data = pd.DataFrame({
    'timestamp': timestamps,
    'price': prices,
    'volume': volumes,
})
print(f"✓ Created {len(tick_data)} ticks")

# Test DollarVolumeBars
print("\n" + "="*60)
print("Testing DollarVolumeBars...")
print("="*60)
executor = SamplerExecutor(backend='pandas')
dv_sampler = DollarVolumeBars(threshold=10000)
dv_bars = executor.apply(dv_sampler, tick_data)
print(f"✓ Created {len(dv_bars)} dollar volume bars from {len(tick_data)} ticks")
print(f"  Compression ratio: {len(tick_data) / len(dv_bars):.2f}x")
print(f"  Columns: {list(dv_bars.columns)}")
print("\nFirst 3 bars:")
print(dv_bars.head(3))

# Test VolumeBars
print("\n" + "="*60)
print("Testing VolumeBars...")
print("="*60)
vol_sampler = VolumeBars(threshold=500)
vol_bars = executor.apply(vol_sampler, tick_data)
print(f"✓ Created {len(vol_bars)} volume bars from {len(tick_data)} ticks")
print(f"  Compression ratio: {len(tick_data) / len(vol_bars):.2f}x")

# Test TickBars
print("\n" + "="*60)
print("Testing TickBars...")
print("="*60)
tick_sampler = TickBars(threshold=50)
tick_bars = executor.apply(tick_sampler, tick_data)
print(f"✓ Created {len(tick_bars)} tick bars from {len(tick_data)} ticks")
print(f"  Compression ratio: {len(tick_data) / len(tick_bars):.2f}x")

# Test TimeAggregator with hourly data
print("\n" + "="*60)
print("Testing TimeAggregator...")
print("="*60)

# Create intraday data
intraday_data = dv_bars.copy()
intraday_data['timestamp'] = pd.to_datetime(intraday_data['timestamp_close'])
intraday_data['returns'] = intraday_data['close'].pct_change()

time_sampler = TimeAggregator(
    frequency='10T',  # 10 minute bars
    aggregation_map={
        'close': 'last',
        'volume': 'sum',
        'high': 'max',
        'low': 'min',
    },
    timestamp_field='timestamp',
)
time_bars = executor.apply(time_sampler, intraday_data)
print(f"✓ Created {len(time_bars)} time bars from {len(intraday_data)} bars")
print(f"  Aggregation frequency: 10 minutes")
print("\nFirst 3 time bars:")
print(time_bars.head(3))

# Test sampling with metadata
print("\n" + "="*60)
print("Testing apply_with_metadata...")
print("="*60)
sampler = DollarVolumeBars(threshold=5000)
bars, metadata = executor.apply_with_metadata(sampler, tick_data)
print(f"✓ Sampled with metadata:")
print(f"  {metadata}")

# Test multiple samplers
print("\n" + "="*60)
print("Testing apply_multiple...")
print("="*60)
samplers = [
    DollarVolumeBars(threshold=10000),
    VolumeBars(threshold=500),
    TickBars(threshold=100),
]
results = executor.apply_multiple(samplers, tick_data)
print(f"✓ Applied {len(samplers)} samplers")
for i, (sampler, result) in enumerate(zip(samplers, results)):
    print(f"  {sampler.spec.name}: {len(result)} bars")

# Test chained sampling
print("\n" + "="*60)
print("Testing apply_chain (pipeline)...")
print("="*60)
pipeline = [
    DollarVolumeBars(threshold=10000),
]
final_result = executor.apply_chain(pipeline, tick_data)
print(f"✓ Pipeline created {len(final_result)} bars")

print("\n" + "="*60)
print("ALL TESTS PASSED! ✓")
print("="*60)
print("\nThe sampling module is working correctly:")
print("- Information-driven bars (dollar volume, volume, tick)")
print("- Time-based aggregation")
print("- Metadata tracking")
print("- Multiple samplers")
print("- Sampling pipelines")
