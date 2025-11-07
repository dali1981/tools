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
- Do NOT mention "Claude" or "Claude Code" in commit messages
- Use imperative mood: "Add feature" not "Added feature"
- Keep messages concise and factual

**Code Organization:**
- Use abstractions and keep code lean
- Encapsulate concepts in classes with single responsibility
- Keep classes decoupled with clear scope
- Encourage reusability
- Use library code in scripts - do not duplicate functionality

**File Organization:**
- Library code: `src/tools/`
- Scripts/examples: `examples/`
- Tests: `tests/`
- Documentation: `docs/`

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

**tools.core**: Shared Pydantic models used across all modules
- `StrategySignal`: Factor value for a single symbol (NOT weights)
- `StrategyResult`: Complete strategy output
- `PortfolioWeights`: Weights from factors module
- `RiskConstraints`: Risk parameters
- `Order`: Typed order object
- `IterationMetrics`: Complete iteration data

**tools.strategies**: Signal generation (factors only)
- Public API: `generate_signals()` returns `StrategyResult`
- Internal methods are private (`_fetch_data`, `_compute_factor`)
- Does NOT generate weights, apply leverage, or filter shorts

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

**tools.execution**: Live trading execution
- `BinanceExecutor`: Exchange API interface
- `PortfolioManager`: Position tracking and PnL
- `SafetyGuard`: Circuit breakers and risk monitoring
- `TradingSession`: Orchestrates complete pipeline
- `OrderGenerator`: Converts weights to rebalancing orders

**tools.indicators**: Multi-backend technical indicators
- Backend-agnostic (Pandas, Polars, PyArrow)
- 35+ indicators (SMA, RSI, MACD, etc.)
- `IndicatorExecutor` for computation

**tools.sampling**: Data sampling and aggregation
- Information-driven bars
- Time-based aggregation
- Z-score normalization

**tools.market_data**: Market microstructure analysis

**tools.utils**: Utilities including centralized logging
- `setup_logging()`: Centralized logging configuration

### Multi-Backend Support

Indicators support Pandas, Polars, and PyArrow via engine abstraction:
- `PandasEngine`: For Pandas DataFrames
- `PolarsEngine`: For Polars DataFrames
- `PyArrowEngine`: For PyArrow Tables

Write indicators backend-agnostically using engine methods.

### Type Safety

- All models use Pydantic with validation
- Frozen models (`model_config = ConfigDict(frozen=True)`) for immutability
- Type hints throughout codebase
- NO dictionaries for data structures - use Pydantic models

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
strategy = FactorStrategy(symbols=["BTCUSDT"])
result = strategy.generate_signals(executor)

# 2. Factors module generates weights
constructor = PortfolioConstructor()
weights = constructor.construct_portfolio(result)

# 3. Risk module applies constraints
constraints = RiskConstraints(max_leverage=1.0, allow_short=False)
sizer = PositionSizer(constraints)
constrained = sizer.apply_constraints(weights, prices, capital)

# 4. Or use TradingSession to orchestrate:
session = TradingSession(strategy, constraints)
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

## Data Sources

**Delta Lake on S3/MinIO:**
```python
from tools.factors.loaders import S3Loader
loader = S3Loader(endpoint_url="http://localhost:9000", bucket="crypto-data")
df = loader.load_delta_table("btcusdt_1h")
```

**Binance Live/Testnet:**
```python
from tools.execution import BinanceExecutor
executor = BinanceExecutor(api_key=key, api_secret=secret, testnet=True)
```
