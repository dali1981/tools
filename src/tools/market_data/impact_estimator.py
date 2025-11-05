"""
Market Impact Estimation Module

This module provides tools for estimating the market impact of trades using
various models. Market impact represents the price movement caused by executing
a trade, which is a critical component of transaction costs for larger orders.

Key Models Implemented:
1. Linear Impact Model: Impact = λ × Order_Size
2. Square-Root Model (Kyle's Lambda): Impact = λ × √(Order_Size / Daily_Volume)
3. Order Book Depth Model: Walk through limit order book levels

References:
- Kyle, A. S. (1985). "Continuous Auctions and Insider Trading"
- Almgren, R., & Chriss, N. (2001). "Optimal Execution of Portfolio Transactions"
- Gatheral, J. (2010). "No-Dynamic-Arbitrage and Market Impact"
- Bouchaud, J. P., et al. (2009). "How Markets Slowly Digest Changes in Supply and Demand"
"""

from typing import Dict, List, Optional, Tuple

import polars as pl
import numpy as np


class ImpactEstimator:
    """
    Estimates market impact of trades using various models.

    This class provides multiple methods for estimating how much a trade will
    move the market price. All costs are reported in basis points (bps) where
    1 bps = 0.01%.

    Models:
    - Kyle's lambda: Square-root impact model calibrated from historical data
    - Order book depth: Direct calculation from limit order book
    - Linear model: Simple proportional impact (for comparison)

    Example:
        >>> estimator = ImpactEstimator()
        >>> lambda_param = estimator.calibrate_kyles_lambda(trades, volumes)
        >>> impact = estimator.estimate_kyle_impact(order_size=10000, daily_volume=1e9, lambda_param=lambda_param)
        >>> print(f"Estimated impact: {impact:.2f} bps")
    """

    def __init__(self):
        """Initialize the ImpactEstimator."""
        pass

    def calibrate_kyles_lambda(
        self,
        trades: pl.DataFrame,
        volumes: pl.DataFrame,
        price_col: str = "price",
        volume_col: str = "volume",
        trade_size_col: str = "quantity",
        timestamp_col: str = "timestamp",
        window: str = "1d",
    ) -> Dict[str, float]:
        """
        Calibrate Kyle's lambda parameter from historical trade data.

        Kyle's model: Price_Impact = λ × √(Order_Size / Daily_Volume)

        The calibration estimates λ by analyzing historical trades and their
        price impact. A higher λ indicates less liquid markets where trades
        have more impact.

        Args:
            trades: DataFrame with executed trades (must have returns/price changes)
            volumes: DataFrame with daily trading volumes
            price_col: Column name for price
            volume_col: Column name for volume
            trade_size_col: Column name for trade quantity
            timestamp_col: Column name for timestamp
            window: Time window for volume aggregation (default: '1d')

        Returns:
            Dictionary with:
                - lambda: Calibrated Kyle's lambda parameter
                - r_squared: Goodness of fit (0-1)
                - sample_size: Number of trades used in calibration
                - mean_impact_bps: Average observed impact in basis points

        Example:
            >>> params = estimator.calibrate_kyles_lambda(historical_trades, volumes)
            >>> print(f"Kyle's lambda: {params['lambda']:.6f}")
            >>> print(f"R-squared: {params['r_squared']:.3f}")
        """
        # Join trades with volumes
        trades_with_volume = trades.sort(timestamp_col).join_asof(
            volumes.select([timestamp_col, volume_col]).sort(timestamp_col),
            on=timestamp_col,
            strategy="backward"
        )

        # Calculate price returns (impact proxy)
        # Impact = |price_change| / price
        df = trades_with_volume.with_columns([
            pl.col(price_col).pct_change().abs().alias("abs_return")
        ]).filter(
            pl.col("abs_return").is_not_null() &
            pl.col(volume_col).is_not_null() &
            (pl.col(volume_col) > 0)
        )

        # Calculate √(Trade_Size / Volume) as predictor
        df = df.with_columns([
            (pl.col(trade_size_col) / pl.col(volume_col)).sqrt().alias("size_volume_sqrt")
        ])

        # Extract arrays for regression
        X = df["size_volume_sqrt"].to_numpy()
        y = df["abs_return"].to_numpy()

        # Simple linear regression: y = λ × X
        # Using least squares: λ = (X^T × y) / (X^T × X)
        if len(X) == 0:
            return {
                "lambda": 0.0,
                "r_squared": 0.0,
                "sample_size": 0,
                "mean_impact_bps": 0.0,
            }

        lambda_param = np.dot(X, y) / np.dot(X, X) if np.dot(X, X) > 0 else 0.0

        # Calculate R-squared
        y_pred = lambda_param * X
        ss_res = np.sum((y - y_pred) ** 2)
        ss_tot = np.sum((y - np.mean(y)) ** 2)
        r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0.0

        # Mean impact in basis points
        mean_impact_bps = float(np.mean(y) * 10000)

        return {
            "lambda": float(lambda_param),
            "r_squared": float(r_squared),
            "sample_size": len(X),
            "mean_impact_bps": mean_impact_bps,
        }

    def estimate_kyle_impact(
        self,
        order_size: float,
        daily_volume: float,
        lambda_param: float,
    ) -> float:
        """
        Estimate market impact using Kyle's square-root model.

        Formula: Impact (bps) = λ × √(Order_Size / Daily_Volume) × 10000

        Args:
            order_size: Size of the order in quote currency (e.g., USD)
            daily_volume: Average daily trading volume in quote currency
            lambda_param: Calibrated Kyle's lambda parameter

        Returns:
            Estimated price impact in basis points

        Example:
            >>> # Estimate impact of $50k order when daily volume is $10M
            >>> impact = estimator.estimate_kyle_impact(
            ...     order_size=50_000,
            ...     daily_volume=10_000_000,
            ...     lambda_param=0.5
            ... )
            >>> print(f"Impact: {impact:.2f} bps")
        """
        if daily_volume <= 0:
            return 0.0

        # Kyle's formula: λ × √(Q / V)
        impact_fraction = lambda_param * np.sqrt(order_size / daily_volume)

        # Convert to basis points
        impact_bps = impact_fraction * 10000

        return float(impact_bps)

    def estimate_linear_impact(
        self,
        order_size: float,
        daily_volume: float,
        lambda_param: float,
    ) -> float:
        """
        Estimate market impact using linear model.

        Formula: Impact (bps) = λ × (Order_Size / Daily_Volume) × 10000

        This is a simpler model that assumes impact is directly proportional
        to order size. Generally less realistic than square-root model but
        easier to interpret.

        Args:
            order_size: Size of the order in quote currency
            daily_volume: Average daily trading volume in quote currency
            lambda_param: Linear impact coefficient

        Returns:
            Estimated price impact in basis points

        Example:
            >>> impact = estimator.estimate_linear_impact(50_000, 10_000_000, 0.5)
        """
        if daily_volume <= 0:
            return 0.0

        # Linear formula: λ × (Q / V)
        impact_fraction = lambda_param * (order_size / daily_volume)

        # Convert to basis points
        impact_bps = impact_fraction * 10000

        return float(impact_bps)

    def estimate_orderbook_impact(
        self,
        order_size: float,
        orderbook: pl.DataFrame,
        side: str = "buy",
        price_col: str = "price",
        size_col: str = "size",
    ) -> Dict[str, float]:
        """
        Estimate market impact by walking through the order book.

        This method simulates executing an order by consuming liquidity at
        each price level in the order book until the order is filled.

        Args:
            order_size: Size of order in base currency (e.g., BTC)
            orderbook: DataFrame with order book levels (asks for buy, bids for sell)
            side: 'buy' or 'sell'
            price_col: Column name for price levels
            size_col: Column name for size at each level

        Returns:
            Dictionary with:
                - avg_price: Volume-weighted average execution price
                - best_price: Best available price (top of book)
                - impact_bps: Price impact in basis points
                - total_size_filled: Total size filled
                - levels_consumed: Number of price levels needed
                - slippage_bps: Slippage cost in basis points

        Example:
            >>> # Estimate cost of buying 1 BTC
            >>> result = estimator.estimate_orderbook_impact(
            ...     order_size=1.0,
            ...     orderbook=asks_df,
            ...     side='buy'
            ... )
            >>> print(f"Average price: ${result['avg_price']:.2f}")
            >>> print(f"Impact: {result['impact_bps']:.2f} bps")
        """
        if side not in ['buy', 'sell']:
            raise ValueError("side must be 'buy' or 'sell'")

        # Sort orderbook appropriately
        if side == 'buy':
            # For buys, walk up the asks (ascending price)
            book = orderbook.sort(price_col)
        else:
            # For sells, walk down the bids (descending price)
            book = orderbook.sort(price_col, descending=True)

        # Extract arrays
        prices = book[price_col].to_numpy()
        sizes = book[size_col].to_numpy()

        if len(prices) == 0:
            return {
                "avg_price": 0.0,
                "best_price": 0.0,
                "impact_bps": 0.0,
                "total_size_filled": 0.0,
                "levels_consumed": 0,
                "slippage_bps": 0.0,
            }

        best_price = float(prices[0])
        remaining = order_size
        total_cost = 0.0
        total_filled = 0.0
        levels_consumed = 0

        # Walk through the order book
        for price, size in zip(prices, sizes):
            if remaining <= 0:
                break

            fill_size = min(remaining, size)
            total_cost += fill_size * price
            total_filled += fill_size
            remaining -= fill_size
            levels_consumed += 1

        if total_filled == 0:
            return {
                "avg_price": 0.0,
                "best_price": best_price,
                "impact_bps": 0.0,
                "total_size_filled": 0.0,
                "levels_consumed": 0,
                "slippage_bps": 0.0,
            }

        # Calculate volume-weighted average price
        avg_price = total_cost / total_filled

        # Calculate impact (deviation from best price)
        impact_bps = abs((avg_price - best_price) / best_price) * 10000

        # Slippage is the same as impact in this model
        slippage_bps = impact_bps

        return {
            "avg_price": float(avg_price),
            "best_price": float(best_price),
            "impact_bps": float(impact_bps),
            "total_size_filled": float(total_filled),
            "levels_consumed": int(levels_consumed),
            "slippage_bps": float(slippage_bps),
        }

    def estimate_portfolio_impact(
        self,
        trades: List[Dict[str, float]],
        daily_volumes: Dict[str, float],
        lambda_params: Dict[str, float],
        model: str = "kyle",
    ) -> Dict[str, float]:
        """
        Estimate total market impact for a portfolio of trades.

        This aggregates impact estimates across multiple assets, which is
        useful for rebalancing a multi-asset portfolio.

        Args:
            trades: List of trade dicts with keys: 'symbol', 'size' (in USD)
            daily_volumes: Dict mapping symbol -> daily volume (in USD)
            lambda_params: Dict mapping symbol -> calibrated lambda
            model: 'kyle' or 'linear'

        Returns:
            Dictionary with:
                - total_impact_bps: Weighted average impact across all trades
                - total_cost_usd: Total dollar cost of impact
                - trade_impacts: Dict mapping symbol -> individual impact (bps)

        Example:
            >>> trades = [
            ...     {'symbol': 'BTC', 'size': 50000},
            ...     {'symbol': 'ETH', 'size': 30000}
            ... ]
            >>> volumes = {'BTC': 1e9, 'ETH': 5e8}
            >>> lambdas = {'BTC': 0.3, 'ETH': 0.4}
            >>> result = estimator.estimate_portfolio_impact(trades, volumes, lambdas)
        """
        if model not in ['kyle', 'linear']:
            raise ValueError("model must be 'kyle' or 'linear'")

        trade_impacts = {}
        total_cost = 0.0
        total_size = 0.0

        for trade in trades:
            symbol = trade['symbol']
            size = trade['size']
            volume = daily_volumes.get(symbol, 0.0)
            lambda_param = lambda_params.get(symbol, 0.0)

            # Estimate impact
            if model == 'kyle':
                impact_bps = self.estimate_kyle_impact(size, volume, lambda_param)
            else:  # linear
                impact_bps = self.estimate_linear_impact(size, volume, lambda_param)

            # Calculate cost in dollars
            cost_usd = (impact_bps / 10000) * size

            trade_impacts[symbol] = impact_bps
            total_cost += cost_usd
            total_size += size

        # Calculate weighted average impact
        total_impact_bps = (total_cost / total_size * 10000) if total_size > 0 else 0.0

        return {
            "total_impact_bps": float(total_impact_bps),
            "total_cost_usd": float(total_cost),
            "trade_impacts": trade_impacts,
        }

    def estimate_almgren_chriss_impact(
        self,
        order_size: float,
        execution_time: float,
        daily_volume: float,
        volatility: float,
        permanent_impact_coef: float = 0.1,
        temporary_impact_coef: float = 0.01,
    ) -> Dict[str, float]:
        """
        Estimate market impact using Almgren-Chriss model.

        This model separates impact into:
        - Permanent impact: Lasting price change from information revealed
        - Temporary impact: Short-term price pressure that reverts

        Formula:
        - Permanent: γ × (Order_Size / Daily_Volume) × Volatility
        - Temporary: η × (Execution_Rate) × Volatility

        Args:
            order_size: Total order size in quote currency
            execution_time: Time to execute order (in hours)
            daily_volume: Daily trading volume
            volatility: Daily volatility (standard deviation of returns)
            permanent_impact_coef: γ parameter (default 0.1)
            temporary_impact_coef: η parameter (default 0.01)

        Returns:
            Dictionary with:
                - permanent_impact_bps: Permanent price impact
                - temporary_impact_bps: Temporary price impact
                - total_impact_bps: Sum of permanent and temporary
                - optimal_execution_time: Suggested execution time (hours)

        Example:
            >>> result = estimator.estimate_almgren_chriss_impact(
            ...     order_size=100_000,
            ...     execution_time=1.0,  # 1 hour
            ...     daily_volume=10_000_000,
            ...     volatility=0.02  # 2% daily vol
            ... )
        """
        if daily_volume <= 0 or execution_time <= 0:
            return {
                "permanent_impact_bps": 0.0,
                "temporary_impact_bps": 0.0,
                "total_impact_bps": 0.0,
                "optimal_execution_time": 0.0,
            }

        # Permanent impact: γ × (Q / V) × σ
        permanent_fraction = permanent_impact_coef * (order_size / daily_volume) * volatility
        permanent_impact_bps = permanent_fraction * 10000

        # Temporary impact: η × (Q / T) × (1 / V) × σ
        # Where Q/T is the execution rate
        execution_rate = order_size / execution_time
        temporary_fraction = temporary_impact_coef * (execution_rate / daily_volume) * volatility
        temporary_impact_bps = temporary_fraction * 10000

        # Total impact
        total_impact_bps = permanent_impact_bps + temporary_impact_bps

        # Optimal execution time (derived from Almgren-Chriss)
        # T_optimal = √(η / γ) × √(Q / V) × (1 / σ)
        optimal_time = np.sqrt(temporary_impact_coef / permanent_impact_coef) * \
                      np.sqrt(order_size / daily_volume) / volatility

        return {
            "permanent_impact_bps": float(permanent_impact_bps),
            "temporary_impact_bps": float(temporary_impact_bps),
            "total_impact_bps": float(total_impact_bps),
            "optimal_execution_time": float(optimal_time),
        }

    def compute_volume_participation_rate(
        self,
        order_size: float,
        execution_time: float,
        daily_volume: float,
        trading_hours: float = 24.0,
    ) -> float:
        """
        Compute volume participation rate (VPR).

        VPR = (Order_Size / Execution_Time) / (Daily_Volume / Trading_Hours)

        A VPR > 0.1 (10%) is generally considered aggressive and likely to
        have significant market impact.

        Args:
            order_size: Total order size
            execution_time: Time to execute (in hours)
            daily_volume: Average daily volume
            trading_hours: Number of trading hours per day (default 24 for crypto)

        Returns:
            Volume participation rate (0-1, where 0.1 = 10%)

        Example:
            >>> vpr = estimator.compute_volume_participation_rate(
            ...     order_size=50_000,
            ...     execution_time=1.0,
            ...     daily_volume=10_000_000
            ... )
            >>> print(f"VPR: {vpr*100:.1f}%")
        """
        if execution_time <= 0 or daily_volume <= 0:
            return 0.0

        execution_rate = order_size / execution_time
        market_rate = daily_volume / trading_hours

        vpr = execution_rate / market_rate if market_rate > 0 else 0.0

        return float(vpr)
