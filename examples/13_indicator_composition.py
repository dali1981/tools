"""
Example: Indicator-Based Composition

Demonstrates the new ability to compose indicators directly without
pre-computing and referencing field names.

New features:
1. ScalarMultiply(indicator, scalar) - Scale indicators
2. Negate(indicator) - Reverse indicator signs
3. All binary operators accept indicators: Minus, Plus, Times, Divide
"""
import polars as pl
from tools.indicators import (
    RSI,
    Momentum,
    LogReturn,
    SMA,
    ScalarMultiply,
    Negate,
    Minus,
    Plus,
    Times,
    Divide,
    IndicatorExecutor
)


def example_negate_and_scale():
    """Example 1: Negating and scaling indicators"""
    print("=" * 70)
    print("Example 1: Negate and Scale Indicators")
    print("=" * 70)

    df = pl.DataFrame({
        'close': [100 + i * 0.5 for i in range(100)]
    })

    executor = IndicatorExecutor(engine='polars')

    # Direct composition - no pre-computation needed!
    neg_rsi = Negate(RSI(period=14, field='close'))
    scaled_momentum = ScalarMultiply(Momentum(period=10, field='close'), 2.0)

    df = executor.compute(neg_rsi, df)
    df = executor.compute(scaled_momentum, df)

    print("\nResults (rows 20-25):")
    print(df.select([
        'close',
        'negate_RSI_14',
        'scalar_mul_Momentum_10_2.0'
    ])[20:25])

    print("\n✓ Negation and scaling work with direct indicator composition!")


def example_log_return_spread():
    """Example 2: Log return spread using direct composition"""
    print("\n" + "=" * 70)
    print("Example 2: Log Return Spread (Direct Composition)")
    print("=" * 70)

    df = pl.DataFrame({
        'close': [100 + (i * 0.5) % 20 - 10 for i in range(100)]
    })

    executor = IndicatorExecutor(engine='polars')

    # OLD WAY: Pre-compute both, then subtract
    # lr5 = LogReturn(field='close', period=5)
    # lr1 = LogReturn(field='close', period=1)
    # df = executor.compute(lr5, df)
    # df = executor.compute(lr1, df)
    # spread = Minus('log_return_5', 'log_return')
    # df = executor.compute(spread, df)

    # NEW WAY: Direct composition in one line!
    lr_spread = Minus(
        LogReturn(field='close', period=5),
        LogReturn(field='close', period=1)
    )

    df = executor.compute(lr_spread, df)

    print("\nResults (rows 10-15):")
    print(df.select([
        'close',
        'minus_LogReturn_5_LogReturn'
    ])[10:15])

    print("\n✓ Direct composition eliminates intermediate columns!")


def example_complex_composition():
    """Example 3: Complex nested composition"""
    print("\n" + "=" * 70)
    print("Example 3: Complex Nested Composition")
    print("=" * 70)

    df = pl.DataFrame({
        'close': [100 + i * 0.3 for i in range(100)]
    })

    executor = IndicatorExecutor(engine='polars')

    # Compute: -(RSI - Momentum) = Momentum - RSI
    # This creates a momentum/RSI divergence signal
    divergence = Negate(
        Minus(
            RSI(period=14, field='close'),
            Momentum(period=10, field='close')
        )
    )

    print(f"Indicator name: {divergence.spec.name}")
    print(f"Output field: {divergence.spec.output_fields[0]}")

    df = executor.compute(divergence, df)

    print("\nResults (rows 20-25):")
    print(df.select([
        'close',
        'negate_Minus_RSI_14_Momentum_10'
    ])[20:25])

    print("\n✓ Arbitrarily complex compositions work!")


def example_mixed_composition():
    """Example 4: Mixing indicators and pre-computed fields"""
    print("\n" + "=" * 70)
    print("Example 4: Mixed Composition (Indicators + Fields)")
    print("=" * 70)

    df = pl.DataFrame({
        'close': [100 + i * 0.5 for i in range(100)]
    })

    executor = IndicatorExecutor(engine='polars')

    # Pre-compute SMA
    sma = SMA(period=20, field='close')
    df = executor.compute(sma, df)

    # Mix pre-computed field with inline indicator
    deviation = Minus(
        RSI(period=14, field='close'),  # Inline indicator
        'sma_20'  # Pre-computed field
    )

    df = executor.compute(deviation, df)

    print("\nResults (rows 25-30):")
    print(df.select([
        'close',
        'sma_20',
        'minus_RSI_14_sma_20'
    ])[25:30])

    print("\n✓ Can mix inline indicators with pre-computed fields!")


def example_ratio_composition():
    """Example 5: Creating ratio indicators"""
    print("\n" + "=" * 70)
    print("Example 5: Creating Ratio Indicators")
    print("=" * 70)

    df = pl.DataFrame({
        'close': [100 + i * 0.5 + (i % 10) * 2 for i in range(100)]
    })

    executor = IndicatorExecutor(engine='polars')

    # SMA crossover ratio (fast/slow)
    sma_ratio = Divide(
        SMA(period=10, field='close'),
        SMA(period=20, field='close')
    )

    df = executor.compute(sma_ratio, df)

    print("\nResults (rows 25-30):")
    print(df.select([
        'close',
        'divide_SMA_10_SMA_20'
    ])[25:30])

    print("\n✓ Ratio indicators created with direct composition!")
    print("   (Ratio > 1 means fast MA above slow MA - bullish)")


if __name__ == "__main__":
    example_negate_and_scale()
    example_log_return_spread()
    example_complex_composition()
    example_mixed_composition()
    example_ratio_composition()

    print("\n" + "=" * 70)
    print("All examples completed!")
    print("=" * 70)
    print("\nKey Benefits:")
    print("  ✓ No intermediate columns cluttering your DataFrame")
    print("  ✓ More readable and composable code")
    print("  ✓ Backward compatible with field-based composition")
