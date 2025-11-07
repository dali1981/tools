"""
Market Data Analysis Module

This module provides tools for analyzing market microstructure data including
bid-ask spreads and market impact estimation, as well as data providers for
fetching historical OHLCV data.

Key Components:
- SpreadAnalyzer: Compute and analyze bid-ask spreads from order book data
- ImpactEstimator: Estimate market impact using various models (Kyle, Almgren-Chriss, etc.)
- MarketDataProvider: Abstract interface for fetching OHLCV data
- BinanceMarketDataProvider: Fetch data from Binance API
- DeltaLakeMarketDataProvider: Fetch data from Delta Lake on S3/MinIO
- MockMarketDataProvider: Mock provider for testing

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
    >>> # Fetch market data
    >>> from tools.execution import BinanceExchange
    >>> exchange = BinanceExchange(api_key=key, api_secret=secret, testnet=True)
    >>> provider = BinanceMarketDataProvider(exchange)
    >>> df = provider.get_ohlcv("BTCUSDT", interval="1h", limit=100)
"""

from tools.market_data.spread_analyzer import SpreadAnalyzer
from tools.market_data.impact_estimator import ImpactEstimator
from tools.market_data.providers import (
    MarketDataProvider,
    BinanceMarketDataProvider,
    DeltaLakeMarketDataProvider,
    MockMarketDataProvider,
)
from tools.market_data.prices import (
    MarketPriceService,
    BinanceMarketPriceService,
    MockMarketPriceService,
)

__all__ = [
    "SpreadAnalyzer",
    "ImpactEstimator",
    "MarketDataProvider",
    "BinanceMarketDataProvider",
    "DeltaLakeMarketDataProvider",
    "MockMarketDataProvider",
    "MarketPriceService",
    "BinanceMarketPriceService",
    "MockMarketPriceService",
]
