"""
Streaming Module

Real-time market data streaming from exchanges.

Key Components:
- StreamConsumer: WebSocket consumers for real-time data
- ConnectionMonitor: Connection health monitoring
- Bar Aggregators: Create bars from raw trades (uses tools.sampling)

Example:
    >>> from tools.streaming import BinanceStreamConsumer, ConnectionMonitor
    >>>
    >>> async def on_trade(symbol, trade):
    ...     print(f"{symbol}: {trade}")
    >>>
    >>> consumer = BinanceStreamConsumer(symbols=["BTCUSDT"], on_trade_callback=on_trade)
    >>> await consumer.start()
"""

from tools.streaming.connection import ConnectionMonitor

__all__ = [
    "ConnectionMonitor",
]
