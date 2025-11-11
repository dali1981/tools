# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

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

## Code Style & Conventions

**Commit Messages:**
- **DO NOT mention "Claude" or "Claude Code" in commit messages**
- Do not add "Generated with Claude Code" footer
- Do not add "Co-Authored-By: Claude" attribution
- Use imperative mood: "Add feature" not "Added feature"
- Keep messages concise and factual

**Commit Workflow:**
- **Commit files regularly as development advances**
- Make atomic commits focused on specific logical changes
- Commit after completing each meaningful unit of work (e.g., after implementing a feature, fixing a bug, or refactoring a module)
- Do not wait until everything is done - commit incrementally
- Always exclude generated files from commits:
  - Database files (*.db, *.sqlite)
  - CSV/data files (*.csv, *.parquet) unless they are test fixtures
  - Python cache (__pycache__, *.pyc, *.pyo)
  - Build artifacts (dist/, build/, *.egg-info/)
  - IDE files (.vscode/, .idea/) unless needed for project setup
- Use `git add <specific-files>` to stage only source code, tests, and documentation
- Review staged changes with `git diff --staged` before committing

**Code Organization:**
- Use abstractions and keep code lean
- Encapsulate concepts in classes with single responsibility
- Keep classes decoupled with clear scope
- Encourage reusability
- Use library code in scripts - do not duplicate functionality
- **ALWAYS use Pydantic models over dictionaries** to express relationships between variables and objects

**File Organization:**
- Library code: `src/tools/`
- Scripts/examples: `examples/`
- Tests: `tests/`
- Documentation: `docs/`

**Refactoring Philosophy:**
- **Prefer clean breaks over backward compatibility**
- Backward compatibility cruft complicates code and creates maintenance burden
- Use git history to preserve old implementations if needed
- When refactoring, simplify - don't add complexity to maintain legacy code
- If breaking changes are necessary, just make them cleanly
- Example: Moving `Order` types from `tools.core` to `tools.orders` module - clean module boundaries matter more than preserving old import paths

## Architecture

### Core Design Pattern: Strategy → Factors → Risk → Execution

The library follows a strict pipeline architecture where each module has isolated responsibilities:

```
1. Strategy (tools.strategies)
   ↓ generates factor signals (StrategySignal)

2. Factors (tools.factors.portfolio)
   ↓ converts factors to weights (PortfolioWeights)

3. Risk (tools.risk)
   ↓ applies constraints (RiskConstraints)

4. Execution (tools.execution)
   → submits orders to exchange
```

**Key principle:** Each module knows nothing about downstream modules. Strategy does NOT generate weights. Factors do NOT apply risk constraints. Risk does NOT execute orders.

### Module Responsibilities

**tools.orders**: Order types and execution results (NEW - prevents circular imports)
- Order type enums: `OrderSide`, `OrderType`, `OrderStatus`, `PositionSide`
- Order models: `MarketOrder`, `LimitOrder`, `StopLossOrder`, `StopLossLimitOrder`
- `Order`: Discriminated union type for all order types
- `ExecutionResult`: Result of order execution
- Imported by both `tools.core` and `tools.execution` to avoid circular dependencies

**tools.core**: Shared Pydantic models used across strategy/factor/risk modules
- `StrategySignal`: Factor value for a single symbol (NOT weights)
- `StrategyResult`: Complete strategy output
- `PortfolioWeights`: Weights from factors module
- `RiskConstraints`: Risk parameters
- `IterationMetrics`: Complete iteration data
- Re-exports from `tools.orders` for convenience (Order, ExecutionResult, etc.)

**tools.strategies**: Signal generation (factors only)
- Public API: `generate_signals()` returns `StrategyResult`
- Uses `IndicatorProvider` for indicator computation (dependency injection)
- Does NOT compute indicators internally (delegated to provider)
- Does NOT generate weights, apply leverage, or filter shorts

**tools.indicators.provider**: Indicator computation abstraction (NEW - Nov 2025)
- `IndicatorProvider` (ABC): Interface for computing indicators across symbols
- `SingleIndicatorProvider`: Computes single indicator for cross-section
- `MockIndicatorProvider`: Returns pre-defined values for testing
- Separates indicator computation from strategy logic
- Enables testing strategies without computation
- Follows the same Provider pattern as `MarketDataProvider`

**tools.factors.portfolio**: Weight generation from factors
- `PortfolioConstructor`: Cross-sectional ranking (top 50% long, bottom 50% short)
- `WeightsCalculator`: Continuous weighting (cross-sectional standardization)
- `PortfolioBacktest`: Backtest with transaction costs
- Returns `PortfolioWeights` (Pydantic model)

**tools.risk**: Risk management and position sizing
- `PositionSizer`: Applies `RiskConstraints` to `PortfolioWeights`
- Filters shorts if `allow_short=False`
- Scales to `max_leverage`
- Caps positions at `max_position_pct`
- Reallocates capital when shorts are filtered

**tools.execution**: Order execution only
- `BinanceExchange`: Exchange API interface
- `ExecutionEngine`: Order submission engine
- `SafetyGuard`: Circuit breakers and risk monitoring
- `TradingSession`: Orchestrates complete pipeline
- `OrderGenerator`: Converts weights to rebalancing orders

**tools.execution.utils**: Position liquidation and balance management (NEW - Nov 2025)
- `liquidate_all_positions()`: Sell all positions to USDT (for strategy cleanup)
- `ensure_usdt_balance()`: Verify/restore USDT before trading (handles stale positions)
- `get_open_positions_from_exchange()`: Query exchange for actual balances
- Use cases: Pre-run USDT verification, post-run cleanup, testnet liquidity management

**tools.backtests**: Strategy backtesting engine (Refactored Nov 2025 - dependency injection)
- `Backtest`: Main backtest engine with dependency injection architecture
- **Architecture**: Pure orchestrator that composes specialized components:
  - `BacktestDataProvider`: Fetches historical OHLCV data
  - `RebalanceScheduler`: Determines rebalancing timestamps based on `RebalanceFrequency` enum
  - `BacktestPipeline`: Executes Strategy → Factors → Risk → Orders
  - `SimulatedExecutor`: Executes orders in simulation with transaction costs
  - `BacktestValidator`: Validates data quality (created in `run()` with lookback_bars)
- **Validation**: Comprehensive data validation before execution
  - Data availability checks (symbol coverage >= 95%)
  - Price validity at rebalancing points (positive, finite, no NaNs)
  - Lookback data sufficiency for strategy
  - Required columns validation
- **Execution Modes** (controlled by `VECTORIZED` flag in `engine.py`):
  - **Iterative mode** (`VECTORIZED = False`): Loop-based execution, proven and stable
  - **Vectorized mode** (`VECTORIZED = True`): 10-20x faster via pre-computed price matrix
  - Both modes produce **identical results** (verified by tests)
- **Performance**: Vectorized mode achieves significant speedup by:
  - Pre-computing price matrix (pivot once, not per-timestamp)
  - Fast O(1) price lookups instead of DataFrame filtering
  - Batch operations where possible
- **Usage** (Advanced API - Dependency Injection):
  ```python
  from tools.backtests import (
      Backtest,
      BacktestPipeline,
      BacktestDataProvider,
      RebalanceScheduler,
      SimulatedExecutor,
  )
  from tools.factors.portfolio import PortfolioConstructor
  from tools.risk import PositionSizer
  from tools.execution.core import OrderGenerator
  from tools.core.models import RiskConstraints, RebalanceFrequency
  from tools.market_data import BinanceMarketDataProvider

  # Construct components explicitly
  symbols = ["BTCUSDT", "ETHUSDT"]

  pipeline = BacktestPipeline(
      strategy=strategy,
      portfolio_constructor=PortfolioConstructor(),
      position_sizer=PositionSizer(RiskConstraints(max_leverage=1.0, allow_short=False)),
      order_generator=OrderGenerator(min_notional=10.0),
  )

  scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)  # Enum required

  market_data = BinanceMarketDataProvider(exchange)
  data_provider = BacktestDataProvider(market_data)

  executor = SimulatedExecutor(cost_bps=10.0, trade_recorder=None)

  # Inject components
  backtest = Backtest(
      pipeline=pipeline,
      scheduler=scheduler,
      data_provider=data_provider,
      executor=executor,
      validator=None,  # Created in run() with lookback_bars
      initial_capital=100_000,
      symbols=symbols,
  )

  # Run backtest
  result = backtest.run(
      start_date=start,
      end_date=end,
      interval='1h',
      lookback_bars=100,
  )
  ```
- **Validation Errors**: Raises `BacktestValidationError` for:
  - Empty or missing data
  - Invalid prices at rebalance points
  - Insufficient lookback data
  - Missing required columns

**tools.portfolio**: Portfolio state tracking (top-level module)
- `PortfolioManager`: Multi-symbol position tracking and PnL
- Records trades to SQLite database
- Calculates realized/unrealized PnL, returns, Sharpe ratio

**tools.streaming**: Real-time market data (top-level module)
- `ConnectionMonitor`: WebSocket connection health monitoring
- StreamConsumers for real-time trade/bar data (exchange-specific)

**tools.indicators**: Multi-backend technical indicators
- Backend-agnostic (Pandas, Polars, PyArrow)
- 35+ indicators (SMA, RSI, MACD, etc.)
- `IndicatorExecutor` for computation

**tools.sampling**: Data sampling and aggregation
- Information-driven bars
- Time-based aggregation
- Z-score normalization

**tools.market_data**: Market microstructure analysis and data providers
- `MarketDataProvider`: Abstract interface for historical OHLCV data
- `BinanceMarketDataProvider`: Fetch historical data from Binance API
- `DeltaLakeMarketDataProvider`: Fetch data from Delta Lake on S3/MinIO
- `MockMarketDataProvider`: Mock provider for testing
- `MarketPriceService`: Abstract interface for live ticker prices
- `BinanceMarketPriceService`: Fetch live prices from Binance
- `MockMarketPriceService`: Mock price service for testing
- `SpreadAnalyzer`: Analyze bid-ask spreads
- `ImpactEstimator`: Estimate market impact

**tools.metrics**: Metrics computation (top-level module)
- `PortfolioMetrics`: Compute portfolio statistics from PortfolioManager state (live trading)
- Separates computation logic from data models (Pydantic) and state tracking (Manager classes)
- Returns immutable `PortfolioStats` and `PositionStats` models
- For comprehensive backtesting metrics, see `tools.factors.portfolio.PerformanceMetrics`

**tools.trading_cost**: Transaction cost models (top-level module)
- Pluggable transaction cost modeling for backtests and live execution
- `TransactionCostModel`: Composable cost model (spread + slippage + market impact)
- Spread models: `ConstantSpread`, `TieredSpread`, `CustomSpread`, `PiecewiseSpread`
- Slippage models: `ConstantSlippage`, `VolumeBasedSlippage`
- Impact models: `KyleLambdaImpact`, `LinearImpact`, `AlmgrenChrissImpact`
- Used by both `PortfolioBacktest` (research) and live execution

**tools.utils**: Utilities including centralized logging
- `setup_logging()`: Centralized logging configuration

**tools.factors**: Research/backtesting tools (LEGACY - see notes below)
- ⚠️ Marked as legacy for production use, maintained for research notebooks
- Active: `PortfolioConstructor`, `PortfolioBacktest`, `PerformanceMetrics`
- Deprecated: `S3Loader` (use `DeltaLakeMarketDataProvider`), `config` (use env vars)

### Multi-Backend Support

Indicators support Pandas, Polars, and PyArrow via engine abstraction:
- `PandasEngine`: For Pandas DataFrames
- `PolarsEngine`: For Polars DataFrames
- `PyArrowEngine`: For PyArrow Tables

Write indicators backend-agnostically using engine methods.

### Type Safety and Data Modeling

**ALWAYS use Pydantic models over dictionaries** to express relationships between variables and concepts:

**❌ Wrong:**
```python
stats = {
    "total_value": 10000.0,
    "cash": 5000.0,
    "returns": 0.05,
    "positions": {...}
}

# Dict access is error-prone
value = stats["total_value"]  # No type checking
return_pct = stats["total_return_pct"]  # KeyError! Field doesn't exist
```

**✅ Correct:**
```python
from tools.core.models import PortfolioStats, PositionStats

stats = PortfolioStats(
    total_value=10000.0,
    cash_balance=5000.0,
    returns=0.05,
    positions={...}
)

# Type-safe attribute access
value = stats.total_value  # Type checker validates
return_pct = stats.total_return_pct  # Property exists and works
```

**Principles:**
- All models use Pydantic with validation
- Frozen models (`model_config = ConfigDict(frozen=True)`) for immutability
- Type hints throughout codebase
- NO dictionaries for data structures - use Pydantic models

**Benefits:**
1. **Type safety**: Catch errors at development time (IDE, mypy)
2. **Validation**: Pydantic validates data on construction
3. **Immutability**: Use `frozen=True` to prevent mutations
4. **Documentation**: Fields are self-documenting with type hints
5. **IDE support**: Autocomplete and refactoring tools work properly
6. **Properties**: Add computed properties like `total_return_pct`

**Separation of Concerns - Data vs Computation:**

Separate immutable data (Pydantic models) from computation logic (Metrics classes):

```python
# ❌ Wrong: Computation logic in data model
class PortfolioStats(BaseModel):
    cash: float
    positions: dict

    def compute_total_value(self):  # Don't mix computation with data
        return self.cash + sum(p["value"] for p in self.positions.values())

# ✅ Correct: Separate concerns
# 1. Pydantic model = Immutable data (in tools.core.models)
class PortfolioStats(BaseModel):
    model_config = ConfigDict(frozen=True)

    cash_balance: float
    total_value: float  # Pre-computed
    positions: dict[str, PositionStats]

# 2. Metrics class = Computation logic (in tools.metrics)
class PortfolioMetrics:
    @staticmethod
    def compute_stats(portfolio: PortfolioManager) -> PortfolioStats:
        total_value = portfolio.cash + sum(...)
        return PortfolioStats(cash_balance=portfolio.cash, total_value=total_value, ...)

# 3. Manager class = State tracking (in respective module)
class PortfolioManager:
    def get_stats(self) -> PortfolioStats:
        return PortfolioMetrics.compute_stats(self)  # Delegate
```

**Architecture Pattern:**
- **tools.core.models**: Pydantic models (immutable data structures)
- **tools.metrics**: Metrics classes (computation logic)
- **tools.{portfolio,execution,etc}**: Manager classes (state tracking)

### Order Submission Pattern

**ALWAYS use typed Order objects** for order submission to exchanges:

**❌ Wrong (old dict-based API):**
```python
# Don't do this - deprecated pattern
result = executor.submit_order(
    symbol="BTCUSDT",
    side="BUY",
    quantity=0.001,
    order_type="MARKET"
)

# Dict access is error-prone
if result.get("status") == "FILLED":  # String comparison, no type safety
    price = result["price"]  # What if key doesn't exist?
```

**✅ Correct (typed objects with enums):**
```python
from tools.core.models import MarketOrder, LimitOrder, OrderSide, OrderStatus
from tools.execution import BinanceExchange, ExecutionEngine

# Initialize exchange and engine
exchange = BinanceExchange(api_key=key, api_secret=secret, testnet=True)
engine = ExecutionEngine(exchange)

# Create typed order
order = MarketOrder(
    symbol="BTCUSDT",
    side=OrderSide.BUY,
    quantity=0.001
)

# Submit order - returns typed ExecutionResult
result = engine.submit_order(order)

# Type-safe access with autocomplete
if result.is_filled:  # Property, not string comparison
    print(f"✓ Filled at ${result.average_price:.2f}")
    print(f"  Commission: ${result.commission:.4f} {result.commission_asset}")
    print(f"  Status: {result.status.value}")  # Enum, validated

# Limit order example
limit_order = LimitOrder(
    symbol="ETHUSDT",
    side=OrderSide.SELL,
    quantity=1.0,
    price=3000.0,
    time_in_force="GTC"
)
result = executor.submit_order(limit_order)
```

**Order Type Hierarchy:**

The system uses a discriminated union pattern for type-safe order handling:

- `MarketOrder`: Executes at current market price (no price needed)
- `LimitOrder`: Executes at specified price or better (requires price)
- `StopLossOrder`: Triggers market order when stop price reached (requires stop_price)
- `StopLossLimitOrder`: Triggers limit order at stop price (requires both prices)

**Type Safety Benefits:**

1. **Compile-time validation:** Can't create LimitOrder without price
2. **Enum safety:** OrderSide.BUY validated at construction
3. **Immutable:** Orders are frozen after creation (can't modify accidentally)
4. **Pattern matching:** Use Python 3.10+ match/case for order type logic
5. **IDE support:** Full autocomplete for all fields and methods

**Pattern Matching Example:**
```python
match order:
    case MarketOrder():
        print("Market order - will execute immediately")
    case LimitOrder(price=price):
        print(f"Limit order at ${price:.2f}")
    case StopLossOrder(stop_price=stop):
        print(f"Stop loss triggered at ${stop:.2f}")
```

**Batch Submission with Error Handling:**
```python
orders = [order1, order2, order3]

# Submit each order individually
for i, order in enumerate(orders):
    result = engine.submit_order(order)
    if result.is_filled:
        print(f"✓ Order {i+1} filled: {result.order_id}")
    else:
        print(f"✗ Order {i+1} failed: {result.status.value}")
```

**Common Pitfalls:**

❌ **Don't use strings for enums:**
```python
# Wrong
order = MarketOrder(symbol="BTCUSDT", side="BUY", quantity=0.001)  # Error!
```

✅ **Use enum values:**
```python
# Correct
order = MarketOrder(symbol="BTCUSDT", side=OrderSide.BUY, quantity=0.001)
```

❌ **Don't try to modify orders:**
```python
# Wrong - orders are frozen
order.quantity = 0.002  # ValidationError!
```

✅ **Create new order:**
```python
# Correct
new_order = MarketOrder(symbol=order.symbol, side=order.side, quantity=0.002)
```

### Backward Compatibility

Legacy code imports `FactorStrategy` from `tools.execution` (deprecated location). New code should import from `tools.strategies`.

## Testing Strategy

Tests validate separation of concerns and prevent regression:

**Test structure:**
- `tests/test_strategies/`: Strategy module tests
- `tests/test_factors/`: Portfolio construction tests
- `tests/test_risk/`: Risk management tests
- `tests/test_execution/`: Execution tests
- `tests/test_indicators/`: Indicator tests

**Key test patterns:**
- Test public APIs only (internal methods are tested indirectly)
- Validate immutability (frozen Pydantic models)
- Test edge cases (empty data, single symbol, odd numbers)
- Regression tests validate architectural boundaries (e.g., strategy has no `max_leverage`)

## Common Pitfalls

**❌ Wrong:**
```python
strategy = FactorStrategy(symbols=["BTCUSDT"], max_leverage=1.0)  # Strategy shouldn't handle risk
factors = strategy.compute_factor(df)  # Internal method exposed
weights = strategy.rank_and_weight(factors)  # Mixing concerns
```

**✅ Correct:**
```python
# 1. Strategy generates factors
from tools.market_data import BinanceMarketDataProvider

provider = BinanceMarketDataProvider(executor)
result = strategy.generate_signals(provider, lookback_bars=100, interval="1h")

# 2. Factors module generates weights
constructor = PortfolioConstructor()
weights = constructor.construct_portfolio(result)

# 3. Risk module applies constraints
constraints = RiskConstraints(max_leverage=1.0, allow_short=False)
sizer = PositionSizer(constraints)
constrained = sizer.apply_constraints(weights, prices, capital)

# 4. Or use TradingSession to orchestrate:
from tools.market_data import BinanceMarketPriceService

historical_data = BinanceMarketDataProvider(executor)
price_service = BinanceMarketPriceService(executor)

session = TradingSession(
    strategy=strategy,
    risk_constraints=constraints,
    historical_data_provider=historical_data,
    price_service=price_service
)
metrics = session.run_iteration(executor, portfolio, guard, iteration)
```

## Key Implementation Details

**Factor Ranking:** Higher factor values (closer to 0) go long, lower values (more negative) go short.
- Example: factors [-10, -30, -70, -90] → long: [-10, -30], short: [-70, -90]

**Capital Reallocation:** When shorts are filtered (`allow_short=False`), remaining longs are scaled to deploy full capital (gross_leverage = max_leverage).

**Position Capping:** Two-step process:
1. Cap oversized positions at `max_position_pct`
2. Scale all positions to maintain `max_leverage`

**Circuit Breaker Modes:**
- `drawdown_from_peak=False` (default): Calculate from initial balance
- `drawdown_from_peak=True`: Calculate from peak balance (more conservative)

## Testnet Best Practices: USDT Management & Liquidation

When running live trading strategies on testnet, follow these best practices to maintain liquidity:

### Problem: USDT Depletion After Interrupted Runs

**Symptom:** After multiple Ctrl+C interruptions, testnet account has insufficient USDT to start new strategy runs. All capital is locked in open positions (BTC, ETH, etc.).

**Root Cause:** Positions opened during strategy runs remain open after interruption, depleting available USDT for next run.

### Solution: Pre-Run Verification + Post-Run Liquidation

**Pattern:**
```python
from tools.execution.utils import ensure_usdt_balance, liquidate_all_positions

# 1. Pre-run: Ensure sufficient USDT
try:
    usdt_balance = ensure_usdt_balance(
        exchange=exchange,
        engine=engine,
        initial_capital=INITIAL_CAPITAL,
        symbols=SYMBOLS
    )
except ValueError as e:
    logger.error(f"Insufficient USDT: {e}")
    sys.exit(1)

# 2. Trading loop with cleanup
try:
    while True:
        # ... run strategy iterations ...
        pass
except KeyboardInterrupt:
    logger.info("Shutdown requested")
finally:
    # 3. Post-run: Liquidate all positions to USDT
    liquidate_all_positions(
        portfolio=portfolio,
        engine=engine,
        price_service=price_service
    )
```

### How It Works

**Pre-Run (`ensure_usdt_balance`)**:
1. Checks current USDT balance from exchange
2. If insufficient (< initial_capital):
   - Queries exchange for all open positions (stale from previous runs)
   - Liquidates those positions (market sell orders)
   - If still insufficient, sells BTC as fallback
3. Validates final balance >= initial_capital
4. Proceeds with trading or raises ValueError

**Post-Run (`liquidate_all_positions`)**:
1. Fetches current prices for all symbols
2. For each position with quantity > 0:
   - Creates MarketOrder(symbol, OrderSide.SELL, quantity)
   - Submits order via ExecutionEngine
   - Records trade in PortfolioManager (updates realized PnL)
3. Returns execution results

**Benefits:**
- ✅ Handles stale positions from interrupted runs
- ✅ Ensures sufficient USDT before trading starts
- ✅ Cleans up positions on exit (Ctrl+C or normal)
- ✅ Frees testnet liquidity for next run
- ✅ Maintains proper realized PnL tracking

**Example:** See `examples/21_live_trading_refactored.py` for complete implementation.

### SafetyGuard Lifecycle: Two-Phase Initialization

**Problem:** SafetyGuard was created early and restored OPEN state from previous runs, blocking pre-run setup (USDT verification/buying).

**Solution:** Separate setup phase from trading phase.

**Phase 1: Pre-Run Setup** (No SafetyGuard)
```python
# 1. Initialize exchange, engine, portfolio (with placeholder balance)
exchange = BinanceExchange(...)
engine = ExecutionEngine(exchange)
portfolio = PortfolioManager(initial_balance=INITIAL_CAPITAL, symbols=SYMBOLS)

# 2. Initialize strategy, risk constraints, data services
strategy = FactorStrategy(...)
risk_constraints = RiskConstraints(...)
historical_data = BinanceMarketDataProvider(exchange)
price_service = BinanceMarketPriceService(exchange)
session = TradingSession(...)

# 3. Run USDT verification/buying (not monitored)
actual_balance = ensure_usdt_balance(exchange, engine, INITIAL_CAPITAL, SYMBOLS)

# 4. Update portfolio with actual balance
portfolio.initial_balance = actual_balance
portfolio.cash_balance = actual_balance
```

**Phase 2: Strategy Execution** (SafetyGuard Active)
```python
# 5. NOW create SafetyGuard with actual balance
guard = SafetyGuard(
    initial_balance=actual_balance,  # Use real balance from exchange
    max_drawdown=0.20,
    max_trades_per_hour=20,
    restore_state=not FRESH_START_MODE,  # Fresh start for testnet
)

# 6. Start trading loop (SafetyGuard only monitors strategy execution)
while True:
    metrics = session.run_iteration(engine, portfolio, guard, iteration, exchange=exchange)
```

**Benefits:**
- ✅ Setup phase isolated from monitoring
- ✅ Fresh start mode for testnet (no previous state restoration)
- ✅ Accurate baseline (drawdown from actual balance after setup)
- ✅ No surprise blocks from previous violations

**Configuration:**
```python
FRESH_START_MODE = True  # True = fresh start each run (testnet)
                         # False = restore state (production continuity)
```

## Trading Pipeline Architecture

The system follows strict separation of concerns through a clear pipeline:

### Pipeline Flow

**Step 1: Strategy** (`tools.strategies`)
- Generates raw factor values for each symbol
- Uses `IndicatorProvider` to compute indicators (dependency injection)
- **Output:** `StrategyResult` with `StrategySignal` objects (factor values)
- **Example:** Inverted RSI values {BTCUSDT: -85, ETHUSDT: -45}

**Step 2: Factor-to-Weight Conversion** (`tools.factors.portfolio`)
- `PortfolioConstructor` performs cross-sectional ranking
- Converts factor values → portfolio weights (equal-weight by default)
- **Input:** `StrategyResult` (factor values)
- **Output:** `PortfolioWeights` (unconstrained)
- **Example:** {BTCUSDT: +0.5, ETHUSDT: -0.5} (top 50% long, bottom 50% short)

**Step 3: Risk Constraints** (`tools.risk`)
- `PositionSizer` applies risk constraints to weights
- **Constraints applied:**
  - Filter shorts if `allow_short=False`
  - Cap individual positions at `max_position_pct` (0.95 default)
  - Scale weights to `max_leverage` (1.0 default for spot)
  - Filter positions below `min_position_value` ($10 default)
- **Input:** `PortfolioWeights` (unconstrained)
- **Output:** `PortfolioWeights` (constrained)
- **Example:** {BTCUSDT: +1.0, ETHUSDT: 0.0} (short filtered, reallocated)

**Step 4: Order Generation** (`tools.execution`)
- `OrderGenerator` converts target weights to rebalancing orders
- Compares target vs current positions (delta)
- Applies exchange-specific precision rules
- Filters orders below `min_notional` ($10 Binance minimum)
- **Input:** `PortfolioWeights` (constrained), current `PortfolioManager` state
- **Output:** `List[Order]` (MarketOrder objects)

**Step 5: Execution** (`tools.execution`)
- `SafetyGuard` checks `can_trade()` before each order (circuit breaker)
- `ExecutionEngine` submits orders to exchange via `BinanceExchange`
- `PortfolioManager` records trades and tracks PnL
- `SafetyGuard` records trades via `record_trade()` (monitoring)

### Key Principles

1. **Strategy outputs factors, NOT weights**
   - Strategy computes indicators and factor values
   - PortfolioConstructor converts factors → weights
   - Clean separation of concerns

2. **Risk constraints ONLY in Risk module**
   - Strategy does NOT apply leverage or filter shorts
   - PortfolioConstructor does NOT apply constraints
   - PositionSizer is the single source of truth for risk management

3. **Execution does NOT modify weights**
   - OrderGenerator just converts weights → orders
   - ExecutionEngine just submits orders
   - No business logic in execution layer

4. **SafetyGuard monitors, does NOT control**
   - Can block orders (circuit breaker)
   - Tracks metrics (drawdown, consecutive losses)
   - Does NOT modify weights or orders

## Data Sources

**Delta Lake on S3/MinIO:**
```python
from tools.market_data import DeltaLakeMarketDataProvider

provider = DeltaLakeMarketDataProvider(
    table_path="s3://binance-data/warehouse/liquid_100_5m",
    endpoint_url="http://localhost:9000",
    access_key="minioadmin",  # Or set AWS_ACCESS_KEY_ID env var
    secret_key="minioadmin"   # Or set AWS_SECRET_ACCESS_KEY env var
)
df = provider.get_ohlcv("BTCUSDT", interval="5m", limit=100)
```

**Binance Live/Testnet:**
```python
from tools.execution import BinanceExchange
from tools.market_data import BinanceMarketDataProvider

exchange = BinanceExchange(api_key=key, api_secret=secret, testnet=True)
provider = BinanceMarketDataProvider(exchange)
```

## Strategy Refactoring (2025-11)

### Overview

Strategies have been refactored to follow dependency injection and separation of concerns:

1. **Strategy Base Class**: All strategies now inherit from `Strategy` (ABC)
2. **MarketDataProvider Interface**: Data fetching is decoupled from strategies
3. **IndicatorProvider Pattern**: Indicator computation is separated from strategy logic (NEW)

### Key Changes - IndicatorProvider Pattern (Nov 2025)

**Before (OLD - Direct indicator computation):**
```python
# Strategies computed indicators internally
from tools.strategies import FactorStrategy
from tools.indicators import RSI, ScalarMultiply, IndicatorExecutor

indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
executor = IndicatorExecutor()

strategy = FactorStrategy(
    symbols=["BTCUSDT"],
    indicator=indicator,
    indicator_executor=executor
)
```

**After (NEW - IndicatorProvider):**
```python
# Strategies use IndicatorProvider for computation
from tools.strategies import FactorStrategy
from tools.indicators import RSI, ScalarMultiply
from tools.indicators.provider import SingleIndicatorProvider

# Create indicator provider
indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
indicator_provider = SingleIndicatorProvider(indicator)

# Create strategy with provider (clean separation)
strategy = FactorStrategy(
    symbols=["BTCUSDT"],
    indicator_provider=indicator_provider
)

# Generate signals using data provider
from tools.market_data import BinanceMarketDataProvider
data_provider = BinanceMarketDataProvider(exchange)
result = strategy.generate_signals(data_provider, lookback_bars=100, interval="1h")
```

### Benefits

1. **Separation of Concerns**: Indicator computation vs. factor logic are separate
2. **Testability**: Use `MockIndicatorProvider` for testing factor logic without computation
3. **Reusability**: Pre-compute indicators once, use in multiple strategies
4. **Flexibility**: Swap computation implementations (single, batch, cached, remote)
5. **Consistency**: Follows same Provider pattern as `MarketDataProvider`

### Creating Custom Strategies

```python
from tools.strategies import Strategy
from tools.core.models import StrategyResult, StrategySignal

class MyCustomStrategy(Strategy):
    def __init__(self, symbols, my_params):
        self._symbols = symbols
        self.my_params = my_params

    @property
    def symbols(self) -> list[str]:
        return self._symbols

    def generate_signals(self, data_provider, **kwargs):
        # Fetch data
        df = data_provider.get_ohlcv_multi(self.symbols, interval="1h", limit=100)

        # Compute your factors
        factors = self._compute_my_custom_factor(df)

        # Return StrategyResult
        signals = {}
        for symbol, factor_value in factors.items():
            signals[symbol] = StrategySignal(
                symbol=symbol,
                factor_value=factor_value,
                timestamp=datetime.now(),
                metadata={"custom_param": self.my_params}
            )

        return StrategyResult(
            timestamp=datetime.now(),
            signals=signals,
            metadata={"strategy": "MyCustomStrategy"}
        )
```

### TradingSession Integration

`TradingSession` automatically creates a `BinanceMarketDataProvider` on first `run_iteration()` call:

```python
from tools.execution import TradingSession

# TradingSession handles data provider internally
session = TradingSession(strategy, risk_constraints)
metrics = session.run_iteration(executor, portfolio, guard, iteration)
```

### Testing with MockIndicatorProvider

The new IndicatorProvider pattern makes testing factor strategies much simpler:

```python
from tools.indicators.provider import MockIndicatorProvider
from tools.strategies import FactorStrategy

# Test factor logic without any indicator computation
indicator_provider = MockIndicatorProvider({
    "BTCUSDT": -65.4,  # Negative inverted RSI (overbought)
    "ETHUSDT": -32.1,  # Negative inverted RSI (oversold)
})

strategy = FactorStrategy(
    symbols=["BTCUSDT", "ETHUSDT"],
    indicator_provider=indicator_provider
)

# No data provider needed (mock ignores it)
result = strategy.generate_signals(None, lookback_bars=100)

# Verify factor logic
assert result.signals["BTCUSDT"].factor_value == -65.4
assert result.signals["ETHUSDT"].factor_value == -32.1
```

**Why this is better:**
- No need to create mock OHLCV data
- No indicator computation overhead in tests
- Test factor logic in complete isolation
- Fast, deterministic unit tests

## Execution Module Refactoring (2025-11)

### Overview

The execution module has been refactored to separate distinct concerns that were previously conflated under one umbrella:

1. **Portfolio Tracking** → Moved to `tools.portfolio` (top-level module)
2. **Real-time Streaming** → Moved to `tools.streaming` (top-level module)
3. **Live Price Fetching** → New `MarketPriceService` interface in `tools.market_data`
4. **Order Execution** → Remains in `tools.execution` (pure execution only)

### Key Changes

**Before (OLD):**
```python
# Everything was under tools.execution
from tools.execution import (
    BinanceExecutor,
    PortfolioManager,      # Portfolio tracking
    ConnectionMonitor,     # Streaming health
    TradingSession,
    SafetyGuard
)

# TradingSession created data providers internally
session = TradingSession(
    strategy=strategy,
    risk_constraints=risk_constraints
)

# Session fetched prices directly from executor
metrics = session.run_iteration(executor, portfolio, guard, iteration)
```

**After (NEW):**
```python
# Modules are properly separated
from tools.execution import BinanceExchange, ExecutionEngine, SafetyGuard, TradingSession
from tools.portfolio import PortfolioManager
from tools.streaming import ConnectionMonitor
from tools.market_data import BinanceMarketDataProvider, BinanceMarketPriceService

# Initialize exchange and execution engine
exchange = BinanceExchange(api_key=key, api_secret=secret, testnet=True)
engine = ExecutionEngine(exchange)

# Initialize separate data services
historical_data = BinanceMarketDataProvider(exchange)
price_service = BinanceMarketPriceService(exchange)

# TradingSession receives data dependencies
session = TradingSession(
    strategy=strategy,
    risk_constraints=risk_constraints,
    historical_data_provider=historical_data,
    price_service=price_service,
    min_notional=10.0
)

# Session uses injected services
metrics = session.run_iteration(engine, portfolio, guard, iteration, exchange=exchange)
```

### Module Boundaries

**tools.portfolio** (Position State):
- Tracks holdings across multiple symbols
- Calculates realized/unrealized PnL
- Records trade history to SQLite
- Computes portfolio metrics (returns, Sharpe ratio)
- **No execution logic**: Just state tracking

**tools.streaming** (Real-time Data):
- WebSocket connection monitoring (`ConnectionMonitor`)
- Stream consumers (exchange-specific implementations)
- Real-time trade and bar data
- **Separate from historical data**: Different interfaces and use cases

**tools.market_data** (Data Providers):
- `MarketDataProvider`: Historical OHLCV data (for strategy signals)
- `MarketPriceService`: Live ticker prices (for order execution)
- **Clear separation**: Historical vs. live data have different interfaces

**tools.execution** (Pure Execution):
- `BinanceExchange`: Exchange API interface
- `ExecutionEngine`: Order submission engine
- `SafetyGuard`: Circuit breakers and risk controls
- `TradingSession`: Pipeline orchestration
- `OrderGenerator`: Convert weights to orders
- **No data fetching, no portfolio tracking, no streaming**

### Benefits

1. **Single Responsibility**: Each module has one clear purpose
2. **Testability**: Mock dependencies independently (no tight coupling)
3. **Reusability**: Use `PortfolioManager` without execution, use streaming without trading
4. **Clarity**: No confusion about what "execution" means (it's just order submission now)

### Migration Guide

**Import Changes:**
```python
# OLD
from tools.execution import PortfolioManager

# NEW
from tools.portfolio import PortfolioManager
```

```python
# OLD
from tools.execution.safety import ConnectionMonitor

# NEW
from tools.streaming import ConnectionMonitor
```

**TradingSession Constructor:**
```python
# OLD
session = TradingSession(
    strategy=strategy,
    risk_constraints=risk_constraints,
    min_notional=10.0
)
# Data providers created internally on first run_iteration()

# NEW
from tools.market_data import BinanceMarketDataProvider, BinanceMarketPriceService

historical_data = BinanceMarketDataProvider(exchange)
price_service = BinanceMarketPriceService(exchange)

session = TradingSession(
    strategy=strategy,
    risk_constraints=risk_constraints,
    historical_data_provider=historical_data,
    price_service=price_service,
    min_notional=10.0
)
```

**Complete Example (OLD vs NEW):**
```python
# ===== OLD =====
from tools.execution import (
    BinanceExecutor,
    PortfolioManager,
    SafetyGuard,
    TradingSession
)

executor = BinanceExecutor(api_key=key, api_secret=secret, testnet=True)
portfolio = PortfolioManager(initial_balance=1000, symbols=["BTCUSDT"])
guard = SafetyGuard(initial_balance=1000, max_drawdown=0.20)

session = TradingSession(strategy=strategy, risk_constraints=constraints)
metrics = session.run_iteration(executor, portfolio, guard, iteration)

# ===== NEW =====
from tools.execution import BinanceExchange, ExecutionEngine, SafetyGuard, TradingSession
from tools.portfolio import PortfolioManager
from tools.market_data import BinanceMarketDataProvider, BinanceMarketPriceService

exchange = BinanceExchange(api_key=key, api_secret=secret, testnet=True)
engine = ExecutionEngine(exchange)
portfolio = PortfolioManager(initial_balance=1000, symbols=["BTCUSDT"])
guard = SafetyGuard(initial_balance=1000, max_drawdown=0.20)

# Create data services
historical_data = BinanceMarketDataProvider(exchange)
price_service = BinanceMarketPriceService(exchange)

session = TradingSession(
    strategy=strategy,
    risk_constraints=constraints,
    historical_data_provider=historical_data,
    price_service=price_service
)
metrics = session.run_iteration(engine, portfolio, guard, iteration, exchange=exchange)
```

### Data Flow in Trading Loop

```
1. MarketPriceService.get_current_prices(symbols)
   → Live ticker prices for portfolio valuation

2. Strategy.generate_signals(MarketDataProvider, ...)
   → Historical OHLCV from MarketDataProvider → Factor signals

3. PortfolioConstructor.construct_portfolio(signals)
   → Convert factors to weights

4. PositionSizer.apply_constraints(weights, prices, capital)
   → Apply risk constraints

5. OrderGenerator.generate_orders(weights, portfolio, prices, capital)
   → Create rebalancing orders

6. ExecutionEngine.submit_order(order)
   → Submit to exchange via BinanceExchange

7. PortfolioManager.record_trade(...)
   → Track position state
```

### Why Separate Historical from Live Prices?

**Historical OHLCV** (`MarketDataProvider`):
- Used by **strategies** to compute indicators and factors
- Fetches multiple bars (e.g., 100 bars of 1h data)
- Returns Polars DataFrame with OHLCV columns
- Can come from API, Delta Lake, CSV, etc.

**Live Ticker Prices** (`MarketPriceService`):
- Used by **execution** to value portfolio and create orders
- Fetches single current price per symbol
- Returns `dict[str, float]`
- Always real-time (no historical lookback)

These are fundamentally different data needs with different interfaces.
