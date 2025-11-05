# Portfolio Management Metrics Enhancement Specification

**Document Version:** 1.1
**Created:** 2024-10-15
**Last Updated:** 2025-01-05
**Status:** Phase 1 Complete ✅ | Phases 2-4 Planned

## Implementation Status

### ✅ Phase 1: Core Transaction Cost Metrics (COMPLETE)
- **Completed:** November 2024
- **Summary:** `docs/portfolio_metrics_phase1_summary.md`
- **Metrics Added:** 20+ transaction cost and efficiency metrics
- **Bug Fixes:** Annualized return calculation, configurable annualization
- **Tests:** 10/10 passing
- **Next:** See `specs/cost_model_integration.md` for cost model improvements

### 📋 Phase 2: Portfolio Construction Metrics (PLANNED)
- **Status:** Not started
- **Dependencies:** None (can start now)
- **Estimated Duration:** 3-4 days

### 📋 Phase 3: Advanced Analysis (PLANNED)
- **Status:** Not started
- **Dependencies:** Phase 2 complete
- **Estimated Duration:** 4-5 days

### 📋 Phase 4: Documentation & Polish (PLANNED)
- **Status:** Not started
- **Dependencies:** Phases 2-3 complete
- **Estimated Duration:** 2-3 days

---

## Executive Summary

This specification outlines enhancements to the portfolio performance metrics system, focusing on **portfolio management-specific metrics** rather than trade-based metrics. The key insight is that portfolio management involves continuous rebalancing, not discrete trades, so metrics should focus on turnover efficiency, transaction costs, and portfolio construction quality.

## Philosophy

Portfolio management is fundamentally different from trading:
- **No discrete trades**: Portfolio is continuously rebalanced
- **Turnover is the key**: Cost is proportional to turnover, not number of "trades"
- **Efficiency matters**: Returns per unit of turnover, not win rate
- **Construction quality**: Concentration, stability, drift tracking

## Current State

### Already Implemented ✅
- Basic turnover metrics: `total_turnover`, `avg_turnover_per_rebalance`
- Transaction costs: `total_transaction_costs`, `transaction_costs_pct`
- Rebalancing tracking: `num_rebalances`
- Standard metrics: Sharpe, Sortino, Calmar, max drawdown

### Missing Critical PM Metrics ❌
- Turnover efficiency ratios
- Cost-adjusted performance metrics
- Capacity/slippage analysis
- Concentration risk measures
- Rebalancing frequency optimization
- Exposure drift tracking
- Gross vs net performance attribution

## Proposed Enhancements

### 1. Transaction Cost Efficiency Metrics

#### 1.1 Turnover Efficiency
**Metric**: Return per unit of turnover
```python
turnover_efficiency = total_return / total_turnover
gross_turnover_efficiency = gross_return / total_turnover
```
**Interpretation**: Higher is better - shows how much return generated per dollar traded

#### 1.2 Cost-Adjusted Sharpe Ratio
```python
gross_sharpe = (gross_return - rf) / volatility
net_sharpe = (net_return - rf) / volatility
sharpe_cost_drag = gross_sharpe - net_sharpe
```
**Interpretation**: Quantifies how much Sharpe ratio is lost to transaction costs

#### 1.3 Breakeven Analysis
```python
avg_cost_per_rebalance = total_costs / num_rebalances
required_return_to_breakeven = avg_cost_per_rebalance / portfolio_value
```
**Interpretation**: What return is needed per rebalance to justify the cost

#### 1.4 Cost Drag Decomposition
```python
cost_drag_pct = (gross_return - net_return) / gross_return * 100
cost_drag_bps = (gross_return - net_return) * 10000
annualized_cost_drag = cost_drag_pct * annualization_factor
cost_per_turnover_bps = (total_costs / total_turnover) * 10000
```
**Interpretation**: Multiple views on how costs erode returns

---

### 2. Gross vs Net Performance Attribution

#### 2.1 Multi-Level Return Analysis
```python
metrics = {
    # Absolute returns
    'gross_total_return': return_before_costs,
    'net_total_return': return_after_costs,
    'gross_annualized_return': annualized_gross,
    'net_annualized_return': annualized_net,

    # Cost impact
    'transaction_costs_pct': costs / gross_return,
    'transaction_costs_drag_pct': (gross - net) / gross * 100,

    # Efficiency
    'return_per_turnover': net_return / total_turnover,
    'gross_return_per_turnover': gross_return / total_turnover,

    # Risk-adjusted (gross vs net)
    'gross_sharpe': (gross - rf) / vol,
    'net_sharpe': (net - rf) / vol,
    'sharpe_cost_drag': gross_sharpe - net_sharpe,

    'gross_calmar': gross_return / max_drawdown,
    'net_calmar': net_return / max_drawdown,
    'calmar_cost_drag': gross_calmar - net_calmar,
}
```

---

### 3. Capacity & Slippage Analysis

#### 3.1 Market Impact Modeling
```python
# Cost breakdown (if detailed data available)
fixed_costs = commission_bps * turnover * portfolio_value
variable_costs = slippage + market_impact  # If tracked separately

# Capacity metrics
total_volume_traded = turnover * portfolio_value
cost_per_million_traded = total_costs / (total_volume_traded / 1e6)
```

#### 3.2 Capacity Estimation
```python
# Simple heuristic: costs scale with size
# If costs are X% at portfolio size Y, estimate max size where costs acceptable
estimated_max_aum = estimate_capacity_threshold(
    current_aum=portfolio_value,
    current_costs_pct=costs_pct,
    max_acceptable_costs_pct=threshold
)
```

---

### 4. Portfolio Construction Metrics

#### 4.1 Concentration Risk
```python
# Herfindahl-Hirschman Index (HHI)
hhi = sum(weight_i ** 2 for all positions)
# HHI ∈ [1/N, 1.0] where 1.0 = single asset, 1/N = equal weight

# Effective number of positions
effective_n_positions = 1 / hhi

# Maximum weights
max_absolute_weight = max(abs(weights))
max_long_weight = max(weights[weights > 0])
max_short_weight = abs(min(weights[weights < 0]))

# Time-series statistics
avg_hhi = mean(hhi over time)
hhi_volatility = std(hhi over time)
```

**Interpretation**:
- Lower HHI = more diversified
- Higher effective_n = more positions actually matter
- Track how concentration changes over time

#### 4.2 Rebalancing Stability
```python
# Turnover stability
turnover_volatility = std(turnover_per_period)
turnover_stability_ratio = mean_turnover / turnover_volatility
# Higher = more predictable turnover

# Rebalancing frequency variability
avg_time_between_rebalances = total_periods / num_rebalances
rebalance_intervals = diff(rebalance_timestamps)
rebalance_frequency_std = std(rebalance_intervals)
```

**Interpretation**:
- Stable turnover = predictable costs
- Variable frequency = may indicate market-driven rebalancing

#### 4.3 Exposure Drift
**Note**: Requires storing both target weights and actual weights

```python
# At each rebalance, measure drift from previous target
drift = abs(actual_weight_before_rebalance - target_weight_previous)
avg_drift_at_rebalance = mean(drift)
max_drift_before_rebalance = max(drift)

# Drift decay analysis
# How does drift accumulate over time since last rebalance?
correlation(drift_magnitude, time_since_last_rebalance)
```

---

### 5. Temporal Efficiency Metrics

#### 5.1 Time-Adjusted Returns
```python
# Capital deployment efficiency
time_deployed_pct = sum(|weights| > threshold) / total_periods
time_adjusted_return = annualized_return / time_deployed_pct

# Average capital utilization
avg_capital_deployed = mean(sum(abs(weights)) over time)
capital_efficiency = annualized_return / avg_capital_deployed
```

**Interpretation**:
- If you're only 50% deployed, time-adjusted return shows opportunity cost
- Capital efficiency shows return per unit of capital used

#### 5.2 Optimal Rebalancing Frequency
**Conceptual framework**:
```python
# Rebalance when: expected_benefit > expected_cost
rebalance_benefit = expected_alpha_decay * position_size
rebalance_cost = expected_turnover * transaction_cost_bps

# Empirical: test multiple frequencies
for frequency in [1h, 4h, 1d, 1w]:
    run_backtest(rebalance_frequency=frequency)
    plot(frequency, net_sharpe)
# Find optimal frequency
```

---

### 6. Critical Bug Fixes

#### 6.1 Annualized Return Formula
**Current (INCORRECT)**:
```python
annualized_return = (1 + mean_return) ** annualization - 1
```
**Problem**: Compounds the arithmetic mean instead of using geometric mean

**Correct**:
```python
# Method 1: Use total return
n_periods = len(returns)
annualized_return = (1 + total_return) ** (annualization / n_periods) - 1

# Method 2: Geometric mean
geometric_mean = np.prod(1 + returns) ** (1/len(returns)) - 1
annualized_return = (1 + geometric_mean) ** annualization - 1
```

#### 6.2 Configurable Annualization
**Issue**: Hardcoded 252 trading days, incorrect for crypto

**Solution**:
```python
ANNUALIZATION_FACTORS = {
    'crypto': {
        '1min': 365 * 24 * 60,
        '5min': 365 * 24 * 12,
        '1H': 365 * 24,
        '1D': 365,
    },
    'equity': {
        '1min': 252 * 6.5 * 60,  # 6.5 hour trading day
        '5min': 252 * 6.5 * 12,
        '1H': 252 * 6.5,
        '1D': 252,
    },
    'forex': {
        '1min': 260 * 24 * 60,  # ~260 trading days
        '5min': 260 * 24 * 12,
        '1H': 260 * 24,
        '1D': 260,
    }
}

def __init__(self, asset_class='crypto'):
    self.asset_class = asset_class
    self.annualization_map = ANNUALIZATION_FACTORS[asset_class]
```

---

## Implementation Plan

### Phase 1: Core Transaction Cost Metrics (Priority: HIGH)

**Files to modify**:
- `src/tools/factors/portfolio/metrics.py`

**New methods**:
```python
class PerformanceMetrics:
    def _compute_cost_efficiency_metrics(self, results, portfolio_values):
        """
        Compute:
        - turnover_efficiency
        - gross_turnover_efficiency
        - cost_per_turnover_bps
        - breakeven_return_per_rebalance
        """

    def _compute_gross_vs_net_metrics(self, results):
        """
        Compute:
        - gross_total_return, net_total_return
        - gross_annualized_return, net_annualized_return
        - gross_sharpe, net_sharpe, sharpe_cost_drag
        - gross_calmar, net_calmar, calmar_cost_drag
        - cost_drag_pct, cost_drag_bps, annualized_cost_drag
        """
```

**Deliverables**:
- 12-15 new transaction cost metrics
- Update `compute_all()` to include new metrics
- Fix annualized return calculation bug
- Add configurable annualization

**Timeline**: 3-4 days

---

### Phase 2: Portfolio Construction Metrics (Priority: MEDIUM)

**Files to modify**:
- `src/tools/factors/portfolio/metrics.py`
- `src/tools/factors/portfolio/backtest.py` (to track weights history)

**New methods**:
```python
class PerformanceMetrics:
    def _compute_concentration_metrics(self, weights_history):
        """
        Compute:
        - hhi (avg, min, max)
        - effective_n_positions (avg, min, max)
        - max_weight, max_long_weight, max_short_weight
        - hhi_volatility
        """

    def _compute_rebalancing_stability_metrics(self, results):
        """
        Compute:
        - turnover_volatility
        - turnover_stability_ratio
        - avg_rebalance_interval
        - rebalance_frequency_std
        """
```

**Data structure changes**:
```python
# In backtest results, store full weights history
results['weights_history'] = weights_df  # All periods, all symbols
```

**Deliverables**:
- 8-10 portfolio construction metrics
- Weights history tracking in backtest
- Concentration risk dashboard

**Timeline**: 3-4 days

---

### Phase 3: Advanced Analysis (Priority: LOW-MEDIUM)

**New features**:
- Capacity estimation
- Temporal efficiency metrics
- Drift tracking (requires target vs actual weights)

**New example files**:
```python
# examples/15_transaction_cost_analysis.py
# Complete demo of transaction cost metrics
# Shows: turnover efficiency, cost drag, breakeven analysis

# examples/16_portfolio_construction_quality.py
# Demo: concentration risk, stability, HHI analysis

# examples/17_rebalancing_optimization.py
# Find optimal rebalancing frequency empirically
```

**Timeline**: 4-5 days

---

### Phase 4: Documentation & Testing (Priority: HIGH)

**Testing**:
- Unit tests for each new metric
- Edge case handling (zero turnover, zero costs, etc.)
- Validation against manual calculations

**Documentation**:
- Update `docs/factors.md` with all metrics
- Mathematical formulas for each metric
- Interpretation guidelines
- Best practices for PM metrics

**Deliverables**:
- `tests/test_metrics.py` with 90%+ coverage
- Updated documentation
- Example notebooks demonstrating all metrics

**Timeline**: 2-3 days

---

## API Design

### Updated `compute_all()` Signature

```python
def compute_all(
    self,
    results: pl.DataFrame,
    frequency: str = "1D",
    risk_free_rate: float = 0.0,
    asset_class: str = 'crypto',  # NEW
    compute_capacity: bool = False,  # NEW
) -> Dict[str, Any]:
    """
    Compute all portfolio performance metrics.

    Args:
        results: Backtest results DataFrame with columns:
            - timestamp
            - period_return (net return after costs)
            - portfolio_value
            - turnover (optional, for cost metrics)
            - transaction_costs (optional, for cost metrics)
            - gross_return (optional, for gross vs net analysis)

        frequency: Data frequency ('1min', '5min', '1H', '1D', '1W')
        risk_free_rate: Annual risk-free rate (default 0.0)
        asset_class: 'crypto', 'equity', or 'forex' (affects annualization)
        compute_capacity: Whether to estimate capacity (expensive)

    Returns:
        Dictionary with categories:
        - returns: basic return metrics
        - risk: volatility, VaR, etc.
        - risk_adjusted: Sharpe, Sortino, Calmar
        - drawdown: max DD, avg DD, duration
        - transaction_costs: NEW - turnover efficiency, cost drag
        - gross_vs_net: NEW - gross/net comparison
        - portfolio_construction: NEW - concentration, stability
        - temporal_efficiency: NEW - time-adjusted metrics
    """
```

### Output Structure

```python
{
    'returns': {
        'total_return': 0.15,
        'annualized_return': 0.18,
        'mean_return': 0.0012,
        'median_return': 0.0010,
        'std_return': 0.025,
    },

    'risk': {
        'volatility': 0.25,
        'annualized_volatility': 0.35,
    },

    'risk_adjusted': {
        'sharpe_ratio': 0.51,
        'sortino_ratio': 0.68,
        'calmar_ratio': 1.2,
    },

    'drawdown': {
        'max_drawdown': 0.15,
        'avg_drawdown': 0.05,
        'max_drawdown_duration': 45,
    },

    # NEW METRICS
    'transaction_costs': {
        'total_turnover': 12.5,
        'total_transaction_costs': 0.02,
        'transaction_costs_pct': 13.3,  # % of gross return
        'num_rebalances': 30,

        # Efficiency
        'turnover_efficiency': 0.012,  # return / turnover
        'gross_turnover_efficiency': 0.014,
        'cost_per_turnover_bps': 16,

        # Cost drag
        'cost_drag_pct': 13.3,
        'cost_drag_bps': 200,
        'annualized_cost_drag': 0.05,

        # Breakeven
        'avg_cost_per_rebalance': 0.00067,
        'required_return_to_breakeven': 0.00067,
    },

    'gross_vs_net': {
        'gross_total_return': 0.17,
        'net_total_return': 0.15,
        'gross_annualized_return': 0.21,
        'net_annualized_return': 0.18,

        'gross_sharpe': 0.60,
        'net_sharpe': 0.51,
        'sharpe_cost_drag': 0.09,

        'gross_calmar': 1.4,
        'net_calmar': 1.2,
        'calmar_cost_drag': 0.2,
    },

    'portfolio_construction': {
        'avg_hhi': 0.15,
        'min_hhi': 0.10,
        'max_hhi': 0.25,
        'hhi_volatility': 0.03,

        'avg_effective_n': 6.7,
        'min_effective_n': 4.0,
        'max_effective_n': 10.0,

        'max_absolute_weight': 0.50,
        'max_long_weight': 0.50,
        'max_short_weight': 0.35,

        'turnover_volatility': 0.05,
        'turnover_stability_ratio': 3.2,
        'avg_rebalance_interval': 24.5,  # periods
        'rebalance_frequency_std': 5.2,
    },

    'temporal_efficiency': {
        'time_deployed_pct': 0.85,
        'time_adjusted_return': 0.21,  # annualized_return / time_deployed
        'avg_capital_deployed': 0.90,
        'capital_efficiency': 0.20,
    },
}
```

---

## Success Criteria

### Functional Requirements ✅
- [ ] All transaction cost efficiency metrics implemented
- [ ] Gross vs net performance attribution working
- [ ] Portfolio construction metrics (HHI, concentration) implemented
- [ ] Annualized return calculation fixed
- [ ] Configurable annualization by asset class
- [ ] Backward compatible with existing code

### Quality Requirements ✅
- [ ] Unit test coverage > 90% for new metrics
- [ ] All metrics validated against manual calculations
- [ ] Documentation includes formulas and interpretation
- [ ] Example notebooks demonstrate all features

### Performance Requirements ✅
- [ ] Metrics computation < 100ms for typical backtest (1000 periods)
- [ ] No significant memory overhead
- [ ] Vectorized operations, no Python loops

---

## Metrics Summary

### Transaction Cost Efficiency (10 metrics)
1. `turnover_efficiency` - net return / turnover
2. `gross_turnover_efficiency` - gross return / turnover
3. `cost_per_turnover_bps` - cost per unit turnover
4. `avg_cost_per_rebalance` - mean cost per rebalance event
5. `required_return_to_breakeven` - min return to cover costs
6. `cost_drag_pct` - costs as % of gross return
7. `cost_drag_bps` - costs in basis points
8. `annualized_cost_drag` - annual cost impact
9. `sharpe_cost_drag` - Sharpe loss due to costs
10. `calmar_cost_drag` - Calmar loss due to costs

### Gross vs Net (6 metrics)
11. `gross_total_return`
12. `net_total_return`
13. `gross_annualized_return`
14. `net_annualized_return`
15. `gross_sharpe` / `net_sharpe`
16. `gross_calmar` / `net_calmar`

### Portfolio Construction (11 metrics)
17. `avg_hhi`, `min_hhi`, `max_hhi`, `hhi_volatility`
18. `avg_effective_n`, `min_effective_n`, `max_effective_n`
19. `max_absolute_weight`, `max_long_weight`, `max_short_weight`
20. `turnover_volatility`, `turnover_stability_ratio`

### Temporal Efficiency (4 metrics)
21. `time_deployed_pct`
22. `time_adjusted_return`
23. `avg_capital_deployed`
24. `capital_efficiency`

### Total: ~31 new PM-specific metrics

---

## References

### Academic Literature
- Grinold & Kahn (2000): "Active Portfolio Management" - turnover efficiency
- DeMiguel et al. (2009): "Optimal Versus Naive Diversification" - concentration metrics
- Moreira & Muir (2017): "Volatility-Managed Portfolios" - cost-adjusted Sharpe

### Industry Standards
- CFA Institute: Performance Presentation Standards
- GIPS: Global Investment Performance Standards
- Quantstats library: Python reference implementation
- PyFolio: Quantopian's metrics framework

### Internal Documentation
- Current: `docs/factors.md`
- Current: `src/tools/factors/portfolio/metrics.py`
- Examples: `examples/10_factor_analysis.py`