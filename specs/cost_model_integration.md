# Cost Model Integration Specification

**Document Version:** 1.0
**Created:** 2025-01-05
**Status:** Draft
**Author:** Trading Tools Team

---

## Executive Summary

This specification outlines the integration of market microstructure models (spread analysis and market impact estimation) into the `PortfolioBacktest` engine. The integration will enable realistic transaction cost modeling in backtests, replacing the current fixed-cost approach with dynamic, order-size-aware cost estimation.

**Current State:**
- Fixed transaction cost (basis points parameter)
- No differentiation by order size or liquidity
- Spread and impact models exist but unused

**Proposed State:**
- Pluggable cost model architecture
- Tiered spread pricing (size-dependent)
- Market impact estimation (Kyle's lambda, order book depth)
- Futures funding rate support
- Backward compatible with existing backtests

**Expected Outcomes:**
- More accurate backtest cost estimates (±50% improvement vs fixed cost)
- Better portfolio sizing decisions
- Realistic capacity estimation
- Foundation for execution algorithm simulation

---

## 1. Background & Motivation

### Work Completed

#### Phase 1: Portfolio Metrics Enhancement ✅
- Added 20+ transaction cost metrics
- Gross vs net performance attribution
- Cost efficiency analysis
- **Status:** Complete (November 2024)
- **Reference:** `specs/portfolio_metrics_enhancement.md`, `docs/portfolio_metrics_phase1_summary.md`

#### Market Microstructure Research ✅
- Comprehensive cost modeling research (3 documents, 2,356 lines)
- Models: Kyle's lambda, Almgren-Chriss, order book depth
- Spread estimation from trade executions
- **Status:** Complete (November 2024)
- **References:**
  - `docs/market_impact_and_slippage.md` (890 lines)
  - `docs/rebalancing_strategies.md` (900 lines)
  - `docs/spot_vs_margin_shorting.md` (566 lines)

#### Market Data Module Implementation ✅
- `src/tools/market_data/spread_analyzer.py` - Bid-ask spread analysis
- `src/tools/market_data/impact_estimator.py` - Market impact models
- Calibrated on 500K real Binance trades
- Validated against live order book data
- **Status:** Complete (November 2024)
- **Reference:** `examples/14_trade_level_impact_and_spread.ipynb`, `examples/SPREAD_COMPARISON_FINDINGS.md`

### The Gap

**Models are built and validated but not integrated into the backtest engine.**

Currently, `PortfolioBacktest` uses a fixed `transaction_cost_bps` parameter that:
- Doesn't scale with order size
- Ignores market liquidity
- Can't model spread vs impact breakdown
- Lacks futures funding rate support

This creates a **70-200% cost estimation error** for large orders based on validation against live executions.

---

## 2. Goals

### Primary Goals

1. **Realistic Cost Modeling**
   - Replace fixed costs with dynamic, order-size-aware models
   - Separate spread costs from market impact
   - Achieve ±10% accuracy vs live execution costs

2. **Configurable Architecture**
   - Pluggable cost model interface
   - Asset-specific calibration (BTC vs altcoins)
   - Venue-specific parameters (Binance vs other exchanges)
   - Order type awareness (market vs limit)

3. **Backward Compatibility**
   - Existing backtests work unchanged
   - Opt-in for new cost models
   - Migration path for legacy code

4. **Foundation for Advanced Features**
   - Execution algorithm simulation (VWAP/TWAP)
   - Order book simulation
   - Optimal execution (Almgren-Chriss)
   - Real-time cost monitoring

### Secondary Goals

5. **Performance**
   - <5% backtest slowdown with cost models
   - Batch cost calculation for efficiency

6. **Observability**
   - Detailed cost breakdown in results
   - Cost attribution by component (spread/impact/funding)
   - Diagnostic logging for debugging

---

## 3. Architecture Design

### Current Architecture

```
PortfolioBacktest
├─ rebalancing_freq: str
├─ transaction_cost_bps: float  ← FIXED COST
├─ initial_capital: float
│
└─ backtest(weights, prices) → results
    ├─ For each rebalance:
    │   ├─ Calculate target positions
    │   ├─ Calculate turnover
    │   └─ Apply: cost = turnover × transaction_cost_bps  ← SIMPLE
    └─ Return results DataFrame
```

**Limitations:**
- Single cost parameter for all orders
- No consideration of order size relative to liquidity
- No spread vs impact decomposition

### Proposed Architecture

```
PortfolioBacktest
├─ rebalancing_freq: str
├─ cost_model: CostModel  ← PLUGGABLE
├─ initial_capital: float
│
└─ backtest(weights, prices, volumes) → results
    ├─ For each rebalance:
    │   ├─ Calculate target positions
    │   ├─ Calculate order sizes
    │   ├─ cost_model.estimate_cost(orders, market_state)  ← DYNAMIC
    │   │   ├─ Spread component
    │   │   ├─ Impact component
    │   │   └─ Funding component (futures)
    │   └─ Apply costs
    └─ Return results with cost breakdown
```

### Cost Model Interface

```python
from abc import ABC, abstractmethod
from typing import Dict, List
import polars as pl

class CostModel(ABC):
    """
    Abstract base class for transaction cost models.

    All cost models must implement estimate_cost() which returns
    costs in basis points for a set of orders.
    """

    @abstractmethod
    def estimate_cost(
        self,
        orders: List[Dict],  # [{symbol, size_usd, side}, ...]
        market_state: Dict,   # {daily_volumes, prices, volatility, ...}
        timestamp: datetime,  # Execution timestamp
    ) -> Dict[str, float]:
        """
        Estimate transaction costs for a set of orders.

        Args:
            orders: List of order dictionaries
                - symbol: str (e.g., 'BTCUSDT')
                - size_usd: float (order size in USD)
                - side: str ('buy' or 'sell')

            market_state: Market data dictionary
                - daily_volumes: Dict[str, float] (symbol -> volume)
                - prices: Dict[str, float] (symbol -> price)
                - volatility: Dict[str, float] (optional)
                - spreads: Dict[str, float] (optional, for validation)

            timestamp: Execution timestamp (for time-of-day effects)

        Returns:
            Dictionary with cost breakdown:
                - total_cost_bps: float (total one-way cost in bps)
                - spread_cost_bps: float (bid-ask spread component)
                - impact_cost_bps: float (market impact component)
                - funding_cost_bps: float (futures funding, if applicable)
                - per_order_costs: Dict[str, float] (costs by symbol)
        """
        pass

    def get_config(self) -> Dict:
        """Return model configuration for logging/debugging."""
        return {"model_type": self.__class__.__name__}
```

---

## 4. Implementation Phases

### Phase 1: Basic Integration (Week 1)

**Goal:** Create cost model infrastructure and integrate into backtest

**Tasks:**
1. Create `CostModel` abstract base class
2. Implement `FixedCostModel` (baseline, same as current)
3. Implement `TieredSpreadModel` (size-dependent spread)
4. Update `PortfolioBacktest.backtest()` to use cost models
5. Add `volumes` parameter to backtest
6. Update tests to verify backward compatibility

**Deliverables:**
- `src/tools/factors/portfolio/cost_models/base.py` - CostModel ABC
- `src/tools/factors/portfolio/cost_models/fixed.py` - FixedCostModel
- `src/tools/factors/portfolio/cost_models/tiered.py` - TieredSpreadModel
- Updated `src/tools/factors/portfolio/backtest.py`
- 10+ new tests

**Example:**
```python
from tools.factors.portfolio.cost_models import TieredSpreadModel

# Create cost model
cost_model = TieredSpreadModel(
    small_order_spread_bps=0.5,   # <1% daily volume
    medium_order_spread_bps=2.5,  # 1-10% daily volume
    large_order_spread_bps=9.0,   # >10% daily volume
)

# Use in backtest
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,  # Instead of transaction_cost_bps
    initial_capital=100_000,
)

results = backtest.backtest(
    weights=weight_matrix,
    prices=price_matrix,
    volumes=volume_matrix,  # NEW: needed for tiered model
)
```

### Phase 2: Market Impact Models (Week 2)

**Goal:** Add market impact estimation using Kyle's lambda

**Tasks:**
1. Create `KyleLambdaCostModel`
2. Integrate `ImpactEstimator` from `market_data/`
3. Add calibration utilities (fit lambda from historical data)
4. Implement volume participation rate (VPR) checks
5. Add impact cost breakdown to results
6. Create validation notebook comparing to manual calculations

**Deliverables:**
- `src/tools/factors/portfolio/cost_models/kyle.py` - KyleLambdaCostModel
- `src/tools/factors/portfolio/cost_models/calibration.py` - Utilities
- `examples/15_cost_model_validation.ipynb` - Validation
- Updated documentation

**Formula:**
```python
# Total cost = spread + impact
spread_cost = get_spread(order_size, daily_volume)  # From tiered model
impact_cost = lambda_param * sqrt(order_size / daily_volume) * 10000  # Kyle
total_cost = spread_cost + impact_cost
```

**Example:**
```python
from tools.factors.portfolio.cost_models import KyleLambdaCostModel

# Calibrate lambda from historical trades
lambda_params = {
    'BTCUSDT': 0.00032,  # From notebook 14 calibration
    'ETHUSDT': 0.00045,
}

cost_model = KyleLambdaCostModel(
    lambda_params=lambda_params,
    base_spread_bps=0.5,  # Minimum spread (for limit orders)
)

backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)
```

### Phase 3: Futures Costs (Days 11-13)

**Goal:** Add funding rate modeling for futures trading

**Tasks:**
1. Create `FuturesCostModel`
2. Add funding rate data loading
3. Model 8-hour funding periods
4. Add margin requirement tracking
5. Implement liquidation price calculation
6. Add futures-specific metrics to results

**Deliverables:**
- `src/tools/factors/portfolio/cost_models/futures.py` - FuturesCostModel
- Funding rate utilities
- Margin tracking
- Updated backtest to support futures

**Formula:**
```python
# Futures total cost = spread + impact + funding
spread_cost = ...  # Same as spot
impact_cost = ...  # Same as spot
funding_cost = funding_rate * holding_period_hours / 8 * 10000  # bps
total_cost = spread_cost + impact_cost + funding_cost
```

**Example:**
```python
from tools.factors.portfolio.cost_models import FuturesCostModel

cost_model = FuturesCostModel(
    lambda_params={'BTCUSDT': 0.00032},
    funding_rate_annual=0.05,  # 5% APY (varies by market)
    margin_requirement=0.1,     # 10x leverage
)
```

### Phase 4: Advanced Models (Week 3)

**Goal:** Implement sophisticated cost models for research

**Tasks:**
1. Create `AlmgrenChrissCostModel` (optimal execution)
2. Implement `OrderBookSimulationModel` (walk through levels)
3. Add time-of-day adjustments (spreads widen off-hours)
4. Add volatility-based spread scaling
5. Create model comparison notebook
6. Performance benchmarking

**Deliverables:**
- `src/tools/factors/portfolio/cost_models/almgren_chriss.py`
- `src/tools/factors/portfolio/cost_models/orderbook.py`
- `examples/16_cost_model_comparison.ipynb`
- Performance benchmarks
- Best practices guide

**Features:**
- **Almgren-Chriss:** Separates permanent vs temporary impact, suggests optimal execution time
- **Order Book:** Simulates walking through limit order levels for realistic fills
- **Time-of-Day:** Spreads 1.5-2x wider outside normal hours
- **Volatility:** Spreads scale with realized volatility

---

## 5. Cost Model Details

### 5.1 Tiered Spread Model

**Rationale:** Spreads are relatively constant for small orders but widen for large orders due to limited liquidity.

**Implementation:**
```python
def get_spread_cost(order_size_usd: float, daily_volume_usd: float) -> float:
    """
    Tiered spread model based on order size relative to daily volume.

    Tiers from SPREAD_COMPARISON_FINDINGS.md validation:
    - Small orders: 0.5 bps (can get passive fills)
    - Medium orders: 2.5 bps (median effective spread)
    - Large orders: 9.0 bps (p95 effective spread)
    """
    vpr = order_size_usd / daily_volume_usd  # Volume participation rate

    if vpr < 0.01:  # <1% of daily volume
        return 0.5  # Small order - passive fills likely
    elif vpr < 0.10:  # 1-10% of daily volume
        return 2.5  # Medium order - median effective spread
    else:  # >10% of daily volume
        return 9.0  # Large order - aggressive execution needed
```

**Asset-Specific Adjustments:**
```python
# BTC/ETH (major pairs)
spread_multiplier = 1.0

# Mid-cap alts
spread_multiplier = 2.0  # 2x spreads

# Small-cap alts
spread_multiplier = 5.0  # 5x spreads
```

### 5.2 Kyle's Lambda Impact Model

**Formula:**
```
Impact (bps) = λ × √(Order_Size / Daily_Volume) × 10000
```

**Calibration (from notebook 14):**
```python
# Calibrated lambda parameters from 500K trades
LAMBDA_PARAMS = {
    'BTCUSDT': 0.000320,  # R² = 0.15
    'ETHUSDT': 0.000450,  # R² = 0.12
}

# For other assets, scale by market cap / liquidity
# λ_asset = λ_BTC × (Volume_BTC / Volume_asset)^0.5
```

**Characteristics:**
- Square-root relationship: doubling order size increases impact by √2 (41%)
- Volume-normalized: Same % of daily volume → same % impact
- Empirically validated: R² ~0.15 (modest but significant)

### 5.3 VPR Limits

**Volume Participation Rate (VPR) = (Order_Size / Execution_Time) / (Daily_Volume / 24 hours)**

**Limits:**
- VPR < 1%: Passive (minimal impact) ✅
- VPR < 5%: Low (modest impact) ✅
- VPR < 10%: Moderate (use VWAP/TWAP) ⚠️
- VPR < 20%: Aggressive (significant impact) ⚠️
- VPR > 20%: Very Aggressive (prohibitive impact) ❌

**Implementation:**
```python
def check_vpr(order_size: float, daily_volume: float, execution_time_hours: float = 1.0):
    """Warn if VPR exceeds safe limits."""
    vpr = (order_size / execution_time_hours) / (daily_volume / 24)

    if vpr > 0.20:
        raise ValueError(f"VPR {vpr:.1%} too aggressive. Split order or extend execution time.")
    elif vpr > 0.10:
        warnings.warn(f"VPR {vpr:.1%} is aggressive. Consider VWAP/TWAP execution.")
```

### 5.4 Futures Funding Costs

**Funding Rate Formula:**
```
Funding_Cost (bps) = Funding_Rate × (Position_Hours / 8) × 10000
```

**Example:**
- Funding rate: 0.01% per 8 hours (Binance typical)
- Hold position 24 hours → 3 funding periods
- Cost: 0.01% × 3 = 0.03% = 3 bps

**Implementation:**
```python
def get_funding_cost(
    position_size_usd: float,
    funding_rate_8h: float,  # e.g., 0.0001 = 0.01%
    holding_hours: float,
) -> float:
    """Calculate futures funding cost."""
    num_periods = holding_hours / 8
    return funding_rate_8h * num_periods * 10000  # Convert to bps
```

**Typical Ranges:**
- BTC perpetuals: -0.05% to +0.05% per 8h (-5 to +5 bps)
- Volatile markets: Can spike to ±0.5% (±50 bps)

---

## 6. API Design

### 6.1 Basic Usage (Fixed Cost - Backward Compatible)

```python
from tools.factors.portfolio import PortfolioBacktest

# Old way (still works)
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    transaction_cost_bps=5.0,  # Fixed 5 bps
    initial_capital=100_000,
)

results = backtest.backtest(weights, prices)
```

### 6.2 Tiered Spread Model

```python
from tools.factors.portfolio import PortfolioBacktest
from tools.factors.portfolio.cost_models import TieredSpreadModel

# New way (tiered spreads)
cost_model = TieredSpreadModel(
    small_order_spread_bps=0.5,
    medium_order_spread_bps=2.5,
    large_order_spread_bps=9.0,
)

backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)

results = backtest.backtest(
    weights=weight_matrix,
    prices=price_matrix,
    volumes=volume_matrix,  # Required for tiered model
)

# Access cost breakdown
print(results['cost_breakdown'])
# {'spread_cost_bps': 2.5, 'impact_cost_bps': 0.0, ...}
```

### 6.3 Kyle's Lambda Impact Model

```python
from tools.factors.portfolio.cost_models import KyleLambdaCostModel

# Calibrate or use default parameters
lambda_params = {
    'BTCUSDT': 0.00032,
    'ETHUSDT': 0.00045,
}

cost_model = KyleLambdaCostModel(
    lambda_params=lambda_params,
    base_spread_bps=0.5,
    max_vpr=0.10,  # Warn if VPR > 10%
)

backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)

results = backtest.backtest(weights, prices, volumes)

# Cost breakdown now includes impact
print(results['cost_breakdown'])
# {'spread_cost_bps': 0.5, 'impact_cost_bps': 1.8, 'total_cost_bps': 2.3}
```

### 6.4 Futures with Funding

```python
from tools.factors.portfolio.cost_models import FuturesCostModel

cost_model = FuturesCostModel(
    lambda_params={'BTCUSDT': 0.00032},
    base_spread_bps=0.5,
    funding_rate_8h=0.0001,  # 0.01% per 8 hours
    margin_requirement=0.1,   # 10x leverage
)

backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)

results = backtest.backtest(weights, prices, volumes, funding_rates)

# Funding costs tracked separately
print(results['cost_breakdown'])
# {
#   'spread_cost_bps': 0.5,
#   'impact_cost_bps': 1.8,
#   'funding_cost_bps': 0.3,  # NEW
#   'total_cost_bps': 2.6
# }
```

### 6.5 Advanced: Custom Cost Model

```python
from tools.factors.portfolio.cost_models import CostModel

class MyCustomCostModel(CostModel):
    """Custom cost model with proprietary logic."""

    def estimate_cost(self, orders, market_state, timestamp):
        # Your custom logic here
        total_cost = 0.0

        for order in orders:
            # Example: size-based + time-of-day
            base_cost = 2.0  # bps

            # Scale by order size
            size_factor = order['size_usd'] / market_state['daily_volumes'][order['symbol']]
            size_cost = base_cost * (1 + size_factor * 10)

            # Time-of-day multiplier
            hour = timestamp.hour
            if hour < 8 or hour > 20:  # Off-hours
                size_cost *= 1.5

            total_cost += size_cost

        return {
            'total_cost_bps': total_cost,
            'spread_cost_bps': base_cost,
            'impact_cost_bps': total_cost - base_cost,
            'funding_cost_bps': 0.0,
            'per_order_costs': {order['symbol']: size_cost for order in orders},
        }

# Use custom model
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=MyCustomCostModel(),
    initial_capital=100_000,
)
```

---

## 7. Testing Strategy

### 7.1 Unit Tests

**Cost Model Tests:**
```python
# tests/test_cost_models.py

def test_fixed_cost_model():
    """FixedCostModel returns constant cost."""
    model = FixedCostModel(cost_bps=5.0)

    orders = [{'symbol': 'BTCUSDT', 'size_usd': 1000, 'side': 'buy'}]
    market_state = {'daily_volumes': {'BTCUSDT': 1e9}, 'prices': {'BTCUSDT': 50000}}

    result = model.estimate_cost(orders, market_state, datetime.now())

    assert result['total_cost_bps'] == 5.0
    assert result['spread_cost_bps'] == 5.0
    assert result['impact_cost_bps'] == 0.0

def test_tiered_spread_model():
    """TieredSpreadModel scales with order size."""
    model = TieredSpreadModel(
        small_order_spread_bps=0.5,
        medium_order_spread_bps=2.5,
        large_order_spread_bps=9.0,
    )

    market_state = {'daily_volumes': {'BTCUSDT': 1_000_000}, 'prices': {'BTCUSDT': 50000}}

    # Small order (<1% daily volume)
    small_order = [{'symbol': 'BTCUSDT', 'size_usd': 5_000, 'side': 'buy'}]
    result = model.estimate_cost(small_order, market_state, datetime.now())
    assert result['total_cost_bps'] == 0.5

    # Medium order (1-10% daily volume)
    medium_order = [{'symbol': 'BTCUSDT', 'size_usd': 50_000, 'side': 'buy'}]
    result = model.estimate_cost(medium_order, market_state, datetime.now())
    assert result['total_cost_bps'] == 2.5

    # Large order (>10% daily volume)
    large_order = [{'symbol': 'BTCUSDT', 'size_usd': 150_000, 'side': 'buy'}]
    result = model.estimate_cost(large_order, market_state, datetime.now())
    assert result['total_cost_bps'] == 9.0

def test_kyle_lambda_model():
    """KyleLambdaCostModel impact grows with sqrt(size)."""
    model = KyleLambdaCostModel(
        lambda_params={'BTCUSDT': 0.0003},
        base_spread_bps=0.5,
    )

    market_state = {'daily_volumes': {'BTCUSDT': 1_000_000_000}, 'prices': {'BTCUSDT': 50000}}

    # Order 1: $100k
    order1 = [{'symbol': 'BTCUSDT', 'size_usd': 100_000, 'side': 'buy'}]
    result1 = model.estimate_cost(order1, market_state, datetime.now())

    # Order 2: $400k (4x larger)
    order2 = [{'symbol': 'BTCUSDT', 'size_usd': 400_000, 'side': 'buy'}]
    result2 = model.estimate_cost(order2, market_state, datetime.now())

    # Impact should grow by sqrt(4) = 2x
    impact1 = result1['impact_cost_bps']
    impact2 = result2['impact_cost_bps']

    assert abs(impact2 / impact1 - 2.0) < 0.1  # Within 10% of 2x
```

### 7.2 Integration Tests

**Backtest Integration:**
```python
# tests/test_backtest_integration.py

def test_backtest_with_cost_model():
    """PortfolioBacktest works with cost models."""
    from tools.factors.portfolio import PortfolioBacktest
    from tools.factors.portfolio.cost_models import TieredSpreadModel

    # Setup
    cost_model = TieredSpreadModel()
    backtest = PortfolioBacktest(
        rebalancing_freq='1D',
        cost_model=cost_model,
        initial_capital=100_000,
    )

    # Run backtest
    results = backtest.backtest(weights, prices, volumes)

    # Verify cost breakdown exists
    assert 'cost_breakdown' in results
    assert 'total_cost_bps' in results['cost_breakdown']
    assert 'spread_cost_bps' in results['cost_breakdown']

    # Verify costs reduce returns
    gross_return = results['gross_return']
    net_return = results['net_return']
    assert net_return < gross_return

def test_backward_compatibility():
    """Old backtest code still works."""
    backtest = PortfolioBacktest(
        rebalancing_freq='1D',
        transaction_cost_bps=5.0,  # Old parameter
        initial_capital=100_000,
    )

    # Should work without volumes
    results = backtest.backtest(weights, prices)

    # Should produce same results as before
    assert 'net_return' in results
    assert results['transaction_costs'] > 0
```

### 7.3 Validation Tests

**Real Execution Validation:**
```python
# tests/test_validation.py

def test_cost_model_accuracy():
    """Compare model estimates to real execution logs."""
    # Load real execution data
    real_executions = load_execution_logs('2024-11-01', '2024-11-30')

    # Setup cost model
    model = KyleLambdaCostModel(lambda_params={'BTCUSDT': 0.00032})

    errors = []
    for execution in real_executions:
        # Estimate cost
        estimated_cost = model.estimate_cost(
            orders=[execution['order']],
            market_state=execution['market_state'],
            timestamp=execution['timestamp'],
        )['total_cost_bps']

        # Compare to actual
        actual_cost = execution['actual_cost_bps']
        error = abs(estimated_cost - actual_cost) / actual_cost
        errors.append(error)

    # Model should be accurate within 10% on average
    mean_error = np.mean(errors)
    assert mean_error < 0.10, f"Mean error {mean_error:.1%} exceeds 10%"
```

### 7.4 Performance Benchmarks

**Goal:** <5% slowdown with cost models

```python
# tests/test_performance.py

def benchmark_cost_models():
    """Benchmark backtest performance with different cost models."""
    import time

    # Setup
    weights = generate_weights(num_assets=20, num_periods=1000)
    prices = generate_prices(num_assets=20, num_periods=1000)
    volumes = generate_volumes(num_assets=20, num_periods=1000)

    # Baseline: Fixed cost
    start = time.time()
    backtest_fixed = PortfolioBacktest(rebalancing_freq='1D', transaction_cost_bps=5.0)
    results_fixed = backtest_fixed.backtest(weights, prices)
    time_fixed = time.time() - start

    # Tiered model
    start = time.time()
    backtest_tiered = PortfolioBacktest(rebalancing_freq='1D', cost_model=TieredSpreadModel())
    results_tiered = backtest_tiered.backtest(weights, prices, volumes)
    time_tiered = time.time() - start

    # Kyle model
    start = time.time()
    backtest_kyle = PortfolioBacktest(rebalancing_freq='1D', cost_model=KyleLambdaCostModel(...))
    results_kyle = backtest_kyle.backtest(weights, prices, volumes)
    time_kyle = time.time() - start

    # Verify performance
    assert time_tiered / time_fixed < 1.05, "Tiered model >5% slower"
    assert time_kyle / time_fixed < 1.10, "Kyle model >10% slower"
```

---

## 8. Migration & Backward Compatibility

### 8.1 Backward Compatibility Guarantee

**All existing backtest code will work unchanged.**

```python
# This still works (converts transaction_cost_bps to FixedCostModel internally)
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    transaction_cost_bps=5.0,
    initial_capital=100_000,
)

results = backtest.backtest(weights, prices)  # No volumes needed
```

**Implementation:**
```python
class PortfolioBacktest:
    def __init__(
        self,
        rebalancing_freq: str,
        transaction_cost_bps: Optional[float] = None,  # Legacy parameter
        cost_model: Optional[CostModel] = None,        # New parameter
        initial_capital: float = 100_000,
    ):
        # Backward compatibility: convert transaction_cost_bps to FixedCostModel
        if cost_model is None:
            if transaction_cost_bps is not None:
                self.cost_model = FixedCostModel(cost_bps=transaction_cost_bps)
            else:
                self.cost_model = FixedCostModel(cost_bps=0.0)  # No costs
        else:
            self.cost_model = cost_model
```

### 8.2 Migration Guide

**Step 1: Update imports**
```python
# Old
from tools.factors.portfolio import PortfolioBacktest

# New (add cost models)
from tools.factors.portfolio import PortfolioBacktest
from tools.factors.portfolio.cost_models import TieredSpreadModel, KyleLambdaCostModel
```

**Step 2: Choose a cost model**
```python
# Old
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    transaction_cost_bps=5.0,  # ← Remove this
    initial_capital=100_000,
)

# New
cost_model = TieredSpreadModel()  # or KyleLambdaCostModel()
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,  # ← Add this
    initial_capital=100_000,
)
```

**Step 3: Add volume data (if using tiered/Kyle models)**
```python
# Old
results = backtest.backtest(
    weights=weight_matrix,
    prices=price_matrix,
)

# New
results = backtest.backtest(
    weights=weight_matrix,
    prices=price_matrix,
    volumes=volume_matrix,  # ← Add this (required for dynamic models)
)
```

**Step 4: Access cost breakdown (optional)**
```python
# New feature: detailed cost attribution
cost_breakdown = results['cost_breakdown']
print(f"Spread cost: {cost_breakdown['spread_cost_bps']:.2f} bps")
print(f"Impact cost: {cost_breakdown['impact_cost_bps']:.2f} bps")
print(f"Total cost: {cost_breakdown['total_cost_bps']:.2f} bps")
```

### 8.3 Deprecation Timeline

**Phase 1 (Immediate):** `transaction_cost_bps` still works, no warnings
**Phase 2 (3 months):** Deprecation warning added
**Phase 3 (6 months):** Parameter marked as deprecated in docs
**Phase 4 (12 months):** Parameter removed (major version bump)

---

## 9. References

### Research Documents

1. **market_impact_and_slippage.md** (890 lines)
   - Kyle's lambda model
   - Almgren-Chriss model
   - Order book depth model
   - Calibration techniques

2. **rebalancing_strategies.md** (900 lines)
   - Frequency optimization
   - Signal persistence analysis
   - Threshold-based rebalancing
   - Cost-benefit tradeoffs

3. **spot_vs_margin_shorting.md** (566 lines)
   - Spot vs futures trading
   - Margin requirements
   - Funding rate mechanics
   - Liquidation risks

4. **SPREAD_COMPARISON_FINDINGS.md**
   - Live vs historical spread validation
   - Tiered spread model justification
   - Asset-specific spread estimates
   - Time-of-day effects

### Notebooks

5. **examples/13_spread_and_impact_analysis.ipynb**
   - Initial impact analysis (flawed bar-level method)
   - Volume metrics
   - Portfolio-level impact

6. **examples/14_trade_level_impact_and_spread.ipynb**
   - Corrected trade-level impact calibration
   - Effective spread estimation
   - Method comparison (flawed vs correct)
   - Kyle's lambda calibration from 500K trades

7. **examples/compare_live_spreads.py**
   - Real-time Binance spread fetching
   - Live vs historical comparison
   - Validation of effective spread estimates

### Specifications

8. **specs/portfolio_metrics_enhancement.md**
   - Multi-phase enhancement plan
   - Phase 1: Transaction costs ✅ Complete
   - Phase 2-4: Planned

9. **docs/portfolio_metrics_phase1_summary.md**
   - Phase 1 completion summary
   - What was built
   - Lessons learned

### Academic References

10. Kyle, A. S. (1985). "Continuous Auctions and Insider Trading"
11. Almgren, R., & Chriss, N. (2001). "Optimal Execution of Portfolio Transactions"
12. Gatheral, J. (2010). "No-Dynamic-Arbitrage and Market Impact"
13. Bouchaud, J. P., et al. (2009). "How Markets Slowly Digest Changes in Supply and Demand"

---

## 10. Timeline & Milestones

### Week 1: Phase 1 - Basic Integration
- **Day 1-2:** Create CostModel interface, FixedCostModel, TieredSpreadModel
- **Day 3-4:** Update PortfolioBacktest to use cost models
- **Day 5:** Testing, backward compatibility validation

**Milestone:** Backtests can use tiered spread model

### Week 2: Phase 2 - Market Impact
- **Day 6-7:** Implement KyleLambdaCostModel
- **Day 8-9:** Calibration utilities, VPR limits
- **Day 10:** Validation notebook, documentation

**Milestone:** Backtests include market impact costs

### Days 11-13: Phase 3 - Futures
- **Day 11:** Implement FuturesCostModel
- **Day 12:** Funding rate data, margin tracking
- **Day 13:** Testing, examples

**Milestone:** Futures backtests with funding costs

### Week 3: Phase 4 - Advanced
- **Day 14-15:** AlmgrenChrissCostModel, OrderBookSimulationModel
- **Day 16-17:** Time-of-day, volatility adjustments
- **Day 18:** Comparison notebook, benchmarks, best practices

**Milestone:** Full suite of cost models ready for research

### Total Duration: 3-4 weeks

---

## 11. Success Criteria

### Quantitative Metrics

1. **Accuracy:** Cost estimates within ±10% of real executions
2. **Performance:** <5% backtest slowdown with cost models
3. **Coverage:** 95%+ test coverage for cost model code
4. **Backward Compatibility:** 100% of existing tests pass

### Qualitative Goals

5. **Ease of Use:** Migrating a backtest takes <5 minutes
6. **Flexibility:** Easy to add custom cost models
7. **Observability:** Clear cost breakdown in results
8. **Documentation:** Comprehensive examples and guides

### Validation

9. **Live Validation:** Compare model to live executions (weekly)
10. **Historical Validation:** Backtest vs realized costs (monthly)
11. **Edge Cases:** Test extreme scenarios (low liquidity, high volatility)

---

## Appendix A: Example Cost Estimates

### BTC Example (from notebook 14 calibration)

**Parameters:**
- Daily volume: $30B
- Kyle's lambda: 0.00032
- Base spread: 0.5 bps

**Cost Estimates:**

| Order Size | % Daily Vol | Spread (bps) | Impact (bps) | Total (bps) | $ Cost (1-way) |
|------------|-------------|--------------|--------------|-------------|----------------|
| $1,000     | 0.000003%   | 0.5          | 0.00         | 0.5         | $0.05          |
| $10,000    | 0.00003%    | 0.5          | 0.02         | 0.52        | $0.52          |
| $100,000   | 0.0003%     | 0.5          | 0.18         | 0.68        | $6.80          |
| $500,000   | 0.0017%     | 2.5          | 0.41         | 2.91        | $145.50        |
| $1,000,000 | 0.0033%     | 2.5          | 0.58         | 3.08        | $308.00        |
| $5,000,000 | 0.017%      | 9.0          | 1.30         | 10.30       | $5,150.00      |

**Key Insight:** Small orders pay mostly spread, large orders pay mostly impact.

### ETH Example

**Parameters:**
- Daily volume: $15B
- Kyle's lambda: 0.00045
- Base spread: 1.0 bps

| Order Size | % Daily Vol | Spread (bps) | Impact (bps) | Total (bps) | $ Cost (1-way) |
|------------|-------------|--------------|--------------|-------------|----------------|
| $1,000     | 0.000007%   | 1.0          | 0.00         | 1.0         | $0.10          |
| $10,000    | 0.00007%    | 1.0          | 0.04         | 1.04        | $1.04          |
| $100,000   | 0.0007%     | 1.0          | 0.37         | 1.37        | $13.70         |
| $500,000   | 0.0033%     | 2.5          | 0.82         | 3.32        | $166.00        |
| $1,000,000 | 0.0067%     | 2.5          | 1.16         | 3.66        | $366.00        |

---

## Appendix B: Cost Model Selection Guide

### When to Use Each Model

**FixedCostModel:**
- ✅ Simple baseline for quick analysis
- ✅ Conservative estimates (set high fixed cost)
- ✅ No volume data available
- ❌ Inaccurate for large orders
- ❌ Doesn't capture liquidity differences

**TieredSpreadModel:**
- ✅ Better than fixed for varying order sizes
- ✅ Simple to understand and explain
- ✅ Requires only volume data
- ⚠️ Doesn't model impact (assumes instant execution)
- ❌ Less accurate for very large orders

**KyleLambdaCostModel:**
- ✅ Most accurate for typical orders
- ✅ Captures sqrt(size) relationship
- ✅ Validated on real data
- ⚠️ Requires calibrated lambda parameters
- ⚠️ Assumes continuous trading (not discrete rebalancing)

**FuturesCostModel:**
- ✅ Required for futures/perpetual swaps
- ✅ Includes funding costs
- ✅ Tracks margin requirements
- ⚠️ Complex configuration
- ❌ Overkill for spot trading

**AlmgrenChrissCostModel:**
- ✅ Sophisticated optimal execution analysis
- ✅ Separates permanent vs temporary impact
- ✅ Suggests execution time
- ⚠️ Complex to calibrate
- ❌ Slow (optimization required)

**OrderBookSimulationModel:**
- ✅ Most realistic (if order book data available)
- ✅ Captures actual liquidity distribution
- ⚠️ Requires detailed order book history
- ❌ Computationally expensive
- ❌ Data-intensive

### Decision Tree

```
Start
├─ Have order book history?
│  ├─ Yes → OrderBookSimulationModel (most accurate)
│  └─ No → Continue
│
├─ Trading futures?
│  ├─ Yes → FuturesCostModel
│  └─ No → Continue
│
├─ Have volume data?
│  ├─ No → FixedCostModel (conservative estimate)
│  └─ Yes → Continue
│
├─ Have calibrated lambda?
│  ├─ Yes → KyleLambdaCostModel (recommended)
│  └─ No → TieredSpreadModel (simpler alternative)
│
└─ Need optimal execution analysis?
   ├─ Yes → AlmgrenChrissCostModel (research)
   └─ No → KyleLambdaCostModel (production)
```

---

**End of Specification**

**Next Steps:**
1. Review and approve spec
2. Begin Phase 1 implementation
3. Create tracking issues for each phase
4. Set up weekly progress reviews
