"""
Market Data Analysis Module

This module provides tools for analyzing market microstructure data including
bid-ask spreads and market impact estimation.

Key Components:
- SpreadAnalyzer: Compute and analyze bid-ask spreads from order book data
- ImpactEstimator: Estimate market impact using various models (Kyle, Almgren-Chriss, etc.)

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
"""

from tools.market_data.spread_analyzer import SpreadAnalyzer
from tools.market_data.impact_estimator import ImpactEstimator

__all__ = [
    "SpreadAnalyzer",
    "ImpactEstimator",
]
