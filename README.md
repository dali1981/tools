# Trading Tools Library

A production-grade, multi-backend library for trading analytics with technical indicators and data sampling tools.

## Features

- **Multi-Backend Support**: Pandas, Polars, and PyArrow engines
- **35+ Technical Indicators**: Comprehensive collection of technical indicators
- **Data Sampling Tools**: Information-driven bars and time-based aggregation
- **Type-Safe**: Full type hints throughout the codebase
- **Explicit Error Handling**: No silent failures - all errors are explicit
- **Backend-Agnostic**: Write once, run on any backend
- **Extensible**: Easy to add custom indicators and samplers

## Installation

```bash
# Install with uv
uv sync

# Or install dependencies manually
pip install pandas polars pyarrow numpy
```

## Quick Start

```python
from tools.indicators import SMA, RSI, IndicatorExecutor
import pandas as pd

# Create sample data
df = pd.DataFrame({
    'close': [100, 102, 101, 103, 105, 104, 106, 108, 107, 109],
})

# Create indicators
sma = SMA(period=5, field='close')
rsi = RSI(period=5, field='close')

# Execute with pandas backend (default)
executor = IndicatorExecutor()
df_with_sma = executor.compute(sma, df)
df_with_both = executor.compute(rsi, df_with_sma)

# Or compute multiple at once
df_result = executor.compute_multiple([sma, rsi], df)

print(df_result)
```

## Available Indicators

### Trend Indicators
- **SMA**: Simple Moving Average
- **EMA**: Exponential Moving Average
- **WMA**: Weighted Moving Average
- **DEMA**: Double Exponential Moving Average
- **MACDLine**: MACD Line
- **MACDSignal**: MACD Signal Line
- **MACDHistogram**: MACD Histogram

### Momentum Indicators
- **RSI**: Relative Strength Index
- **ROC**: Rate of Change
- **Momentum**: Price Momentum
- **Stochastic**: Stochastic Oscillator

### Volatility Indicators
- **ATR**: Average True Range
- **BollingerBandUpper**: Bollinger Band Upper
- **BollingerBandLower**: Bollinger Band Lower
- **Volatility**: Historical Volatility (annualized)

### Volume Indicators
- **OBV**: On-Balance Volume
- **VolumeZScore**: Volume Z-Score

### Statistical Indicators
- **RollingZScore**: Rolling Z-Score
- **Rank**: Cross-sectional Rank
- **Ratio**: Ratio of two fields
- **Range**: High - Low
- **LogReturn**: Logarithmic Returns
- **StandardDeviation**: Rolling Standard Deviation

### Advanced Indicators
- **FractionalDifferentiation**: Fractional Differentiation (López de Prado)
- **AR1Residual**: AR(1) Residuals
- **BollingerBandPosition**: Normalized Bollinger Band Position

## Using Different Backends

```python
from tools.indicators import IndicatorExecutor, SMA

# Pandas (default)
executor_pandas = IndicatorExecutor(engine='pandas')

# Polars
import polars as pl
df_polars = pl.DataFrame({'close': [100, 102, 101, 103, 105]})
executor_polars = IndicatorExecutor(engine='polars')
result = executor_polars.compute(SMA(period=3), df_polars)

# PyArrow
import pyarrow as pa
table = pa.Table.from_pydict({'close': [100, 102, 101, 103, 105]})
executor_arrow = IndicatorExecutor(engine='arrow')
result = executor_arrow.compute(SMA(period=3), table)
```

## Error Handling

The library uses explicit error handling - no silent failures:

```python
from tools.indicators import SMA, IndicatorExecutor
from tools.indicators import (
    IndicatorValidationError,
    InsufficientDataError,
    MissingFieldError,
)

# Invalid parameters caught immediately
try:
    sma = SMA(period=-20)  # ❌ Negative period
except IndicatorValidationError as e:
    print(f"Validation error: {e}")

# Missing column caught during computation
try:
    executor.compute(SMA(period=20, field='close'), df_without_close)
except MissingFieldError as e:
    print(f"Missing field: {e}")

# Insufficient data caught during computation
try:
    executor.compute(SMA(period=20), df_with_5_rows)
except InsufficientDataError as e:
    print(f"Not enough data: {e}")
```

## Using the Registry

```python
from tools.indicators import IndicatorRegistry

# List available indicators
print(IndicatorRegistry.available_indicators())

# Create indicator from registry
sma = IndicatorRegistry.create('SMA', period=20, field='close')
rsi = IndicatorRegistry.create('RSI', period=14)

# Register custom indicator
from tools.indicators import Indicator

@IndicatorRegistry.register
class MyCustomIndicator(Indicator):
    # ... implementation
    pass
```

## Data Sampling Tools

The library includes powerful data sampling and aggregation tools:

### Information-Driven Bars

Sample data based on information flow rather than fixed time intervals:

```python
from tools.sampling import DollarVolumeBars, VolumeBars, TickBars, SamplerExecutor

# Create executor
executor = SamplerExecutor(backend='pandas')

# Dollar Volume Bars - sample when cumulative $ volume reaches threshold
dv_sampler = DollarVolumeBars(threshold=100000)
dv_bars = executor.apply(dv_sampler, tick_data)

# Volume Bars - sample when cumulative volume reaches threshold
vol_sampler = VolumeBars(threshold=10000)
vol_bars = executor.apply(vol_sampler, tick_data)

# Tick Bars - sample every N ticks
tick_sampler = TickBars(threshold=100)
tick_bars = executor.apply(tick_sampler, tick_data)
```

### Time-Based Aggregation

Aggregate data to lower frequencies with flexible aggregation methods:

```python
from tools.sampling import TimeAggregator

# Compute daily statistics for z-scores
daily_stats = TimeAggregator(
    frequency='1D',
    aggregation_map={
        'returns': 'mean',
        'returns_std': 'std',
        'volume': 'sum',
        'close': 'last',
    }
)
daily_data = executor.apply(daily_stats, intraday_data)

# Downsample to hourly OHLCV bars
hourly_bars = TimeAggregator(
    frequency='1H',
    aggregation_map={
        'open': 'first',
        'high': 'max',
        'low': 'min',
        'close': 'last',
        'volume': 'sum',
    }
)
hourly_data = executor.apply(hourly_bars, minute_bars)
```

### Grouped Aggregation

Aggregate by any grouping field (e.g., symbol, date):

```python
from tools.sampling import GroupedAggregator

# Compute statistics per symbol
symbol_stats = GroupedAggregator(
    group_field='symbol',
    aggregation_map={
        'returns': 'mean',
        'returns_std': 'std',
        'volume': 'sum',
    }
)
stats = executor.apply(symbol_stats, multi_symbol_data)
```

### Z-Score Normalization

Normalize indicators using rolling historical windows with **no look-ahead bias**:

```python
from tools.sampling import GroupedZScore

# Normalize using last 5 days of data
zscore_sampler = GroupedZScore(
    fields=['rsi_14', 'macd_line'],
    lookback_window='5D',  # Use previous 5 days for stats
    grouping_freq='1D',     # All bars in a day share same stats
)
normalized = executor.apply(zscore_sampler, bars_with_indicators)
# Output: original columns + rsi_14_zscore, macd_line_zscore

# Key features:
# - No look-ahead: Day 6 uses stats from Days 1-5 only
# - Daily grouping: All intraday bars share same normalization
# - NaN handling: Returns NaN for insufficient history
# - Multiple fields: Normalize several indicators at once

# Compare different lookback windows
zscore_5d = GroupedZScore(fields=['returns'], lookback_window='5D')
zscore_30d = GroupedZScore(fields=['returns'], lookback_window='30D')
```

### Sampling Pipelines

Chain multiple samplers for multi-stage processing:

```python
# First create dollar volume bars, then aggregate to daily
samplers = [
    DollarVolumeBars(threshold=100000),
    TimeAggregator(
        frequency='1D',
        aggregation_map={
            'close': 'last',
            'volume': 'sum',
            'high': 'max',
            'low': 'min',
        },
    ),
]
daily_bars = executor.apply_chain(samplers, tick_data)
```

## Architecture

```
src/tools/
├── indicators/              # Technical indicators module
│   ├── __init__.py         # Public API
│   ├── exceptions.py       # Error hierarchy
│   ├── executor.py         # IndicatorExecutor
│   ├── core/
│   │   ├── base.py        # Indicator, IndicatorSpec
│   │   ├── registry.py    # IndicatorRegistry
│   │   ├── types.py       # Enums
│   │   └── result.py      # IndicatorResult
│   ├── engines/
│   │   ├── base.py        # ComputeEngine (abstract)
│   │   ├── pandas_engine.py    # Native pandas implementation
│   │   ├── polars_engine.py    # Native polars implementation
│   │   ├── arrow_engine.py     # Native arrow implementation
│   │   └── factory.py     # EngineFactory
│   └── indicators/
│       ├── trend.py       # Trend indicators
│       ├── momentum.py    # Momentum indicators
│       ├── volatility.py  # Volatility indicators
│       ├── volume.py      # Volume indicators
│       ├── statistical.py # Statistical indicators
│       └── advanced.py    # Advanced indicators
└── sampling/               # Data sampling module
    ├── __init__.py        # Public API
    ├── exceptions.py      # Error hierarchy
    ├── executor.py        # SamplerExecutor
    ├── core/
    │   ├── base.py       # Sampler, SamplerSpec
    │   ├── types.py      # Enums
    │   └── result.py     # SamplerResult
    ├── engines/
    │   ├── base.py       # SamplingEngine (abstract)
    │   ├── pandas_engine.py    # Native pandas implementation
    │   ├── polars_engine.py    # Native polars implementation
    │   ├── arrow_engine.py     # Native arrow implementation
    │   └── factory.py    # SamplingEngineFactory
    └── samplers/
        ├── information_bars.py  # Dollar volume, volume, tick bars
        └── time_aggregation.py  # Time-based and grouped aggregation
```

## Design Principles

1. **Engine-Based Abstraction**: Each backend implements operations natively
2. **No Backend-Agnostic Math**: Each engine uses its native operations
3. **Explicit Errors**: All errors are raised explicitly, no silent failures
4. **No Fallbacks**: Fail fast with clear error messages
5. **Type Safety**: Full type hints throughout

## Creating Custom Indicators

```python
from tools.indicators import Indicator, IndicatorSpec, IndicatorType

class MyIndicator(Indicator):
    def __init__(self, period: int, field: str = 'close'):
        self.period = period
        self.field = field

    @property
    def spec(self) -> IndicatorSpec:
        return IndicatorSpec(
            name=f"MyIndicator_{self.period}",
            indicator_type=IndicatorType.TREND,
            params={"period": self.period, "field": self.field},
            input_fields=[self.field],
            output_fields=[f"my_indicator_{self.period}"]
        )

    def validate_params(self):
        errors = []
        if self.period <= 0:
            errors.append("Period must be positive")
        return errors

    def compute(self, data, engine):
        # Use engine methods for backend-agnostic computation
        engine.validate_fields(data, [self.field])
        return engine.rolling_mean(data, self.field, self.period)
```

## License

MIT

## References

- [kedro-crypto-ind](https://github.com/...)  - Pandas-based indicator implementations
- [auto-trader](https://github.com/...) - Multi-backend architecture patterns
