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
├── factors/                # Multi-asset factor analysis
│   ├── __init__.py        # Public API
│   ├── exceptions.py      # Factor-specific errors
│   ├── pipeline.py        # End-to-end pipeline
│   ├── core/
│   │   ├── base.py       # DataLoader abstract class
│   │   └── types.py      # Weighting schemes, enums
│   ├── loaders/
│   │   └── s3_loader.py  # S3/MinIO Delta Lake loader
│   ├── transforms/
│   │   └── pivot.py      # Long ↔ Wide format conversion
│   └── portfolio/
│       ├── weights.py    # Portfolio weighting schemes
│       ├── backtest.py   # Backtesting engine
│       ├── returns.py    # Return calculation
│       └── metrics.py    # Performance metrics
└── market_data/            # Market microstructure analysis (NEW)
    ├── __init__.py        # Public API
    ├── spread_analyzer.py # Bid-ask spread analysis
    └── impact_estimator.py # Market impact estimation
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

## Market Microstructure Module

The `market_data` module provides tools for analyzing transaction costs and market impact, essential for realistic backtesting and portfolio optimization.

### Components

**SpreadAnalyzer** - Bid-ask spread analysis
- Compute spreads from order book data (bid/ask prices)
- Effective spread estimation from trade executions
- Statistical analysis: mean, median, percentiles, time-weighted average
- Rolling spread statistics over time windows
- Spread distribution analysis

**ImpactEstimator** - Market impact estimation
- Kyle's lambda calibration from historical trades
- Square-root impact model: `Impact = λ × √(Order_Size / Daily_Volume)`
- Linear impact model for comparison
- Almgren-Chriss model (permanent + temporary impact)
- Order book depth simulation
- Portfolio-level impact aggregation
- Volume participation rate (VPR) calculation

### Use Cases

1. **Realistic Backtesting**: Replace fixed transaction costs with dynamic models
2. **Portfolio Sizing**: Estimate capacity limits based on impact
3. **Execution Analysis**: Compare different execution strategies
4. **Cost Attribution**: Decompose costs into spread vs impact components

### Integration

The market_data module integrates with the portfolio backtesting engine:
- `PortfolioBacktest` can use cost models from market_data
- See `specs/cost_model_integration.md` for integration plan
- See `examples/14_trade_level_impact_and_spread.ipynb` for usage examples

### References

- Research: `docs/market_impact_and_slippage.md`
- Validation: `examples/SPREAD_COMPARISON_FINDINGS.md`
- Specification: `specs/cost_model_integration.md`