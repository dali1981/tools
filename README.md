# Trading Tools Library

A production-grade, multi-backend library for trading analytics with technical indicators, data sampling tools, and multi-asset factor analysis.

## Features

- **Multi-Backend Support**: Pandas, Polars, and PyArrow engines
- **35+ Technical Indicators**: Comprehensive collection of technical indicators
- **Data Sampling Tools**: Information-driven bars and time-based aggregation
- **Multi-Asset Factor Analysis**: Cross-sectional ranking and portfolio construction
- **Portfolio Backtesting**: Realistic backtesting with transaction costs and rebalancing
- **S3/MinIO Integration**: Load data directly from Delta Lake on S3-compatible storage
- **Type-Safe**: Full type hints throughout the codebase
- **Explicit Error Handling**: No silent failures - all errors are explicit
- **Backend-Agnostic**: Write once, run on any backend
- **Extensible**: Easy to add custom indicators and samplers

## Documentation

- **[Installation](docs/installation.md)** - Installation guide and quick start
- **[Architecture](docs/architecture.md)** - System design and principles
- **[Indicators](docs/indicators.md)** - Technical indicators and sampling tools
- **[Factors](docs/factors.md)** - Multi-asset factor analysis and backtesting

## Quick Example

```python
from tools.indicators import SMA, RSI, IndicatorExecutor
import pandas as pd

# Create sample data
df = pd.DataFrame({'close': [100, 102, 101, 103, 105, 104, 106, 108, 107, 109]})

# Compute indicators
executor = IndicatorExecutor()
result = executor.compute_multiple([SMA(period=5), RSI(period=5)], df)
print(result)
```

## License

MIT

## References

- [kedro-crypto-ind](https://github.com/...)  - Pandas-based indicator implementations
- [auto-trader](https://github.com/...) - Multi-backend architecture patterns
