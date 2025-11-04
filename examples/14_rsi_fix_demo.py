"""
Example: RSI Fix Demonstration

This example demonstrates that the RSI indicator now works correctly with PolarsEngine
after fixing the missing 'name' attribute bug.

Bug that was fixed:
- PolarsEngine didn't have a 'name' attribute
- Engine detection in RSI.compute() failed
- Fell back to numpy path which propagated NaN through calculations
- Result: all RSI values were NaN, causing zero portfolio weights

Fix:
- Added 'name' attribute to PolarsEngine and PandasEngine
- Now uses correct Polars when/then/otherwise expressions
- Properly converts null → 0.0 instead of null → NaN
"""
import polars as pl
from tools.indicators import RSI, IndicatorExecutor


def demo_rsi_with_polars():
    """Demonstrate RSI working correctly with PolarsEngine"""
    print("=" * 70)
    print("RSI Fix Demonstration - PolarsEngine")
    print("=" * 70)

    # Create test data with realistic price movements (ups and downs)
    df = pl.DataFrame({
        'timestamp': list(range(30)),
        'close': [
            100, 101, 102, 101, 103, 102, 104, 103, 105, 104,
            106, 105, 107, 106, 108, 107, 109, 108, 110, 109,
            111, 110, 112, 111, 113, 112, 114, 113, 115, 114
        ]
    })

    executor = IndicatorExecutor(engine='polars')
    rsi = RSI(period=14, field='close')

    print(f"\nComputing RSI(14) on {len(df)} price bars...")
    result_df = executor.compute(rsi, df)

    # Check results
    rsi_values = result_df['rsi_14']
    null_count = rsi_values.null_count()
    nan_count = rsi_values.is_nan().sum()

    print(f"\nResults:")
    print(f"  Null count: {null_count}")
    print(f"  NaN count: {nan_count}")

    # Show first 20 values
    print(f"\nFirst 20 RSI values:")
    for i, val in enumerate(rsi_values[:20].to_list()):
        if val is None:
            print(f"  [{i:2d}] null")
        elif pl.Series([val]).is_nan()[0]:
            print(f"  [{i:2d}] NaN")
        else:
            print(f"  [{i:2d}] {val:.2f}")

    # Verify we have valid values after warmup
    warmup_period = 14
    valid_values = [
        v for v in rsi_values[warmup_period:].to_list()
        if v is not None and not pl.Series([v]).is_nan()[0]
    ]

    print(f"\n✓ Valid RSI values after warmup: {len(valid_values)}/{len(rsi_values) - warmup_period}")

    if len(valid_values) > 0:
        print(f"  Min RSI: {min(valid_values):.2f}")
        print(f"  Max RSI: {max(valid_values):.2f}")
        print(f"  Mean RSI: {sum(valid_values)/len(valid_values):.2f}")
        print("\n✓ RSI is working correctly!")
    else:
        print("\n✗ ERROR: No valid RSI values found!")
        return False

    return True


def demo_rsi_with_pandas():
    """Demonstrate RSI also works with PandasEngine"""
    print("\n" + "=" * 70)
    print("RSI Fix Demonstration - PandasEngine")
    print("=" * 70)

    import pandas as pd

    # Create same test data in pandas
    df = pd.DataFrame({
        'timestamp': list(range(30)),
        'close': [
            100, 101, 102, 101, 103, 102, 104, 103, 105, 104,
            106, 105, 107, 106, 108, 107, 109, 108, 110, 109,
            111, 110, 112, 111, 113, 112, 114, 113, 115, 114
        ]
    })

    executor = IndicatorExecutor(engine='pandas')
    rsi = RSI(period=14, field='close')

    print(f"\nComputing RSI(14) on {len(df)} price bars...")
    result_df = executor.compute(rsi, df)

    # Check results
    rsi_values = result_df['rsi_14']
    null_count = rsi_values.isna().sum()

    print(f"\nResults:")
    print(f"  NaN count: {null_count}")

    # Show first 20 values
    print(f"\nFirst 20 RSI values:")
    for i, val in enumerate(rsi_values[:20]):
        if pd.isna(val):
            print(f"  [{i:2d}] NaN")
        else:
            print(f"  [{i:2d}] {val:.2f}")

    # Verify we have valid values after warmup
    warmup_period = 14
    valid_values = rsi_values[warmup_period:].dropna()

    print(f"\n✓ Valid RSI values after warmup: {len(valid_values)}/{len(rsi_values) - warmup_period}")

    if len(valid_values) > 0:
        print(f"  Min RSI: {valid_values.min():.2f}")
        print(f"  Max RSI: {valid_values.max():.2f}")
        print(f"  Mean RSI: {valid_values.mean():.2f}")
        print("\n✓ RSI is working correctly!")
    else:
        print("\n✗ ERROR: No valid RSI values found!")
        return False

    return True


def demo_engine_name_attribute():
    """Show that engines now have the 'name' attribute"""
    print("\n" + "=" * 70)
    print("Engine Name Attribute Check")
    print("=" * 70)

    from tools.indicators.engines import PolarsEngine, PandasEngine

    polars_engine = PolarsEngine()
    pandas_engine = PandasEngine()

    print(f"\nPolarsEngine:")
    print(f"  has 'name' attribute: {hasattr(polars_engine, 'name')}")
    print(f"  name value: '{polars_engine.name}'")

    print(f"\nPandasEngine:")
    print(f"  has 'name' attribute: {hasattr(pandas_engine, 'name')}")
    print(f"  name value: '{pandas_engine.name}'")

    print("\n✓ Both engines have correct 'name' attributes!")


if __name__ == "__main__":
    # Run all demos
    demo_engine_name_attribute()

    polars_success = demo_rsi_with_polars()
    pandas_success = demo_rsi_with_pandas()

    print("\n" + "=" * 70)
    print("Summary")
    print("=" * 70)
    print(f"\nPolarsEngine RSI: {'✓ PASS' if polars_success else '✗ FAIL'}")
    print(f"PandasEngine RSI: {'✓ PASS' if pandas_success else '✗ FAIL'}")

    if polars_success and pandas_success:
        print("\n✓ All tests passed! RSI fix is working correctly.")
    else:
        print("\n✗ Some tests failed!")
