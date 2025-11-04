# Installation

## Requirements

- Python 3.9+
- One of: pandas, polars, or pyarrow (or all three)

## Install with uv

```bash
# Clone the repository
git clone <repository-url>
cd tools

# Install dependencies
uv sync
```

## Install with pip

```bash
# Install core dependencies
pip install pandas polars pyarrow numpy

# For factor analysis with S3/MinIO support
pip install deltalake boto3
```

## Quick Start

### Basic Indicator Usage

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

### Using Different Backends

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

### Error Handling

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

### Using the Registry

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
