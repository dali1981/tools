"""
Basic usage examples for the indicators library.
"""
import pandas as pd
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


def create_sample_data(n=100):
    """Create sample OHLCV data for testing."""
    np.random.seed(42)

    dates = pd.date_range('2024-01-01', periods=n, freq='D')
    base_price = 100
    returns = np.random.normal(0.001, 0.02, n)
    prices = base_price * np.exp(np.cumsum(returns))

    df = pd.DataFrame({
        'date': dates,
        'open': prices * (1 + np.random.uniform(-0.01, 0.01, n)),
        'high': prices * (1 + np.random.uniform(0, 0.02, n)),
        'low': prices * (1 - np.random.uniform(0, 0.02, n)),
        'close': prices,
        'volume': np.random.randint(1000000, 10000000, n),
    })

    return df


def example_single_indicator():
    """Example: Computing a single indicator."""
    print("=" * 60)
    print("Example 1: Single Indicator")
    print("=" * 60)

    # Create sample data
    df = create_sample_data(50)

    # Create indicator
    sma = SMA(period=20, field='close')

    # Create executor
    executor = IndicatorExecutor(engine='pandas')

    # Compute indicator
    df_result = executor.compute(sma, df)

    print(f"\nOriginal columns: {list(df.columns)}")
    print(f"After SMA: {list(df_result.columns)}")
    print(f"\nLast 5 rows:")
    print(df_result[['date', 'close', 'sma_20']].tail())


def example_multiple_indicators():
    """Example: Computing multiple indicators."""
    print("\n" + "=" * 60)
    print("Example 2: Multiple Indicators")
    print("=" * 60)

    # Create sample data
    df = create_sample_data(50)

    # Create indicators
    indicators = [
        SMA(period=20, field='close'),
        EMA(period=12, field='close'),
        RSI(period=14, field='close'),
    ]

    # Create executor
    executor = IndicatorExecutor(engine='pandas')

    # Compute all indicators
    df_result = executor.compute_multiple(indicators, df)

    print(f"\nComputed columns: {list(df_result.columns)}")
    print(f"\nLast 5 rows:")
    print(df_result[['date', 'close', 'sma_20', 'ema_12', 'rsi_14']].tail())


def example_macd():
    """Example: Computing MACD indicator."""
    print("\n" + "=" * 60)
    print("Example 3: MACD Indicator")
    print("=" * 60)

    # Create sample data
    df = create_sample_data(50)

    # MACD requires computing line, signal, and histogram in sequence
    macd_line = MACDLine(fast_period=12, slow_period=26, field='close')
    macd_signal = MACDSignal(macd_field='macd_12_26', signal_period=9)
    macd_histogram = MACDHistogram(
        macd_field='macd_12_26',
        signal_field='macd_signal_9'
    )

    # Compute in sequence
    executor = IndicatorExecutor(engine='pandas')
    df_result = executor.compute_multiple(
        [macd_line, macd_signal, macd_histogram],
        df
    )

    print(f"\nLast 5 rows:")
    print(df_result[[
        'date', 'close', 'macd_12_26', 'macd_signal_9', 'macd_histogram'
    ]].tail())


def example_bollinger_bands():
    """Example: Computing Bollinger Bands."""
    print("\n" + "=" * 60)
    print("Example 4: Bollinger Bands")
    print("=" * 60)

    # Create sample data
    df = create_sample_data(50)

    # Create Bollinger Bands
    indicators = [
        BollingerBandUpper(period=20, num_std=2.0, field='close'),
        BollingerBandLower(period=20, num_std=2.0, field='close'),
    ]

    # Compute
    executor = IndicatorExecutor(engine='pandas')
    df_result = executor.compute_multiple(indicators, df)

    print(f"\nLast 5 rows:")
    print(df_result[['date', 'close', 'bb_upper_20', 'bb_lower_20']].tail())


def example_error_handling():
    """Example: Error handling."""
    print("\n" + "=" * 60)
    print("Example 5: Error Handling")
    print("=" * 60)

    from tools.indicators import (
        IndicatorValidationError,
        InsufficientDataError,
        MissingFieldError,
    )

    # Example 1: Invalid parameters
    print("\n1. Invalid parameters:")
    try:
        sma = SMA(period=-20, field='close')
    except IndicatorValidationError as e:
        print(f"   ✓ Caught: {e}")

    # Example 2: Insufficient data
    print("\n2. Insufficient data:")
    try:
        df_small = create_sample_data(5)
        executor = IndicatorExecutor()
        sma = SMA(period=20, field='close')
        executor.compute(sma, df_small)
    except InsufficientDataError as e:
        print(f"   ✓ Caught: {e}")

    # Example 3: Missing field
    print("\n3. Missing field:")
    try:
        df = create_sample_data(50)
        df_no_close = df.drop(columns=['close'])
        sma = SMA(period=20, field='close')
        executor.compute(sma, df_no_close)
    except MissingFieldError as e:
        print(f"   ✓ Caught: {e}")


if __name__ == '__main__':
    example_single_indicator()
    example_multiple_indicators()
    example_macd()
    example_bollinger_bands()
    example_error_handling()

    print("\n" + "=" * 60)
    print("All examples completed successfully!")
    print("=" * 60)
