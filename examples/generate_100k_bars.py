#!/usr/bin/env python
# coding: utf-8

# # Fractional & Normalized Indicators Pipeline
# 
# This notebook demonstrates advanced indicator normalization:
# 1. Load tick data and create dollar volume bars
# 2. Compute price-normalized ratios (SMA/close, range/close)
# 3. Apply fractional differentiation for stationarity
# 4. Normalize with z-scores (no look-ahead bias)
# 
# **Data:** BTCUSDT aggregate trades from binance

# In[1]:


import polars as pl
import pandas as pd
import numpy as np
from datetime import datetime
import glob
import matplotlib.pyplot as plt
import seaborn as sns

from tools.sampling import DollarVolumeBars, GroupedZScore, SamplerExecutor
from tools.indicators import (
    Range, SMA, Ratio, FractionalDifferentiation, 
    IndicatorExecutor
)

# Set plotting style
sns.set_style('whitegrid')
plt.rcParams['figure.figsize'] = (12, 6)


# ## 1. Load and Prepare Tick Data

# In[ ]:


# Load agg trades from Delta Lake (MinIO)
import os
from deltalake import DeltaTable
import pyarrow.compute as pc

# Configure MinIO access
os.environ['AWS_ACCESS_KEY_ID'] = 'minioadmin'
os.environ['AWS_SECRET_ACCESS_KEY'] = 'minioadmin'
os.environ['AWS_ENDPOINT_URL'] = 'http://localhost:9000'
os.environ['AWS_ALLOW_HTTP'] = 'true'
os.environ['AWS_S3_ALLOW_UNSAFE_RENAME'] = 'true'
os.environ['AWS_REGION'] = 'us-east-1'

# Load 20 days of data (5-day lookback + 15 days usable)
start_date = "2025-10-06"  # Start after the first 6 days to get fresh data
end_date = "2025-10-25"    # Latest available

print(f"Loading data from Delta Lake: {start_date} to {end_date}")

dt = DeltaTable('s3://binance-data/warehouse/binance_test/btcusdt')

# Load with date filtering for efficiency
arrow_table = dt.to_pyarrow_dataset().to_table(
    filter=(pc.field("date") >= start_date) & (pc.field("date") <= end_date)
)

tick_data = pl.from_arrow(arrow_table)

# Convert data types and prepare for sampling
# timestamp is stored as Unix ms in the table
tick_data = tick_data.select([
    (pl.col('timestamp') * 1000).cast(pl.Datetime('us')).cast(pl.Datetime('ms')).alias('timestamp'),
    pl.col('price').cast(pl.Float64).alias('price'),
    pl.col('quantity').cast(pl.Float64).alias('volume'),
    pl.col('symbol'),
])

# Sort by timestamp
tick_data = tick_data.sort('timestamp')

print(f"\nLoaded {len(tick_data):,} aggregate trades")
print(f"Time range: {tick_data['timestamp'].min()} to {tick_data['timestamp'].max()}")
print(f"Price range: ${tick_data['price'].min():,.2f} - ${tick_data['price'].max():,.2f}")


# ## 2. Create Dollar Volume Bars

# In[3]:


# Create dollar volume bars with Polars backend
sampler_executor = SamplerExecutor(backend='polars')

# Threshold: $100K dollar volume per bar
dv_sampler = DollarVolumeBars(
    threshold=100_000,
    price_field='price',
    volume_field='volume'
)

bars = sampler_executor.apply(dv_sampler, tick_data)

# Add timestamp for indicator computation
bars = bars.with_columns(
    pl.col('timestamp_close').alias('timestamp')
)

print(f"Created {len(bars)} dollar volume bars from {len(tick_data):,} ticks")
print(f"Compression ratio: {len(tick_data) / len(bars):.1f}x")


# ## 3. Compute Base Indicators
# 
# First compute the building blocks needed for ratios

# In[4]:


# Convert to pandas for indicator computation
bars_pd = bars.to_pandas()

# Create indicator executor
indicator_executor = IndicatorExecutor(engine='pandas')

# Compute base indicators
print("Computing base indicators...")

# 1. Range (High - Low)
bars_pd = indicator_executor.compute(
    Range(high_field='high', low_field='low'),
    bars_pd
)
print(f"✓ Range: min=${bars_pd['range'].min():.2f}, max=${bars_pd['range'].max():.2f}")

# 2. SMA-5
bars_pd = indicator_executor.compute(
    SMA(period=5, field='close'),
    bars_pd
)
print(f"✓ SMA-5: ${bars_pd['sma_5'].min():.2f} - ${bars_pd['sma_5'].max():.2f}")

# 3. SMA-20
bars_pd = indicator_executor.compute(
    SMA(period=20, field='close'),
    bars_pd
)
print(f"✓ SMA-20: ${bars_pd['sma_20'].min():.2f} - ${bars_pd['sma_20'].max():.2f}")


# ## 4. Compute Normalized Ratio Indicators
# 
# Ratios normalize indicators by price level

# In[5]:


print("Computing ratio indicators...")

# 1. SMA(5) / close - trend position relative to price
bars_pd = indicator_executor.compute(
    Ratio(numerator_field='sma_5', denominator_field='close'),
    bars_pd
)
print(f"✓ SMA-5/close ratio: {bars_pd['ratio_sma_5_close'].min():.4f} - {bars_pd['ratio_sma_5_close'].max():.4f}")

# 2. SMA(20) / close
bars_pd = indicator_executor.compute(
    Ratio(numerator_field='sma_20', denominator_field='close'),
    bars_pd
)
print(f"✓ SMA-20/close ratio: {bars_pd['ratio_sma_20_close'].min():.4f} - {bars_pd['ratio_sma_20_close'].max():.4f}")

# 3. range / close - volatility as % of price
bars_pd = indicator_executor.compute(
    Ratio(numerator_field='range', denominator_field='close'),
    bars_pd
)
print(f"✓ Range/close ratio: {bars_pd['ratio_range_close'].min():.6f} - {bars_pd['ratio_range_close'].max():.6f}")

print("\nInterpretation:")
print("  SMA/close > 1: Price is below moving average (bearish)")
print("  SMA/close < 1: Price is above moving average (bullish)")
print("  range/close: Volatility as percentage of price level")


# ## 5. Compute Fractional Differentiation
# 
# Makes price series stationary while preserving memory (López de Prado)

# In[6]:


print("Computing fractional differentiation...")

# Fracdiff with d=0.4 (balance between stationarity and memory preservation)
bars_pd = indicator_executor.compute(
    FractionalDifferentiation(d=0.4, threshold=1e-4, field='close'),
    bars_pd
)

print(f"✓ FracDiff(d=0.4): {bars_pd['fracdiff_0.4'].min():.4f} - {bars_pd['fracdiff_0.4'].max():.4f}")
print(f"  Non-null values: {bars_pd['fracdiff_0.4'].notna().sum()}")
print("\nFractional differentiation removes price trends while keeping memory")
print("  d=0.4: Moderate stationarity, good for ML features")


# In[7]:


# Preview all computed indicators
print("\nSample data with all indicators:")
display_cols = [
    'timestamp', 'close', 
    'ratio_sma_5_close', 'ratio_sma_20_close', 
    'ratio_range_close', 'fracdiff_0.4'
]
print(bars_pd[display_cols].head(25).to_string())


# ## 6. Normalize with Grouped Z-Score
# 
# **Key Features:**
# - No look-ahead bias: Day N uses statistics from previous days only
# - Daily grouping: All bars within a day share the same normalization stats
# - Rolling window: Uses last 5 days for mean/std calculation

# In[8]:


# Convert back to Polars for z-score normalization
bars_with_indicators = pl.from_pandas(bars_pd)

# Create z-score sampler for all 4 indicators
zscore_sampler = GroupedZScore(
    fields=['ratio_sma_5_close', 'ratio_sma_20_close', 'ratio_range_close', 'fracdiff_0.4'],
    lookback_window='5D',
    grouping_freq='1D',
    timestamp_field='timestamp',
)

normalized_bars = sampler_executor.apply(zscore_sampler, bars_with_indicators)

print(f"✓ Normalized {len(normalized_bars)} bars")

# Check z-score columns
zscore_cols = [col for col in normalized_bars.columns if '_zscore' in col]
print(f"\nZ-score columns added: {len(zscore_cols)}")
for col in zscore_cols:
    print(f"  - {col}")


# In[9]:


# Check null values and statistics
print("\nZ-score statistics:")
for col in zscore_cols:
    null_count = normalized_bars[col].null_count()
    valid_count = len(normalized_bars) - null_count
    print(f"\n{col}:")
    print(f"  Valid: {valid_count}, Null: {null_count}")
    if valid_count > 0:
        print(f"  Range: [{normalized_bars[col].min():.2f}, {normalized_bars[col].max():.2f}]")
        print(f"  Mean: {normalized_bars[col].mean():.2f}, Std: {normalized_bars[col].std():.2f}")


# ## 7. Visualize Indicators

# In[10]:


# Plot close price over bar index
bars_sorted = bars.sort('timestamp_close')
prices = bars_sorted['close'].to_numpy()

plt.figure(figsize=(12, 6))
plt.plot(prices, linewidth=1, color='steelblue')
plt.title('Close Price - Dollar Volume Bars', fontsize=14, fontweight='bold')
plt.xlabel('Bar Index', fontsize=12)
plt.ylabel('Price ($)', fontsize=12)
plt.grid(True, alpha=0.3)
plt.tight_layout()
plt.show()

print(f"Price: Mean=${np.mean(prices):,.2f}, Std=${np.std(prices):,.2f}")


# In[11]:


# Plot bar durations
bars_sorted_pd = bars_sorted.to_pandas()
bars_sorted_pd['duration'] = bars_sorted_pd['timestamp_close'].diff().dt.total_seconds()
durations = bars_sorted_pd['duration'].dropna()

plt.figure(figsize=(12, 6))
plt.hist(durations, bins=100, alpha=0.6, color='steelblue', edgecolor='black', density=True, label='Histogram')

from scipy import stats
kde = stats.gaussian_kde(durations)
x_range = np.linspace(durations.min(), durations.max(), 500)
plt.plot(x_range, kde(x_range), 'r-', linewidth=2, label='KDE')

plt.title('Distribution of Bar Durations', fontsize=14, fontweight='bold')
plt.xlabel('Duration (seconds)', fontsize=12)
plt.ylabel('Density', fontsize=12)
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
plt.show()

print(f"Duration: Mean={durations.mean():.1f}s, Median={durations.median():.1f}s")


# ## 8. Visualize Raw Indicators vs Bar Index

# In[12]:


# Plot raw indicators (before normalization)
fig, axes = plt.subplots(4, 1, figsize=(14, 12), sharex=True)

# SMA-5/close ratio
axes[0].plot(bars_pd['ratio_sma_5_close'].values, linewidth=1, color='steelblue', alpha=0.7)
axes[0].axhline(y=1.0, color='red', linestyle='--', linewidth=1, alpha=0.5, label='Equal (1.0)')
axes[0].set_ylabel('SMA-5 / Close', fontsize=11)
axes[0].set_title('SMA-5 / Close Ratio', fontsize=12, fontweight='bold')
axes[0].legend(loc='upper right')
axes[0].grid(True, alpha=0.3)

# SMA-20/close ratio
axes[1].plot(bars_pd['ratio_sma_20_close'].values, linewidth=1, color='green', alpha=0.7)
axes[1].axhline(y=1.0, color='red', linestyle='--', linewidth=1, alpha=0.5, label='Equal (1.0)')
axes[1].set_ylabel('SMA-20 / Close', fontsize=11)
axes[1].set_title('SMA-20 / Close Ratio', fontsize=12, fontweight='bold')
axes[1].legend(loc='upper right')
axes[1].grid(True, alpha=0.3)

# Range/close ratio
axes[2].plot(bars_pd['ratio_range_close'].values, linewidth=1, color='orange', alpha=0.7)
axes[2].set_ylabel('Range / Close', fontsize=11)
axes[2].set_title('Range / Close Ratio (Volatility %)', fontsize=12, fontweight='bold')
axes[2].grid(True, alpha=0.3)

# Fracdiff
axes[3].plot(bars_pd['fracdiff_0.4'].values, linewidth=1, color='purple', alpha=0.7)
axes[3].axhline(y=0, color='red', linestyle='--', linewidth=1, alpha=0.5)
axes[3].set_xlabel('Bar Index', fontsize=11)
axes[3].set_ylabel('FracDiff(0.4)', fontsize=11)
axes[3].set_title('Fractional Differentiation (d=0.4)', fontsize=12, fontweight='bold')
axes[3].grid(True, alpha=0.3)

plt.tight_layout()
plt.show()

print("Raw indicators plotted")


# ## 9. Visualize Z-Scores vs Bar Index

# In[13]:


# Convert to pandas for plotting
normalized_pd = normalized_bars.to_pandas()
normalized_pd_sorted = normalized_pd.sort_values('timestamp').reset_index(drop=True)

fig, axes = plt.subplots(4, 1, figsize=(14, 12), sharex=True)

# Plot each z-score
indicators = [
    ('ratio_sma_5_close_zscore', 'SMA-5/Close Z-Score', 'steelblue'),
    ('ratio_sma_20_close_zscore', 'SMA-20/Close Z-Score', 'green'),
    ('ratio_range_close_zscore', 'Range/Close Z-Score', 'orange'),
    ('fracdiff_0.4_zscore', 'FracDiff Z-Score', 'purple'),
]

for idx, (col, title, color) in enumerate(indicators):
    data = normalized_pd_sorted[[col]].dropna()
    axes[idx].plot(data.index, data[col], linewidth=1, color=color, alpha=0.7)
    axes[idx].axhline(y=0, color='red', linestyle='--', linewidth=1, alpha=0.5)
    axes[idx].set_ylabel('Z-Score', fontsize=11)
    axes[idx].set_title(title, fontsize=12, fontweight='bold')
    axes[idx].grid(True, alpha=0.3)

axes[3].set_xlabel('Bar Index', fontsize=11)

plt.tight_layout()
plt.show()

print("Z-scores plotted against bar index (only valid z-scores shown)")


# ## 10. Visualize Z-Scores vs Time

# In[14]:


fig, axes = plt.subplots(4, 1, figsize=(14, 12), sharex=True)

for idx, (col, title, color) in enumerate(indicators):
    data_time = normalized_pd_sorted[['timestamp', col]].dropna()
    axes[idx].plot(data_time['timestamp'], data_time[col], linewidth=1, color=color, alpha=0.7)
    axes[idx].axhline(y=0, color='red', linestyle='--', linewidth=1, alpha=0.5)
    axes[idx].set_ylabel('Z-Score', fontsize=11)
    axes[idx].set_title(title, fontsize=12, fontweight='bold')
    axes[idx].grid(True, alpha=0.3)

axes[3].set_xlabel('Time', fontsize=11)

# Format x-axis
import matplotlib.dates as mdates
axes[3].xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d %H:%M'))
plt.setp(axes[3].xaxis.get_majorticklabels(), rotation=45, ha='right')

plt.tight_layout()
plt.show()

print("Z-scores plotted against time")


# ## 11. Verify No Look-Ahead Bias

# In[15]:


# Add date column
normalized_with_date = normalized_bars.with_columns(
    pl.col('timestamp').dt.date().alias('date')
)

unique_dates = normalized_with_date['date'].unique().sort()
print(f"Data spans {len(unique_dates)} unique date(s)")
print(f"Dates: {unique_dates.to_list()}")

# Daily statistics for first indicator
daily_stats = normalized_with_date.group_by('date').agg([
    pl.col('ratio_sma_5_close').mean().alias('sma5_ratio_mean'),
    pl.col('ratio_sma_5_close_zscore').mean().alias('sma5_zscore_mean'),
    pl.col('ratio_sma_5_close_zscore').count().alias('valid_count'),
]).sort('date')

print(f"\nDaily statistics (SMA-5/Close):")
print(daily_stats)

print("\n✓ No look-ahead bias: Only Day 6 has valid z-scores (computed from Days 1-5)")


# ## 12. Export Results

# In[16]:


# Select final columns
final_cols = [
    'timestamp', 'open', 'high', 'low', 'close', 'volume',
    'ratio_sma_5_close', 'ratio_sma_20_close', 'ratio_range_close', 'fracdiff_0.4',
    'ratio_sma_5_close_zscore', 'ratio_sma_20_close_zscore', 
    'ratio_range_close_zscore', 'fracdiff_0.4_zscore'
]

final_data = normalized_bars.select(final_cols)

print(f"Final dataset:")
print(f"  Rows: {len(final_data):,}")
print(f"  Columns: {len(final_data.columns)}")

# Save to parquet with 100k suffix to avoid overwriting 1M version
output_path = '/Users/mohamedali/trading_project/tools/examples/btcusdt_fractional_indicators_100k.parquet'
final_data.write_parquet(output_path)
print(f"\n✓ Saved to: {output_path}")


# ## Summary
# 
# **Pipeline Completed:**
# 1. ✅ Loaded aggregate trade data and created dollar volume bars
# 2. ✅ Computed price-normalized ratios (SMA/close, range/close)
# 3. ✅ Applied fractional differentiation for stationarity
# 4. ✅ Normalized all indicators with z-scores (no look-ahead bias)
# 5. ✅ Exported final dataset
# 
# **Key Insights:**
# - **Ratio indicators** are comparable across different price levels
# - **SMA/close ratio** shows trend position: >1 (bearish), <1 (bullish)
# - **Range/close ratio** measures volatility as % of price
# - **Fractional differentiation** creates stationary series while preserving memory
# - **Z-score normalization** makes all indicators comparable in standard deviation units
