"""
Polars backend usage examples for the indicators library.
"""
import polars as pl
import numpy as np

from tools.indicators import (
    SMA,
    EMA,
    RSI,
    MACDLine,
    MACDSignal,
    MACDHistogram,
    BollingerBandUpper,
    BollingerBandLower,
    ATR,
    IndicatorExecutor,
)


def create_sample_data_polars(n=100):
    """Create sample OHLCV data as Polars DataFrame."""
    np.random.seed(42)

    dates = pl.date_range(
        start=pl.datetime(2024, 1, 1),
        end=pl.datetime(2024, 1, 1) + pl.duration(days=n-1),
        interval="1d",
        eager=True
    )

    base_price = 100
    returns = np.random.normal(0.001, 0.02, n)
    prices = base_price * np.exp(np.cumsum(returns))

    df = pl.DataFrame({
        'date': dates,
        'open': prices * (1 + np.random.uniform(-0.01, 0.01, n)),
        'high': prices * (1 + np.random.uniform(0, 0.02, n)),
        'low': prices * (1 - np.random.uniform(0, 0.02, n)),
        'close': prices,
        'volume': np.random.randint(1000000, 10000000, n),
    })

    return df


def example_single_indicator_polars():
    """Example: Computing a single indicator with Polars."""
    print("=" * 60)
    print("Polars Example 1: Single Indicator")
    print("=" * 60)

    # Create sample data
    df = create_sample_data_polars(50)

    # Create indicator
    sma = SMA(period=20, field='close')

    # Create executor with Polars engine
    executor = IndicatorExecutor(engine='polars')

    # Compute indicator
    df_result = executor.compute(sma, df)

    print(f"\nOriginal columns: {df.columns}")
    print(f"After SMA: {df_result.columns}")
    print(f"\nLast 5 rows:")
    print(df_result.select(['date', 'close', 'sma_20']).tail(5))


def example_multiple_indicators_polars():
    """Example: Computing multiple indicators with Polars."""
    print("\n" + "=" * 60)
    print("Polars Example 2: Multiple Indicators")
    print("=" * 60)

    # Create sample data
    df = create_sample_data_polars(50)

    # Create indicators
    indicators = [
        SMA(period=20, field='close'),
        EMA(period=12, field='close'),
        RSI(period=14, field='close'),
    ]

    # Create executor with Polars engine
    executor = IndicatorExecutor(engine='polars')

    # Compute all indicators
    df_result = executor.compute_multiple(indicators, df)

    print(f"\nComputed columns: {df_result.columns}")
    print(f"\nLast 5 rows:")
    print(df_result.select(['date', 'close', 'sma_20', 'ema_12', 'rsi_14']).tail(5))


def example_macd_polars():
    """Example: Computing MACD indicator with Polars."""
    print("\n" + "=" * 60)
    print("Polars Example 3: MACD Indicator")
    print("=" * 60)

    # Create sample data
    df = create_sample_data_polars(50)

    # MACD requires computing line, signal, and histogram in sequence
    macd_line = MACDLine(fast_period=12, slow_period=26, field='close')
    macd_signal = MACDSignal(macd_field='macd_12_26', signal_period=9)
    macd_histogram = MACDHistogram(
        macd_field='macd_12_26',
        signal_field='macd_signal_9'
    )

    # Compute in sequence with Polars
    executor = IndicatorExecutor(engine='polars')
    df_result = executor.compute_multiple(
        [macd_line, macd_signal, macd_histogram],
        df
    )

    print(f"\nLast 5 rows:")
    print(df_result.select([
        'date', 'close', 'macd_12_26', 'macd_signal_9', 'macd_histogram'
    ]).tail(5))


def example_bollinger_bands_polars():
    """Example: Computing Bollinger Bands with Polars."""
    print("\n" + "=" * 60)
    print("Polars Example 4: Bollinger Bands")
    print("=" * 60)

    # Create sample data
    df = create_sample_data_polars(50)

    # Create Bollinger Bands
    indicators = [
        BollingerBandUpper(period=20, num_std=2.0, field='close'),
        BollingerBandLower(period=20, num_std=2.0, field='close'),
    ]

    # Compute with Polars
    executor = IndicatorExecutor(engine='polars')
    df_result = executor.compute_multiple(indicators, df)

    print(f"\nLast 5 rows:")
    print(df_result.select(['date', 'close', 'bb_upper_20', 'bb_lower_20']).tail(5))


def example_atr_polars():
    """Example: Computing ATR with Polars (multi-field indicator)."""
    print("\n" + "=" * 60)
    print("Polars Example 5: ATR (Multi-Field Indicator)")
    print("=" * 60)

    # Create sample data
    df = create_sample_data_polars(50)

    # Create ATR indicator (uses high, low, close)
    atr = ATR(period=14, high_field='high', low_field='low', close_field='close')

    # Compute with Polars
    executor = IndicatorExecutor(engine='polars')
    df_result = executor.compute(atr, df)

    print(f"\nLast 5 rows:")
    print(df_result.select(['date', 'high', 'low', 'close', 'atr_14']).tail(5))


def example_performance_comparison():
    """Example: Compare performance between backends."""
    print("\n" + "=" * 60)
    print("Polars Example 6: Performance Comparison")
    print("=" * 60)

    import time

    # Create larger dataset
    df_polars = create_sample_data_polars(10000)

    # Convert to pandas for comparison
    df_pandas = df_polars.to_pandas()

    # Define indicators
    indicators = [
        SMA(period=20, field='close'),
        EMA(period=12, field='close'),
        RSI(period=14, field='close'),
    ]

    # Test Pandas
    executor_pandas = IndicatorExecutor(engine='pandas')
    start = time.time()
    result_pandas = executor_pandas.compute_multiple(indicators, df_pandas)
    pandas_time = time.time() - start

    # Test Polars
    executor_polars = IndicatorExecutor(engine='polars')
    start = time.time()
    result_polars = executor_polars.compute_multiple(indicators, df_polars)
    polars_time = time.time() - start

    print(f"\nDataset size: {len(df_polars)} rows")
    print(f"Pandas execution time: {pandas_time:.4f}s")
    print(f"Polars execution time: {polars_time:.4f}s")
    print(f"Speedup: {pandas_time/polars_time:.2f}x")


if __name__ == '__main__':
    example_single_indicator_polars()
    example_multiple_indicators_polars()
    example_macd_polars()
    example_bollinger_bands_polars()
    example_atr_polars()
    example_performance_comparison()

    print("\n" + "=" * 60)
    print("All Polars examples completed successfully!")
    print("=" * 60)
