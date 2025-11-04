# Indicators

## Overview

The indicators module provides 35+ technical indicators with multi-backend support (Pandas, Polars, PyArrow). All indicators are type-safe, explicitly handle errors, and can be computed individually or in batches.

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

## Data Sampling Tools

### Information-Driven Bars

```python
from tools.sampling import DollarVolumeBars, VolumeBars, TickBars, SamplerExecutor

executor = SamplerExecutor(backend='pandas')
dv_sampler = DollarVolumeBars(threshold=100000)
dv_bars = executor.apply(dv_sampler, tick_data)
```

### Time-Based Aggregation

```python
from tools.sampling import TimeAggregator

daily_stats = TimeAggregator(
    frequency='1D',
    aggregation_map={'returns': 'mean', 'volume': 'sum'}
)
daily_data = executor.apply(daily_stats, intraday_data)
```

### Z-Score Normalization

```python
from tools.sampling import GroupedZScore

zscore_sampler = GroupedZScore(
    fields=['rsi_14', 'macd_line'],
    lookback_window='5D',
    grouping_freq='1D',
)
normalized = executor.apply(zscore_sampler, bars_with_indicators)
```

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
        engine.validate_fields(data, [self.field])
        return engine.rolling_mean(data, self.field, self.period)
```
