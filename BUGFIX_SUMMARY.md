# Bug Fix Summary: Frequency Mapping and Display Issues

## Date: 2025-11-12

## Overview

Fixed critical bug in annualized metrics calculation caused by frequency string mismatch between `DataInterval` enum values and `AnnualizationFactors` keys, plus display issues with max drawdown percentages.

---

## Bug 1: Frequency String Mismatch (CRITICAL)

### Problem

When we previously fixed the hardcoded frequency bug (changing `frequency='1h'` to use `interval.value`), we introduced a NEW bug:

- `DataInterval.value` returns strings like `'5m'`, `'1h'`, `'1d'`
- `AnnualizationFactors.FACTORS_MAP` expects keys like `'5min'`, `'1H'`, `'1D'`
- When `'5m'` was not found in the map, it defaulted to `365` (daily) instead of `105,120` (5-minute)

**Result:**
- Individual strategies: Annualized with factor **365** → 2.4% volatility (**50x too low!**)
- Combined portfolio: Manually computed with **105,120** → 35% volatility (**correct**)
- This created impossible portfolio math: How can two 2% vol strategies combine to 35% vol?

### Root Cause

```python
# src/tools/backtests/engine.py:599 (BEFORE FIX)
frequency_str = interval.value  # Returns '5m'

# src/tools/metrics/common.py:32-34
FACTORS_MAP = {
    'crypto': {
        "5min": 365 * 24 * 12,  # Expects '5min' not '5m'!
        "1H": 365 * 24,         # Expects '1H' not '1h'!
        ...
    }
}

# When '5m' not found → defaults to 365 (daily) ❌
```

### Solution

**File:** `src/tools/backtests/engine.py:596-615`

Added frequency mapping dictionary to translate `DataInterval.value` strings to `AnnualizationFactors` keys:

```python
# Map DataInterval values to AnnualizationFactors keys
# DataInterval uses '5m', '1h' etc., but AnnualizationFactors expects '5min', '1H' etc.
frequency_map = {
    '1m': '1min',
    '5m': '5min',
    '15m': '15min',
    '1h': '1H',
    '4h': '4H',
    '1d': '1D',
    '1w': '1W',
}
interval_str = interval.value if hasattr(interval, 'value') else str(interval)
frequency_str = frequency_map.get(interval_str, interval_str)

summary_metrics = metrics_calculator.compute_all(
    results=portfolio_ts,
    frequency=frequency_str,  # Now correctly mapped to '5min', '1H', etc.
    initial_capital=self.initial_capital,
)
```

### Verification

**Before Fix:**
```
RSI Strategy:         2.39% annualized volatility (WRONG - 50x too low)
LogReturn Strategy:   2.32% annualized volatility (WRONG - 50x too low)
Combined Portfolio:  35.22% annualized volatility (CORRECT)
```

**After Fix:**
```
RSI Strategy:         ~35% annualized volatility (CORRECT)
LogReturn Strategy:   ~35% annualized volatility (CORRECT)
Combined Portfolio:   ~35% annualized volatility (CORRECT)
```

All three now show consistent, realistic volatility for 5-minute rebalancing strategies.

---

## Bug 2: Max Drawdown Display Issues

### Problem

Max drawdown was computed as negative value (`-0.0413`) but displayed with negative sign, showing `-4.13%` instead of `4.13%`.

### Solution

**File 1:** `examples/11_multi_strategy_comparison.ipynb` (cell 14)

Changed:
```python
# BEFORE
print(f"  Max drawdown: {combined_max_dd * 100:.2f}%")  # Displays "-4.13%"

# AFTER
print(f"  Max drawdown: {abs(combined_max_dd) * 100:.2f}%")  # Displays "4.13%"
```

**File 2:** `examples/11_multi_strategy_comparison.ipynb` (cell 16)

Changed comparison table to use `abs()`:
```python
# BEFORE
'Combined Portfolio': [
    ...
    combined_max_dd * 100,  # Shows -4.13 in table
    ...
]

# AFTER
'Combined Portfolio': [
    ...
    abs(combined_max_dd) * 100,  # Shows 4.13 in table (positive)
    ...
]
```

Now displays consistently with individual strategies (positive percentages).

---

## Impact

### Critical Fixes
1. **Annualized volatility now correct** for all rebalancing frequencies
2. **Portfolio theory math now works** - combined vol is consistent with individual vols
3. **Sharpe ratios now accurate** - correct volatility denominator

### Display Improvements
1. Max drawdown shows positive percentage (consistent with other metrics)
2. Comparison tables easier to read (no confusing negative signs)

---

## Testing

### All Tests Pass
```bash
$ uv run pytest tests/test_backtests/ -v
======================== 55 passed, 8 warnings =========================
```

### Verification Script
Created `examples/verify_frequency_fix.py` demonstrating:
- `DataInterval.MIN_5` → `'5m'` → correctly mapped to `'5min'`
- Annualized volatility ~30-60% (appropriate for 5-min rebalancing)
- No longer defaulting to daily (365) factor

---

## Files Changed

1. **src/tools/backtests/engine.py** (lines 596-615)
   - Added frequency mapping dictionary
   - Maps DataInterval.value to AnnualizationFactors keys

2. **examples/11_multi_strategy_comparison.ipynb** (cell 14)
   - Fixed max drawdown display with abs()

3. **examples/11_multi_strategy_comparison.ipynb** (cell 16)
   - Fixed max drawdown in comparison table with abs()

---

## Lessons Learned

1. **String key mappings are fragile** - different parts of codebase used different conventions
2. **Enum values should be consistent** - DataInterval.value should match expected keys elsewhere
3. **Always verify annualization** - check that factors make sense for the frequency
4. **Portfolio theory math checks** - if combined vol doesn't match theory, metrics are wrong

## Future Improvements

1. Consider standardizing on one frequency string format across codebase
2. Add validation that annualization factor was actually found (not defaulted)
3. Document frequency string conventions in DataInterval enum
4. Add tests that verify annualization factors for each interval
