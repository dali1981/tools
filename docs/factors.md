# Multi-Asset Factor Analysis

## Overview

The factors module provides tools for multi-asset factor analysis, including cross-sectional ranking, portfolio construction, and realistic backtesting with transaction costs.

## Quick Start

```python
from tools.factors import FactorPipeline, S3Loader
from tools.indicators import SMA, Momentum

# Create pipeline
pipeline = FactorPipeline(
    data_loader=S3Loader(
        table_path='s3://binance-data/warehouse/liquid_100_5m',
        symbols=['BTCUSDT', 'ETHUSDT', 'SOLUSDT'],
        start_date='2025-10-01',
        end_date='2025-10-31',
        endpoint_url='http://localhost:9000',
    ),
    indicators=[SMA(period=5), Momentum(period=10)],
    weighting_scheme='rank',
    rank_order='ascending',
    rebalancing_freq='1D',
    transaction_cost_bps=10,
)

# Run full pipeline
results = pipeline.run()

# Access results
print(results['summary'])
```

## Features

### Multi-Symbol Support
- Analyze 100+ assets simultaneously
- Automatic data loading from S3/MinIO Delta Lake
- Support for any time frequency (1m, 5m, 1h, 1d, etc.)

### Cross-Sectional Ranking
- Rank assets by factor values at each timestep
- Support for both ascending and descending ranking

### Portfolio Weighting Schemes

**Rank-based**: Normalized ranks as weights
```python
weighting_scheme='rank'
```

**Value-based**: Normalized factor values as weights
```python
weighting_scheme='value'
```

**Equal-weight**: Equal allocation across assets
```python
weighting_scheme='equal'
```

### Realistic Backtesting

- **Configurable rebalancing frequency**: Daily, weekly, monthly, etc.
- **Transaction costs**: Specified in basis points
- **Mark-to-market position tracking**: Accurate P&L calculation

### Comprehensive Metrics

The pipeline returns detailed performance metrics:

```python
{
  'total_return_pct': 15.23,
  'annualized_return_pct': 182.76,
  'sharpe_ratio': 1.85,
  'sortino_ratio': 2.31,
  'calmar_ratio': 21.68,
  'max_drawdown_pct': -8.42,
  'avg_drawdown_pct': -2.15,
  'max_drawdown_duration_days': 3.2,
  'total_transaction_cost_pct': 1.23,
  'avg_turnover_pct': 12.5,
}
```

## S3/MinIO Data Loading

The `S3Loader` supports loading data directly from Delta Lake tables:

```python
from tools.factors import S3Loader

loader = S3Loader(
    table_path='s3://bucket-name/path/to/table',
    symbols=['BTCUSDT', 'ETHUSDT'],
    start_date='2025-01-01',
    end_date='2025-01-31',
    endpoint_url='http://localhost:9000',  # MinIO endpoint
    aws_access_key_id='minioadmin',         # Optional
    aws_secret_access_key='minioadmin',     # Optional
)

# Load data
df = loader.load()
```

## Examples

See `examples/09_multi_asset_factor_backtest.ipynb` for a complete example with:
- Loading multi-asset data from S3
- Computing technical indicators
- Building factor-based portfolios
- Analyzing performance metrics
