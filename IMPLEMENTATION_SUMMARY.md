# Time-Based Backtest Analysis Implementation Summary

**Date**: November 12, 2025
**Feature**: Hourly/Time-Based Backtest Analysis

## Overview

Implemented a comprehensive time-based analysis system for backtests that answers the question:
> **"What would my strategy's performance be if I only traded during specific time windows?"**

This is a "what-if" simulation that filters backtest results to only include rebalances that occurred during specified time periods (hour, day, month, custom windows) and computes full performance metrics on the filtered data.

---

## Implementation Details

### 1. New Module: `tools.backtests.analysis`

**Location**: `src/tools/backtests/analysis.py` (~1,050 lines)

#### Components Implemented:

1. **BaseAnalyzer** (Base Class)
   - Shared filtering logic for all analyzer types
   - Metric computation wrapper using existing `PerformanceMetrics`
   - Time component extraction (hour, day of week, month)

2. **TimeOfDayAnalyzer** (Hour: 0-23)
   - `analyze_by_hour()`: Compute metrics for each hour
   - `hourly_summary()`: Create summary DataFrame
   - `plot_hourly_metrics()`: Visualize hourly performance
   - **Use Case**: "Which hours have the best Sharpe ratio?"

3. **CalendarAnalyzer** (Day/Month Analysis)
   - `analyze_by_day_of_week()`: Monday-Sunday analysis
   - `analyze_by_month()`: January-December analysis
   - `day_of_week_summary()` / `monthly_summary()`: Summary DataFrames
   - `plot_day_of_week_comparison()` / `plot_monthly_comparison()`: Visualizations
   - **Use Case**: "Does my strategy perform better on weekends?"

4. **CustomWindowAnalyzer** (Flexible Time Ranges)
   - `analyze_custom_windows()`: User-defined time ranges
   - `custom_windows_summary()`: Summary DataFrame
   - **Use Case**: "Compare Asian vs European vs US trading sessions"
   - Example windows:
     ```python
     windows = {
         "asian_session": (0, 0, 8, 0),      # 00:00-08:00 UTC
         "european_session": (8, 0, 16, 0),  # 08:00-16:00 UTC
         "us_session": (16, 0, 24, 0),       # 16:00-00:00 UTC
     }
     ```

5. **AnalysisVisualizer** (Plotting Utilities)
   - `plot_comparison_heatmap()`: Bar chart with color coding (green/red)
   - `plot_heatmap_hour_by_day()`: 2D heatmap (hour × day of week)
   - **Use Case**: "Visualize performance patterns across time dimensions"

---

## Key Features

### Architecture Decisions

✅ **Clean Separation**: Analysis is post-processing, doesn't modify backtest engine
✅ **Reuse Existing Logic**: Leverages `PerformanceMetrics.compute_all()` for all metrics
✅ **Type Safety**: All results are Pydantic `BacktestPerformanceMetrics` models
✅ **Flexible**: Supports hour, day, month, and custom time windows
✅ **Visualization**: Built-in plotting with matplotlib

### Filtering Logic

The analysis filters `BacktestResult.data` to:
1. Only include rows where `is_rebalance == True` (actual rebalances, not all timestamps)
2. Match the target time condition (hour, day, month, or custom range)
3. Compute full metrics on the filtered subset

This simulates: **"What if I had only rebalanced during these time windows?"**

### All Metrics Available

Each time window receives full `BacktestPerformanceMetrics`:
- **Returns**: Total, annualized, mean, median, std
- **Risk**: Sharpe, Sortino, Calmar, volatility
- **Drawdown**: Max, average, duration
- **Costs**: Turnover, transaction costs, efficiency
- **Volume**: Trading volume analysis

---

## Files Created/Modified

### New Files

1. **`src/tools/backtests/analysis.py`** (~1,050 lines)
   - All analyzer classes and visualization utilities

2. **`tests/test_backtests/test_analysis.py`** (~500 lines)
   - 20 comprehensive tests covering:
     - Hour of day analysis
     - Day of week analysis
     - Monthly analysis
     - Custom window analysis
     - Visualization functions
     - Edge cases (empty data, single rebalance, etc.)
   - **Test Results**: ✅ All 20 tests pass

3. **`examples/12_hourly_backtest_analysis.ipynb`**
   - Complete demonstration notebook
   - Shows all analyzer types
   - Multiple visualization techniques
   - Interpretation guidelines

### Modified Files

1. **`src/tools/backtests/__init__.py`**
   - Added exports for all analyzer classes
   - Updated module documentation

---

## Usage Examples

### 1. Hour of Day Analysis

```python
from tools.backtests import Backtest
from tools.backtests.analysis import TimeOfDayAnalyzer

# Run backtest
result = backtest.run()

# Analyze by hour
analyzer = TimeOfDayAnalyzer(asset_class='crypto', frequency='1H')
hourly_metrics = analyzer.analyze_by_hour(result.data)

# Get summary
summary_df = analyzer.hourly_summary(result.data)
print(summary_df)

# Plot
analyzer.plot_hourly_metrics(result.data, metrics=['sharpe_ratio', 'total_return'])
```

### 2. Day of Week Analysis

```python
from tools.backtests.analysis import CalendarAnalyzer

analyzer = CalendarAnalyzer()

# Day of week
dow_metrics = analyzer.analyze_by_day_of_week(result.data)
print(f"Monday Sharpe: {dow_metrics[0].risk.sharpe_ratio:.2f}")

# Plot
analyzer.plot_day_of_week_comparison(result.data)
```

### 3. Custom Time Windows

```python
from tools.backtests.analysis import CustomWindowAnalyzer

analyzer = CustomWindowAnalyzer()

windows = {
    "market_open": (9, 30, 10, 30),
    "lunch": (12, 0, 13, 0),
    "close": (15, 0, 16, 0),
}

window_metrics = analyzer.analyze_custom_windows(result.data, windows)
print(f"Market open return: {window_metrics['market_open'].returns.total_return_pct:.2f}%")
```

### 4. 2D Heatmap Visualization

```python
from tools.backtests.analysis import AnalysisVisualizer

visualizer = AnalysisVisualizer()

# Hour × Day of Week heatmap
fig = visualizer.plot_heatmap_hour_by_day(
    result.data,
    metric='sharpe_ratio'
)
```

---

## Testing

### Test Coverage

**20 tests** covering:
- ✅ Hourly analysis (basic, empty data, summary, filtering, plotting)
- ✅ Calendar analysis (day of week, month, summaries, plotting)
- ✅ Custom windows (basic, no overlap, summary)
- ✅ Visualization (comparison heatmap, 2D heatmap)
- ✅ Edge cases (missing columns, single rebalance, all in one hour)

### Running Tests

```bash
uv run pytest tests/test_backtests/test_analysis.py -v
```

**Result**: ✅ All 20 tests pass (1.4s runtime)

---

## Interpretation Guidelines

### Important Considerations

1. **Sample Size**: Hours/days with few rebalances may have unreliable metrics
   - Check `num_rebalances` in summary DataFrames
   - More data = more reliable patterns

2. **Not Additive**: Sum of hourly returns ≠ total return
   - This is a filtering simulation, not contribution analysis
   - Each time window is analyzed independently

3. **What-If Simulation**: Shows "what if I ONLY traded during these hours?"
   - Not showing contribution to overall return
   - Useful for optimizing rebalancing schedules

4. **Statistical Significance**:
   - When comparing 24 hours, some may appear significant by chance
   - Consider multiple testing adjustments
   - Look for consistent patterns across multiple backtests

### Actionable Insights

✅ **Focus Trading Hours**: If certain hours consistently outperform, limit rebalances to those windows
✅ **Avoid Bad Hours**: Hours with negative Sharpe or high drawdown = poor market conditions
✅ **Seasonal Patterns**: Monthly analysis reveals predictable seasonal effects
✅ **Session-Based Strategies**: Use custom windows to align with market sessions

---

## Performance Characteristics

- **Fast**: Leverages Polars for efficient filtering and grouping
- **Scalable**: Handles large backtest datasets (tested with 168+ hours of data)
- **Memory Efficient**: Operates on filtered views, doesn't duplicate data
- **Parallel**: Metric computation could be parallelized for 24+ analyses if needed

---

## Future Enhancements (Optional)

Potential future additions (not implemented):
- Parallel metric computation for faster analysis
- Caching of intermediate results
- Statistical significance testing (t-tests, bootstrap)
- More visualization types (violin plots, box plots)
- Export to Excel/CSV with formatting

---

## Integration with Existing Codebase

✅ **Clean Architecture**: Follows existing patterns
- Separates analysis from core backtest engine
- Reuses `PerformanceMetrics` (no code duplication)
- Type-safe Pydantic models throughout

✅ **No Breaking Changes**: Existing backtest code unchanged
✅ **Backward Compatible**: New module, doesn't affect existing functionality
✅ **Well Documented**: Module, class, and method docstrings
✅ **Comprehensive Tests**: 20 tests with good coverage

---

## Summary

**Status**: ✅ **COMPLETE**

Implemented a full-featured time-based analysis system for backtests with:
- 4 analyzer classes (Base, TimeOfDay, Calendar, CustomWindow)
- 1 visualizer class
- 20 comprehensive tests (all passing)
- 1 demonstration notebook
- Full module exports and documentation

**Ready to Use**: Import from `tools.backtests.analysis` and start analyzing!

```python
from tools.backtests.analysis import (
    TimeOfDayAnalyzer,
    CalendarAnalyzer,
    CustomWindowAnalyzer,
    AnalysisVisualizer,
)
```
