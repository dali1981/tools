"""
PyArrow backend usage examples for the indicators library.
"""
import pyarrow as pa
import numpy as np
from datetime import datetime, timedelta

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


def create_sample_data_arrow(n=100):
    """Create sample OHLCV data as PyArrow Table."""
    np.random.seed(42)

    # Generate dates
    start_date = datetime(2024, 1, 1)
    dates = [start_date + timedelta(days=i) for i in range(n)]

    base_price = 100
    returns = np.random.normal(0.001, 0.02, n)
    prices = base_price * np.exp(np.cumsum(returns))

    # Create PyArrow Table
    table = pa.table({
        'date': pa.array(dates, type=pa.timestamp('ms')),
        'open': pa.array(prices * (1 + np.random.uniform(-0.01, 0.01, n)), type=pa.float64()),
        'high': pa.array(prices * (1 + np.random.uniform(0, 0.02, n)), type=pa.float64()),
        'low': pa.array(prices * (1 - np.random.uniform(0, 0.02, n)), type=pa.float64()),
        'close': pa.array(prices, type=pa.float64()),
        'volume': pa.array(np.random.randint(1000000, 10000000, n), type=pa.int64()),
    })

    return table


def print_table_tail(table, n=5):
    """Helper to print last n rows of Arrow table."""
    # Convert to pandas for pretty printing
    df = table.to_pandas()
    print(df.tail(n))


def example_single_indicator_arrow():
    """Example: Computing a single indicator with PyArrow."""
    print("=" * 60)
    print("PyArrow Example 1: Single Indicator")
    print("=" * 60)

    # Create sample data
    table = create_sample_data_arrow(50)

    # Create indicator
    sma = SMA(period=20, field='close')

    # Create executor with Arrow engine
    executor = IndicatorExecutor(engine='arrow')

    # Compute indicator
    table_result = executor.compute(sma, table)

    print(f"\nOriginal columns: {table.column_names}")
    print(f"After SMA: {table_result.column_names}")
    print(f"\nLast 5 rows:")
    print_table_tail(table_result.select(['date', 'close', 'sma_20']))


def example_multiple_indicators_arrow():
    """Example: Computing multiple indicators with PyArrow."""
    print("\n" + "=" * 60)
    print("PyArrow Example 2: Multiple Indicators")
    print("=" * 60)

    # Create sample data
    table = create_sample_data_arrow(50)

    # Create indicators
    indicators = [
        SMA(period=20, field='close'),
        EMA(period=12, field='close'),
        RSI(period=14, field='close'),
    ]

    # Create executor with Arrow engine
    executor = IndicatorExecutor(engine='arrow')

    # Compute all indicators
    table_result = executor.compute_multiple(indicators, table)

    print(f"\nComputed columns: {table_result.column_names}")
    print(f"\nLast 5 rows:")
    print_table_tail(table_result.select(['date', 'close', 'sma_20', 'ema_12', 'rsi_14']))


def example_macd_arrow():
    """Example: Computing MACD indicator with PyArrow."""
    print("\n" + "=" * 60)
    print("PyArrow Example 3: MACD Indicator")
    print("=" * 60)

    # Create sample data
    table = create_sample_data_arrow(50)

    # MACD requires computing line, signal, and histogram in sequence
    macd_line = MACDLine(fast_period=12, slow_period=26, field='close')
    macd_signal = MACDSignal(macd_field='macd_12_26', signal_period=9)
    macd_histogram = MACDHistogram(
        macd_field='macd_12_26',
        signal_field='macd_signal_9'
    )

    # Compute in sequence with Arrow
    executor = IndicatorExecutor(engine='arrow')
    table_result = executor.compute_multiple(
        [macd_line, macd_signal, macd_histogram],
        table
    )

    print(f"\nLast 5 rows:")
    print_table_tail(table_result.select([
        'date', 'close', 'macd_12_26', 'macd_signal_9', 'macd_histogram'
    ]))


def example_bollinger_bands_arrow():
    """Example: Computing Bollinger Bands with PyArrow."""
    print("\n" + "=" * 60)
    print("PyArrow Example 4: Bollinger Bands")
    print("=" * 60)

    # Create sample data
    table = create_sample_data_arrow(50)

    # Create Bollinger Bands
    indicators = [
        BollingerBandUpper(period=20, num_std=2.0, field='close'),
        BollingerBandLower(period=20, num_std=2.0, field='close'),
    ]

    # Compute with Arrow
    executor = IndicatorExecutor(engine='arrow')
    table_result = executor.compute_multiple(indicators, table)

    print(f"\nLast 5 rows:")
    print_table_tail(table_result.select(['date', 'close', 'bb_upper_20', 'bb_lower_20']))


def example_atr_arrow():
    """Example: Computing ATR with PyArrow (multi-field indicator)."""
    print("\n" + "=" * 60)
    print("PyArrow Example 5: ATR (Multi-Field Indicator)")
    print("=" * 60)

    # Create sample data
    table = create_sample_data_arrow(50)

    # Create ATR indicator (uses high, low, close)
    atr = ATR(period=14, high_field='high', low_field='low', close_field='close')

    # Compute with Arrow
    executor = IndicatorExecutor(engine='arrow')
    table_result = executor.compute(atr, table)

    print(f"\nLast 5 rows:")
    print_table_tail(table_result.select(['date', 'high', 'low', 'close', 'atr_14']))


def example_zero_copy_benefits():
    """Example: Demonstrate zero-copy benefits of Arrow."""
    print("\n" + "=" * 60)
    print("PyArrow Example 6: Zero-Copy Benefits")
    print("=" * 60)

    # Create large dataset
    table = create_sample_data_arrow(10000)

    print(f"\nDataset info:")
    print(f"  Rows: {table.num_rows}")
    print(f"  Columns: {table.num_columns}")
    print(f"  Memory size: {table.nbytes / 1024 / 1024:.2f} MB")

    # Compute indicator
    sma = SMA(period=20, field='close')
    executor = IndicatorExecutor(engine='arrow')

    import time
    start = time.time()
    table_result = executor.compute(sma, table)
    elapsed = time.time() - start

    print(f"\nComputation time: {elapsed:.4f}s")
    print(f"Result memory size: {table_result.nbytes / 1024 / 1024:.2f} MB")
    print("\nNote: PyArrow uses zero-copy operations where possible,")
    print("which can significantly reduce memory usage and improve performance")
    print("for large datasets.")


def example_streaming_compatible():
    """Example: Arrow tables are compatible with streaming systems."""
    print("\n" + "=" * 60)
    print("PyArrow Example 7: Streaming-Compatible Format")
    print("=" * 60)

    # Create sample data
    table = create_sample_data_arrow(100)

    # Compute indicators
    indicators = [
        SMA(period=20, field='close'),
        RSI(period=14, field='close'),
    ]

    executor = IndicatorExecutor(engine='arrow')
    table_result = executor.compute_multiple(indicators, table)

    # Arrow tables can be easily serialized for streaming
    print("\nDemonstrating serialization capabilities:")

    # Serialize to IPC format (for streaming or file storage)
    import io
    sink = io.BytesIO()

    with pa.ipc.new_stream(sink, table_result.schema) as writer:
        writer.write_table(table_result)

    serialized_size = len(sink.getvalue())
    print(f"  Serialized size: {serialized_size / 1024:.2f} KB")
    print(f"  Original size: {table_result.nbytes / 1024:.2f} KB")
    print(f"  Compression ratio: {table_result.nbytes / serialized_size:.2f}x")

    # Can also convert to other formats
    print("\nConversion to other formats:")
    print(f"  → Pandas: df = table_result.to_pandas()")
    print(f"  → Polars: df = pl.from_arrow(table_result)")
    print(f"  → Parquet: pq.write_table(table_result, 'data.parquet')")


if __name__ == '__main__':
    example_single_indicator_arrow()
    example_multiple_indicators_arrow()
    example_macd_arrow()
    example_bollinger_bands_arrow()
    example_atr_arrow()
    example_zero_copy_benefits()
    example_streaming_compatible()

    print("\n" + "=" * 60)
    print("All PyArrow examples completed successfully!")
    print("=" * 60)
