# Single-Asset Strategy Implementation Plan

## Overview
Create a flexible single-asset strategy framework that allocates between cash and an asset based on:
1. Custom indicator-to-weight mapping function
2. Target risk level (volatility targeting)
3. Asset realized volatility
4. Support for long/short/cash positions (weight ∈ [-1, 1])

## Architecture

### 1. Core Components (New Modules)

**`tools/strategies/single_asset.py`**
- `SingleAssetStrategy(Strategy)`: Base class for one-asset strategies
  - Constructor params: `symbol`, `indicator_provider`, `signal_mapper` (callable)
  - `generate_signals()`: Returns indicator value wrapped in `StrategyResult`
  - `signal_mapper`: User-defined function `(indicator_value) -> raw_weight`

**`tools/factors/portfolio/single_asset_weights.py`**
- `SingleAssetWeightsCalculator`: Converts single-asset signal → `PortfolioWeights`
  - Input: `StrategyResult` (single symbol)
  - Process: Apply `signal_mapper` function to indicator value
  - Output: `PortfolioWeights` with one asset + implicit cash (weight ∈ [-1, 1])

**`tools/strategies/ensemble.py`**
- `MultiStrategyEnsemble`: Combine multiple single-asset strategies
  - **Four combination modes**:
    1. `EqualCapital`: Divide capital equally across N strategies
    2. `WeightedCapital`: User-specified allocation percentages
    3. `SeparateAccounts`: Independent portfolios (for comparison/analysis)
    4. `SignalAggregation`: Combine signals before weight generation
  - Returns combined `PortfolioWeights` across all assets

### 2. Integration with Existing Risk System

**Leverage existing `PositionSizer` with volatility targeting:**
- Already supports: `use_volatility_targeting=True`, `target_volatility`
- Process: `raw_weight → (raw_weight * target_vol / asset_vol)`
- Works seamlessly for single-asset scenarios

**New convenience constructor: `RiskConstraints.for_volatility_targeting()`**
```python
RiskConstraints.for_volatility_targeting(
    target_volatility=0.15,  # 15% annualized
    allow_short=True,
    max_leverage=2.0
)
```

### 3. Example Usage Patterns

**Example 1: RSI Contrarian (1/indicator mapping)**
```python
# Define custom signal mapper
def rsi_contrarian_mapper(rsi_value):
    # RSI ∈ [0, 100] → weight ∈ [-1, 1]
    # RSI 70+ → short, RSI 30- → long
    return (50 - rsi_value) / 50  # Normalized contrarian

indicator = RSI(period=14)
provider = SingleIndicatorProvider(indicator)

strategy = SingleAssetStrategy(
    symbol="BTCUSDT",
    indicator_provider=provider,
    signal_mapper=rsi_contrarian_mapper
)

weights_calc = SingleAssetWeightsCalculator()
result = strategy.generate_signals(data_provider, lookback_bars=100)
weights = weights_calc.construct_portfolio(result)

# Apply volatility targeting
constraints = RiskConstraints.for_volatility_targeting(target_volatility=0.20)
sizer = PositionSizer(constraints)
final_weights = sizer.apply_constraints(weights, prices, capital, vol_estimates)
```

**Example 2: Multi-Strategy Ensemble**
```python
# Strategy 1: BTC with RSI
btc_strategy = SingleAssetStrategy("BTCUSDT", rsi_provider, rsi_mapper)

# Strategy 2: ETH with MACD
eth_strategy = SingleAssetStrategy("ETHUSDT", macd_provider, macd_mapper)

# Strategy 3: SOL with momentum
sol_strategy = SingleAssetStrategy("SOLUSDT", momentum_provider, momentum_mapper)

# Combine with equal capital allocation
ensemble = MultiStrategyEnsemble(
    strategies=[btc_strategy, eth_strategy, sol_strategy],
    mode=EnsembleMode.EQUAL_CAPITAL
)

# Or weighted allocation
ensemble = MultiStrategyEnsemble(
    strategies=[btc_strategy, eth_strategy, sol_strategy],
    mode=EnsembleMode.WEIGHTED_CAPITAL,
    weights=[0.5, 0.3, 0.2]  # 50% BTC, 30% ETH, 20% SOL
)
```

### 4. Implementation Steps

1. **Create `SingleAssetStrategy` class** (`tools/strategies/single_asset.py`)
   - Inherit from `Strategy` ABC
   - Accept `signal_mapper: Callable[[float], float]`
   - Generate single-symbol `StrategyResult`

2. **Create `SingleAssetWeightsCalculator`** (`tools/factors/portfolio/single_asset_weights.py`)
   - Accept `StrategyResult` with one symbol
   - Apply `signal_mapper` to convert indicator → raw weight
   - Return `PortfolioWeights` (one asset, implicit cash)
   - Validate weight ∈ [-1, 1] range

3. **Create `MultiStrategyEnsemble`** (`tools/strategies/ensemble.py`)
   - Define `EnsembleMode` enum (4 modes)
   - Implement capital allocation logic
   - Implement signal aggregation logic
   - Return combined `PortfolioWeights`

4. **Add convenience methods** to `RiskConstraints`
   - `for_volatility_targeting()` factory method
   - Clear defaults for single-asset use cases

5. **Write comprehensive tests**
   - `tests/test_strategies/test_single_asset.py`
   - `tests/test_strategies/test_ensemble.py`
   - `tests/test_factors/test_single_asset_weights.py`
   - Test all ensemble modes
   - Test various signal mappers (linear, inverse, sigmoid, custom)

6. **Create example notebooks**
   - `examples/22_single_asset_strategy.ipynb`: Basic usage
   - `examples/23_multi_strategy_ensemble.ipynb`: Combining strategies
   - Demonstrate backtesting and live trading

7. **Update documentation**
   - Add section to `CLAUDE.md` for single-asset patterns
   - Document signal mapper best practices
   - Document ensemble combination modes

## Key Design Principles

✅ **Follows Clean Architecture:**
- Strategy generates signals (not weights)
- Weights calculator applies signal mapping (not risk)
- Position sizer applies volatility targeting (not signal logic)

✅ **Dependency Injection:**
- `IndicatorProvider` injected into strategy
- `signal_mapper` function injected (testable with lambdas/mocks)

✅ **Type Safety:**
- Pydantic models throughout
- Enums for ensemble modes
- Callable type hints for mappers

✅ **Backwards Compatible:**
- No changes to existing multi-asset strategies
- Existing `PositionSizer` handles both cases
- Ensemble can mix single-asset and multi-asset strategies

## Benefits

1. **Flexibility**: Custom signal mappers enable any indicator-to-weight transformation
2. **Composability**: Combine strategies via ensemble patterns
3. **Risk Management**: Leverage existing volatility targeting infrastructure
4. **Testability**: Mock indicator providers and signal mappers independently
5. **Reusability**: Single-asset strategies can be backtested, live-traded, or combined

## Signal Mapper Examples

### 1. Linear Mapping (Direct)
```python
def linear_mapper(indicator_value):
    """Direct mapping: indicator value = weight"""
    return np.clip(indicator_value, -1.0, 1.0)
```

### 2. Inverse Relationship (Contrarian)
```python
def inverse_mapper(indicator_value):
    """1/indicator with normalization"""
    if abs(indicator_value) < 0.01:  # Avoid division by zero
        return 0.0
    return np.clip(1.0 / indicator_value, -1.0, 1.0)
```

### 3. RSI Mean Reversion
```python
def rsi_mean_reversion(rsi_value):
    """RSI [0, 100] → weight [-1, 1]"""
    # RSI > 70 (overbought) → short
    # RSI < 30 (oversold) → long
    return (50 - rsi_value) / 50
```

### 4. Z-Score Normalization
```python
def zscore_mapper(indicator_value, mean=0.0, std=1.0):
    """Standardize indicator to z-score"""
    zscore = (indicator_value - mean) / std if std > 0 else 0.0
    return np.clip(zscore / 3, -1.0, 1.0)  # ±3 std → [-1, 1]
```

### 5. Sigmoid Transformation
```python
def sigmoid_mapper(indicator_value, scale=1.0):
    """Smooth S-curve mapping"""
    return 2 / (1 + np.exp(-scale * indicator_value)) - 1  # → [-1, 1]
```

### 6. Threshold-Based (Binary)
```python
def threshold_mapper(indicator_value, long_threshold=0.3, short_threshold=-0.3):
    """Binary long/short/neutral"""
    if indicator_value > long_threshold:
        return 1.0
    elif indicator_value < short_threshold:
        return -1.0
    else:
        return 0.0
```

## Volatility Targeting Formula

For a single-asset strategy with volatility targeting:

```
final_weight = raw_weight × (target_volatility / asset_volatility)
```

Where:
- `raw_weight`: Output from signal mapper ∈ [-1, 1]
- `target_volatility`: Desired portfolio volatility (e.g., 0.15 for 15% annualized)
- `asset_volatility`: Realized volatility of the asset (computed via `VolatilityEstimator`)

**Example:**
- `raw_weight = 0.8` (80% long from signal)
- `target_volatility = 0.15` (15% target)
- `asset_volatility = 0.60` (60% realized)
- `final_weight = 0.8 × (0.15 / 0.60) = 0.2` (20% position)

This scales down high-volatility assets and scales up low-volatility assets to maintain consistent portfolio risk.

## Testing Strategy

### Unit Tests
1. **SingleAssetStrategy**
   - Test with various indicator providers
   - Test signal mapper application
   - Test error handling (invalid symbols, no data)
   - Test with mock providers

2. **SingleAssetWeightsCalculator**
   - Test various signal mappers
   - Test weight clipping (∈ [-1, 1])
   - Test single symbol validation
   - Test edge cases (zero signal, extreme values)

3. **MultiStrategyEnsemble**
   - Test all 4 combination modes
   - Test with different numbers of strategies (1, 2, 5, 10)
   - Test weight normalization
   - Test error handling (invalid weights, mismatched symbols)

### Integration Tests
1. **Backtest Integration**
   - Run single-asset strategy through full backtest pipeline
   - Verify volatility targeting works correctly
   - Compare single-asset vs multi-asset performance

2. **Ensemble Integration**
   - Run ensemble with multiple strategies
   - Verify capital allocation across strategies
   - Test signal aggregation mode

### Example Notebooks
1. **22_single_asset_strategy.ipynb**
   - Basic RSI strategy on BTC
   - Demonstrate signal mappers
   - Show volatility targeting effect
   - Backtest and analyze results

2. **23_multi_strategy_ensemble.ipynb**
   - Create 3 different strategies (BTC RSI, ETH MACD, SOL Momentum)
   - Compare all 4 ensemble modes
   - Analyze correlation between strategies
   - Demonstrate portfolio optimization via ensembles

---

**Estimated Implementation Time:** 4-6 hours
**Lines of Code:** ~500-700 (implementation) + ~800-1000 (tests) + notebooks
**Dependencies:** None (uses existing infrastructure)
