# Execution Module

Production-ready live trading execution infrastructure for Binance testnet and live markets.

**Status**: Initial extraction from rl-trading-lab - requires refactoring before production use.

## Overview

This module provides core components for executing algorithmic trading strategies on Binance:

- **Portfolio Management**: Multi-symbol position tracking, PnL calculation, trade history
- **Order Execution**: Market orders with commission tracking and position management
- **Safety Controls**: Circuit breakers, drawdown limits, rate limits
- **Market Data Streaming**: Real-time WebSocket data from Binance
- **Risk Management**: Connection monitoring, violation tracking

## Components

### Core (`core/`)
- `types.py` - Order types, position sides, action enums
- `exceptions.py` - Execution-specific error classes

### Portfolio (`portfolio/`)
- `manager.py` - PortfolioManager class
  - Multi-symbol position and cash tracking
  - SQLite database for trade persistence
  - Realized/unrealized PnL calculation
  - Portfolio metrics (returns, drawdown, Sharpe ratio)

### Executors (`executors/`)
- `binance.py` - BinanceExecutor class (copied from rl-trading-lab)
  - Execute market BUY/SELL/HOLD orders
  - Position tracking per symbol
  - Commission calculation
  - Symbol precision and lot size handling

### Safety (`safety/`)
- `circuit_breaker.py` - SafetyGuard and ConnectionMonitor classes
  - Circuit breaker states (CLOSED/OPEN/MANUAL)
  - Drawdown monitoring
  - Trade rate limits (per hour/day)
  - Position size validation
  - Heartbeat and reconnection logic

### Streaming (`streaming/`)
- `binance.py` - BinanceStreamConsumer class (copied from rl-trading-lab)
  - WebSocket streaming of trade data
  - Multi-symbol support
  - Async callbacks for new bars/trades
  - Dollar volume bar aggregation (uses rl-trading-lab BarProcessor)

## Installation

```bash
# Already included in tools project
uv sync

# python-binance is added as a dependency
```

## Quick Start

### Portfolio Management

```python
from tools.execution.portfolio.manager import PortfolioManager

portfolio = PortfolioManager(
    initial_balance=10000,
    symbols=["BTCUSDT", "ETHUSDT"],
    db_path="portfolio.db"
)

# Record a trade
portfolio.record_trade(
    symbol="BTCUSDT",
    action="BUY",
    quantity=0.1,
    price=67000,
    commission=6.7
)

# Get portfolio statistics
stats = portfolio.get_stats()
print(f"Total return: {stats['total_return_pct']:.2f}%")
print(f"Sharpe ratio: {stats['sharpe_ratio']:.2f}")
```

### Order Execution (Testnet)

```python
from tools.execution.executors.binance import OrderExecutor

# Initialize executor
executor = OrderExecutor(
    api_key="your_testnet_key",
    api_secret="your_testnet_secret",
    testnet=True,
    commission_rate=0.001  # 0.1%
)

# Execute market order
result = executor.execute_action(
    symbol="BTCUSDT",
    action=1,  # BUY
    price=67000.0,
    max_position_size=1000
)

print(f"Order executed: {result['side']} {result['quantity']} @ ${result['price']}")
print(f"Position: {executor.get_position('BTCUSDT')}")
```

### Safety Guards

```python
from tools.execution.safety.circuit_breaker import SafetyGuard

guard = SafetyGuard(
    initial_balance=10000,
    max_drawdown=0.20,  # 20% max drawdown
    max_trades_per_hour=20,
    max_trades_per_day=100
)

# Check if trading is allowed
if guard.should_trade(current_balance=9500):
    # Execute trade
    guard.record_trade()
else:
    print(f"Circuit breaker: {guard.get_state()}")
    print(f"Violations: {guard.get_violations()}")
```

## Testnet Setup

1. Get Binance testnet API keys:
   ```
   https://testnet.binance.vision/
   ```

2. Set environment variables:
   ```bash
   export BINANCE_TESTNET_KEY="your_key"
   export BINANCE_TESTNET_SECRET="your_secret"
   ```

3. Use `testnet=True` when initializing executors and streams

## Refactoring Needed

This is an initial extraction from rl-trading-lab. Before production use:

### High Priority
1. **Remove RL dependencies**:
   - `executor.py`: Remove `Action` enum, use string literals
   - `stream_consumer.py`: Remove dependency on `BarProcessor` from rl-trading-lab

2. **Create base classes**:
   - `executors/base.py`: Abstract executor interface
   - `streaming/base.py`: Abstract stream interface

3. **Split safety.py**:
   - Extract `ConnectionMonitor` to `safety/connection.py`
   - Keep `SafetyGuard` in `safety/circuit_breaker.py`

4. **Fix imports**:
   - Update all internal imports to use `tools.execution.*`
   - Remove references to rl-trading-lab modules

### Medium Priority
5. **Add tests**:
   - Unit tests for portfolio accounting
   - Unit tests for circuit breaker logic
   - Integration tests with mocked Binance API

6. **Improve streaming**:
   - Use `tools.sampling` for bar aggregation instead of rl-trading-lab
   - Make bar creation optional
   - Add support for raw trade callbacks

### Low Priority
7. **Add mock executor** for paper trading
8. **Add limit order support**
9. **Add dashboard** (optional Rich TUI)

## Integration with tools/factors

The execution module can be integrated with the `tools/factors` portfolio backtesting:

1. Use `tools/factors/portfolio/weights.py` to compute factor-based weights
2. Use `tools/execution/executors/binance.py` to execute rebalancing trades
3. Use `tools/execution/portfolio/manager.py` to track live portfolio performance

Example integration will be added after refactoring.

## Related Projects

- **rl-trading-lab**: Source of this extraction
  - Location: `~/trading_project/rl-trading-lab/src/rl_trading_lab/live/`
  - Status: Verified working on Binance testnet (Nov 5, 2025)
  - Reference: See `TESTNET_VERIFICATION_REPORT.md` in rl-trading-lab

- **tools/factors**: Factor backtesting framework
  - Portfolio weighting: `tools/factors/portfolio/weights.py`
  - Backtesting: `tools/factors/portfolio/backtest.py`
  - Can be combined with execution module for live trading

## Future Plans

This module will eventually be extracted into a standalone library:
- Package name: TBD
- Scope: Exchange-agnostic execution infrastructure
- Multi-exchange support: Binance, Coinbase, Kraken, etc.
- Advanced order types: Limit, stop-loss, OCO, iceberg

## Contributing

Current status: **Development branch (feature/testnet)**

Before making changes:
1. Review the refactoring checklist above
2. Ensure changes maintain backward compatibility with rl-trading-lab
3. Add tests for new functionality
4. Update this README

## License

MIT (same as parent tools project)
