#!/usr/bin/env python3
"""
Generate fractional indicators with 20 days of data from Delta Lake.
Based on 07_fractional_indicators.ipynb
"""

import os
import polars as pl
import pandas as pd
import numpy as np
from deltalake import DeltaTable
import pyarrow.compute as pc

from tools.sampling import DollarVolumeBars, GroupedZScore, SamplerExecutor
from tools.indicators import (
    Range, SMA, Ratio, FractionalDifferentiation,
    IndicatorExecutor
)

print("=" * 80)
print("Fractional & Normalized Indicators Pipeline - 20 Days")
print("=" * 80)

# Configure MinIO access
os.environ['AWS_ACCESS_KEY_ID'] = 'minioadmin'
os.environ['AWS_SECRET_ACCESS_KEY'] = 'minioadmin'
os.environ['AWS_ENDPOINT_URL'] = 'http://localhost:9000'
os.environ['AWS_ALLOW_HTTP'] = 'true'
os.environ['AWS_S3_ALLOW_UNSAFE_RENAME'] = 'true'
os.environ['AWS_REGION'] = 'us-east-1'

# Load 20 days of data (5-day lookback + 15 days usable)
start_date = "2025-10-06"
end_date = "2025-10-25"

print(f"\n1. Loading data from Delta Lake: {start_date} to {end_date}")
dt = DeltaTable('s3://binance-data/warehouse/binance_test/btcusdt')

arrow_table = dt.to_pyarrow_dataset().to_table(
    filter=(pc.field("date") >= start_date) & (pc.field("date") <= end_date)
)

tick_data = pl.from_arrow(arrow_table)

# Convert data types
tick_data = tick_data.select([
    (pl.col('timestamp') * 1000).cast(pl.Datetime('us')).cast(pl.Datetime('ms')).alias('timestamp'),
    pl.col('price').cast(pl.Float64).alias('price'),
    pl.col('quantity').cast(pl.Float64).alias('volume'),
    pl.col('symbol'),
])

tick_data = tick_data.sort('timestamp')

print(f"✓ Loaded {len(tick_data):,} aggregate trades")
print(f"  Time range: {tick_data['timestamp'].min()} to {tick_data['timestamp'].max()}")
print(f"  Price range: ${tick_data['price'].min():,.2f} - ${tick_data['price'].max():,.2f}")

# Create dollar volume bars
print(f"\n2. Creating dollar volume bars ($1M threshold)")
sampler_executor = SamplerExecutor(backend='polars')
dv_sampler = DollarVolumeBars(
    threshold=1_000_000,
    price_field='price',
    volume_field='volume'
)

bars = sampler_executor.apply(dv_sampler, tick_data)
bars = bars.with_columns(pl.col('timestamp_close').alias('timestamp'))

print(f"✓ Created {len(bars)} dollar volume bars")
print(f"  Compression ratio: {len(tick_data) / len(bars):.1f}x")

# Compute indicators
print(f"\n3. Computing indicators")
bars_pd = bars.to_pandas()
indicator_executor = IndicatorExecutor(engine='pandas')

# Range, SMAs
bars_pd = indicator_executor.compute(Range(high_field='high', low_field='low'), bars_pd)
bars_pd = indicator_executor.compute(SMA(period=5, field='close'), bars_pd)
bars_pd = indicator_executor.compute(SMA(period=20, field='close'), bars_pd)

# Ratios
bars_pd = indicator_executor.compute(Ratio(numerator_field='sma_5', denominator_field='close'), bars_pd)
bars_pd = indicator_executor.compute(Ratio(numerator_field='sma_20', denominator_field='close'), bars_pd)
bars_pd = indicator_executor.compute(Ratio(numerator_field='range', denominator_field='close'), bars_pd)

# Fractional differentiation
bars_pd = indicator_executor.compute(
    FractionalDifferentiation(d=0.4, threshold=1e-4, field='close'),
    bars_pd
)

print(f"✓ Computed 7 indicators")

# Z-score normalization
print(f"\n4. Computing z-scores (5-day lookback)")
bars_with_indicators = pl.from_pandas(bars_pd)

zscore_sampler = GroupedZScore(
    fields=['ratio_sma_5_close', 'ratio_sma_20_close', 'ratio_range_close', 'fracdiff_0.4'],
    lookback_window='5D',
    grouping_freq='1D',
    timestamp_field='timestamp',
)

normalized_bars = sampler_executor.apply(zscore_sampler, bars_with_indicators)

zscore_cols = [col for col in normalized_bars.columns if '_zscore' in col]
print(f"✓ Normalized {len(zscore_cols)} features")

# Check statistics
print(f"\nZ-score statistics:")
for col in zscore_cols:
    null_count = normalized_bars[col].null_count()
    valid_count = len(normalized_bars) - null_count
    if valid_count > 0:
        print(f"  {col:30s} Valid: {valid_count:5d}, Null: {null_count:5d}")

# Export
print(f"\n5. Exporting results")
final_cols = [
    'timestamp', 'open', 'high', 'low', 'close', 'volume',
    'ratio_sma_5_close', 'ratio_sma_20_close', 'ratio_range_close', 'fracdiff_0.4',
    'ratio_sma_5_close_zscore', 'ratio_sma_20_close_zscore',
    'ratio_range_close_zscore', 'fracdiff_0.4_zscore'
]

final_data = normalized_bars.select(final_cols)

output_path = '/Users/mohamedali/trading_project/tools/examples/btcusdt_fractional_indicators.parquet'
final_data.write_parquet(output_path)

print(f"✓ Saved to: {output_path}")
print(f"  Rows: {len(final_data):,}")
print(f"  Columns: {len(final_data.columns)}")

# Count valid z-scores
valid_zscores = final_data['ratio_sma_5_close_zscore'].drop_nulls().len()
print(f"\n✓ Valid z-score rows: {valid_zscores:,} ({valid_zscores/len(final_data)*100:.1f}%)")
print(f"✓ Expected train/val/test split (70/20/10):")
print(f"  Train: ~{int(valid_zscores * 0.7):,} rows")
print(f"  Val:   ~{int(valid_zscores * 0.2):,} rows")
print(f"  Test:  ~{int(valid_zscores * 0.1):,} rows")

print("\n" + "=" * 80)
print("✓ Pipeline complete!")
print("=" * 80)
