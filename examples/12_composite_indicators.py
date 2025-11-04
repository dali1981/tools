"""
Example: Using Composite Indicators

Demonstrates:
1. LogReturn with custom period parameter
2. Composing indicators with Minus, Plus, Times, Divide
3. Building complex derived signals from multiple indicators
"""
import polars as pl
from tools.indicators import (
    LogReturn,
    SMA,
    RSI,
    Minus,
    Plus,
    Times,
    Divide,
    IndicatorExecutor
)


def example_log_return_spread():
    """Example: Computing log return spread (momentum indicator)"""
    print("=" * 70)
    print("Example 1: Log Return Spread")
    print("=" * 70)

    # Create sample data
    df = pl.DataFrame({
        'timestamp': list(range(100)),
        'close': [100 + (i * 0.5) % 20 - 10 for i in range(100)]
    })

    # Define indicators
    lr5 = LogReturn(field='close', period=5)   # 5-period log return
    lr1 = LogReturn(field='close', period=1)   # 1-period log return
    spread = Minus(field1='log_return_5', field2='log_return')  # Spread

    # Compute
    executor = IndicatorExecutor(engine='polars')
    df = executor.compute(lr5, df)
    df = executor.compute(lr1, df)
    df = executor.compute(spread, df)

    print("\nResults (rows 10-20):")
    print(df.select([
        'timestamp',
        'close',
        'log_return',
        'log_return_5',
        'minus_log_return_5_log_return'
    ])[10:20])

    print("\n✓ Log return spread computed successfully!")


def example_sma_crossover_composite():
    """Example: SMA crossover with composite indicators"""
    print("\n" + "=" * 70)
    print("Example 2: SMA Crossover Composite")
    print("=" * 70)

    # Create sample data
    df = pl.DataFrame({
        'close': [100 + i * 0.3 + (i % 10) * 2 for i in range(50)]
    })

    # Define indicators
    sma_fast = SMA(period=10, field='close')
    sma_slow = SMA(period=20, field='close')

    # Compute SMA difference (crossover signal)
    sma_diff = Minus(field1='sma_10', field2='sma_20')

    # Compute SMA ratio (relative strength)
    sma_ratio = Divide(field1='sma_10', field2='sma_20')

    # Execute
    executor = IndicatorExecutor(engine='polars')
    df = executor.compute(sma_fast, df)
    df = executor.compute(sma_slow, df)
    df = executor.compute(sma_diff, df)
    df = executor.compute(sma_ratio, df)

    print("\nResults (rows 25-30):")
    print(df.select([
        'close',
        'sma_10',
        'sma_20',
        'minus_sma_10_sma_20',
        'divide_sma_10_sma_20'
    ])[25:30])

    print("\n✓ SMA crossover composites computed successfully!")


def example_multi_indicator_combination():
    """Example: Combining multiple indicators"""
    print("\n" + "=" * 70)
    print("Example 3: Multi-Indicator Combination")
    print("=" * 70)

    # Create sample data
    df = pl.DataFrame({
        'close': [100 + i * 0.5 for i in range(100)],
        'volume': [1000000 + i * 1000 for i in range(100)]
    })

    # Compute base indicators
    rsi = RSI(period=14, field='close')
    sma = SMA(period=20, field='close')

    # Create composite: price deviation from SMA
    price_deviation = Minus(field1='close', field2='sma_20')

    # Create composite: RSI normalized deviation (RSI * deviation)
    rsi_weighted_dev = Times(field1='rsi_14', field2='minus_close_sma_20')

    # Execute
    executor = IndicatorExecutor(engine='polars')
    df = executor.compute(rsi, df)
    df = executor.compute(sma, df)
    df = executor.compute(price_deviation, df)
    df = executor.compute(rsi_weighted_dev, df)

    print("\nResults (rows 50-55):")
    print(df.select([
        'close',
        'rsi_14',
        'sma_20',
        'minus_close_sma_20',
        'times_rsi_14_minus_close_sma_20'
    ])[50:55])

    print("\n✓ Multi-indicator combination computed successfully!")


if __name__ == "__main__":
    example_log_return_spread()
    example_sma_crossover_composite()
    example_multi_indicator_combination()

    print("\n" + "=" * 70)
    print("All examples completed!")
    print("=" * 70)
