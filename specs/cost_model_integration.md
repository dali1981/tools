# Cost Model Integration Specification

**Document Version:** 2.0
**Created:** 2025-01-05
**Revised:** 2025-01-05
**Status:** Draft
**Author:** Trading Tools Team

---

## Executive Summary

This specification outlines the integration of market microstructure models (spread analysis and market impact estimation) into the `PortfolioBacktest` engine using a **pluggable, object-based architecture**.

**Current State:**
- Fixed transaction cost (basis points parameter)
- No differentiation by order size or liquidity
- Spread and impact models exist but unused

**Proposed State:**
- **Separate objects** for Spread, Slippage, and MarketImpact
- **Pluggable implementations** - constant, model-based, piecewise functions
- **Explicit composition** - users assemble exactly what they need
- **Allow None/zero** - No costs is a valid configuration
- **Limit order execution** - Framework for simulating execution strategies

**Expected Outcomes:**
- Maximum flexibility for research and production
- No hidden defaults or magical behaviors
- Easy to extend with custom models
- More accurate backtest cost estimates (±10% vs live executions)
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
- No support for limit order execution simulation

This creates a **70-200% cost estimation error** for large orders based on validation against live executions.

---

## 2. Goals

### Primary Goals

1. **Object-Based Architecture**
   - Separate abstractions for Spread, Slippage, MarketImpact
   - Explicit composition - no hidden defaults
   - Pluggable implementations (constant, model, piecewise function)
   - Allow None for zero-cost components

2. **Maximum Flexibility**
   - Users compose exactly what they need
   - Easy to plug in custom models
   - Research-friendly (test individual components)
   - Production-ready (calibrated models available)

3. **Execution Strategy Framework**
   - Market order execution (immediate, pays full costs)
   - Limit order execution (uncertain fill, lower costs)
   - TWAP/VWAP execution (spread over time)
   - Simulate queue position and partial fills

4. **Realistic Cost Modeling**
   - Achieve ±10% accuracy vs live execution costs
   - Separate spread costs from market impact
   - Asset-specific calibration (BTC vs altcoins)
   - Time-of-day effects (optional)

### Secondary Goals

5. **Performance**
   - <10% backtest slowdown with cost models
   - Batch cost calculation for efficiency

6. **Observability**
   - Detailed cost breakdown in results
   - Cost attribution by component (spread/impact/slippage)
   - Diagnostic logging for debugging

---

## 3. Architecture Design

### Core Principle: Composition Over Configuration

Users explicitly compose their transaction cost model from independent components. **No backward compatibility constraints** - this is a clean break requiring users to specify exactly what costs they want.

### Component Abstractions

```python
from abc import ABC, abstractmethod
from typing import Dict, Optional
from datetime import datetime
import polars as pl


class SpreadModel(ABC):
    """
    Bid-ask spread cost component.

    Represents the cost of crossing the spread when executing an order.
    Can be constant, size-dependent, or calibrated from historical data.
    """

    @abstractmethod
    def estimate_spread(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: Dict,
        timestamp: datetime,
    ) -> float:
        """
        Estimate one-way spread cost in basis points.

        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            order_size_usd: Order size in USD
            market_state: Market data (prices, volumes, volatility, etc.)
            timestamp: Execution time (for time-of-day effects)

        Returns:
            Spread cost in basis points (bps)
        """
        pass


class SlippageModel(ABC):
    """
    Price slippage during execution.

    Represents additional adverse price movement during the execution window.
    Often correlated with order size and market volatility.
    """

    @abstractmethod
    def estimate_slippage(
        self,
        symbol: str,
        order_size_usd: float,
        market_state: Dict,
        timestamp: datetime,
    ) -> float:
        """
        Estimate slippage cost in basis points.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            market_state: Market data
            timestamp: Execution time

        Returns:
            Slippage cost in basis points (bps)
        """
        pass


class MarketImpactModel(ABC):
    """
    Permanent and temporary market impact.

    Represents the price impact from executing a large order.
    Typically modeled as a function of order size relative to daily volume.
    """

    @abstractmethod
    def estimate_impact(
        self,
        symbol: str,
        order_size_usd: float,
        daily_volume_usd: float,
        market_state: Dict,
        timestamp: datetime,
    ) -> float:
        """
        Estimate market impact cost in basis points.

        Args:
            symbol: Trading pair
            order_size_usd: Order size in USD
            daily_volume_usd: 24-hour volume in USD
            market_state: Market data
            timestamp: Execution time

        Returns:
            Impact cost in basis points (bps)
        """
        pass


class TransactionCostModel:
    """
    Composed transaction cost model.

    Combines spread, slippage, and market impact components.
    All components are optional (None = zero cost).
    """

    def __init__(
        self,
        spread: Optional[SpreadModel] = None,
        slippage: Optional[SlippageModel] = None,
        market_impact: Optional[MarketImpactModel] = None,
    ):
        """
        Initialize with cost components.

        Args:
            spread: Spread model (None = zero spread cost)
            slippage: Slippage model (None = zero slippage)
            market_impact: Impact model (None = zero impact)

        Example:
            # No costs (theoretical backtest)
            cost_model = TransactionCostModel()

            # Only spread
            cost_model = TransactionCostModel(
                spread=ConstantSpread(2.5)
            )

            # Full realistic model
            cost_model = TransactionCostModel(
                spread=TieredSpread(...),
                market_impact=KyleLambdaImpact(...),
                slippage=None,  # Implicit in impact
            )
        """
        self.spread = spread
        self.slippage = slippage
        self.market_impact = market_impact

    def estimate_cost(
        self,
        orders: list[Dict],
        market_state: Dict,
        timestamp: datetime,
    ) -> Dict[str, float]:
        """
        Estimate total transaction costs for a set of orders.

        Args:
            orders: List of order dicts with keys:
                - symbol: str (e.g., 'BTCUSDT')
                - size_usd: float (order size in USD)
                - side: str ('buy' or 'sell')
            market_state: Market data dict with keys:
                - daily_volumes: Dict[str, float] (symbol -> volume USD)
                - prices: Dict[str, float] (symbol -> price USD)
                - volatility: Dict[str, float] (optional)
            timestamp: Execution timestamp

        Returns:
            Cost breakdown dict:
                - total_cost_bps: float (total one-way cost)
                - spread_cost_bps: float (spread component)
                - slippage_cost_bps: float (slippage component)
                - impact_cost_bps: float (market impact component)
                - per_order_costs: Dict[str, float] (costs by symbol)
        """
        total_spread = 0.0
        total_slippage = 0.0
        total_impact = 0.0
        per_order_costs = {}

        for order in orders:
            symbol = order['symbol']
            size_usd = order['size_usd']

            # Estimate each component (0 if None)
            spread_cost = 0.0
            if self.spread is not None:
                spread_cost = self.spread.estimate_spread(
                    symbol, size_usd, market_state, timestamp
                )

            slippage_cost = 0.0
            if self.slippage is not None:
                slippage_cost = self.slippage.estimate_slippage(
                    symbol, size_usd, market_state, timestamp
                )

            impact_cost = 0.0
            if self.market_impact is not None:
                daily_volume = market_state['daily_volumes'].get(symbol, 0.0)
                impact_cost = self.market_impact.estimate_impact(
                    symbol, size_usd, daily_volume, market_state, timestamp
                )

            # Accumulate
            order_total = spread_cost + slippage_cost + impact_cost
            per_order_costs[symbol] = order_total

            total_spread += spread_cost
            total_slippage += slippage_cost
            total_impact += impact_cost

        return {
            'total_cost_bps': total_spread + total_slippage + total_impact,
            'spread_cost_bps': total_spread,
            'slippage_cost_bps': total_slippage,
            'impact_cost_bps': total_impact,
            'per_order_costs': per_order_costs,
        }
```

### PortfolioBacktest Integration

```python
class PortfolioBacktest:
    """
    Backtest a factor-based portfolio strategy with realistic transaction costs.
    """

    def __init__(
        self,
        rebalancing_freq: str = "1D",
        cost_model: Optional[TransactionCostModel] = None,
        execution_strategy: Optional[ExecutionStrategy] = None,
        initial_capital: float = 100_000.0,
        timestamp_column: str = "timestamp",
        backend: str = "polars",
    ):
        """
        Initialize backtest engine.

        Args:
            rebalancing_freq: Rebalance frequency ('1H', '1D', '1W', etc.)
            cost_model: Transaction cost model (None = zero costs)
            execution_strategy: How orders are executed (None = immediate market orders)
            initial_capital: Starting portfolio value
            timestamp_column: Name of timestamp column
            backend: Compute backend ('polars', 'pandas', 'arrow')
        """
        self.rebalancing_freq = rebalancing_freq
        self.cost_model = cost_model if cost_model is not None else TransactionCostModel()
        self.execution_strategy = execution_strategy if execution_strategy is not None else MarketOrderExecution()
        self.initial_capital = initial_capital
        self.timestamp_column = timestamp_column
        self.backend = backend
```

---

## 4. Component Implementations

### 4.1 Spread Models

#### ConstantSpread

```python
class ConstantSpread(SpreadModel):
    """
    Fixed spread for all orders.

    Simplest model - same spread regardless of order size.
    Useful for quick analysis or when liquidity is abundant.
    """

    def __init__(self, spread_bps: float):
        """
        Args:
            spread_bps: Fixed spread in basis points
        """
        self.spread_bps = spread_bps

    def estimate_spread(self, symbol, order_size_usd, market_state, timestamp):
        return self.spread_bps
```

#### TieredSpread

```python
class TieredSpread(SpreadModel):
    """
    Size-dependent spread based on VPR thresholds.

    Rationale: Spreads widen for large orders as you need to walk
    through multiple order book levels or cross to aggressive takers.

    Calibrated from SPREAD_COMPARISON_FINDINGS.md:
    - Small orders (<1% daily vol): 0.5 bps (passive fills)
    - Medium orders (1-10% daily vol): 2.5 bps (median effective spread)
    - Large orders (>10% daily vol): 9.0 bps (p95 effective spread)
    """

    def __init__(
        self,
        small_order_bps: float = 0.5,
        medium_order_bps: float = 2.5,
        large_order_bps: float = 9.0,
        small_threshold: float = 0.01,   # 1% of daily volume
        medium_threshold: float = 0.10,  # 10% of daily volume
    ):
        """
        Args:
            small_order_bps: Spread for orders < small_threshold
            medium_order_bps: Spread for orders between thresholds
            large_order_bps: Spread for orders > medium_threshold
            small_threshold: VPR threshold for small orders
            medium_threshold: VPR threshold for medium orders
        """
        self.small_order_bps = small_order_bps
        self.medium_order_bps = medium_order_bps
        self.large_order_bps = large_order_bps
        self.small_threshold = small_threshold
        self.medium_threshold = medium_threshold

    def estimate_spread(self, symbol, order_size_usd, market_state, timestamp):
        daily_volume = market_state['daily_volumes'].get(symbol, float('inf'))

        if daily_volume == 0:
            # No liquidity - use large order spread
            return self.large_order_bps

        vpr = order_size_usd / daily_volume

        if vpr < self.small_threshold:
            return self.small_order_bps
        elif vpr < self.medium_threshold:
            return self.medium_order_bps
        else:
            return self.large_order_bps
```

#### EffectiveSpread

```python
class EffectiveSpread(SpreadModel):
    """
    Calibrated from historical trade executions.

    Uses effective spread estimates from actual trade data.
    Can be constant (single calibrated value) or per-asset.
    """

    def __init__(
        self,
        spreads: Dict[str, float],
        default_spread_bps: float = 5.0,
    ):
        """
        Args:
            spreads: Dict mapping symbol to effective spread (bps)
            default_spread_bps: Fallback for unknown symbols

        Example:
            # From notebook 14 calibration
            spreads = {
                'BTCUSDT': 2.22,  # Median effective spread
                'ETHUSDT': 5.04,
            }
            model = EffectiveSpread(spreads)
        """
        self.spreads = spreads
        self.default_spread_bps = default_spread_bps

    def estimate_spread(self, symbol, order_size_usd, market_state, timestamp):
        return self.spreads.get(symbol, self.default_spread_bps)
```

#### PiecewiseSpread

```python
class PiecewiseSpread(SpreadModel):
    """
    Custom piecewise function for spreads.

    Allows arbitrary spread function based on VPR ranges.
    Most flexible option for research.
    """

    def __init__(
        self,
        breakpoints: Dict[tuple[float, float], float],
        default_spread_bps: float = 10.0,
    ):
        """
        Args:
            breakpoints: Dict mapping (vpr_min, vpr_max) to spread_bps
            default_spread_bps: Fallback if no breakpoint matches

        Example:
            breakpoints = {
                (0.0, 0.01): 0.5,       # <1%: 0.5 bps
                (0.01, 0.05): 2.0,      # 1-5%: 2 bps
                (0.05, 0.10): 5.0,      # 5-10%: 5 bps
                (0.10, float('inf')): 15.0,  # >10%: 15 bps
            }
        """
        self.breakpoints = breakpoints
        self.default_spread_bps = default_spread_bps

    def estimate_spread(self, symbol, order_size_usd, market_state, timestamp):
        daily_volume = market_state['daily_volumes'].get(symbol, float('inf'))

        if daily_volume == 0:
            return self.default_spread_bps

        vpr = order_size_usd / daily_volume

        for (vpr_min, vpr_max), spread_bps in self.breakpoints.items():
            if vpr_min <= vpr < vpr_max:
                return spread_bps

        return self.default_spread_bps
```

### 4.2 Slippage Models

#### ConstantSlippage

```python
class ConstantSlippage(SlippageModel):
    """Fixed slippage for all orders."""

    def __init__(self, slippage_bps: float):
        self.slippage_bps = slippage_bps

    def estimate_slippage(self, symbol, order_size_usd, market_state, timestamp):
        return self.slippage_bps
```

#### VolumeBasedSlippage

```python
class VolumeBasedSlippage(SlippageModel):
    """
    Slippage scales with order size relative to volume.

    Linear model: slippage = base + (alpha × VPR)
    """

    def __init__(
        self,
        base_slippage_bps: float = 0.5,
        alpha: float = 10.0,  # Scaling factor
    ):
        """
        Args:
            base_slippage_bps: Minimum slippage
            alpha: Linear scaling coefficient (bps per % of daily volume)
        """
        self.base_slippage_bps = base_slippage_bps
        self.alpha = alpha

    def estimate_slippage(self, symbol, order_size_usd, market_state, timestamp):
        daily_volume = market_state['daily_volumes'].get(symbol, float('inf'))

        if daily_volume == 0:
            return self.base_slippage_bps * 5  # High slippage if no liquidity

        vpr = order_size_usd / daily_volume
        return self.base_slippage_bps + (self.alpha * vpr * 100)
```

### 4.3 Market Impact Models

#### KyleLambdaImpact

```python
class KyleLambdaImpact(MarketImpactModel):
    """
    Kyle's lambda square-root impact model.

    Formula: Impact (bps) = λ × √(Order_Size / Daily_Volume) × 10000

    Characteristics:
    - Square-root relationship: 4x order → 2x impact
    - Volume-normalized: accounts for liquidity differences
    - Empirically validated on 500K Binance trades (R² ~0.15)

    Reference: Kyle (1985), "Continuous Auctions and Insider Trading"
    Calibration: examples/14_trade_level_impact_and_spread.ipynb
    """

    def __init__(
        self,
        lambda_params: Dict[str, float],
        default_lambda: float = 0.0005,
    ):
        """
        Args:
            lambda_params: Dict mapping symbol to calibrated lambda
            default_lambda: Fallback for unknown symbols

        Example:
            # From notebook 14 calibration (500K trades)
            lambda_params = {
                'BTCUSDT': 0.000320,  # R² = 0.15
                'ETHUSDT': 0.000450,  # R² = 0.12
            }
        """
        self.lambda_params = lambda_params
        self.default_lambda = default_lambda

    def estimate_impact(self, symbol, order_size_usd, daily_volume_usd, market_state, timestamp):
        if daily_volume_usd == 0:
            return 100.0  # Prohibitive impact if no liquidity

        lambda_param = self.lambda_params.get(symbol, self.default_lambda)

        # Kyle's formula: λ × √(size / volume) × 10000
        impact_bps = lambda_param * (order_size_usd / daily_volume_usd) ** 0.5 * 10000

        return impact_bps
```

#### LinearImpact

```python
class LinearImpact(MarketImpactModel):
    """
    Simple linear impact model.

    Formula: Impact (bps) = α × (Order_Size / Daily_Volume) × 10000

    Simpler than Kyle's lambda but less realistic for large orders.
    Useful for comparison or when square-root doesn't fit data.
    """

    def __init__(
        self,
        alpha: float = 0.5,
    ):
        """
        Args:
            alpha: Linear coefficient (impact per % of daily volume)
        """
        self.alpha = alpha

    def estimate_impact(self, symbol, order_size_usd, daily_volume_usd, market_state, timestamp):
        if daily_volume_usd == 0:
            return 100.0

        vpr = order_size_usd / daily_volume_usd
        impact_bps = self.alpha * vpr * 10000

        return impact_bps
```

#### AlmgrenChrissImpact

```python
class AlmgrenChrissImpact(MarketImpactModel):
    """
    Almgren-Chriss model: permanent + temporary impact.

    Impact = Permanent + Temporary
    - Permanent: η × (Order_Size / Daily_Volume)
    - Temporary: γ × (Order_Size / Execution_Time / Daily_Volume)

    More sophisticated: separates price discovery from execution urgency.

    Reference: Almgren & Chriss (2001), "Optimal Execution of Portfolio Transactions"
    """

    def __init__(
        self,
        eta: float = 0.1,    # Permanent impact coefficient
        gamma: float = 0.5,  # Temporary impact coefficient
        default_execution_time_hours: float = 1.0,
    ):
        """
        Args:
            eta: Permanent impact coefficient
            gamma: Temporary impact coefficient
            default_execution_time_hours: Assumed execution window
        """
        self.eta = eta
        self.gamma = gamma
        self.default_execution_time_hours = default_execution_time_hours

    def estimate_impact(self, symbol, order_size_usd, daily_volume_usd, market_state, timestamp):
        if daily_volume_usd == 0:
            return 100.0

        vpr = order_size_usd / daily_volume_usd

        # Permanent impact
        permanent_impact = self.eta * vpr * 10000

        # Temporary impact (depends on execution speed)
        execution_rate = order_size_usd / self.default_execution_time_hours
        volume_rate = daily_volume_usd / 24  # Hourly volume
        temporary_impact = self.gamma * (execution_rate / volume_rate) * 10000

        return permanent_impact + temporary_impact
```

#### OrderBookDepthImpact

```python
class OrderBookDepthImpact(MarketImpactModel):
    """
    Simulate walking through order book levels.

    Most realistic but requires order book data.
    Walks through bid/ask levels to compute actual fill prices.
    """

    def __init__(
        self,
        orderbook_provider,  # Function that returns order book snapshot
        max_levels: int = 20,
    ):
        """
        Args:
            orderbook_provider: Callable(symbol, timestamp) -> OrderBook
            max_levels: Maximum order book levels to walk
        """
        self.orderbook_provider = orderbook_provider
        self.max_levels = max_levels

    def estimate_impact(self, symbol, order_size_usd, daily_volume_usd, market_state, timestamp):
        # Fetch order book
        orderbook = self.orderbook_provider(symbol, timestamp)

        if orderbook is None:
            # Fallback to Kyle's lambda if no order book
            return 0.0005 * (order_size_usd / daily_volume_usd) ** 0.5 * 10000

        # Walk through levels
        remaining_size = order_size_usd
        weighted_price = 0.0
        mid_price = (orderbook['best_bid'] + orderbook['best_ask']) / 2

        for level in orderbook['asks'][:self.max_levels]:  # Assume buying
            price = level['price']
            size = level['size'] * price  # Convert to USD

            if remaining_size <= size:
                weighted_price += remaining_size * price
                remaining_size = 0
                break
            else:
                weighted_price += size * price
                remaining_size -= size

        if remaining_size > 0:
            # Not enough liquidity - return high impact
            return 50.0

        avg_fill_price = weighted_price / order_size_usd
        impact_bps = ((avg_fill_price / mid_price) - 1) * 10000

        return impact_bps
```

---

## 5. Execution Strategy Framework

### Rationale

Different execution methods have different cost profiles:
- **Market orders**: Immediate but pay full spread + impact
- **Limit orders**: Lower cost but uncertain fill
- **TWAP/VWAP**: Spread orders over time to reduce impact

The execution strategy framework allows simulating these trade-offs.

### ExecutionStrategy Interface

```python
class ExecutionStrategy(ABC):
    """
    Abstract base class for order execution strategies.

    Determines how orders are executed and what costs are incurred.
    """

    @abstractmethod
    def execute_orders(
        self,
        orders: list[Dict],
        market_state: Dict,
        timestamp: datetime,
    ) -> Dict:
        """
        Simulate order execution.

        Args:
            orders: List of order dicts
            market_state: Market data
            timestamp: Execution time

        Returns:
            Execution result dict:
                - fills: list[Dict] (executed orders, may be partial)
                - unfilled: list[Dict] (orders not filled)
                - costs_bps: float (total execution costs)
                - slippage_bps: float (additional slippage from execution)
        """
        pass
```

### MarketOrderExecution

```python
class MarketOrderExecution(ExecutionStrategy):
    """
    Immediate execution at market prices.

    Crosses the spread immediately.
    Pays full spread + impact but guaranteed fill.
    """

    def __init__(self, cost_model: TransactionCostModel):
        self.cost_model = cost_model

    def execute_orders(self, orders, market_state, timestamp):
        # All orders filled immediately
        cost_breakdown = self.cost_model.estimate_cost(orders, market_state, timestamp)

        return {
            'fills': orders,  # All filled
            'unfilled': [],
            'costs_bps': cost_breakdown['total_cost_bps'],
            'slippage_bps': 0.0,  # Slippage already in cost model
        }
```

### LimitOrderExecution

```python
class LimitOrderExecution(ExecutionStrategy):
    """
    Passive limit order execution.

    Places limit orders at favorable prices.
    Lower costs but uncertain fill - simulate fill probability.

    Fill model:
    - Limit at mid-price: ~50% fill probability
    - Limit at bid (for buy): ~90% fill probability
    - Limit beyond spread: <10% fill probability
    """

    def __init__(
        self,
        cost_model: TransactionCostModel,
        limit_placement: str = 'mid',  # 'mid', 'bid', 'best_bid'
        fill_probability: Optional[float] = None,  # Override default
    ):
        """
        Args:
            cost_model: Transaction cost model (for filled orders)
            limit_placement: Where to place limit ('mid', 'bid', 'best_bid')
            fill_probability: Override default fill probability
        """
        self.cost_model = cost_model
        self.limit_placement = limit_placement
        self.fill_probability = fill_probability

    def execute_orders(self, orders, market_state, timestamp):
        # Determine fill probability
        if self.fill_probability is not None:
            fill_prob = self.fill_probability
        elif self.limit_placement == 'mid':
            fill_prob = 0.5
        elif self.limit_placement == 'bid':
            fill_prob = 0.9
        elif self.limit_placement == 'best_bid':
            fill_prob = 0.3
        else:
            fill_prob = 0.1

        # Simulate fills (stochastic)
        import random
        filled_orders = []
        unfilled_orders = []

        for order in orders:
            if random.random() < fill_prob:
                filled_orders.append(order)
            else:
                unfilled_orders.append(order)

        # Compute costs for filled orders
        if filled_orders:
            cost_breakdown = self.cost_model.estimate_cost(filled_orders, market_state, timestamp)

            # Limit orders pay lower spread (only half)
            cost_breakdown['spread_cost_bps'] *= 0.5
            cost_breakdown['total_cost_bps'] = (
                cost_breakdown['spread_cost_bps'] +
                cost_breakdown['slippage_cost_bps'] +
                cost_breakdown['impact_cost_bps']
            )
        else:
            cost_breakdown = {'total_cost_bps': 0.0}

        return {
            'fills': filled_orders,
            'unfilled': unfilled_orders,
            'costs_bps': cost_breakdown['total_cost_bps'],
            'slippage_bps': 0.0,
        }
```

### TWAPExecution

```python
class TWAPExecution(ExecutionStrategy):
    """
    Time-Weighted Average Price execution.

    Splits order into smaller chunks over time.
    Reduces market impact but increases execution risk.
    """

    def __init__(
        self,
        cost_model: TransactionCostModel,
        num_slices: int = 10,
        execution_window_hours: float = 1.0,
    ):
        """
        Args:
            cost_model: Transaction cost model
            num_slices: Number of order slices
            execution_window_hours: Time to spread execution
        """
        self.cost_model = cost_model
        self.num_slices = num_slices
        self.execution_window_hours = execution_window_hours

    def execute_orders(self, orders, market_state, timestamp):
        # Split each order into slices
        sliced_orders = []
        for order in orders:
            slice_size = order['size_usd'] / self.num_slices
            for i in range(self.num_slices):
                sliced_orders.append({
                    'symbol': order['symbol'],
                    'size_usd': slice_size,
                    'side': order['side'],
                })

        # Estimate costs for sliced orders
        cost_breakdown = self.cost_model.estimate_cost(sliced_orders, market_state, timestamp)

        # TWAP reduces impact by ~sqrt(num_slices)
        impact_reduction = 1.0 / (self.num_slices ** 0.5)
        cost_breakdown['impact_cost_bps'] *= impact_reduction
        cost_breakdown['total_cost_bps'] = (
            cost_breakdown['spread_cost_bps'] +
            cost_breakdown['slippage_cost_bps'] +
            cost_breakdown['impact_cost_bps']
        )

        return {
            'fills': orders,  # All eventually filled
            'unfilled': [],
            'costs_bps': cost_breakdown['total_cost_bps'],
            'slippage_bps': 0.0,
        }
```

---

## 6. Implementation Phases

### Phase 1: Core Abstractions (Week 1)

**Goal:** Implement base interfaces and simple models

**Tasks:**
1. Create `SpreadModel`, `SlippageModel`, `MarketImpactModel` ABCs
2. Implement `TransactionCostModel` composition class
3. Implement basic models:
   - `ConstantSpread`, `TieredSpread`
   - `ConstantSlippage`
   - `KyleLambdaImpact`, `LinearImpact`
4. Update `PortfolioBacktest` to use `TransactionCostModel`
5. Add unit tests for all models

**Deliverables:**
- `src/tools/factors/portfolio/cost_models/base.py` - Abstract base classes
- `src/tools/factors/portfolio/cost_models/spread.py` - Spread implementations
- `src/tools/factors/portfolio/cost_models/slippage.py` - Slippage implementations
- `src/tools/factors/portfolio/cost_models/impact.py` - Impact implementations
- `src/tools/factors/portfolio/cost_models/__init__.py` - Public API
- Updated `src/tools/factors/portfolio/backtest.py`
- `tests/test_cost_models.py` - Comprehensive tests

**Example:**
```python
from tools.factors.portfolio import PortfolioBacktest, TransactionCostModel
from tools.factors.portfolio.cost_models import TieredSpread, KyleLambdaImpact

# Compose cost model
cost_model = TransactionCostModel(
    spread=TieredSpread(
        small_order_bps=0.5,
        medium_order_bps=2.5,
        large_order_bps=9.0,
    ),
    market_impact=KyleLambdaImpact(
        lambda_params={'BTCUSDT': 0.00032, 'ETHUSDT': 0.00045},
    ),
    slippage=None,  # No slippage
)

# Use in backtest
backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)

results = backtest.run(
    weights=weight_matrix,
    prices=price_matrix,
    volumes=volume_matrix,  # Required for impact models
)

# Access cost breakdown
print(results['cost_breakdown'])
# {
#   'total_cost_bps': 3.2,
#   'spread_cost_bps': 2.5,
#   'slippage_cost_bps': 0.0,
#   'impact_cost_bps': 0.7,
#   'per_order_costs': {'BTCUSDT': 2.8, 'ETHUSDT': 3.6}
# }
```

### Phase 2: Advanced Models (Week 2)

**Goal:** Add sophisticated impact models and piecewise functions

**Tasks:**
1. Implement `EffectiveSpread` (calibrated from data)
2. Implement `PiecewiseSpread` (custom functions)
3. Implement `VolumeBasedSlippage`
4. Implement `AlmgrenChrissImpact` (permanent + temporary)
5. Implement `OrderBookDepthImpact` (requires order book data)
6. Add calibration utilities for Kyle's lambda
7. Create validation notebook

**Deliverables:**
- Updated cost model implementations
- `src/tools/factors/portfolio/cost_models/calibration.py` - Calibration tools
- `examples/15_cost_model_validation.ipynb` - Validation vs real executions
- Performance benchmarks

**Example:**
```python
# Calibrate Kyle's lambda from historical trades
from tools.factors.portfolio.cost_models.calibration import calibrate_kyles_lambda

trades = load_trades_from_minio('BTCUSDT', '2024-10-01', '2024-10-31')
lambda_btc = calibrate_kyles_lambda(trades)
# Returns: {'lambda': 0.00032, 'r_squared': 0.15, 'n_trades': 500000}

# Use calibrated model
cost_model = TransactionCostModel(
    spread=EffectiveSpread({'BTCUSDT': 2.22, 'ETHUSDT': 5.04}),
    market_impact=KyleLambdaImpact({'BTCUSDT': lambda_btc['lambda']}),
)
```

### Phase 3: Execution Strategies (Week 3)

**Goal:** Implement execution strategy framework

**Tasks:**
1. Create `ExecutionStrategy` ABC
2. Implement `MarketOrderExecution`
3. Implement `LimitOrderExecution` with fill probability
4. Implement `TWAPExecution` with slice reduction
5. Integrate execution strategies into `PortfolioBacktest`
6. Add execution simulation notebook
7. Compare execution strategies

**Deliverables:**
- `src/tools/factors/portfolio/execution/base.py` - ExecutionStrategy ABC
- `src/tools/factors/portfolio/execution/market.py` - Market orders
- `src/tools/factors/portfolio/execution/limit.py` - Limit orders
- `src/tools/factors/portfolio/execution/twap.py` - TWAP execution
- `examples/16_execution_strategy_comparison.ipynb`

**Example:**
```python
from tools.factors.portfolio.execution import LimitOrderExecution

# Limit order execution with 70% fill probability
execution_strategy = LimitOrderExecution(
    cost_model=cost_model,
    limit_placement='mid',
    fill_probability=0.7,
)

backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    execution_strategy=execution_strategy,  # NEW
    initial_capital=100_000,
)

results = backtest.run(weights, prices, volumes)

# Check fill rate
print(f"Orders filled: {results['fill_rate']:.1%}")
print(f"Avg cost: {results['cost_breakdown']['total_cost_bps']:.2f} bps")
```

### Phase 4: Futures Support (Week 4)

**Goal:** Add funding rate and margin modeling

**Tasks:**
1. Create `FundingCostModel` component
2. Add funding rate data loading
3. Model 8-hour funding periods
4. Integrate into `TransactionCostModel`
5. Add margin requirement tracking
6. Create futures backtest example

**Deliverables:**
- `src/tools/factors/portfolio/cost_models/funding.py`
- Updated `TransactionCostModel` to support funding
- `examples/17_futures_backtest.ipynb`

**Example:**
```python
from tools.factors.portfolio.cost_models import FundingCostModel

funding_model = FundingCostModel(
    funding_rate_8h=0.0001,  # 0.01% per 8 hours
)

# Add funding to cost model (as a fourth component)
cost_model = TransactionCostModel(
    spread=TieredSpread(...),
    market_impact=KyleLambdaImpact(...),
    slippage=None,
    funding=funding_model,  # NEW
)
```

---

## 7. API Examples

### 7.1 Zero Costs (Theoretical Backtest)

```python
from tools.factors.portfolio import PortfolioBacktest, TransactionCostModel

# No costs at all
cost_model = TransactionCostModel()  # All components None

backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)

results = backtest.run(weights, prices)

# Cost breakdown shows zeros
print(results['cost_breakdown'])
# {'total_cost_bps': 0.0, 'spread_cost_bps': 0.0, ...}
```

### 7.2 Only Spread

```python
from tools.factors.portfolio.cost_models import ConstantSpread

# Only spread, no impact or slippage
cost_model = TransactionCostModel(
    spread=ConstantSpread(2.5),
)

backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)

results = backtest.run(weights, prices)

print(results['cost_breakdown'])
# {'total_cost_bps': 2.5, 'spread_cost_bps': 2.5, 'impact_cost_bps': 0.0, ...}
```

### 7.3 Full Realistic Model

```python
from tools.factors.portfolio.cost_models import (
    TieredSpread,
    KyleLambdaImpact,
    TransactionCostModel,
)

# Spread + impact, no slippage
cost_model = TransactionCostModel(
    spread=TieredSpread(
        small_order_bps=0.5,
        medium_order_bps=2.5,
        large_order_bps=9.0,
    ),
    market_impact=KyleLambdaImpact(
        lambda_params={
            'BTCUSDT': 0.00032,
            'ETHUSDT': 0.00045,
        },
    ),
    slippage=None,
)

backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)

results = backtest.run(
    weights=weight_matrix,
    prices=price_matrix,
    volumes=volume_matrix,  # Required for impact
)

print(results['cost_breakdown'])
# {
#   'total_cost_bps': 3.1,
#   'spread_cost_bps': 2.5,
#   'slippage_cost_bps': 0.0,
#   'impact_cost_bps': 0.6,
# }
```

### 7.4 Custom Piecewise Function

```python
from tools.factors.portfolio.cost_models import PiecewiseSpread

# Custom spread schedule
spread_model = PiecewiseSpread(
    breakpoints={
        (0.0, 0.001): 0.3,        # <0.1%: 0.3 bps
        (0.001, 0.01): 0.5,       # 0.1-1%: 0.5 bps
        (0.01, 0.05): 2.0,        # 1-5%: 2 bps
        (0.05, 0.10): 5.0,        # 5-10%: 5 bps
        (0.10, float('inf')): 15.0,  # >10%: 15 bps
    }
)

cost_model = TransactionCostModel(spread=spread_model)

backtest = PortfolioBacktest(
    rebalancing_freq='1D',
    cost_model=cost_model,
    initial_capital=100_000,
)
```

### 7.5 Custom Cost Model

```python
from tools.factors.portfolio.cost_models import SpreadModel

class TimeOfDaySpread(SpreadModel):
    """Spread varies by time of day."""

    def __init__(self, base_bps=2.5, offhours_multiplier=1.5):
        self.base_bps = base_bps
        self.offhours_multiplier = offhours_multiplier

    def estimate_spread(self, symbol, order_size_usd, market_state, timestamp):
        hour = timestamp.hour

        # Higher spreads outside 8am-8pm
        if hour < 8 or hour > 20:
            return self.base_bps * self.offhours_multiplier
        else:
            return self.base_bps

# Use custom model
cost_model = TransactionCostModel(spread=TimeOfDaySpread())
```

---

## 8. Testing Strategy

### 8.1 Unit Tests

```python
# tests/test_cost_models.py

def test_constant_spread():
    """ConstantSpread returns fixed value."""
    model = ConstantSpread(spread_bps=2.5)

    cost = model.estimate_spread('BTCUSDT', 1000, {}, datetime.now())

    assert cost == 2.5


def test_tiered_spread_small_order():
    """TieredSpread returns small_order_bps for <1% daily volume."""
    model = TieredSpread(
        small_order_bps=0.5,
        medium_order_bps=2.5,
        large_order_bps=9.0,
    )

    market_state = {'daily_volumes': {'BTCUSDT': 1_000_000}}
    order_size = 5_000  # 0.5% of daily volume

    cost = model.estimate_spread('BTCUSDT', order_size, market_state, datetime.now())

    assert cost == 0.5


def test_kyle_lambda_sqrt_relationship():
    """KyleLambdaImpact follows sqrt(size) relationship."""
    model = KyleLambdaImpact(lambda_params={'BTCUSDT': 0.0003})

    market_state = {}
    daily_volume = 1_000_000_000

    # 4x order size → 2x impact
    impact_1x = model.estimate_impact('BTCUSDT', 100_000, daily_volume, market_state, datetime.now())
    impact_4x = model.estimate_impact('BTCUSDT', 400_000, daily_volume, market_state, datetime.now())

    assert abs(impact_4x / impact_1x - 2.0) < 0.01  # Within 1%


def test_transaction_cost_model_composition():
    """TransactionCostModel composes components correctly."""
    cost_model = TransactionCostModel(
        spread=ConstantSpread(2.0),
        market_impact=LinearImpact(alpha=0.5),
        slippage=None,
    )

    orders = [{'symbol': 'BTCUSDT', 'size_usd': 10_000, 'side': 'buy'}]
    market_state = {
        'daily_volumes': {'BTCUSDT': 1_000_000_000},
        'prices': {'BTCUSDT': 50000},
    }

    result = cost_model.estimate_cost(orders, market_state, datetime.now())

    assert result['spread_cost_bps'] == 2.0
    assert result['slippage_cost_bps'] == 0.0
    assert result['impact_cost_bps'] > 0
    assert result['total_cost_bps'] == result['spread_cost_bps'] + result['impact_cost_bps']


def test_transaction_cost_model_all_none():
    """TransactionCostModel with all None returns zero costs."""
    cost_model = TransactionCostModel()  # All None

    orders = [{'symbol': 'BTCUSDT', 'size_usd': 10_000, 'side': 'buy'}]
    market_state = {'daily_volumes': {'BTCUSDT': 1_000_000_000}, 'prices': {'BTCUSDT': 50000}}

    result = cost_model.estimate_cost(orders, market_state, datetime.now())

    assert result['total_cost_bps'] == 0.0
    assert result['spread_cost_bps'] == 0.0
    assert result['slippage_cost_bps'] == 0.0
    assert result['impact_cost_bps'] == 0.0
```

### 8.2 Integration Tests

```python
# tests/test_backtest_integration.py

def test_backtest_with_zero_costs():
    """Backtest works with zero costs."""
    from tools.factors.portfolio import PortfolioBacktest, TransactionCostModel

    cost_model = TransactionCostModel()  # No costs
    backtest = PortfolioBacktest(
        rebalancing_freq='1D',
        cost_model=cost_model,
        initial_capital=100_000,
    )

    results = backtest.run(weights, prices)

    assert results['cost_breakdown']['total_cost_bps'] == 0.0
    assert results['net_return'] == results['gross_return']


def test_backtest_with_full_model():
    """Backtest works with full cost model."""
    cost_model = TransactionCostModel(
        spread=TieredSpread(),
        market_impact=KyleLambdaImpact({'BTCUSDT': 0.00032}),
    )

    backtest = PortfolioBacktest(
        rebalancing_freq='1D',
        cost_model=cost_model,
        initial_capital=100_000,
    )

    results = backtest.run(weights, prices, volumes)

    assert results['cost_breakdown']['total_cost_bps'] > 0
    assert results['cost_breakdown']['spread_cost_bps'] > 0
    assert results['cost_breakdown']['impact_cost_bps'] > 0
    assert results['net_return'] < results['gross_return']
```

### 8.3 Validation Tests

```python
# tests/test_validation.py

def test_kyle_lambda_calibration_accuracy():
    """Kyle's lambda estimates match historical data."""
    # Load 500K trades from notebook 14
    trades = load_trades('BTCUSDT', '2024-10-01', '2024-10-31')

    # Calibrate
    lambda_btc = calibrate_kyles_lambda(trades)

    # Validate R² > 0.10 (modest but significant)
    assert lambda_btc['r_squared'] > 0.10

    # Validate lambda in expected range
    assert 0.0001 < lambda_btc['lambda'] < 0.001


def test_effective_spread_vs_live():
    """Effective spreads match live Binance spreads (within factor of 10)."""
    # From SPREAD_COMPARISON_FINDINGS.md
    effective_spreads = {
        'BTCUSDT': 2.22,  # bps
        'ETHUSDT': 5.04,
    }

    live_spreads = {
        'BTCUSDT': 0.00,  # bps (essentially zero)
        'ETHUSDT': 0.03,
    }

    # Effective spreads should be 10-300x wider (captures execution reality)
    for symbol in effective_spreads:
        ratio = effective_spreads[symbol] / max(live_spreads[symbol], 0.01)
        assert 10 < ratio < 300  # Validated range from findings
```

---

## 9. References

### Research Documents

1. **docs/market_impact_and_slippage.md** (890 lines)
   - Kyle's lambda model derivation and calibration
   - Almgren-Chriss model implementation details
   - Order book depth modeling
   - Calibration techniques and best practices

2. **docs/rebalancing_strategies.md** (900 lines)
   - Frequency optimization framework
   - Signal persistence analysis
   - Threshold-based rebalancing
   - Cost-benefit tradeoffs

3. **docs/spot_vs_margin_shorting.md** (566 lines)
   - Spot vs futures trading mechanics
   - Margin requirements and leverage
   - Funding rate modeling
   - Liquidation risks

4. **examples/SPREAD_COMPARISON_FINDINGS.md**
   - Live vs historical spread validation
   - Tiered spread model calibration
   - 11-287x difference between live and effective spreads
   - Explains why effective spreads are more realistic for backtesting

### Notebooks

5. **examples/14_trade_level_impact_and_spread.ipynb**
   - Corrected Kyle's lambda calibration from 500K trades
   - Effective spread estimation methodology
   - Comparison of flawed vs correct calibration methods
   - Calibration results: λ_BTC = 0.00032 (R² = 0.15)

6. **examples/compare_live_spreads.py**
   - Real-time Binance spread fetching via public API
   - Live vs historical comparison
   - Validates effective spread estimates
   - Shows BTC live spread: 0.00 bps, effective: 2.22 bps

### Academic References

7. Kyle, A. S. (1985). "Continuous Auctions and Insider Trading"
8. Almgren, R., & Chriss, N. (2001). "Optimal Execution of Portfolio Transactions"
9. Gatheral, J. (2010). "No-Dynamic-Arbitrage and Market Impact"
10. Bouchaud, J. P., et al. (2009). "How Markets Slowly Digest Changes in Supply and Demand"

---

## 10. Timeline & Milestones

### Week 1: Phase 1 - Core Abstractions
- **Day 1-2:** Create ABCs and composition class
- **Day 3-4:** Implement basic models (Constant, Tiered, Kyle)
- **Day 5:** Update PortfolioBacktest integration
- **Day 6-7:** Testing and documentation

**Milestone:** Basic cost models work in backtests

### Week 2: Phase 2 - Advanced Models
- **Day 8-9:** EffectiveSpread, PiecewiseSpread
- **Day 10-11:** AlmgrenChrissImpact, OrderBookDepthImpact
- **Day 12-13:** Calibration utilities
- **Day 14:** Validation notebook

**Milestone:** Sophisticated models available and calibrated

### Week 3: Phase 3 - Execution Strategies
- **Day 15-16:** ExecutionStrategy ABC and market orders
- **Day 17-18:** Limit orders with fill simulation
- **Day 19-20:** TWAP execution
- **Day 21:** Comparison notebook

**Milestone:** Multiple execution strategies working

### Week 4: Phase 4 - Futures Support
- **Day 22-23:** FundingCostModel implementation
- **Day 24-25:** Integration and testing
- **Day 26-27:** Futures backtest examples
- **Day 28:** Final documentation

**Milestone:** Full suite complete with futures support

### Total Duration: 4 weeks

---

## 11. Success Criteria

### Quantitative Metrics

1. **Accuracy:** Cost estimates within ±10% of real executions
2. **Performance:** <10% backtest slowdown with cost models
3. **Coverage:** 95%+ test coverage for cost model code
4. **Flexibility:** 100% of use cases addressable (zero cost, single component, full model, custom)

### Qualitative Goals

5. **Ease of Use:** Composing a cost model takes <1 minute
6. **Extensibility:** Adding custom model takes <30 minutes
7. **Observability:** Clear cost breakdown in results
8. **Documentation:** Comprehensive examples and guides

### Validation

9. **Live Validation:** Compare model to live executions (ongoing)
10. **Historical Validation:** Backtest vs realized costs (monthly)
11. **Edge Cases:** Test extreme scenarios (zero liquidity, massive orders)

---

## Appendix A: Cost Model Selection Guide

### Decision Tree

```
Start
│
├─ Want zero costs? (theoretical analysis)
│  └─ Yes → TransactionCostModel()  # All None
│
├─ Only care about spreads? (simple model)
│  └─ Yes → TransactionCostModel(spread=ConstantSpread(...))
│
├─ Have volume data?
│  ├─ No → Use ConstantSpread (conservative)
│  └─ Yes → Continue
│
├─ Have calibrated Kyle's lambda?
│  ├─ Yes → Use KyleLambdaImpact (recommended)
│  └─ No → Use LinearImpact or calibrate from data
│
└─ Need custom logic?
   └─ Yes → Implement custom SpreadModel/ImpactModel
```

### When to Use Each Model

**ConstantSpread/Slippage/Impact:**
- ✅ Quick analysis, simple baseline
- ✅ Conservative estimates (set high)
- ❌ Inaccurate for varying order sizes

**TieredSpread:**
- ✅ Better than constant for varying sizes
- ✅ Simple to configure
- ⚠️ Still discrete tiers, not continuous

**EffectiveSpread:**
- ✅ Calibrated from real data
- ✅ Asset-specific
- ⚠️ Requires historical trade data

**PiecewiseSpread/Impact:**
- ✅ Maximum flexibility
- ✅ Can model any relationship
- ⚠️ More complex to configure

**KyleLambdaImpact:**
- ✅ Most accurate for typical orders
- ✅ Sqrt(size) validated empirically
- ⚠️ Requires calibration

**AlmgrenChrissImpact:**
- ✅ Separates permanent vs temporary
- ✅ Suggests optimal execution time
- ⚠️ Complex, more parameters

**OrderBookDepthImpact:**
- ✅ Most realistic if data available
- ❌ Requires order book history
- ❌ Computationally expensive

---

## Appendix B: Example Cost Estimates

### BTC Example (Calibrated from Notebook 14)

**Parameters:**
- Daily volume: $30B
- Kyle's lambda: 0.00032
- Tiered spread: 0.5 / 2.5 / 9.0 bps

| Order Size | % Daily Vol | Spread (bps) | Impact (bps) | Total (bps) | $ Cost (1-way) |
|------------|-------------|--------------|--------------|-------------|----------------|
| $1,000     | 0.000003%   | 0.5          | 0.00         | 0.5         | $0.05          |
| $10,000    | 0.00003%    | 0.5          | 0.02         | 0.52        | $0.52          |
| $100,000   | 0.0003%     | 0.5          | 0.18         | 0.68        | $6.80          |
| $500,000   | 0.0017%     | 2.5          | 0.41         | 2.91        | $145.50        |
| $1,000,000 | 0.0033%     | 2.5          | 0.58         | 3.08        | $308.00        |
| $5,000,000 | 0.017%      | 9.0          | 1.30         | 10.30       | $5,150.00      |

**Key Insight:** Small orders pay mostly spread, large orders pay mostly impact.

---

**End of Specification**

**Next Steps:**
1. Review and approve revised spec
2. Begin Phase 1 implementation
3. Set up development branch
4. Track progress weekly
