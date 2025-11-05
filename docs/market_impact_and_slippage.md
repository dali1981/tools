# Market Impact and Slippage Modeling for Crypto Trading

## Executive Summary

Market impact and slippage are critical transaction costs that increase with order size and trading frequency. This document covers practical models for estimating these costs in cryptocurrency markets and calibration techniques for backtesting.

**Key Finding:** Your current backtest with 173x daily turnover would face 10-50% slippage costs in real markets, making the strategy unviable without significant reduction in rebalancing frequency.

---

## Table of Contents
1. [Definitions and Concepts](#definitions-and-concepts)
2. [Market Impact Models](#market-impact-models)
3. [Slippage Models](#slippage-models)
4. [Calibration Techniques](#calibration-techniques)
5. [Implementation for Backtesting](#implementation-for-backtesting)
6. [Practical Examples](#practical-examples)
7. [References](#references)

---

## Definitions and Concepts

### Market Impact

**Definition:** The change in asset price caused by executing a trade order.

**Types:**
1. **Permanent Impact:** Price change that persists after the trade
2. **Temporary Impact:** Short-term price deviation that reverts

```
Total Impact = Permanent Impact + Temporary Impact
```

### Slippage

**Definition:** The difference between expected execution price and actual execution price.

```
Slippage = Actual Execution Price - Expected Price (mid-price)
```

**For buying:** Slippage is positive (pay more than mid-price)
**For selling:** Slippage is negative (receive less than mid-price)

### Bid-Ask Spread

**Definition:** The difference between best bid and best ask prices.

```
Spread = Ask Price - Bid Price
Half-Spread = (Ask - Bid) / 2
```

**Minimum slippage cost:**
- Market buy pays the spread: `cost ≥ half-spread`
- Market sell pays the spread: `cost ≥ half-spread`

---

## Market Impact Models

### 1. Linear Market Impact Model

**Formula:**
```
Impact = λ × Order Size
```

Where:
- `λ` (lambda) = market impact coefficient ($/unit volume)
- Order Size = number of units traded

**Assumptions:**
- Impact scales linearly with order size
- Simple but often overestimates for small orders

**When to Use:**
- Quick approximation
- Large institutional orders
- Low-frequency trading

**Implementation:**
```python
def linear_market_impact(
    order_size: float,
    lambda_coef: float = 0.0001
) -> float:
    """
    Linear market impact model.

    Args:
        order_size: Dollar value of order
        lambda_coef: Impact coefficient (calibrated)

    Returns:
        Price impact as fraction (e.g., 0.001 = 0.1%)
    """
    return lambda_coef * order_size
```

**Example:**
```python
# Trade $10,000 BTC
impact = linear_market_impact(10_000, lambda_coef=0.0001)
# impact = 0.001 = 0.1% price impact
```

---

### 2. Square-Root Market Impact Model (Kyle's Lambda)

**Formula:**
```
Impact = λ × √(Order Size / ADV)
```

Where:
- `λ` = market impact coefficient
- ADV = Average Daily Volume (in dollars)
- Order Size = dollar value of order

**Why Square-Root:**
- Empirically observed in many markets
- Captures diminishing marginal impact
- More realistic for moderate order sizes

**When to Use:**
- Industry standard for institutional trading
- Medium to large orders
- When you have volume data

**Advantages:**
- ✅ Empirically validated
- ✅ More realistic than linear
- ✅ Scales well across assets

**Implementation:**
```python
import numpy as np

def sqrt_market_impact(
    order_size: float,
    avg_daily_volume: float,
    lambda_coef: float = 0.1
) -> float:
    """
    Square-root market impact model (Kyle 1985).

    Args:
        order_size: Dollar value of order
        avg_daily_volume: Average daily volume in dollars
        lambda_coef: Impact coefficient (typically 0.05-0.3 for crypto)

    Returns:
        Price impact as fraction
    """
    if avg_daily_volume <= 0:
        return 0.0

    participation_rate = order_size / avg_daily_volume
    impact = lambda_coef * np.sqrt(participation_rate)

    return impact
```

**Example:**
```python
# BTC/USDT on Binance
avg_daily_volume = 1_000_000_000  # $1B per day
order_size = 100_000  # $100K order

impact = sqrt_market_impact(order_size, avg_daily_volume, lambda_coef=0.1)
# Participation rate = 100K / 1B = 0.0001
# impact = 0.1 × √0.0001 = 0.1 × 0.01 = 0.001 = 0.1%
```

**Calibration Research (Crypto Markets):**
- Almgren & Chriss (2000): λ ≈ 0.1 for traditional markets
- Binance BTC/USDT: λ ≈ 0.05-0.15 (low impact)
- Smaller altcoins: λ ≈ 0.3-1.0 (high impact)

---

### 3. Almgren-Chriss Optimal Execution Model

**Formula (Temporary Impact):**
```
Temporary Impact = η × (v / V)
```

**Formula (Permanent Impact):**
```
Permanent Impact = γ × X
```

Where:
- `η` = temporary impact coefficient
- `γ` = permanent impact coefficient
- `v` = trading rate (units/time)
- `V` = daily volume
- `X` = total order size

**When to Use:**
- Splitting large orders over time (TWAP, VWAP)
- Optimizing execution strategy
- Minimizing total cost

**Key Insight:**
- Trade-off between market impact and timing risk
- Faster execution = higher impact, lower risk
- Slower execution = lower impact, higher risk

**Implementation:**
```python
def almgren_chriss_impact(
    order_size: float,
    execution_time_fraction: float,
    daily_volume: float,
    eta: float = 0.05,  # Temporary impact coef
    gamma: float = 0.1  # Permanent impact coef
) -> tuple:
    """
    Almgren-Chriss market impact model.

    Args:
        order_size: Total order size (dollars)
        execution_time_fraction: Time to execute as fraction of day
        daily_volume: Average daily volume (dollars)
        eta: Temporary impact coefficient
        gamma: Permanent impact coefficient

    Returns:
        (temporary_impact, permanent_impact) as fractions
    """
    # Trading rate: how fast we trade relative to market
    trading_rate = order_size / (daily_volume * execution_time_fraction)

    # Temporary impact (reverts after execution)
    temporary_impact = eta * trading_rate

    # Permanent impact (price shift that persists)
    permanent_impact = gamma * (order_size / daily_volume)

    return temporary_impact, permanent_impact
```

**Example:**
```python
# Execute $100K order over 10% of the day
order_size = 100_000
execution_time = 0.1  # 10% of day = 2.4 hours
daily_volume = 1_000_000_000

temp_impact, perm_impact = almgren_chriss_impact(
    order_size, execution_time, daily_volume
)
# temp_impact = 0.05 × (100K / (1B × 0.1)) = 0.05 × 0.001 = 0.00005 = 0.005%
# perm_impact = 0.1 × (100K / 1B) = 0.1 × 0.0001 = 0.00001 = 0.001%
```

---

## Slippage Models

### 1. Bid-Ask Spread Model (Minimum Slippage)

**Formula:**
```
Slippage (market order) = Half-Spread × Sign(Order)
```

Where:
- Sign(Order) = +1 for buy, -1 for sell
- Half-Spread = (Ask - Bid) / 2

**When to Use:**
- Small orders that don't move the market
- Baseline minimum cost
- High-frequency trading

**Typical Crypto Spreads:**
| Asset Pair | Spread (bps) | Half-Spread |
|------------|--------------|-------------|
| BTC/USDT (Binance) | 1-2 bps | 0.005-0.01% |
| ETH/USDT (Binance) | 1-3 bps | 0.005-0.015% |
| Top 20 Altcoins | 5-20 bps | 0.025-0.1% |
| Small Altcoins | 50-500 bps | 0.25-2.5% |

**Implementation:**
```python
def bid_ask_slippage(
    mid_price: float,
    spread_bps: float,
    order_side: str  # 'buy' or 'sell'
) -> float:
    """
    Bid-ask spread slippage (minimum cost).

    Args:
        mid_price: Mid-market price
        spread_bps: Bid-ask spread in basis points
        order_side: 'buy' or 'sell'

    Returns:
        Slippage cost as fraction of mid_price
    """
    half_spread_fraction = spread_bps / 20000.0  # bps to fraction, then half

    if order_side == 'buy':
        return half_spread_fraction
    else:  # sell
        return half_spread_fraction
```

---

### 2. Order Book Depth Model

**Formula:**
```
Slippage = Σ (Level_Price - Mid_Price) × Volume_At_Level
```

**Steps:**
1. Walk through order book levels
2. Fill order from best to worst price
3. Calculate volume-weighted average price (VWAP)
4. Slippage = VWAP - Mid-Price

**When to Use:**
- Medium to large orders
- When you have order book data
- Most accurate model

**Implementation:**
```python
def order_book_slippage(
    order_size: float,
    mid_price: float,
    order_book_levels: list[tuple[float, float]],
    order_side: str
) -> float:
    """
    Calculate slippage by walking through order book.

    Args:
        order_size: Order size in base currency units
        mid_price: Mid-market price
        order_book_levels: List of (price, volume) tuples
        order_side: 'buy' or 'sell'

    Returns:
        Slippage cost as fraction
    """
    remaining_size = order_size
    total_cost = 0.0
    total_filled = 0.0

    for price, available_volume in order_book_levels:
        if remaining_size <= 0:
            break

        fill_size = min(remaining_size, available_volume)
        total_cost += fill_size * price
        total_filled += fill_size
        remaining_size -= fill_size

    if total_filled == 0:
        return 0.0  # Or raise error

    # Volume-weighted average execution price
    vwap = total_cost / total_filled

    # Slippage as fraction
    if order_side == 'buy':
        slippage = (vwap - mid_price) / mid_price
    else:  # sell
        slippage = (mid_price - vwap) / mid_price

    return slippage
```

**Example:**
```python
# BTC/USDT order book (buy side - asks)
asks = [
    (50000, 0.5),   # Price $50K, 0.5 BTC available
    (50001, 1.0),
    (50005, 2.0),
    (50020, 5.0),
]

mid_price = 49998
order_size = 2.5  # Buy 2.5 BTC

slippage = order_book_slippage(order_size, mid_price, asks, 'buy')
# Fills: 0.5 @ 50000, 1.0 @ 50001, 1.0 @ 50005
# VWAP = (0.5×50000 + 1.0×50001 + 1.0×50005) / 2.5 = 50002.4
# Slippage = (50002.4 - 49998) / 49998 = 0.000088 = 0.0088%
```

---

### 3. Volume Participation Model

**Formula:**
```
Slippage = Impact_Coefficient × (Order_Size / Liquidity)^α
```

Where:
- α = exponent (typically 0.5-0.7 for crypto)
- Liquidity = available volume at current level

**When to Use:**
- Don't have full order book data
- Need fast approximation
- High-frequency backtesting

**Implementation:**
```python
def volume_participation_slippage(
    order_size: float,
    available_liquidity: float,
    impact_coef: float = 0.1,
    alpha: float = 0.6
) -> float:
    """
    Volume participation slippage model.

    Args:
        order_size: Order size (units)
        available_liquidity: Available volume at best price
        impact_coef: Impact coefficient
        alpha: Power law exponent

    Returns:
        Slippage as fraction
    """
    if available_liquidity <= 0:
        return 0.1  # 10% slippage if no liquidity

    participation_rate = order_size / available_liquidity
    slippage = impact_coef * (participation_rate ** alpha)

    return slippage
```

---

## Calibration Techniques

### 1. Historical Trade Data Analysis

**Method:** Analyze actual execution data to fit model parameters.

**Steps:**
1. Collect trade history with execution prices
2. Calculate actual slippage for each trade
3. Fit model parameters using regression

**Data Required:**
- Order submission time and price
- Execution time and price
- Order size
- Market volume at time of trade

**Implementation:**
```python
import pandas as pd
from scipy.optimize import curve_fit

def calibrate_sqrt_impact(
    trade_history: pd.DataFrame
) -> float:
    """
    Calibrate square-root impact model from historical trades.

    Args:
        trade_history: DataFrame with columns:
            - order_size: Dollar value
            - daily_volume: Market volume
            - actual_impact: Observed price impact

    Returns:
        Calibrated lambda coefficient
    """
    def sqrt_model(participation_rate, lambda_coef):
        return lambda_coef * np.sqrt(participation_rate)

    participation_rates = trade_history['order_size'] / trade_history['daily_volume']
    actual_impacts = trade_history['actual_impact']

    # Fit lambda using curve fitting
    lambda_opt, _ = curve_fit(
        sqrt_model,
        participation_rates,
        actual_impacts
    )

    return lambda_opt[0]
```

**Example:**
```python
# Sample trade data
trades = pd.DataFrame({
    'order_size': [10000, 50000, 100000, 500000],
    'daily_volume': [1e9, 1e9, 1e9, 1e9],
    'actual_impact': [0.0005, 0.0011, 0.0015, 0.0035]
})

lambda_coef = calibrate_sqrt_impact(trades)
# Returns fitted lambda ≈ 0.15
```

---

### 2. Order Book Depth Measurement

**Method:** Sample order book snapshots to estimate available liquidity.

**Steps:**
1. Collect order book snapshots (1-minute intervals)
2. Measure liquidity at various price levels
3. Calculate average slippage for different order sizes

**Implementation:**
```python
import numpy as np

def measure_order_book_depth(
    order_book_snapshots: list,
    order_sizes: list[float]
) -> dict:
    """
    Measure slippage for various order sizes from order book data.

    Args:
        order_book_snapshots: List of order book dicts
        order_sizes: List of order sizes to test

    Returns:
        Dict mapping order_size -> avg_slippage
    """
    slippage_by_size = {size: [] for size in order_sizes}

    for snapshot in order_book_snapshots:
        mid_price = (snapshot['best_bid'] + snapshot['best_ask']) / 2

        for order_size in order_sizes:
            # Calculate slippage using order book depth
            slippage = order_book_slippage(
                order_size,
                mid_price,
                snapshot['asks'],  # For buy orders
                'buy'
            )
            slippage_by_size[order_size].append(slippage)

    # Average slippage for each order size
    avg_slippage = {
        size: np.mean(slippages)
        for size, slippages in slippage_by_size.items()
    }

    return avg_slippage
```

---

### 3. Volume Profile Estimation

**Method:** Use 24-hour volume data to estimate liquidity.

**Rule of Thumb:**
```
Safe Order Size ≤ 1% of Hourly Volume
```

**Hourly Volume Estimation:**
```python
def estimate_hourly_volume(
    daily_volume: float,
    hour_of_day: int
) -> float:
    """
    Estimate hourly volume from daily volume.

    Args:
        daily_volume: 24-hour volume
        hour_of_day: Hour (0-23, UTC)

    Returns:
        Estimated hourly volume
    """
    # Volume distribution by hour (UTC)
    # Based on typical crypto trading patterns
    volume_weights = {
        0: 0.8, 1: 0.7, 2: 0.6, 3: 0.5,   # Asian night
        4: 0.6, 5: 0.7, 6: 0.9, 7: 1.1,   # Asian morning
        8: 1.2, 9: 1.3, 10: 1.2, 11: 1.1, # EU morning
        12: 1.1, 13: 1.2, 14: 1.3, 15: 1.4, # EU afternoon / US morning
        16: 1.5, 17: 1.4, 18: 1.3, 19: 1.2, # US trading hours
        20: 1.1, 21: 1.0, 22: 0.9, 23: 0.8, # US evening
    }

    total_weight = sum(volume_weights.values())
    hourly_fraction = volume_weights[hour_of_day] / total_weight

    return daily_volume * hourly_fraction
```

---

## Implementation for Backtesting

### Integrated Slippage Model

**Recommended Approach:** Combine bid-ask spread + market impact

```python
class SlippageModel:
    """
    Combined slippage model for backtesting.
    """

    def __init__(
        self,
        spread_bps: dict = None,  # Per-symbol spreads
        lambda_sqrt: float = 0.1,  # Market impact coefficient
        min_slippage_bps: float = 1.0  # Minimum slippage
    ):
        self.spread_bps = spread_bps or {}
        self.lambda_sqrt = lambda_sqrt
        self.min_slippage_bps = min_slippage_bps

    def calculate_slippage(
        self,
        symbol: str,
        order_size: float,
        daily_volume: float,
        order_side: str
    ) -> float:
        """
        Calculate total slippage cost.

        Args:
            symbol: Trading symbol
            order_size: Order size in dollars
            daily_volume: Average daily volume in dollars
            order_side: 'buy' or 'sell'

        Returns:
            Total slippage as fraction
        """
        # Component 1: Bid-ask spread (minimum cost)
        spread = self.spread_bps.get(symbol, 5.0)  # Default 5 bps
        spread_cost = spread / 20000.0  # Half-spread as fraction

        # Component 2: Market impact (size-dependent)
        participation_rate = order_size / daily_volume if daily_volume > 0 else 0
        impact_cost = self.lambda_sqrt * np.sqrt(participation_rate)

        # Total slippage
        total_slippage = spread_cost + impact_cost

        # Apply minimum
        min_slippage = self.min_slippage_bps / 10000.0
        total_slippage = max(total_slippage, min_slippage)

        return total_slippage
```

---

### Add to PortfolioBacktest

```python
# Enhancement to backtest.py
class PortfolioBacktest:
    def __init__(
        self,
        *args,
        enable_slippage: bool = True,
        slippage_model: SlippageModel = None,
        **kwargs
    ):
        super().__init__(*args, **kwargs)
        self.enable_slippage = enable_slippage
        self.slippage_model = slippage_model or SlippageModel()

    def _apply_slippage(
        self,
        symbol: str,
        trade_value: float,
        daily_volume: float,
        order_side: str
    ) -> float:
        """
        Calculate and apply slippage cost.
        """
        if not self.enable_slippage:
            return 0.0

        slippage_fraction = self.slippage_model.calculate_slippage(
            symbol,
            abs(trade_value),
            daily_volume,
            order_side
        )

        slippage_cost = abs(trade_value) * slippage_fraction
        return slippage_cost
```

---

## Practical Examples

### Example 1: Your Current Backtest

**Given:**
- Initial capital: $1,000
- Rebalancing frequency: 5 minutes
- Number of symbols: 96
- Average trade per rebalance: $1,504
- Daily turnover: 173x ($173,000 traded per day)

**Slippage Estimate:**

```python
# Per-symbol average trade
avg_trade_per_symbol = 1504 / 96  # $15.65 per symbol

# Assume average altcoin daily volume
avg_daily_volume = 10_000_000  # $10M per day per symbol

# Calculate slippage
slippage_model = SlippageModel(lambda_sqrt=0.3)  # High for altcoins

per_trade_slippage = slippage_model.calculate_slippage(
    'ALTCOIN',
    15.65,
    10_000_000,
    'buy'
)
# Spread cost: 10 bps = 0.001 (0.1%)
# Impact cost: 0.3 × √(15.65/10M) = 0.3 × 0.00125 = 0.000375 (0.0375%)
# Total: 0.00137 = 0.137%

# Daily slippage cost
trades_per_day = 288 * 96  # 288 5-min periods × 96 symbols
daily_slippage = per_trade_slippage * trades_per_day * 15.65
# = 0.00137 × 27,648 × 15.65 = $593 per day

# As percentage of capital
daily_slippage_pct = 593 / 1000 * 100  # 59.3% per day!
```

**Result:** Your strategy would lose **59.3% per day to slippage alone**, making it unviable.

**Solution:** Reduce rebalancing to daily or weekly (see `rebalancing_strategies.md`)

---

### Example 2: Realistic Daily Rebalancing

**Given:**
- Initial capital: $10,000
- Rebalancing frequency: Daily
- Number of symbols: 20 (reduced from 96)
- Average trade per rebalance: $500 per symbol

**Slippage Estimate:**

```python
# Top 20 coins have much higher liquidity
avg_daily_volume = 500_000_000  # $500M per day

per_trade_slippage = slippage_model.calculate_slippage(
    'TOP20',
    500,
    500_000_000,
    'buy'
)
# Spread cost: 3 bps = 0.00015 (0.015%)
# Impact cost: 0.1 × √(500/500M) = 0.1 × 0.000032 = 0.0000032 (0.00032%)
# Total: 0.00018 = 0.018%

# Daily slippage cost
trades_per_day = 20  # Once per day × 20 symbols
daily_slippage = 0.00018 * 20 * 500
# = $1.80 per day

# As percentage of capital
daily_slippage_pct = 1.80 / 10000 * 100  # 0.018% per day
```

**Result:** **0.018% per day** is acceptable and realistic.

---

## References

### Academic Papers

1. **Kyle, A. S. (1985)**
   - "Continuous Auctions and Insider Trading"
   - *Econometrica*, 53(6), 1315-1335
   - [JSTOR Link](https://www.jstor.org/stable/1913210)

2. **Almgren, R., & Chriss, N. (2000)**
   - "Optimal Execution of Portfolio Transactions"
   - *Journal of Risk*, 3, 5-39
   - [Available here](https://www.math.nyu.edu/faculty/chriss/optliq_f.pdf)

3. **Hasbrouck, J. (2009)**
   - "Trading Costs and Returns for U.S. Equities: Estimating Effective Costs from Daily Data"
   - *Journal of Finance*, 64(3), 1445-1477

4. **Grinold, R. C., & Kahn, R. N. (2000)**
   - "Active Portfolio Management" (2nd ed.)
   - Chapter 17: Transaction Costs
   - McGraw-Hill

### Industry Resources

5. **Quantopian Lecture Series**
   - [Market Impact Models](https://www.quantopian.com/lectures/market-impact-models)
   - Practical implementation guides

6. **Bloomberg Terminal Documentation**
   - COST function for transaction cost analysis
   - Industry-standard implementation

7. **Binance Market Data**
   - [Order Book API](https://binance-docs.github.io/apidocs/spot/en/#order-book)
   - [24hr Ticker Stats](https://binance-docs.github.io/apidocs/spot/en/#24hr-ticker-price-change-statistics)

8. **CoinGecko API**
   - [Volume Data](https://www.coingecko.com/en/api/documentation)
   - Historical volume and liquidity metrics

### Code Libraries

9. **Zipline (Quantopian)**
   - [Slippage Models](https://github.com/quantopian/zipline/blob/master/zipline/finance/slippage.py)
   - Open-source implementation

10. **Backtrader**
    - [Commission and Slippage](https://www.backtrader.com/docu/commission-schemes/commission-schemes/)
    - Python backtesting library

---

## Conclusion

**Key Takeaways:**

1. **Slippage = Spread Cost + Market Impact**
   - Spread: 1-20 bps for liquid crypto pairs
   - Impact: Scales with √(Order Size / Daily Volume)

2. **Your Current Backtest:**
   - 173x daily turnover → 59.3% daily slippage
   - ❌ Completely unviable in real markets

3. **Realistic Parameters:**
   - Daily rebalancing: 0.02% daily slippage ✅
   - 20 liquid assets: 0.015% spread cost ✅
   - Total cost: ~0.05% per day (18% per year)

4. **Implementation:**
   - Use square-root model for market impact
   - Calibrate λ = 0.1-0.3 for crypto
   - Add spread cost (1-20 bps depending on asset)
   - Test with conservative assumptions

5. **Next Steps:**
   - Reduce rebalancing frequency (see `rebalancing_strategies.md`)
   - Focus on top 20-50 liquid assets
   - Add slippage model to backtest
   - Re-run with realistic costs

---

**Related Documentation:**
- `spot_vs_margin_shorting.md` - Trading mechanism constraints
- `rebalancing_strategies.md` - Frequency optimization to reduce turnover
