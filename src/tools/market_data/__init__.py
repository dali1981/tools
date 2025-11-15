"""
Market Data Analysis Module

This module provides tools for analyzing market microstructure data including
bid-ask spreads and market impact estimation, as well as data providers for
fetching historical OHLCV data.

Key Components:
- SpreadAnalyzer: Compute and analyze bid-ask spreads from order book data
- ImpactEstimator: Estimate market impact using various models (Kyle, Almgren-Chriss, etc.)
- LiveMarketDataProvider: Abstract interface for fetching recent OHLCV bars (live/recent data)
- HistoricalMarketDataProvider: Abstract interface for fetching OHLCV by date range (backtesting)
- BinanceMarketDataProvider: Fetch recent data from Binance API (implements LiveMarketDataProvider)
- DeltaLakeMarketDataProvider: Fetch historical data from Delta Lake (implements HistoricalMarketDataProvider)
- MockLiveMarketDataProvider: Mock provider for testing live strategies
- MockHistoricalMarketDataProvider: Mock provider for testing backtests

Example:
    >>> from tools.market_data import SpreadAnalyzer, ImpactEstimator
    >>>
    >>> # Analyze spreads
    >>> spread_analyzer = SpreadAnalyzer()
    >>> spreads = spread_analyzer.compute_spreads(orderbook_data)
    >>> stats = spread_analyzer.get_spread_statistics(spreads)
    >>>
    >>> # Estimate market impact
    >>> impact_estimator = ImpactEstimator()
    >>> params = impact_estimator.calibrate_kyles_lambda(trades, volumes)
    >>> impact = impact_estimator.estimate_kyle_impact(order_size, daily_volume, params['lambda'])
    >>>
    >>> # Fetch live/recent data
    >>> from tools.execution import BinanceExchange
    >>> exchange = BinanceExchange(api_key=key, api_secret=secret, testnet=True)
    >>> provider = BinanceMarketDataProvider(exchange)
    >>> df = provider.get_ohlcv("BTCUSDT", interval="1h", limit=100)  # Last 100 bars
    >>>
    >>> # Fetch historical data for backtesting
    >>> from datetime import datetime
    >>> historical_provider = DeltaLakeMarketDataProvider(
    ...     table_path="s3://binance-data/warehouse/liquid_100_5m",
    ...     endpoint_url="http://localhost:9000",
    ...     access_key="minioadmin",
    ...     secret_key="minioadmin"
    ... )
    >>> df = historical_provider.get_ohlcv(
    ...     "BTCUSDT",
    ...     interval="5m",
    ...     start_date=datetime(2024, 1, 1),
    ...     end_date=datetime(2024, 12, 31)
    ... )
"""

from tools.market_data.spread_analyzer import SpreadAnalyzer
from tools.market_data.impact_estimator import ImpactEstimator
from tools.market_data.base_live import LiveMarketDataProvider
from tools.market_data.base_historical import HistoricalMarketDataProvider
from tools.market_data.binance_provider import BinanceMarketDataProvider
from tools.market_data.deltalake_provider import DeltaLakeMarketDataProvider
from tools.market_data.mock_providers import (
    MockLiveMarketDataProvider,
    MockHistoricalMarketDataProvider,
)
from tools.market_data.prices import (
    MarketPriceService,
    BinanceMarketPriceService,
    MockMarketPriceService,
)

__all__ = [
    "SpreadAnalyzer",
    "ImpactEstimator",
    "LiveMarketDataProvider",
    "HistoricalMarketDataProvider",
    "BinanceMarketDataProvider",
    "DeltaLakeMarketDataProvider",
    "MockLiveMarketDataProvider",
    "MockHistoricalMarketDataProvider",
    "MarketPriceService",
    "BinanceMarketPriceService",
    "MockMarketPriceService",
]
