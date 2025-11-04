# RSI NaN Bug Fix

## Problem

When using RSI as a factor in the multi-asset factor backtest, all portfolio weights were 0.0 because RSI values were all NaN.

## Root Cause

The bug was caused by a missing `name` attribute on the engine classes:

1. **Missing attribute**: `PolarsEngine` and `PandasEngine` didn't have a `name` class attribute
2. **Failed detection**: The engine-specific code in `RSI.compute()` checked:
   ```python
   if hasattr(engine, 'name') and engine.name == 'polars':
   ```
   This check failed because `hasattr(engine, 'name')` returned `False`

3. **Wrong code path**: The code fell through to the generic numpy path instead of using Polars-specific operations

4. **NaN propagation**: The numpy path converted Polars `null` → numpy `NaN`, which then propagated through all EWM calculations, resulting in all-NaN RSI values

## Technical Details

### Why Polars null vs numpy NaN matters

In the RSI calculation:
- `diff()` creates a `null` value in the first row (no previous value to subtract)
- Polars `when/then/otherwise` expressions properly convert `null` → `0.0`
- numpy `np.where()` converts `null` → `NaN`, and `NaN` propagates through arithmetic

### The numpy path (buggy for Polars data)
```python
delta_values = engine.get_column(data_with_delta, "_delta")
delta_np = np.asarray(delta_values)  # Polars null becomes numpy NaN
gains = np.where(np.isnan(delta_np), np.nan,  # NaN stays NaN
                 np.where(delta_np > 0, delta_np, 0.0))
```

Result: First gain is `NaN` → EWM propagates `NaN` → all RSI values are `NaN`

### The Polars path (correct)
```python
gains = data_with_delta.select(
    pl.when(pl.col("_delta") > 0)
    .then(pl.col("_delta"))
    .otherwise(0.0)  # null becomes 0.0
    .alias("_gains")
).to_series()
```

Result: First gain is `0.0` → EWM works correctly → valid RSI values

## Fix

Added `name` class attribute to both engine classes:

**`polars_engine.py`**:
```python
class PolarsEngine(ComputeEngine):
    """..."""

    name = 'polars'  # ← Added

    def _ensure_dataframe(self, data: Any) -> pl.DataFrame:
        ...
```

**`pandas_engine.py`**:
```python
class PandasEngine(ComputeEngine):
    """..."""

    name = 'pandas'  # ← Added

    def _ensure_dataframe(self, data: Any) -> pd.DataFrame:
        ...
```

## Verification

After the fix:
- ✓ PolarsEngine RSI produces valid values: `[nan, 100, 100, 61.8, 79.7, ...]`
- ✓ PandasEngine RSI produces valid values: `[nan, nan, ..., 73.5, 66.4, ...]`
- ✓ Portfolio weights are non-zero: ranging from -0.46 to +0.50
- ✓ Portfolio shows actual trading activity with realistic P&L

## Files Changed

1. `src/tools/indicators/engines/polars_engine.py` - Added `name = 'polars'`
2. `src/tools/indicators/engines/pandas_engine.py` - Added `name = 'pandas'`

## Test

Run the demonstration:
```bash
uv run python examples/14_rsi_fix_demo.py
```

Or run the full factor backtest notebook:
```bash
jupyter notebook examples/10_multi_asset_factor_backtest.ipynb
```
