"""
Complete Strategy-to-Execution Workflow

Demonstrates the full pipeline from signal generation to live order execution:
1. Load market data from Delta Lake
2. Generate factor signals (RSI mean reversion)
3. Compute target portfolio weights
4. Check safety rules
5. Generate order list (rebalancing)
6. Submit orders to Binance testnet
7. Track portfolio locally

This shows how to integrate:
- tools.factors (signal generation)
- tools.execution (order submission)
- SafetyGuard (risk management)
- PortfolioManager (local tracking)

Prerequisites:
1. Set environment variables:
   export BINANCE_TESTNET_KEY="your_key"
   export BINANCE_TESTNET_SECRET="your_secret"
2. Fund testnet account: https://testnet.binance.vision/
3. Delta Lake data available in S3/MinIO
"""

import os
import sys
from datetime import datetime, timedelta
import polars as pl

from tools.execution import BinanceExchange, ExecutionEngine, SafetyGuard
from tools.portfolio import PortfolioManager
from tools.core.models import OrderSide, MarketOrder
from tools.indicators import RSI, IndicatorExecutor


def load_recent_data(symbols: list[str], lookback_hours: int = 24) -> pl.DataFrame:
    """
    Load recent market data from Delta Lake or fetch from Binance.

    For demo: fetch from Binance directly.
    In production: load from your Delta Lake pipeline.
    """
    print(f"Loading {lookback_hours}h of data for {len(symbols)} symbols...")

    # In production, you'd load from Delta Lake:
    # from tools.data import load_from_delta_lake
    # df = load_from_delta_lake(symbols=symbols, lookback_hours=lookback_hours)

    # For demo: we'll use mock data
    # In real usage, fetch from executor.client.get_historical_klines()

    print("⚠️  Using mock data for demo. In production, load from Delta Lake or Binance API.")

    # Mock recent data
    timestamps = [datetime.now() - timedelta(hours=i) for i in range(lookback_hours, 0, -1)]

    data = []
    for symbol in symbols:
        for ts in timestamps:
            data.append({
                "symbol": symbol,
                "timestamp": ts,
                "open": 100.0,
                "high": 102.0,
                "low": 98.0,
                "close": 101.0 + (hash(str(ts)) % 10 - 5),  # Random walk
                "volume": 1000.0,
            })

    return pl.DataFrame(data)


def generate_signals(df: pl.DataFrame) -> pl.DataFrame:
    """
    Generate trading signals from market data.

    Strategy: RSI mean reversion
    - RSI < 30: Oversold (BUY signal)
    - RSI > 70: Overbought (SELL signal)
    - Else: Neutral
    """
    print("Generating RSI signals...")

    # Compute RSI for each symbol
    executor = IndicatorExecutor()

    signals = []
    for symbol in df["symbol"].unique():
        symbol_df = df.filter(pl.col("symbol") == symbol).sort("timestamp")

        # Convert to pandas for indicator calculation
        pd_df = symbol_df.to_pandas()

        # Compute RSI
        result = executor.compute(RSI(period=14), pd_df)

        # Get latest RSI value
        latest_rsi = result["rsi"].iloc[-1]

        # Generate signal
        if latest_rsi < 30:
            signal = 1.0  # BUY (oversold)
        elif latest_rsi > 70:
            signal = -1.0  # SELL (overbought)
        else:
            signal = 0.0  # NEUTRAL

        signals.append({
            "symbol": symbol,
            "timestamp": symbol_df["timestamp"].max(),
            "rsi": latest_rsi,
            "signal": signal,
        })

    return pl.DataFrame(signals)


def compute_target_weights(signals: pl.DataFrame) -> dict[str, float]:
    """
    Convert signals to target portfolio weights.

    Uses equal-weight long/short:
    - Positive signals → equal weight longs
    - Negative signals → equal weight shorts
    """
    print("Computing target portfolio weights...")

    # Separate long and short signals
    long_symbols = signals.filter(pl.col("signal") > 0)["symbol"].to_list()
    short_symbols = signals.filter(pl.col("signal") < 0)["symbol"].to_list()

    weights = {}

    # Equal weight longs
    if long_symbols:
        long_weight = 0.5 / len(long_symbols)  # 50% allocated to longs
        for symbol in long_symbols:
            weights[symbol] = long_weight

    # Equal weight shorts
    if short_symbols:
        short_weight = -0.5 / len(short_symbols)  # 50% allocated to shorts
        for symbol in short_symbols:
            weights[symbol] = short_weight

    return weights


def generate_orders(
    current_positions: dict[str, float],
    target_weights: dict[str, float],
    current_prices: dict[str, float],
    portfolio_value: float,
) -> list[MarketOrder]:
    """
    Generate order list to rebalance from current positions to target weights.

    Args:
        current_positions: {symbol: quantity} (positive for long, negative for short)
        target_weights: {symbol: weight} (negative for shorts)
        current_prices: {symbol: price}
        portfolio_value: Total portfolio value in USD

    Returns:
        List of typed MarketOrder objects
    """
    print("Generating rebalancing orders...")

    orders = []

    # Get all symbols (current + target)
    all_symbols = set(current_positions.keys()) | set(target_weights.keys())

    for symbol in all_symbols:
        # Current position
        current_qty = current_positions.get(symbol, 0.0)

        # Target position
        target_weight = target_weights.get(symbol, 0.0)
        target_value = portfolio_value * target_weight
        price = current_prices.get(symbol, 0.0)

        if price == 0:
            print(f"⚠️  Skipping {symbol}: no price available")
            continue

        target_qty = target_value / price

        # Compute delta
        delta_qty = target_qty - current_qty

        # Skip if change is too small
        if abs(delta_qty * price) < 10:  # Min $10 order
            continue

        # Generate typed order
        if delta_qty > 0:
            orders.append(MarketOrder(
                symbol=symbol,
                side=OrderSide.BUY,
                quantity=abs(delta_qty)
            ))
        else:
            orders.append(MarketOrder(
                symbol=symbol,
                side=OrderSide.SELL,
                quantity=abs(delta_qty)
            ))

    return orders


def main():
    print("=" * 70)
    print("STRATEGY-TO-EXECUTION WORKFLOW")
    print("=" * 70)
    print()

    # Configuration
    SYMBOLS = ["BTCUSDT", "ETHUSDT"]
    INITIAL_CAPITAL = 1000.0

    # Get API credentials
    api_key = os.getenv("BINANCE_TESTNET_KEY")
    api_secret = os.getenv("BINANCE_TESTNET_SECRET")

    if not api_key or not api_secret:
        print("❌ ERROR: API credentials not found!")
        print()
        print("Set environment variables:")
        print("  export BINANCE_TESTNET_KEY='your_key'")
        print("  export BINANCE_TESTNET_SECRET='your_secret'")
        print()
        print("Get testnet keys: https://testnet.binance.vision/")
        sys.exit(1)

    # Step 1: Initialize components
    print("STEP 1: Initialize Exchange, Engine, Portfolio, Safety")
    print("-" * 70)

    exchange = BinanceExchange(
        api_key=api_key,
        api_secret=api_secret,
        testnet=True
    )
    engine = ExecutionEngine(exchange)
    print("✓ BinanceExchange and ExecutionEngine initialized (testnet)")

    portfolio = PortfolioManager(
        initial_balance=INITIAL_CAPITAL,
        symbols=SYMBOLS
    )
    print("✓ PortfolioManager initialized")

    guard = SafetyGuard(
        initial_balance=INITIAL_CAPITAL,
        max_drawdown=0.20,
        max_trades_per_hour=20
    )
    print("✓ SafetyGuard initialized (20% max drawdown)")
    print()

    # Step 2: Load market data
    print("STEP 2: Load Market Data")
    print("-" * 70)
    df = load_recent_data(SYMBOLS, lookback_hours=24)
    print(f"✓ Loaded {len(df)} bars")
    print()

    # Step 3: Generate signals
    print("STEP 3: Generate Trading Signals")
    print("-" * 70)
    signals = generate_signals(df)
    print("✓ Signals generated:")
    print(signals)
    print()

    # Step 4: Compute target weights
    print("STEP 4: Compute Target Portfolio Weights")
    print("-" * 70)
    target_weights = compute_target_weights(signals)
    print("✓ Target weights:")
    for symbol, weight in target_weights.items():
        print(f"   {symbol}: {weight:+.2%}")
    print()

    # Step 5: Get current positions and prices
    print("STEP 5: Fetch Current Positions and Prices")
    print("-" * 70)

    # Get positions from portfolio tracker
    stats = portfolio.get_stats()
    current_positions = {symbol: pos.quantity for symbol, pos in stats.positions.items()}
    print(f"✓ Current positions: {len(current_positions)}")
    for symbol, qty in current_positions.items():
        print(f"   {symbol}: {qty:.5f}")

    # Get current prices
    current_prices = {}
    for symbol in SYMBOLS:
        ticker = exchange.client.get_symbol_ticker(symbol=symbol)
        current_prices[symbol] = float(ticker["price"])
        print(f"   {symbol} price: ${current_prices[symbol]:,.2f}")

    # Get account balance
    balances = exchange.get_account_balance()
    usdt_balance = balances.get("USDT", 0)
    print(f"   USDT balance: ${usdt_balance:,.2f}")
    print()

    # Step 6: Generate orders
    print("STEP 6: Generate Rebalancing Orders")
    print("-" * 70)

    # Calculate total portfolio value
    portfolio_value = usdt_balance
    for symbol, pos in current_positions.items():
        if symbol in current_prices:
            portfolio_value += pos["quantity"] * current_prices[symbol]

    print(f"   Total portfolio value: ${portfolio_value:,.2f}")

    orders = generate_orders(
        current_positions=current_positions,
        target_weights=target_weights,
        current_prices=current_prices,
        portfolio_value=portfolio_value
    )

    print(f"✓ Generated {len(orders)} orders:")
    for order in orders:
        value = order.quantity * current_prices[order.symbol]
        print(f"   {order.side.value:4} {order.quantity:.5f} {order.symbol} (${value:.2f})")
    print()

    # Step 7: Check safety rules
    print("STEP 7: Check Safety Rules")
    print("-" * 70)

    if not guard.should_trade(current_balance=portfolio_value):
        print("❌ Circuit breaker triggered! Not trading.")
        print(f"   Reason: {guard.get_status()}")
        sys.exit(0)

    print("✓ Safety checks passed")
    print()

    # Step 8: Submit orders
    print("STEP 8: Submit Orders to Binance")
    print("-" * 70)

    if not orders:
        print("No orders to submit (already at target weights)")
    else:
        response = input(f"Submit {len(orders)} orders to testnet? (yes/no): ").strip().lower()

        if response == "yes":
            print()
            print("Submitting orders...")

            # Submit each order individually
            results = []
            for order in orders:
                result = engine.submit_order(order)
                results.append(result)

                # Record trade in safety guard
                guard.record_trade()

            # Display results
            print()
            print("✓ Orders submitted:")
            for result in results:
                if result.is_filled:
                    print(f"   ✓ {result.symbol} {result.side.value}: {result.filled_quantity} @ ${result.average_price:,.2f}")

                    # Update portfolio tracker
                    portfolio.record_trade(
                        symbol=result.symbol,
                        action=result.side.value,
                        quantity=result.filled_quantity,
                        price=result.average_price,
                        commission=result.commission,
                    )
                else:
                    print(f"   ✗ {result.symbol}: {result.status.value}")

            print()

            # Step 9: Show updated portfolio
            print("STEP 9: Updated Portfolio")
            print("-" * 70)

            new_balances = exchange.get_account_balance()

            print("Account balances:")
            for asset in ["USDT", "BTC", "ETH"]:
                if asset in new_balances:
                    print(f"   {asset}: {new_balances[asset]:,.8f}")

            print()
            print("Positions (from portfolio tracker):")
            new_stats = portfolio.get_stats()
            for symbol, pos in new_stats.positions.items():
                print(f"   {symbol}: {pos.quantity:.5f}")

            print()

            # Portfolio stats
            print("Portfolio stats:")
            print(f"   Total trades: {new_stats.total_trades}")
            print(f"   Total return: {new_stats.total_return_pct:.2f}%")
        else:
            print()
            print("Skipped order submission")

    print()
    print("=" * 70)
    print("WORKFLOW COMPLETE")
    print("=" * 70)
    print()
    print("This demonstrates the complete pipeline:")
    print("  1. Load data (Delta Lake or Binance API)")
    print("  2. Generate signals (RSI mean reversion)")
    print("  3. Compute target weights (equal-weight long/short)")
    print("  4. Fetch current positions from portfolio tracker")
    print("  5. Generate rebalancing orders (typed MarketOrder objects)")
    print("  6. Check safety rules (circuit breaker)")
    print("  7. Submit orders via ExecutionEngine")
    print("  8. Track portfolio locally with PortfolioManager")
    print()
    print("Next steps:")
    print("  - Replace mock data with real Delta Lake pipeline")
    print("  - Add more sophisticated strategy logic")
    print("  - Integrate with tools.factors for cross-sectional ranking")
    print("  - Add risk management (position limits, stop losses)")
    print("  - Deploy as scheduled job or websocket stream consumer")
    print()


if __name__ == "__main__":
    main()
