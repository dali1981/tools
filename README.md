# Technical Indicators Library

A production-grade, multi-backend technical indicators library for trading analytics.

## Features

- **Multi-Backend Support**: Pandas, Polars, and PyArrow engines
- **35+ Indicators**: Comprehensive collection of technical indicators
- **Type-Safe**: Full type hints throughout the codebase
- **Explicit Error Handling**: No silent failures - all errors are explicit
- **Backend-Agnostic Indicators**: Write once, run on any backend
- **Extensible**: Easy to add custom indicators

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

## Architecture

```
src/tools/indicators/
├── __init__.py              # Public API
├── exceptions.py            # Error hierarchy
├── executor.py              # IndicatorExecutor
├── core/
│   ├── base.py             # Indicator, IndicatorSpec
│   ├── registry.py         # IndicatorRegistry
│   ├── types.py            # Enums
│   └── result.py           # IndicatorResult
├── engines/
│   ├── base.py             # ComputeEngine (abstract)
│   ├── pandas_engine.py    # Native pandas implementation
│   ├── polars_engine.py    # Native polars implementation
│   ├── arrow_engine.py     # Native arrow implementation
│   └── factory.py          # EngineFactory
└── indicators/
    ├── trend.py            # Trend indicators
    ├── momentum.py         # Momentum indicators
    ├── volatility.py       # Volatility indicators
    ├── volume.py           # Volume indicators
    ├── statistical.py      # Statistical indicators
    └── advanced.py         # Advanced indicators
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
