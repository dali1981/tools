# Implementation Plan: Multi-Backend Indicators Library (Engine-Based Architecture)

## Overview
Create `src/tools/indicators/` - a production-grade, multi-backend technical indicators library with engine-based abstraction and explicit error handling.

## Architecture Design

### 1. Error Classes (`src/tools/indicators/exceptions.py`)
Custom exception hierarchy:
- `IndicatorError` - Base exception
- `IndicatorValidationError` - Invalid parameters
- `IndicatorComputationError` - Computation failures
- `InsufficientDataError` - Not enough data points
- `MissingFieldError` - Required column missing
- `UnsupportedBackendError` - Backend not available
- `EngineCompatibilityError` - Data type incompatible with engine
- `IndicatorNotFoundError` - Registry lookup failures

### 2. Core Module (`src/tools/indicators/core/`)
- `base.py` - Abstract `Indicator` class + `IndicatorSpec` dataclass
- `registry.py` - `IndicatorRegistry` for dynamic management
- `types.py` - Enums (`IndicatorType`, `BackendType`)
- `result.py` - `IndicatorResult` dataclass

### 3. Computation Engines (`src/tools/indicators/engines/`)

**`base.py` - Abstract ComputeEngine interface:**
```python
class ComputeEngine(ABC):
    # Basic operations
    @abstractmethod
    def rolling_mean(self, data, field: str, window: int)

    @abstractmethod
    def rolling_std(self, data, field: str, window: int)

    @abstractmethod
    def rolling_sum(self, data, field: str, window: int)

    @abstractmethod
    def ewm_mean(self, data, field: str, alpha: float)

    # Multi-field operations
    @abstractmethod
    def diff(self, data, field: str, periods: int)

    @abstractmethod
    def pct_change(self, data, field: str, periods: int)

    @abstractmethod
    def shift(self, data, field: str, periods: int)

    # Statistical operations
    @abstractmethod
    def rank(self, data, field: str, pct: bool)

    @abstractmethod
    def zscore(self, data, field: str, window: int)

    # Arithmetic operations
    @abstractmethod
    def add_columns(self, data, field1: str, field2: str)

    @abstractmethod
    def subtract_columns(self, data, field1: str, field2: str)

    @abstractmethod
    def divide_columns(self, data, field1: str, field2: str)

    # Utilities
    @abstractmethod
    def get_column(self, data, field: str)

    @abstractmethod
    def add_column(self, data, name: str, values)

    @abstractmethod
    def validate_fields(self, data, fields: List[str])
```

**Engine Implementations:**
- `pandas_engine.py` - Uses `.rolling()`, `.ewm()`, pandas methods
- `polars_engine.py` - Uses `pl.col().rolling_mean()`, polars expressions
- `arrow_engine.py` - Uses `pc.mean()`, window functions, PyArrow compute
- `factory.py` - Engine factory with explicit backend selection

Each engine implements operations **natively** - no shared math code.

### 4. Indicator Implementations (`src/tools/indicators/indicators/`)

**Indicators are backend-agnostic by calling engine methods:**

```python
class SMA(Indicator):
    def __init__(self, period: int, field: str = 'close'):
        if period <= 0:
            raise IndicatorValidationError("Period must be positive")
        self.period = period
        self.field = field

    def compute(self, data, engine: ComputeEngine):
        # Validate field exists
        engine.validate_fields(data, [self.field])

        # Check sufficient data
        if len(data) < self.period:
            raise InsufficientDataError(
                f"SMA requires {self.period} rows, got {len(data)}"
            )

        # Call engine-specific implementation
        return engine.rolling_mean(data, self.field, self.period)
```

**Organized by type:**
- `trend.py` - SMA, EMA, WMA, DEMA, MACD(Line/Signal/Histogram)
- `momentum.py` - RSI, ROC, Stochastic, Momentum
- `volatility.py` - ATR, BollingerBands(Upper/Lower/Position), Volatility, VolatilitySpike
- `volume.py` - OBV, VolumeProfile, VolumeZScore
- `statistical.py` - ZScore, RollingZScore, CrossSectionRank
- `advanced.py` - FractionalDifferentiation, AR1Residual, Ratio

### 5. Executor (`src/tools/indicators/executor.py`)
```python
class IndicatorExecutor:
    def __init__(self, engine: Union[str, ComputeEngine] = 'pandas'):
        if isinstance(engine, str):
            self.engine = EngineFactory.create(engine)
        else:
            self.engine = engine

    def compute(self, indicator: Indicator, data):
        # Validate indicator parameters
        errors = indicator.validate_params()
        if errors:
            raise IndicatorValidationError(errors)

        # Compute using engine
        result = indicator.compute(data, self.engine)

        # Add to data and return
        output_col = indicator.spec.output_fields[0]
        return self.engine.add_column(data, output_col, result)
```

## Directory Structure
```
src/tools/indicators/
├── __init__.py              # Public API exports
├── exceptions.py            # Error hierarchy
├── core/
│   ├── __init__.py
│   ├── base.py             # Indicator, IndicatorSpec
│   ├── registry.py         # IndicatorRegistry
│   ├── types.py            # Enums
│   └── result.py           # IndicatorResult
├── engines/
│   ├── __init__.py
│   ├── base.py             # ComputeEngine (abstract)
│   ├── pandas_engine.py    # Native pandas implementation
│   ├── polars_engine.py    # Native polars implementation
│   ├── arrow_engine.py     # Native arrow implementation
│   └── factory.py          # EngineFactory
├── indicators/
│   ├── __init__.py
│   ├── trend.py            # SMA, EMA, MACD, etc.
│   ├── momentum.py         # RSI, ROC, Stochastic
│   ├── volatility.py       # ATR, Bollinger Bands
│   ├── volume.py           # OBV, VolumeProfile
│   ├── statistical.py      # ZScore, Rank
│   └── advanced.py         # FractionalDiff, AR1
└── executor.py             # IndicatorExecutor
```

## Implementation Steps

1. **Error classes** - Define complete exception hierarchy
2. **Setup dependencies** - Add pandas, polars, pyarrow to pyproject.toml
3. **Core abstractions** - Implement Indicator, IndicatorSpec, types
4. **Engine base class** - Define ComputeEngine interface (all required operations)
5. **PandasEngine** - Implement all operations natively with pandas
6. **PolarsEngine** - Implement all operations natively with polars
7. **ArrowEngine** - Implement all operations natively with pyarrow.compute
8. **Engine factory** - Auto-detect or explicit backend selection
9. **Indicators - Batch 1** - Trend indicators (SMA, EMA, MACD)
10. **Indicators - Batch 2** - Momentum indicators (RSI, ROC, Stochastic)
11. **Indicators - Batch 3** - Volatility & volume indicators
12. **Indicators - Batch 4** - Statistical & advanced indicators
13. **Executor** - Implement IndicatorExecutor
14. **Registry** - Implement IndicatorRegistry
15. **Main exports** - Clean public API
16. **Documentation** - Docstrings with error documentation

## Key Design Decisions

✅ Engine-based abstraction - NO backend-agnostic math
✅ Each engine implements operations natively (pandas/.rolling(), polars/pl.col(), arrow/pc.mean())
✅ Indicators call engine methods, making them backend-agnostic
✅ Explicit error hierarchy - NO SILENT FAILURES
✅ NO FALLBACKS - Fail fast with clear messages
✅ Multi-backend support (Pandas/Polars/Arrow)
✅ Programmatic API (pipelines handle YAML separately)
✅ No built-in grouping (users handle per-symbol logic)
✅ Registry pattern for extensibility
✅ All ~35 indicators from both projects

## API Usage Examples

### Basic Usage
```python
from tools.indicators import SMA, RSI, BollingerBands
from tools.indicators import IndicatorExecutor

# Create indicators
sma = SMA(period=20, field='close')
rsi = RSI(period=14, field='close')
bb = BollingerBands(period=20, std_dev=2, field='close')

# Execute with pandas backend (default)
executor = IndicatorExecutor()
df_with_sma = executor.compute(sma, df)

# Or specify backend explicitly
executor_polars = IndicatorExecutor(engine='polars')
df_with_rsi = executor_polars.compute(rsi, polars_df)
```

### Error Handling
```python
from tools.indicators.exceptions import (
    IndicatorValidationError,
    InsufficientDataError,
    MissingFieldError
)

try:
    # Invalid parameters caught immediately
    bad_sma = SMA(period=-20, field='close')
except IndicatorValidationError as e:
    print(f"Validation error: {e}")

try:
    # Missing column caught during computation
    executor.compute(sma, df_without_close)
except MissingFieldError as e:
    print(f"Missing field: {e}")

try:
    # Insufficient data caught during computation
    small_df = df.head(5)
    executor.compute(SMA(period=20), small_df)
except InsufficientDataError as e:
    print(f"Not enough data: {e}")
```

### Registry Usage
```python
from tools.indicators import IndicatorRegistry

# Register custom indicator
@IndicatorRegistry.register
class CustomIndicator(Indicator):
    pass

# List available indicators
print(IndicatorRegistry.available_indicators())

# Create from registry
sma = IndicatorRegistry.create('SMA', period=20, field='close')
```
