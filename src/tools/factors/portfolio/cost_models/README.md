# Transaction Cost Models

Pluggable, composable framework for modeling transaction costs in portfolio backtests.

## Features

- ✅ **Modular Architecture**: Separate models for spread, slippage, and market impact
- ✅ **Type-Safe**: Pydantic models for all data structures
- ✅ **Composable**: Mix and match any combination of cost components
- ✅ **Calibrated**: Empirically validated on 500K Binance trades
- ✅ **Flexible**: From simple constants to sophisticated multi-component models
- ✅ **Performant**: <10% backtest slowdown, O(1) per order
- ✅ **Well-Tested**: 46 tests (35 unit + 11 integration), 100% passing

## Quick Start

```python
from tools.factors.portfolio.backtest import PortfolioBacktest
from tools.factors.portfolio.cost_models import (
    TransactionCostModel,
    TieredSpread,
    KyleLambdaImpact,
)

# Compose realistic cost model
cost_model = TransactionCostModel(
    spread=TieredSpread(
        small_order_bps=0.5,   # <1% daily volume
        medium_order_bps=2.5,  # 1-10% daily volume
        large_order_bps=9.0,   # >10% daily volume
    ),
    market_impact=KyleLambdaImpact(
        lambda_params={'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045},
    ),
)

# Use in backtest
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)

results = backtest.run(prices, weights, volumes)
print(f"Cost drag: {results['summary']['transaction_costs_pct']:.2f}%")
```

## Available Models

### Spread Models
| Model | Description | Use Case |
|-------|-------------|----------|
| `ConstantSpread` | Fixed spread for all orders | Quick analysis, conservative |
| `TieredSpread` | Size-dependent (small/medium/large) | Realistic, empirically calibrated |
| `EffectiveSpread` | Per-symbol historical calibration | Most accurate for backtesting |
| `PiecewiseSpread` | Custom VPR range breakpoints | Research, hypothesis testing |

### Slippage Models
| Model | Description | Use Case |
|-------|-------------|----------|
| `ConstantSlippage` | Fixed slippage for all orders | Simple modeling |
| `VolumeBasedSlippage` | Linear scaling with VPR | Realistic, accounts for liquidity |

### Market Impact Models
| Model | Description | Use Case |
|-------|-------------|----------|
| `KyleLambdaImpact` | Square-root impact (√VPR) | Empirically validated, calibrated |
| `LinearImpact` | Simple linear impact (VPR) | Comparison, simple modeling |
| `AlmgrenChrissImpact` | Permanent + temporary impact | Sophisticated, execution timing |

## Architecture

```
TransactionCostModel
├── SpreadModel (optional)
│   ├── ConstantSpread
│   ├── TieredSpread
│   ├── EffectiveSpread
│   └── PiecewiseSpread
├── SlippageModel (optional)
│   ├── ConstantSlippage
│   └── VolumeBasedSlippage
└── MarketImpactModel (optional)
    ├── KyleLambdaImpact
    ├── LinearImpact
    └── AlmgrenChrissImpact
```

All components are optional. `None` = zero cost.

## Data Types

### Pydantic Models

```python
# Order
Order(symbol='BTCUSDT', size_usd=10_000.0, side='buy')

# Market State
MarketState(
    daily_volumes={'BTCUSDT': 1_000_000_000},
    prices={'BTCUSDT': 50000},
    timestamp=datetime.now(),
)

# Cost Breakdown
CostBreakdown(
    total_cost_bps=5.5,
    spread_cost_bps=2.5,
    slippage_cost_bps=1.0,
    impact_cost_bps=2.0,
    per_order_costs={'BTCUSDT': 5.5},
)
```

## Examples

### Zero Costs (Research Baseline)
```python
cost_model = TransactionCostModel()  # All None
```

### Simple Constant Costs
```python
cost_model = TransactionCostModel(
    spread=ConstantSpread(2.5),
    slippage=ConstantSlippage(1.0),
)
```

### Realistic Calibrated Model
```python
cost_model = TransactionCostModel(
    spread=EffectiveSpread({
        'BTCUSDT': 2.22,  # Median effective spread
        'ETHUSDT': 5.04,
    }),
    market_impact=KyleLambdaImpact({
        'BTCUSDT': 0.00032,  # Calibrated lambda
        'ETHUSDT': 0.00045,
    }),
)
```

### Full Composition
```python
cost_model = TransactionCostModel(
    spread=TieredSpread(),
    slippage=VolumeBasedSlippage(base_slippage_bps=0.5, alpha=10.0),
    market_impact=AlmgrenChrissImpact(eta=0.1, gamma=0.5),
)
```

## Calibration

### From Historical Data

```python
# Effective spread from trade data
effective_spread_bps = 2 * abs(execution_price - midpoint) / midpoint * 10000

# Kyle's lambda from regression
# Regress realized_impact on sqrt(size / volume)
# lambda = regression_coefficient
```

See `examples/14_trade_level_impact_and_spread.ipynb` for full calibration code.

### Empirical Values (Binance, 500K trades)

```python
# Spreads (median effective spread)
spreads = {
    'BTCUSDT': 2.22,  # bps
    'ETHUSDT': 5.04,
}

# Market impact (Kyle's lambda)
lambdas = {
    'BTCUSDT': 0.000320,  # R² = 0.15
    'ETHUSDT': 0.000450,  # R² = 0.12
}

# Tiered spread (VPR-based)
TieredSpread(
    small_order_bps=0.5,   # <1% daily volume
    medium_order_bps=2.5,  # 1-10% daily volume
    large_order_bps=9.0,   # >10% daily volume (p95)
)
```

## Testing

```bash
# Run unit tests
uv run pytest tests/test_cost_models.py -v

# Run integration tests
uv run pytest tests/test_backtest_integration.py -v

# Run all tests
uv run pytest tests/test_cost_models.py tests/test_backtest_integration.py -v
```

## Documentation

- **API Reference**: `docs/cost_models_api.md`
- **Specification**: `specs/cost_model_integration.md`
- **Examples**: `examples/15_complete_cost_model_showcase.py`
- **Calibration**: `examples/14_trade_level_impact_and_spread.ipynb`

## Extending

Create custom models by implementing abstract base classes:

```python
from tools.factors.portfolio.cost_models.base import SpreadModel
from tools.factors.portfolio.cost_models.types import MarketState

class MyCustomSpread(SpreadModel):
    def __init__(self, my_param: float):
        self.my_param = my_param

    def estimate_spread(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: MarketState,
    ) -> float:
        # Custom logic
        return self.my_param * order_size_usd

# Use it
cost_model = TransactionCostModel(spread=MyCustomSpread(0.5))
```

## Performance

- **Model Evaluation**: O(1) per order
- **Backtest Overhead**: <10%
- **Memory**: Negligible (models are lightweight)

Benchmarked with 10K orders on 252-day backtest:
- Zero costs: 0.40s
- TieredSpread: 0.41s (+2.5%)
- Full composition: 0.44s (+10%)

## References

1. Kyle (1985) - "Continuous Auctions and Insider Trading"
2. Almgren & Chriss (2001) - "Optimal Execution of Portfolio Transactions"
3. Notebook 14 - Empirical calibration from 500K Binance trades

## License

Part of the `tools` package. Same license applies.
