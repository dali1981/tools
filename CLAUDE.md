# CLAUDE.md

This file provides architectural guidance and coding principles for working with this trading system codebase.

## Clean Architecture Principles

This codebase follows **Martin Fowler's Clean Architecture** patterns with strict separation of concerns and dependency rules.

### Core Architectural Tenets

**1. Dependency Rule: Dependencies Point Inward**
- Outer layers depend on inner layers, NEVER the reverse
- Domain logic (strategies, factors) knows nothing about infrastructure (execution, databases)
- Use **Dependency Inversion**: depend on abstractions (interfaces), not concretions

**2. Single Responsibility Principle**
- Each module has **one reason to change**
- Strategy generates signals (NOT weights, NOT orders)
- Risk module applies constraints (NOT execution)
- Execution submits orders (NOT business logic)

**3. Separation of Concerns**
- **Data Models** (Pydantic) ≠ **Computation Logic** (Metrics classes) ≠ **State Management** (Manager classes)
- No mixing: Models are immutable DTOs, logic is stateless functions, managers track mutable state
- Example: `PortfolioStats` (immutable model) vs `PortfolioMetrics` (computation) vs `PortfolioManager` (state)

**4. Interface Segregation**
- Clients depend only on interfaces they use
- Provider pattern for pluggable implementations: `MarketDataProvider`, `IndicatorProvider`, `MarketPriceService`
- Testing via mocks: `MockMarketDataProvider`, `MockIndicatorProvider`

**5. Open/Closed Principle**
- Open for extension (add new strategies, indicators, cost models)
- Closed for modification (core pipeline unchanged)
- Use composition over inheritance

**6. Prefer Clean Breaks Over Backward Compatibility**
- Legacy code creates maintenance burden
- When refactoring, make clean architectural boundaries
- Use git history to preserve old implementations if needed
- Example: Moving `Order` types to `tools.orders` module prevents circular dependencies

### Dependency Injection Throughout

All components use **constructor injection** for testability and flexibility:
- Strategies receive `IndicatorProvider` and `MarketDataProvider`
- Backtest receives `Pipeline`, `Scheduler`, `DataProvider`, `Executor`, `Validator`
- TradingSession receives `Strategy`, `RiskConstraints`, `HistoricalDataProvider`, `PriceService`

**Why:** Enables testing with mocks, swapping implementations, and clear dependency graphs.

## Development Commands

**Package Management (uv):**
```bash
uv sync                    # Install/sync dependencies
uv add <package>          # Add new dependency
uv run python <script>    # Run Python with managed environment
```

**Testing:**
```bash
uv run pytest                                    # Run all tests
uv run pytest tests/test_strategies -v          # Run specific test module
uv run pytest tests/test_risk/test_position_sizer.py::TestPositionSizerInit -v  # Run specific test class
uv run pytest -k "test_name" -v                 # Run tests matching pattern
```

**Jupyter Notebooks:**
```bash
uv run jupyter notebook examples/              # Launch notebook server
```

. 
**File Organization:**
- Library code: `src/tools/`
- Scripts/examples: `examples/`
- Tests: `tests/`
- Documentation: `docs/`

## Architecture

### Pipeline Architecture: Strategy → Factors → Risk → Execution

The system follows a **unidirectional data flow** with strict isolation between stages:

```
Domain Layer (Business Logic)
├── 1. Strategy (tools.strategies)
│   └── Generates factor signals (StrategySignal)
│       - Uses IndicatorProvider (abstraction)
│       - Uses MarketDataProvider (abstraction)
│       - NO knowledge of weights, risk, or execution
│
├── 2. Factors (tools.factors.portfolio)
│   └── Converts factors → portfolio weights (PortfolioWeights)
│       - Cross-sectional ranking or continuous weighting
│       - NO knowledge of risk constraints or execution
│
├── 3. Risk (tools.risk)
│   └── Applies constraints (RiskConstraints → PortfolioWeights)
│       - Filters shorts, caps positions, scales leverage
│       - NO knowledge of execution or orders

Infrastructure Layer (I/O, External Systems)
└── 4. Execution (tools.execution)
    └── Generates and submits orders
        - Converts weights → orders (OrderGenerator)
        - Submits via exchange API (ExecutionEngine)
        - NO business logic, pure I/O
```

**Dependency Rule Enforcement:**
- Each stage depends ONLY on data models (DTOs) from previous stages
- Strategy returns `StrategyResult`, NOT `PortfolioWeights`
- Factors return `PortfolioWeights`, NOT `List[Order]`
- Risk module doesn't execute, Execution doesn't apply business rules

**Why This Matters:**
- **Testability**: Mock each stage independently
- **Flexibility**: Swap strategies without touching risk/execution
- **Maintainability**: Changes to execution don't ripple to strategies

### Module Responsibilities & Boundaries

**Domain Layer (Business Logic):**

- **tools.core**: Immutable data models (Pydantic DTOs)
  - `StrategySignal`, `StrategyResult`, `PortfolioWeights`, `RiskConstraints`, `IterationMetrics`
  - Re-exports from `tools.orders` for convenience
  - **Pattern**: Frozen models with validation, NO computation logic

- **tools.orders**: Order types and results (prevents circular deps)
  - `MarketOrder`, `LimitOrder`, `StopLossOrder`, `StopLossLimitOrder`
  - Discriminated union pattern for type-safe order handling
  - Enums: `OrderSide`, `OrderType`, `OrderStatus`, `PositionSide`

- **tools.strategies**: Signal generation (factors only)
  - Public API: `generate_signals(data_provider, **kwargs) → StrategyResult`
  - Uses injected `IndicatorProvider` for computation (dependency inversion)
  - **Boundary**: Returns factor signals, NOT weights/orders

- **tools.factors.portfolio**: Weight generation from factors
  - `PortfolioConstructor`: Cross-sectional ranking, equal-weighted longs/shorts
    - Optional `top_k` parameter: Limit to top K longs and bottom K shorts (default: 50% split)
  - `WeightsCalculator`: Continuous weighting via standardization
  - **Boundary**: Returns `PortfolioWeights`, NO risk constraints applied

- **tools.risk**: Risk management and position sizing
  - `PositionSizer`: Applies `RiskConstraints` to `PortfolioWeights`
  - Filters shorts, caps positions, scales leverage, reallocates capital
  - **Boundary**: Returns constrained weights, NO execution

**Infrastructure Layer (I/O, External Systems):**

- **tools.execution**: Pure order execution (no business logic)
  - `BinanceExchange`: Exchange API client
  - `ExecutionEngine`: Order submission engine
  - `OrderGenerator`: Converts weights → orders (pure translation)
  - `SafetyGuard`: Circuit breakers (monitors, can block orders)
  - `TradingSession`: Pipeline orchestrator (composes Strategy → Factors → Risk → Execution)

- **tools.portfolio**: Portfolio state tracking
  - `PortfolioManager`: Multi-symbol position tracking, PnL calculation
  - Records trades to SQLite (persistence layer)
  - **Pattern**: Mutable state manager, delegates computation to `PortfolioMetrics`

- **tools.metrics**: Computation logic separated from data/state
  - `PortfolioMetrics`: Computes statistics from `PortfolioManager` state
  - Returns immutable `PortfolioStats`, `PositionStats` models
  - **Pattern**: Stateless computation, receives manager → returns DTO

- **tools.market_data**: Data provider abstractions (strategy pattern)
  - `MarketDataProvider` (ABC): Historical OHLCV data
    - Implementations: `BinanceMarketDataProvider`, `DeltaLakeMarketDataProvider`, `MockMarketDataProvider`
  - `MarketPriceService` (ABC): Live ticker prices
    - Implementations: `BinanceMarketPriceService`, `MockMarketPriceService`
  - **Why separate**: Historical (multi-bar DataFrames) vs live (single-price dict) have different interfaces

- **tools.indicators**: Multi-backend technical indicators
  - Backend-agnostic: Pandas, Polars, PyArrow (engine abstraction)
  - `IndicatorProvider` (ABC): Computation interface for strategies
    - Implementations: `SingleIndicatorProvider`, `MockIndicatorProvider`
  - **Pattern**: Provider pattern enables testing without computation

- **tools.backtests**: Backtesting engine with dependency injection
  - `Backtest`: Pure orchestrator, composes specialized components
  - Components: `BacktestPipeline`, `RebalanceScheduler`, `BacktestDataProvider`, `SimulatedExecutor`, `BacktestValidator`
  - **Architecture**: All dependencies injected, NOT created internally
  - **Performance**: Vectorized mode (10-20x faster) via pre-computed price matrix

- **tools.trading_cost**: Pluggable transaction cost models
  - Composable: spread + slippage + market impact
  - Strategy pattern: multiple implementations per component type
  - Used by both backtests and live execution

- **tools.streaming**: Real-time data (WebSocket monitoring)
  - `ConnectionMonitor`: WebSocket health monitoring
  - StreamConsumers: Exchange-specific implementations

- **tools.sampling**: Data sampling and aggregation
  - Information-driven bars, time-based aggregation, z-score normalization

- **tools.utils**: Cross-cutting concerns (logging)
  - `setup_logging()`: Centralized logging configuration

### Type Safety Guidelines

**1. Always Use Pydantic Models (Never Dicts)**
```python
# ❌ Wrong: Untyped dictionary
stats = {"total_value": 10000.0, "cash": 5000.0}

# ✅ Correct: Typed Pydantic model
stats = PortfolioStats(total_value=10000.0, cash_balance=5000.0)
```

**Why:**
- Type safety (IDE autocomplete, mypy validation)
- Automatic validation on construction
- Immutability via `frozen=True`
- Self-documenting with type hints

**2. Separate Data, Computation, and State**

| Concern | Pattern | Location | Example |
|---------|---------|----------|---------|
| **Data** | Frozen Pydantic models (DTOs) | `tools.core.models` | `PortfolioStats`, `StrategyResult` |
| **Computation** | Stateless functions/classes | `tools.metrics` | `PortfolioMetrics.compute_stats()` |
| **State** | Mutable manager classes | Module-specific | `PortfolioManager`, `SafetyGuard` |

**Anti-pattern:** Mixing computation logic into data models
```python
# ❌ Wrong: Business logic in DTO
class PortfolioStats(BaseModel):
    def compute_total_value(self): ...  # Don't do this

# ✅ Correct: Separate DTO and computation
class PortfolioStats(BaseModel):
    model_config = ConfigDict(frozen=True)
    total_value: float  # Pre-computed

class PortfolioMetrics:
    @staticmethod
    def compute_stats(manager: PortfolioManager) -> PortfolioStats: ...
```

**3. Use Enums and Discriminated Unions**
- Order types: `OrderSide.BUY`, not `"BUY"`
- Discriminated unions: `Order = MarketOrder | LimitOrder | ...`
- Pattern matching: Use Python 3.10+ `match/case` for type-safe dispatch

## Coding Guidelines

### Order Submission: Type-Safe Pattern

**Always use typed Order objects with enums:**
```python
# ❌ Wrong: String-based (deprecated)
result = executor.submit_order(symbol="BTCUSDT", side="BUY", quantity=0.001, order_type="MARKET")

# ✅ Correct: Typed objects with enums
order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
result = engine.submit_order(order)

if result.is_filled:
    print(f"Filled at ${result.average_price:.2f}")
```

**Order Type Hierarchy (Discriminated Union):**
- `MarketOrder`: Immediate execution at market price
- `LimitOrder`: Execution at specified price (requires `price`)
- `StopLossOrder`: Triggered market order (requires `stop_price`)
- `StopLossLimitOrder`: Triggered limit order (requires both prices)

**Key Rules:**
- Use enums: `OrderSide.BUY`, not `"BUY"`
- Orders are frozen (immutable after creation)
- Pattern matching: Use `match/case` for order type dispatch

### Testing Principles

**Test Structure:**
- `tests/test_strategies/`, `tests/test_factors/`, `tests/test_risk/`, `tests/test_execution/`, `tests/test_indicators/`

**Key Patterns:**
- Test public APIs only (internals tested indirectly)
- Validate immutability (frozen models)
- Test edge cases (empty data, single symbol, odd numbers)
- Regression tests enforce architectural boundaries (e.g., strategy has no `max_leverage`)
- Use mocks: `MockIndicatorProvider`, `MockMarketDataProvider` for isolated unit tests

### Common Anti-Patterns to Avoid

**❌ Mixing concerns:**
```python
strategy = FactorStrategy(max_leverage=1.0)  # Strategy shouldn't handle risk
factors = strategy.compute_factor(df)  # Internal method exposed
```

**✅ Respect boundaries:**
```python
# 1. Strategy → factors
result = strategy.generate_signals(data_provider, lookback_bars=100)

# 2. Factors → weights
# Default: 50% split (top 50% long, bottom 50% short)
constructor = PortfolioConstructor()
weights = constructor.construct_portfolio(result)

# Alternative: Limit to top K positions
# Example: top 3 longs + bottom 3 shorts
constructor = PortfolioConstructor(top_k=3)
weights = constructor.construct_portfolio(result)

# 3. Risk → constrained weights
constrained = sizer.apply_constraints(weights, prices, capital)

# 4. Execution → orders
orders = order_generator.generate_orders(constrained, portfolio, prices)
```

**Or use TradingSession to orchestrate the pipeline automatically.**

## Implementation Notes

**Factor Ranking Convention:**
- Higher factor values (closer to 0) → long positions
- Lower factor values (more negative) → short positions
- Example: `[-10, -30, -70, -90]` → long: `[-10, -30]`, short: `[-70, -90]`

**Capital Reallocation:**
- When `allow_short=False`, remaining longs scaled to deploy full capital
- Result: `gross_leverage = max_leverage` (all capital deployed)

**Position Sizing (Two-Step):**
1. Cap oversized positions at `max_position_pct` (0.95 default)
2. Scale all positions to maintain `max_leverage`

**SafetyGuard Circuit Breakers:**
- `drawdown_from_peak=False` (default): From initial balance
- `drawdown_from_peak=True`: From peak balance (more conservative)

## Testnet Best Practices

### USDT Management for Interrupted Runs

**Problem:** After Ctrl+C interruptions, testnet account has insufficient USDT (capital locked in open positions).

**Solution:** Two-phase lifecycle with pre-run verification and post-run cleanup.

**Pattern:**
```python
from tools.execution.utils import ensure_usdt_balance, liquidate_all_positions

# Phase 1: Pre-run setup (NO SafetyGuard yet)
# 1. Initialize exchange, engine, portfolio
# 2. Ensure sufficient USDT (liquidates stale positions if needed)
actual_balance = ensure_usdt_balance(exchange, engine, INITIAL_CAPITAL, SYMBOLS)
portfolio.cash_balance = actual_balance

# Phase 2: Trading loop (SafetyGuard active)
# 3. Create SafetyGuard with actual balance
guard = SafetyGuard(initial_balance=actual_balance, restore_state=not FRESH_START_MODE)

# 4. Run strategy iterations with monitoring
try:
    while True:
        metrics = session.run_iteration(engine, portfolio, guard, iteration)
except KeyboardInterrupt:
    pass
finally:
    # 5. Post-run: Liquidate all positions to USDT
    liquidate_all_positions(portfolio, engine, price_service)
```

**Why Two Phases:**
- Pre-run USDT setup should NOT be monitored by SafetyGuard (not strategy execution)
- Prevents SafetyGuard from blocking setup due to restored OPEN state from previous violations
- Fresh start mode for testnet: `restore_state=False` (ignore previous SafetyGuard state)

**Functions:**
- `ensure_usdt_balance()`: Checks balance, liquidates stale positions, validates >= initial_capital
- `liquidate_all_positions()`: Sells all holdings to USDT (cleanup)

**See:** `examples/21_live_trading_refactored.py` for complete implementation.

## Pipeline Data Flow

The pipeline transforms data through stages, with each stage operating on DTOs from the previous stage:

```
1. Strategy
   Input:  Historical OHLCV (via MarketDataProvider)
   Process: Compute indicators → factor values
   Output: StrategyResult (factor signals)

2. Factors
   Input:  StrategyResult
   Process: Cross-sectional ranking/weighting
   Output: PortfolioWeights (unconstrained)

3. Risk
   Input:  PortfolioWeights + current prices + capital
   Process: Filter shorts, cap positions, scale leverage
   Output: PortfolioWeights (constrained)

4. Execution
   Input:  PortfolioWeights + current portfolio state
   Process: Compute deltas → generate orders → submit
   Output: ExecutionResults → update PortfolioManager

5. Monitoring
   SafetyGuard: Circuit breaker checks before/after each order
   PortfolioManager: Records trades, updates PnL
```

**Key Invariants:**
- Strategy outputs factors (NOT weights)
- Risk constraints ONLY in Risk module (NOT in Strategy/Factors)
- Execution does NOT modify weights (pure translation)
- SafetyGuard monitors (does NOT control business logic)

## Data Providers

**Historical OHLCV (`MarketDataProvider` implementations):**
- `BinanceMarketDataProvider`: Fetch from Binance API (live/testnet)
- `DeltaLakeMarketDataProvider`: Fetch from Delta Lake on S3/MinIO
- `MockMarketDataProvider`: Mock for testing

**Live Prices (`MarketPriceService` implementations):**
- `BinanceMarketPriceService`: Real-time ticker prices from Binance
- `MockMarketPriceService`: Mock for testing

**Why Separate Historical vs Live:**
- Historical: Multi-bar DataFrames for strategy indicators (e.g., 100 bars of 1h data)
- Live: Single current price per symbol for portfolio valuation/order generation

## Recent Architectural Refactorings (Nov 2025)

### IndicatorProvider Pattern (Strategies)

**What Changed:**
- Indicator computation separated from strategy logic via `IndicatorProvider` interface
- Strategies receive `IndicatorProvider` via constructor injection
- Strategies call `data_provider.get_ohlcv_multi()` for historical data

**Benefits:**
- **Testability**: Use `MockIndicatorProvider` to test factor logic without computation
- **Flexibility**: Swap computation implementations (single, batch, cached, remote)
- **Consistency**: Same Provider pattern as `MarketDataProvider`

**Pattern:**
```python
# Create provider with indicator definition
indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
indicator_provider = SingleIndicatorProvider(indicator)

# Inject into strategy
strategy = FactorStrategy(symbols=["BTCUSDT"], indicator_provider=indicator_provider)

# Strategy uses data provider for OHLCV, indicator provider for computation
result = strategy.generate_signals(data_provider, lookback_bars=100)
```

**Testing:**
```python
# Mock indicator values for isolated unit tests
mock_provider = MockIndicatorProvider({"BTCUSDT": -65.4, "ETHUSDT": -32.1})
strategy = FactorStrategy(symbols=["BTCUSDT", "ETHUSDT"], indicator_provider=mock_provider)
result = strategy.generate_signals(None, lookback_bars=100)  # No data needed
```

### Module Separation (Execution → Portfolio/Streaming/Market Data)

**What Changed:**
- `tools.execution` split into focused modules with single responsibilities
- **Portfolio tracking** → `tools.portfolio` (state management)
- **Streaming** → `tools.streaming` (WebSocket monitoring)
- **Price services** → `tools.market_data` (live prices, separate from historical)
- **Execution** → `tools.execution` (pure order submission)

**Why:**
- **Single Responsibility**: Each module has one reason to change
- **Testability**: Mock dependencies independently (no tight coupling)
- **Reusability**: Use `PortfolioManager` without execution, streaming without trading
- **Clarity**: "Execution" now means order submission only

**Import Changes:**
```python
# OLD
from tools.execution import PortfolioManager, ConnectionMonitor

# NEW
from tools.portfolio import PortfolioManager
from tools.streaming import ConnectionMonitor
```

**TradingSession Now Requires Data Dependencies:**
```python
# OLD: Data providers created internally
session = TradingSession(strategy, risk_constraints)

# NEW: Data providers injected
historical_data = BinanceMarketDataProvider(exchange)
price_service = BinanceMarketPriceService(exchange)

session = TradingSession(
    strategy=strategy,
    risk_constraints=risk_constraints,
    historical_data_provider=historical_data,
    price_service=price_service
)
```

### Backtest Refactoring (Dependency Injection)

**What Changed:**
- `Backtest` is now a pure orchestrator (composes components, doesn't create them)
- All dependencies injected: `Pipeline`, `Scheduler`, `DataProvider`, `Executor`, `Validator`
- **Vectorized mode**: 10-20x performance improvement via pre-computed price matrix

**Why:**
- **Testability**: Mock each component independently
- **Flexibility**: Swap implementations (different schedulers, executors, validators)
- **Composability**: Build custom backtests by combining components

**Pattern:**
```python
pipeline = BacktestPipeline(strategy, portfolio_constructor, position_sizer, order_generator)
scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)
data_provider = BacktestDataProvider(market_data)
executor = SimulatedExecutor(cost_bps=10.0)

backtest = Backtest(
    pipeline=pipeline,
    scheduler=scheduler,
    data_provider=data_provider,
    executor=executor,
    initial_capital=100_000,
    symbols=symbols
)
```

## Single-Asset Strategy Pattern (Nov 2025)

### Overview

The single-asset strategy pattern enables trading a single asset with dynamic allocation between cash and the asset. Unlike cross-sectional strategies that compare multiple assets, single-asset strategies make decisions based on time-series analysis of one asset.

**Key Features:**
- Dynamic cash/asset allocation (weight ∈ [-1, 1])
- Custom signal-to-weight mapping functions  
- Integrated volatility targeting
- Support for long, short, and cash positions
- Composable via ensemble patterns

### Components

**1. SingleAssetStrategy** (`tools/strategies/single_asset.py`)

Generates signals for a single asset using an indicator and optional signal mapper.

```python
from tools.strategies.single_asset import SingleAssetStrategy
from tools.indicators import RSI, SingleIndicatorProvider

# Create indicator provider
indicator = RSI(period=14, field='close')
provider = SingleIndicatorProvider(indicator)

# Define custom signal mapper (RSI contrarian)
def rsi_contrarian(rsi_value):
    # RSI > 70 (overbought) → short
    # RSI < 30 (oversold) → long
    return (50 - rsi_value) / 50

# Create strategy
strategy = SingleAssetStrategy(
    symbol="BTCUSDT",
    indicator_provider=provider,
    signal_mapper=rsi_contrarian
)

# Generate signals
result = strategy.generate_signals(data_provider, lookback_bars=100)
```

**2. SingleAssetWeightsCalculator** (`tools/factors/portfolio/single_asset_weights.py`)

Converts single-asset signals to portfolio weights with built-in signal mappers.

```python
from tools.factors.portfolio.single_asset_weights import (
    SingleAssetWeightsCalculator,
    rsi_contrarian_mapper,
    sigmoid_mapper,
    threshold_mapper
)

# Option 1: Use built-in mapper
calculator = SingleAssetWeightsCalculator(signal_mapper=rsi_contrarian_mapper)

# Option 2: Custom lambda mapper
calculator = SingleAssetWeightsCalculator(
    signal_mapper=lambda x: np.clip(x / 100, -1, 1)
)

# Convert signals → weights
weights = calculator.construct_portfolio(strategy_result)
# weights.weights = {"BTCUSDT": 0.65}  # 65% long, 35% cash
```

**Built-in Signal Mappers:**
- `identity_mapper`: Direct mapping (signal = weight)
- `inverse_mapper`: 1/signal relationship (contrarian)
- `rsi_contrarian_mapper`: RSI mean-reversion [0,100] → [-1,1]
- `zscore_mapper`: Z-score normalization
- `sigmoid_mapper`: Smooth S-curve transformation
- `threshold_mapper`: Binary long/short/cash

**3. MultiStrategyEnsemble** (`tools/strategies/ensemble.py`)

Combines multiple strategies (single-asset or multi-asset) into unified portfolio.

```python
from tools.strategies.ensemble import MultiStrategyEnsemble, EnsembleMode

# Create multiple single-asset strategies
btc_strategy = SingleAssetStrategy("BTCUSDT", btc_indicator, btc_mapper)
eth_strategy = SingleAssetStrategy("ETHUSDT", eth_indicator, eth_mapper)
sol_strategy = SingleAssetStrategy("SOLUSDT", sol_indicator, sol_mapper)

# Equal capital allocation (1/3 each)
ensemble = MultiStrategyEnsemble(
    strategies=[btc_strategy, eth_strategy, sol_strategy],
    mode=EnsembleMode.EQUAL_CAPITAL
)

# Weighted allocation (custom percentages)
ensemble = MultiStrategyEnsemble(
    strategies=[btc_strategy, eth_strategy, sol_strategy],
    mode=EnsembleMode.WEIGHTED_CAPITAL,
    allocation_weights=[0.5, 0.3, 0.2]  # 50% BTC, 30% ETH, 20% SOL
)

# Signal aggregation (average overlapping signals)
ensemble = MultiStrategyEnsemble(
    strategies=[btc_strategy1, btc_strategy2, btc_strategy3],
    mode=EnsembleMode.SIGNAL_AGGREGATION  # Average 3 BTC strategies
)
```

**Ensemble Modes:**
1. **EQUAL_CAPITAL**: Divide capital equally (1/N per strategy)
2. **WEIGHTED_CAPITAL**: Custom allocation percentages
3. **SEPARATE_ACCOUNTS**: Independent portfolios (analysis only)
4. **SIGNAL_AGGREGATION**: Average signals for overlapping symbols

### Volatility Targeting

Single-asset strategies leverage existing volatility targeting infrastructure:

```python
from tools.core.models import RiskConstraints
from tools.risk import PositionSizer, VolatilityEstimator, VolatilityMethod

# 1. Estimate asset volatility
estimator = VolatilityEstimator(window=20, annualization_factor=np.sqrt(365*24))
vol_estimates = estimator.compute_historical(
    prices_df, 
    symbols=["BTCUSDT"],
    method=VolatilityMethod.YANG_ZHANG
)

# 2. Create volatility-targeted constraints
constraints = RiskConstraints.for_volatility_targeting(
    target_volatility=0.15,  # 15% annualized
    allow_short=True,
    max_leverage=2.0
)

# 3. Apply volatility targeting
sizer = PositionSizer(constraints)
final_weights = sizer.apply_constraints(
    weights, 
    prices, 
    capital, 
    vol_estimates
)

# Formula: final_weight = raw_weight × (target_vol / asset_vol)
# Example: 0.8 × (0.15 / 0.60) = 0.2 (scales down high-volatility asset)
```

### Complete Pipeline Example

```python
from tools.strategies.single_asset import SingleAssetStrategy
from tools.factors.portfolio.single_asset_weights import (
    SingleAssetWeightsCalculator,
    rsi_contrarian_mapper
)
from tools.indicators import RSI, ScalarMultiply, SingleIndicatorProvider
from tools.core.models import RiskConstraints
from tools.risk import PositionSizer, VolatilityEstimator, VolatilityMethod
from tools.market_data import BinanceMarketDataProvider

# 1. Setup indicator (inverted RSI: lower = more bullish)
indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
indicator_provider = SingleIndicatorProvider(indicator)

# 2. Create strategy with signal mapper
strategy = SingleAssetStrategy(
    symbol="BTCUSDT",
    indicator_provider=indicator_provider,
    signal_mapper=rsi_contrarian_mapper
)

# 3. Generate signals
data_provider = BinanceMarketDataProvider(exchange)
result = strategy.generate_signals(data_provider, lookback_bars=100)

# 4. Convert signals → weights
weights_calc = SingleAssetWeightsCalculator()
weights = weights_calc.construct_portfolio(result)

# 5. Estimate volatility
estimator = VolatilityEstimator(window=20, annualization_factor=np.sqrt(365*24))
vol_estimates = estimator.compute_historical(
    prices_df,
    symbols=["BTCUSDT"],
    method=VolatilityMethod.YANG_ZHANG
)

# 6. Apply volatility targeting
constraints = RiskConstraints.for_volatility_targeting(target_volatility=0.20)
sizer = PositionSizer(constraints)
final_weights = sizer.apply_constraints(
    weights,
    prices={"BTCUSDT": 50000.0},
    capital=100_000,
    vol_estimates=vol_estimates
)

# 7. Generate and submit orders
from tools.execution import OrderGenerator, ExecutionEngine
order_generator = OrderGenerator()
orders = order_generator.generate_orders(final_weights, portfolio, prices)

engine = ExecutionEngine(exchange)
for order in orders:
    result = engine.submit_order(order)
```

### Signal Mapper Best Practices

**1. Use Built-in Mappers When Possible**
```python
# Good: Leverage tested implementations
from tools.factors.portfolio.single_asset_weights import rsi_contrarian_mapper
calculator = SingleAssetWeightsCalculator(signal_mapper=rsi_contrarian_mapper)

# Avoid: Re-implementing standard patterns
def my_rsi_mapper(rsi):  # Don't do this if rsi_contrarian_mapper exists
    return (50 - rsi) / 50
```

**2. Keep Mappers Pure (Stateless)**
```python
# Good: Pure function
def zscore_mapper(signal, mean=0.0, std=1.0):
    return (signal - mean) / std if std > 0 else 0.0

# Bad: Stateful mapper
class StatefulMapper:
    def __init__(self):
        self.history = []
    def __call__(self, signal):
        self.history.append(signal)  # State mutation
        return np.mean(self.history)
```

**3. Handle Edge Cases**
```python
# Good: Robust to edge cases
def safe_inverse(signal, min_threshold=0.01):
    if abs(signal) < min_threshold:
        return 0.0  # Avoid division by zero
    return np.clip(1.0 / signal, -1.0, 1.0)

# Bad: No edge case handling
def unsafe_inverse(signal):
    return 1.0 / signal  # Crashes on signal=0
```

**4. Document Weight Semantics**
```python
def momentum_mapper(signal):
    """
    Maps momentum signal to portfolio weight.
    
    Semantics:
    - signal > 0.5 → full long (1.0)
    - signal < -0.5 → full short (-1.0)
    - otherwise → proportional allocation
    
    Returns:
        Weight in [-1, 1] where:
        - 1.0 = 100% long, 0% cash
        - 0.0 = 0% position, 100% cash
        - -1.0 = 100% short, 200% cash (leveraged short)
    """
    return np.clip(signal * 2, -1.0, 1.0)
```

### Testing Single-Asset Strategies

```python
from tools.strategies.single_asset import SingleAssetStrategy
from tools.indicators.provider import MockIndicatorProvider
from tools.market_data import MockLiveMarketDataProvider

# Mock indicator values for isolated testing
mock_indicator = MockIndicatorProvider({"BTCUSDT": 65.4})

# Create strategy with test mapper
strategy = SingleAssetStrategy(
    symbol="BTCUSDT",
    indicator_provider=mock_indicator,
    signal_mapper=lambda x: (50 - x) / 50  # RSI contrarian
)

# Mock data provider
import polars as pl
from datetime import datetime

mock_data = pl.DataFrame({
    "symbol": ["BTCUSDT"] * 1000,
    "timestamp": pl.datetime_range(datetime(2024, 1, 1), datetime(2024, 12, 31), "1h", eager=True)[:1000],
    "open": [50000.0] * 1000,
    "high": [51000.0] * 1000,
    "low": [49000.0] * 1000,
    "close": [50500.0] * 1000,
    "volume": [1000.0] * 1000,
})
data_provider = MockLiveMarketDataProvider({"BTCUSDT": mock_data})

# Test signal generation
result = strategy.generate_signals(data_provider, lookback_bars=100)
assert "BTCUSDT" in result.signals
assert abs(result.signals["BTCUSDT"].factor_value - (-0.308)) < 1e-2  # (50-65.4)/50
```

### Architecture Compliance

**Separation of Concerns:**
- **Strategy**: Generates signals (NOT weights, NOT risk-adjusted)
- **WeightsCalculator**: Applies signal mapper (NOT volatility targeting)
- **PositionSizer**: Applies volatility targeting (NOT signal logic)

**Dependency Injection:**
- `IndicatorProvider` injected into strategy
- `signal_mapper` injected into weights calculator
- All components mockable for testing

**Type Safety:**
- Pydantic models throughout (`StrategyResult`, `PortfolioWeights`)
- Enums for ensemble modes (`EnsembleMode`)
- Callable type hints for mappers

**Backwards Compatibility:**
- No changes to existing multi-asset strategies
- Existing `PositionSizer` works for both single-asset and multi-asset
- Ensemble can mix single-asset and multi-asset strategies

