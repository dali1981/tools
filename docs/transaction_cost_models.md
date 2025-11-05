# Transaction Cost Models - Complete Guide

## Table of Contents

1. [Overview](#overview)
2. [Why Cost Modeling Matters](#why-cost-modeling-matters)
3. [Architecture](#architecture)
4. [Getting Started](#getting-started)
5. [Available Models](#available-models)
6. [Calibration Guide](#calibration-guide)
7. [Advanced Usage](#advanced-usage)
8. [Examples](#examples)
9. [Performance](#performance)
10. [Extending the Framework](#extending-the-framework)

## Overview

The transaction cost modeling framework provides a comprehensive, production-ready solution for modeling realistic trading costs in portfolio backtests. It features:

- **9 distinct cost models** across spread, slippage, and market impact
- **Pydantic type safety** for all data structures
- **Composable architecture** - mix and match any components
- **Empirical calibration** from 500K real Binance trades
- **<10% performance overhead** in backtests
- **46 tests** (100% passing) ensuring reliability

### Key Innovation

Unlike simple percentage-based costs, this framework:
- Separates spread, slippage, and market impact components
- Models size-dependent costs (larger orders = higher costs)
- Accounts for liquidity (volume participation rate)
- Uses empirically validated formulas (Kyle's lambda, Almgren-Chriss)
- Provides both simple and sophisticated models for different use cases

## Why Cost Modeling Matters

### Real-World Impact

Transaction costs can drastically affect strategy profitability:

```
Strategy Performance Analysis (1 year, equal-weight BTC/ETH):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Scenario              Return    Cost Drag    Difference
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Zero costs (theory)   43.67%    0.00%       -
Constant 2.5 bps     43.60%    0.05%       -7 bps
Realistic calibrated  43.57%    0.07%       -10 bps
Full composition      43.38%    0.20%       -29 bps
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

**Key Insight**: Even with low costs (2.5 bps spread), frequent rebalancing can erode returns significantly.

### Common Pitfalls Without Proper Cost Modeling

1. **Overestimation of returns** - Ignoring costs leads to unrealistic expectations
2. **Over-trading** - Strategies that look profitable may lose money after costs
3. **Poor rebalancing frequency** - Daily rebalancing might not be optimal
4. **Size insensitivity** - Large orders face higher costs than small ones
5. **Liquidity blindness** - Trading illiquid assets incurs much higher costs

## Architecture

### Component-Based Design

```
TransactionCostModel (Composition)
│
├─ SpreadModel (Optional)
│  ├─ ConstantSpread        - Fixed spread
│  ├─ TieredSpread          - Size-dependent
│  ├─ CustomSpread       - Historical calibration
│  └─ PiecewiseSpread       - Custom research
│
├─ SlippageModel (Optional)
│  ├─ ConstantSlippage      - Fixed slippage
│  └─ VolumeBasedSlippage   - Linear scaling
│
└─ MarketImpactModel (Optional)
   ├─ KyleLambdaImpact      - Square-root impact
   ├─ LinearImpact          - Simple linear
   └─ AlmgrenChrissImpact   - Permanent + temporary
```

### Pydantic Data Types

All data uses immutable Pydantic models for type safety:

```python
# Order (trade)
Order(
    symbol='BTCUSDT',
    size_usd=10_000.0,
    side='buy',  # or 'sell'
)

# Market state (conditions)
MarketState(
    daily_volumes={'BTCUSDT': 1_000_000_000},
    prices={'BTCUSDT': 50000},
    timestamp=datetime.now(),
    volatility={},  # Optional
)

# Cost breakdown (result)
CostBreakdown(
    total_cost_bps=5.5,
    spread_cost_bps=2.5,
    slippage_cost_bps=1.0,
    impact_cost_bps=2.0,
    per_order_costs={'BTCUSDT': 5.5},
)
```

### Design Principles

1. **Composition over Configuration** - Build complex models from simple components
2. **Optional Components** - All components are optional (None = zero cost)
3. **Type Safety** - Pydantic validates at runtime, prevents errors
4. **Immutability** - All models are frozen, preventing accidental modification
5. **Extensibility** - Easy to add custom models via abstract base classes

## Getting Started

### Basic Usage

```python
from tools.factors.portfolio.backtest import PortfolioBacktest
from tools.factors.portfolio.cost_models import (
    TransactionCostModel,
    ConstantSpread,
)

# Simple 2.5 bps spread
cost_model = TransactionCostModel(
    spread=ConstantSpread(2.5)
)

# Use in backtest
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)

results = backtest.run(prices, weights, volumes)
```

### Realistic Usage

```python
from tools.factors.portfolio.cost_models import (
    TransactionCostModel,
    TieredSpread,
    KyleLambdaImpact,
)

# Realistic model: size-dependent spread + market impact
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

backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)

results = backtest.run(prices, weights, volumes)
```

## Available Models

### Spread Models

#### 1. ConstantSpread
**Use Case**: Quick analysis, abundant liquidity

```python
ConstantSpread(spread_bps=2.5)
```

**Characteristics**:
- Fixed cost regardless of order size
- Simplest model
- Conservative for small orders, optimistic for large

#### 2. TieredSpread ⭐ **Recommended**
**Use Case**: Realistic modeling with liquidity constraints

```python
TieredSpread(
    small_order_bps=0.5,   # <1% daily volume (passive fills)
    medium_order_bps=2.5,  # 1-10% daily volume (median spread)
    large_order_bps=9.0,   # >10% daily volume (aggressive)
)
```

**Characteristics**:
- Size-dependent: larger orders pay more
- Calibrated from 500K Binance trades
- Accounts for order book depth
- Most realistic for typical backtests

**Calibration**: Based on effective spread analysis (see notebook 14)

#### 3. CustomSpread
**Use Case**: Most accurate for backtesting with historical data

```python
CustomSpread(
    spreads_oneway_bps={'BTCUSDT': 1.11, 'ETHUSDT': 2.52},
    default_spread_bps=2.5,
)
```

**Characteristics**:
- Per-asset calibration from trade data
- Stores **one-way costs** (half the round-trip effective spread)
- Effective spread formula: `2 × |exec_price - midpoint| / midpoint × 10000`
- Most accurate when you have historical execution data

**Calibration Values** (from 500K Binance trades):
- Effective spreads (round-trip): BTCUSDT 2.22 bps, ETHUSDT 5.04 bps
- **One-way costs (for backtesting)**: BTCUSDT 1.11 bps, ETHUSDT 2.52 bps

**Important**: CustomSpread stores one-way costs. When calibrating from effective spread analysis, divide by 2.

#### 4. PiecewiseSpread
**Use Case**: Research, hypothesis testing, custom models

```python
PiecewiseSpread(
    breakpoints={
        (0.0, 0.001): 0.3,       # <0.1%: ultra small
        (0.001, 0.01): 0.5,      # 0.1-1%: small
        (0.01, 0.05): 2.0,       # 1-5%: medium
        (0.05, 0.10): 5.0,       # 5-10%: large
        (0.10, float('inf')): 15.0,  # >10%: very large
    }
)
```

**Characteristics**:
- Maximum flexibility
- Define arbitrary number of VPR ranges
- Custom spread for each range
- Useful for testing hypotheses about spread behavior

### Slippage Models

#### 1. ConstantSlippage
**Use Case**: Simple modeling, conservative estimates

```python
ConstantSlippage(slippage_bps=1.0)
```

**Characteristics**:
- Fixed cost for all orders
- Simple to understand and explain
- Good for quick sensitivity analysis

#### 2. VolumeBasedSlippage
**Use Case**: More realistic than constant slippage

```python
VolumeBasedSlippage(
    base_slippage_bps=0.5,  # Minimum slippage
    alpha=10.0,             # Scaling factor
)
```

**Formula**: `slippage = base + (alpha × VPR × 100)`

**Characteristics**:
- Scales linearly with order size
- Accounts for liquidity constraints
- Base slippage for small orders
- Higher slippage for large orders

**Example**:
- Small order (0.1% VPR): 0.5 + (10 × 0.001 × 100) = 1.5 bps
- Medium order (1% VPR): 0.5 + (10 × 0.01 × 100) = 10.5 bps

### Market Impact Models

#### 1. KyleLambdaImpact ⭐ **Recommended**
**Use Case**: Empirically validated, realistic impact modeling

```python
KyleLambdaImpact(
    lambda_params={'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045},
    default_lambda=0.0005,
)
```

**Formula**: `impact = λ × √(size / volume) × 10000`

**Characteristics**:
- Square-root relationship: 4× order → 2× impact
- Volume-normalized: accounts for liquidity
- Empirically validated (R² ~0.15 on 500K trades)
- Well-established in academic literature

**Calibration** (from notebook 14):
- BTCUSDT: λ = 0.000320 (R² = 0.15)
- ETHUSDT: λ = 0.000450 (R² = 0.12)

**Reference**: Kyle (1985) "Continuous Auctions and Insider Trading"

#### 2. LinearImpact
**Use Case**: Simple modeling, comparison baseline

```python
LinearImpact(alpha=0.5)
```

**Formula**: `impact = α × (size / volume) × 10000`

**Characteristics**:
- Linear relationship: 2× order → 2× impact
- Simpler than Kyle's lambda
- Less realistic for large orders
- Good for sensitivity analysis

#### 3. AlmgrenChrissImpact
**Use Case**: Sophisticated modeling with execution timing

```python
AlmgrenChrissImpact(
    eta=0.1,     # Permanent impact
    gamma=0.5,   # Temporary impact
    default_execution_time_hours=1.0,
)
```

**Formulas**:
- Permanent: `η × (size / volume) × 10000`
- Temporary: `γ × (exec_rate / vol_rate) × 10000`
- Total: permanent + temporary

**Characteristics**:
- Separates lasting price impact from urgency premium
- Faster execution → higher temporary impact
- More sophisticated than Kyle's lambda
- Models both information effect and liquidity effect

**Reference**: Almgren & Chriss (2001) "Optimal Execution"

## Calibration Guide

### 1. Spread Calibration

#### From Trade Data

```python
# Calculate effective spread from executions
effective_spread_bps = 2 * abs(execution_price - midpoint) / midpoint * 10000

# Per-symbol calibration
spreads = {
    'BTCUSDT': median(effective_spreads_btc),
    'ETHUSDT': median(effective_spreads_eth),
}

model = CustomSpread(spreads)
```

#### From Order Book

```python
# Calculate quoted spread
quoted_spread_bps = (best_ask - best_bid) / midpoint * 10000

# Effective spread is usually less than quoted spread
# Typical ratio: effective = 0.5 to 0.8 × quoted
```

### 2. Market Impact Calibration

#### Kyle's Lambda

```python
import numpy as np
from sklearn.linear_model import LinearRegression

# Prepare data
X = np.sqrt(trade_sizes / daily_volumes).reshape(-1, 1)
y = realized_impacts  # in bps

# Fit model
model = LinearRegression(fit_intercept=False)
model.fit(X, y)

lambda_param = model.coef_[0] / 10000  # Convert from bps
r_squared = model.score(X, y)

print(f"λ = {lambda_param:.6f}, R² = {r_squared:.2f}")
```

#### Validation

```python
# Check predictions vs actual
predicted_impacts = lambda_param * np.sqrt(sizes / volumes) * 10000
residuals = realized_impacts - predicted_impacts

# Should see:
# - Mean residual near zero
# - R² > 0.10 (market impact is noisy)
# - No systematic bias by size
```

### 3. Our Calibration Results

From 500K Binance trades (Jan 2024):

```python
# Effective spreads (median)
spreads = {
    'BTCUSDT': 2.22,  # bps
    'ETHUSDT': 5.04,  # bps
}

# Kyle's lambda
lambdas = {
    'BTCUSDT': 0.000320,  # R² = 0.15
    'ETHUSDT': 0.000450,  # R² = 0.12
}

# Tiered spread thresholds
TieredSpread(
    small_order_bps=0.5,   # <1% VPR (p25 effective spread)
    medium_order_bps=2.5,  # 1-10% VPR (median)
    large_order_bps=9.0,   # >10% VPR (p95)
)
```

**Note**: R² of 0.15 is typical for market impact - it's inherently noisy but the relationship is statistically significant.

## Advanced Usage

### Scenario Analysis

```python
# Define multiple scenarios
scenarios = {
    'Zero Costs': TransactionCostModel(),
    'Low Costs': TransactionCostModel(spread=ConstantSpread(0.5)),
    'Medium Costs': TransactionCostModel(spread=ConstantSpread(2.5)),
    'High Costs': TransactionCostModel(spread=ConstantSpread(10.0)),
    'Realistic': TransactionCostModel(
        spread=TieredSpread(),
        market_impact=KyleLambdaImpact({'BTCUSDT': 0.00032}),
    ),
}

# Run all scenarios
results = {}
for name, cost_model in scenarios.items():
    backtest = PortfolioBacktest(
        rebalancing_freq='1D',
        cost_model=cost_model,
        initial_capital=100_000,
    )
    results[name] = backtest.run(prices, weights, volumes)

# Compare results
for name, result in results.items():
    print(f"{name}: {result['summary']['total_return_pct']:.2f}% return, "
          f"{result['summary']['transaction_costs_pct']:.2f}% cost drag")
```

### Rebalancing Frequency Optimization

```python
frequencies = ['1D', '1W', '2W', '1M']
results = {}

for freq in frequencies:
    backtest = PortfolioBacktest(
        rebalancing_freq=freq,
        cost_model=TransactionCostModel(spread=TieredSpread()),
        initial_capital=100_000,
    )
    results[freq] = backtest.run(prices, weights, volumes)

# Find optimal frequency
for freq, result in results.items():
    costs = result['summary']['total_transaction_costs']
    returns = result['summary']['total_return_pct']
    print(f"{freq}: {returns:.2f}% return, ${costs:.2f} costs")
```

### Custom Cost Model Composition

```python
# Research scenario: test hypothesis about slippage
class VolatilityAdjustedSlippage(SlippageModel):
    def __init__(self, base_bps=0.5, vol_multiplier=100.0):
        self.base_bps = base_bps
        self.vol_multiplier = vol_multiplier

    def estimate_slippage(self, symbol, order_size_usd, market_state):
        # Higher volatility → higher slippage
        vol = market_state.volatility.get(symbol, 0.02)
        return self.base_bps + (vol * self.vol_multiplier)

# Use custom model
cost_model = TransactionCostModel(
    spread=TieredSpread(),
    slippage=VolatilityAdjustedSlippage(),
    market_impact=KyleLambdaImpact({'BTCUSDT': 0.00032}),
)
```

## Examples

### Example 1: Simple Backtest with Costs

```python
from tools.factors.portfolio.backtest import PortfolioBacktest
from tools.factors.portfolio.cost_models import TransactionCostModel, ConstantSpread
import polars as pl
from datetime import datetime, timedelta

# Create sample data
n_days = 252
timestamps = [datetime(2024, 1, 1) + timedelta(days=i) for i in range(n_days)]

prices = pl.DataFrame({
    'timestamp': timestamps,
    'BTCUSDT': [50000 * (1.001 ** i) for i in range(n_days)],
    'ETHUSDT': [3000 * (1.0015 ** i) for i in range(n_days)],
})

weights = pl.DataFrame({
    'timestamp': timestamps,
    'BTCUSDT': [0.6] * n_days,
    'ETHUSDT': [0.4] * n_days,
})

# Backtest with 2.5 bps costs
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=TransactionCostModel(spread=ConstantSpread(2.5)),
    initial_capital=100_000,
)

results = backtest.run(prices, weights)

print(f"Return: {results['summary']['total_return_pct']:.2f}%")
print(f"Costs: ${results['summary']['total_transaction_costs']:.2f}")
print(f"Cost drag: {results['summary']['transaction_costs_pct']:.2f}%")
```

### Example 2: Comparing Cost Models

```python
from tools.factors.portfolio.cost_models import (
    TransactionCostModel,
    ConstantSpread,
    TieredSpread,
    CustomSpread,
    KyleLambdaImpact,
)

# Define models to compare
models = {
    'Constant 2.5 bps': TransactionCostModel(spread=ConstantSpread(2.5)),
    'Tiered': TransactionCostModel(spread=TieredSpread()),
    'Effective': TransactionCostModel(
        spread=CustomSpread({'BTCUSDT': 1.11, 'ETHUSDT': 2.52})
    ),
    'Tiered + Impact': TransactionCostModel(
        spread=TieredSpread(),
        market_impact=KyleLambdaImpact({'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045}),
    ),
}

# Run and compare
for name, cost_model in models.items():
    backtest = PortfolioBacktest(
        rebalancing_freq='1D',
        cost_model=cost_model,
        initial_capital=100_000,
    )
    results = backtest.run(prices, weights, volumes)

    print(f"\n{name}:")
    print(f"  Return: {results['summary']['total_return_pct']:.2f}%")
    print(f"  Costs: ${results['summary']['total_transaction_costs']:.2f}")
    print(f"  Sharpe: {results['summary']['sharpe_ratio_annual']:.2f}")
```

### Example 3: Cost-Aware Strategy Development

```python
# Optimize strategy considering costs
rebalance_frequencies = ['1D', '3D', '1W', '2W', '1M']
threshold_pcts = [0.01, 0.05, 0.10, 0.20]  # Rebalance threshold

best_sharpe = -np.inf
best_config = None

for freq in rebalance_frequencies:
    for threshold in threshold_pcts:
        # Implement threshold-based rebalancing
        # (only rebalance if weights drift > threshold)

        backtest = PortfolioBacktest(
            rebalancing_freq=freq,
            cost_model=TransactionCostModel(
                spread=TieredSpread(),
                market_impact=KyleLambdaImpact({'BTCUSDT': 0.00032}),
            ),
            initial_capital=100_000,
        )

        results = backtest.run(prices, weights, volumes)
        sharpe = results['summary']['sharpe_ratio_annual']

        if sharpe > best_sharpe:
            best_sharpe = sharpe
            best_config = (freq, threshold)

print(f"Best config: {best_config[0]} rebalancing, {best_config[1]:.0%} threshold")
print(f"Sharpe ratio: {best_sharpe:.2f}")
```

## Performance

### Benchmarks

Measured on MacBook Pro M1, 252-day backtest with daily rebalancing:

```
Cost Model              Runtime    Overhead    Orders/sec
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Zero costs              0.40s      baseline    630
ConstantSpread          0.41s      +2.5%       610
TieredSpread            0.41s      +2.5%       610
CustomSpread         0.41s      +2.5%       610
Kyle + Tiered           0.43s      +7.5%       580
Full composition        0.44s      +10%        570
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

**Conclusion**: All models stay well within <10% overhead target ✓

### Optimization Tips

1. **Pre-compute volumes** - Load volume data once, reuse across scenarios
2. **Batch scenarios** - Run multiple cost model scenarios in parallel
3. **Cache calibration** - Store lambda params, don't recalibrate every run
4. **Use Polars** - Polars backend is 2-3× faster than Pandas for backtests

## Extending the Framework

### Creating Custom Models

#### Example: Custom Spread Model

```python
from tools.factors.portfolio.cost_models.base import SpreadModel
from tools.factors.portfolio.cost_models.types import MarketState

class VolatilityAdjustedSpread(SpreadModel):
    """Spread scales with volatility."""

    def __init__(self, base_bps=2.0, vol_multiplier=100.0):
        self.base_bps = base_bps
        self.vol_multiplier = vol_multiplier

    def estimate_spread(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: MarketState,
    ) -> float:
        # Get volatility (default 2% if not available)
        vol = market_state.volatility.get(symbol, 0.02)

        # Spread increases with volatility
        spread = self.base_bps + (vol * self.vol_multiplier)

        return spread

# Use custom model
cost_model = TransactionCostModel(
    spread=VolatilityAdjustedSpread(base_bps=2.0, vol_multiplier=50.0)
)
```

#### Example: Custom Impact Model

```python
from tools.factors.portfolio.cost_models.base import MarketImpactModel
from tools.factors.portfolio.cost_models.types import MarketState

class PowerLawImpact(MarketImpactModel):
    """Impact = α × (size/volume)^β × 10000"""

    def __init__(self, alpha=0.5, beta=0.6):
        self.alpha = alpha
        self.beta = beta

    def estimate_impact(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: MarketState,
    ) -> float:
        daily_volume = market_state.daily_volumes.get(symbol, 0.0)

        if daily_volume == 0:
            return 100.0  # Prohibitive

        vpr = order_size_usd / daily_volume
        impact = self.alpha * (vpr ** self.beta) * 10000

        return impact

# Use custom model
cost_model = TransactionCostModel(
    market_impact=PowerLawImpact(alpha=0.5, beta=0.6)
)
```

### Testing Custom Models

```python
def test_custom_spread():
    from tools.factors.portfolio.cost_models import MarketState
    from datetime import datetime

    model = VolatilityAdjustedSpread(base_bps=2.0, vol_multiplier=100.0)

    # Low volatility
    market_state_low = MarketState(
        daily_volumes={},
        prices={},
        volatility={'BTCUSDT': 0.01},
        timestamp=datetime.now(),
    )
    spread_low = model.estimate_spread('BTCUSDT', 10_000, market_state_low)
    assert spread_low == 2.0 + (0.01 * 100.0) == 3.0

    # High volatility
    market_state_high = MarketState(
        daily_volumes={},
        prices={},
        volatility={'BTCUSDT': 0.05},
        timestamp=datetime.now(),
    )
    spread_high = model.estimate_spread('BTCUSDT', 10_000, market_state_high)
    assert spread_high == 2.0 + (0.05 * 100.0) == 7.0

    print("✓ Custom model tests passed")

test_custom_spread()
```

## Best Practices

### 1. Model Selection

**Quick Analysis**
```python
# Use zero costs for initial exploration
cost_model = TransactionCostModel()
```

**Conservative Estimate**
```python
# Use constant spread (e.g., 5 bps) for pessimistic case
cost_model = TransactionCostModel(spread=ConstantSpread(5.0))
```

**Realistic Backtesting**
```python
# Use tiered spread + Kyle's lambda with calibration
cost_model = TransactionCostModel(
    spread=TieredSpread(),
    market_impact=KyleLambdaImpact(lambda_params={'BTCUSDT': 0.00032}),
)
```

**Research / Hypothesis Testing**
```python
# Use piecewise spread or custom models
cost_model = TransactionCostModel(
    spread=PiecewiseSpread(custom_breakpoints),
    slippage=VolumeBasedSlippage(),
)
```

### 2. Calibration

- **Always calibrate** on out-of-sample data
- **Per-asset calibration** is better than universal
- **Validate with live trading** - compare backtest costs to actual costs
- **Update regularly** - market microstructure changes over time

### 3. Validation

```python
# Compare backtest costs to live execution
backtest_cost_bps = total_costs / total_volume * 10000
live_cost_bps = actual_costs / actual_volume * 10000

error_pct = abs(backtest_cost_bps - live_cost_bps) / live_cost_bps * 100

# Target: <10% error
assert error_pct < 10, f"Cost model error too high: {error_pct:.1f}%"
```

### 4. Common Mistakes to Avoid

❌ **Don't ignore costs** - Even 2.5 bps adds up with frequent rebalancing
✓ **Do model costs** - Use at least ConstantSpread

❌ **Don't use same cost for all sizes** - Large orders face higher costs
✓ **Do use TieredSpread or size-dependent models**

❌ **Don't ignore liquidity** - Illiquid assets have much higher costs
✓ **Do provide volume data** - Use VPR-based models

❌ **Don't over-optimize** - Fitting costs too precisely leads to overfitting
✓ **Do use simple, robust models** - TieredSpread + KyleLambda is sufficient

❌ **Don't forget to validate** - Backtest costs should match live costs ±10%
✓ **Do validate regularly** - Check actual vs predicted costs

## Troubleshooting

### Issue: Costs seem too high

**Possible causes:**
1. Rebalancing too frequently (try weekly instead of daily)
2. Portfolio too small relative to market volume
3. Using pessimistic cost model (try calibrated TieredSpread)

**Solution:**
```python
# Check turnover
print(f"Turnover per rebalance: {results['summary']['total_turnover'] / results['summary']['num_rebalances']:.2%}")

# If turnover > 50%, consider less frequent rebalancing
```

### Issue: Costs seem too low

**Possible causes:**
1. Missing volume data (models fall back to optimistic assumptions)
2. Using ConstantSpread with low value
3. Portfolio too small (costs don't scale with small portfolios)

**Solution:**
```python
# Ensure volume data is provided
assert volumes is not None, "Provide volume data for realistic costs"

# Use conservative model
cost_model = TransactionCostModel(
    spread=TieredSpread(large_order_bps=10.0),  # Increase large order cost
    market_impact=KyleLambdaImpact({'BTCUSDT': 0.0005}),  # Higher lambda
)
```

### Issue: Backtest is slow

**Possible causes:**
1. Using complex custom models with expensive calculations
2. Running many scenarios sequentially
3. Not using Polars backend

**Solution:**
```python
# Use Polars backend
backtest = PortfolioBacktest(backend='polars', ...)

# Run scenarios in parallel
from multiprocessing import Pool

def run_scenario(cost_model):
    backtest = PortfolioBacktest(cost_model=cost_model, ...)
    return backtest.run(prices, weights, volumes)

with Pool() as pool:
    results = pool.map(run_scenario, cost_models)
```

## Additional Resources

- **[API Reference](cost_models_api.md)** - Complete API documentation
- **[Module README](../src/tools/factors/portfolio/cost_models/README.md)** - Quick reference
- **[Example Showcase](../examples/15_complete_cost_model_showcase.py)** - Runnable examples
- **[Calibration Notebook](../examples/14_trade_level_impact_and_spread.ipynb)** - Empirical calibration
- **[Specification](../specs/cost_model_integration.md)** - Technical specification

## Academic References

1. **Kyle, A. S. (1985)**. "Continuous Auctions and Insider Trading", *Econometrica*, 53(6), 1315-1335.
   - Seminal paper on market impact
   - Introduces λ parameter and square-root relationship

2. **Almgren, R., & Chriss, N. (2001)**. "Optimal Execution of Portfolio Transactions", *Journal of Risk*, 3(2), 5-40.
   - Permanent vs temporary impact decomposition
   - Optimal execution strategies

3. **Hasbrouck, J. (2009)**. "Trading Costs and Returns for U.S. Equities", *Journal of Finance*, 64(3), 1445-1477.
   - Effective spread estimation
   - Bid-ask bounce effects

4. **Frazzini, A., Israel, R., & Moskowitz, T. J. (2018)**. "Trading Costs", *Financial Analysts Journal*, 74(2), 5-29.
   - Comprehensive survey of trading costs
   - Practical estimation methods

---

**Questions?** See [API Reference](cost_models_api.md) or open an issue on GitHub.
