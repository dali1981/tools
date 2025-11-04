# Architecture

## Project Structure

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
├── sampling/               # Data sampling module
│   ├── __init__.py        # Public API
│   ├── exceptions.py      # Error hierarchy
│   ├── executor.py        # SamplerExecutor
│   ├── core/
│   │   ├── base.py       # Sampler, SamplerSpec
│   │   ├── types.py      # Enums
│   │   └── result.py     # SamplerResult
│   ├── engines/
│   │   ├── base.py       # SamplingEngine (abstract)
│   │   ├── pandas_engine.py    # Native pandas implementation
│   │   ├── polars_engine.py    # Native polars implementation
│   │   ├── arrow_engine.py     # Native arrow implementation
│   │   └── factory.py    # SamplingEngineFactory
│   └── samplers/
│       ├── information_bars.py  # Dollar volume, volume, tick bars
│       └── time_aggregation.py  # Time-based and grouped aggregation
└── factors/                # Multi-asset factor analysis
    ├── __init__.py        # Public API
    ├── exceptions.py      # Factor-specific errors
    ├── pipeline.py        # End-to-end pipeline
    ├── core/
    │   ├── base.py       # DataLoader abstract class
    │   └── types.py      # Weighting schemes, enums
    ├── loaders/
    │   └── s3_loader.py  # S3/MinIO Delta Lake loader
    ├── transforms/
    │   └── pivot.py      # Long ↔ Wide format conversion
    └── portfolio/
        ├── weights.py    # Portfolio weighting schemes
        ├── backtest.py   # Backtesting engine
        └── metrics.py    # Performance metrics
```

## Design Principles

1. **Engine-Based Abstraction**: Each backend implements operations natively
2. **No Backend-Agnostic Math**: Each engine uses its native operations
3. **Explicit Errors**: All errors are raised explicitly, no silent failures
4. **No Fallbacks**: Fail fast with clear error messages
5. **Type Safety**: Full type hints throughout

## Multi-Backend Support

The library supports three computational backends:

- **Pandas**: The default backend, widely used and well-documented
- **Polars**: High-performance DataFrame library written in Rust
- **PyArrow**: In-memory columnar data format, ideal for data interchange

Each backend implements operations natively without conversion overhead. All backends share the same API, making it easy to switch between them based on your performance requirements.

## Error Handling

The library uses explicit error handling with a well-defined exception hierarchy:

- `IndicatorValidationError`: Invalid indicator parameters
- `InsufficientDataError`: Not enough data for computation
- `MissingFieldError`: Required field not found in data
- `SamplerValidationError`: Invalid sampler parameters
- `FactorValidationError`: Invalid factor configuration

No silent failures - all errors are raised explicitly with clear messages.