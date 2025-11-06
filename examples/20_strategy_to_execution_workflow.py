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

from tools.execution import (
    BinanceExecutor,
    PortfolioManager,
    SafetyGuard,
    OrderSide,
)
from tools.indicators import RSI, IndicatorExecutor
from tools.factors.ranking import rank_signals
from tools.factors.portfolio.weights import equal_weight_long_short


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
    current_positions: dict[str, dict],
    target_weights: dict[str, float],
    current_prices: dict[str, float],
    portfolio_value: float,
) -> list[dict]:
    """
    Generate order list to rebalance from current positions to target weights.

    Args:
        current_positions: {symbol: {'quantity': float, 'side': str}}
        target_weights: {symbol: weight} (negative for shorts)
        current_prices: {symbol: price}
        portfolio_value: Total portfolio value in USD

    Returns:
        List of orders: [{"symbol": str, "side": str, "quantity": float}]
    """
    print("Generating rebalancing orders...")

    orders = []

    # Get all symbols (current + target)
    all_symbols = set(current_positions.keys()) | set(target_weights.keys())

    for symbol in all_symbols:
        # Current position
        current_qty = current_positions.get(symbol, {}).get("quantity", 0.0)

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

        # Generate order
        if delta_qty > 0:
            orders.append({
                "symbol": symbol,
                "side": "BUY",
                "quantity": abs(delta_qty),
            })
        else:
            orders.append({
                "symbol": symbol,
                "side": "SELL",
                "quantity": abs(delta_qty),
            })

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
    print("STEP 1: Initialize Executor, Portfolio, Safety")
    print("-" * 70)

    executor = BinanceExecutor(
        api_key=api_key,
        api_secret=api_secret,
        testnet=True
    )
    print("✓ BinanceExecutor initialized (testnet)")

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
    current_positions = executor.get_positions()
    print(f"✓ Current positions: {len(current_positions)}")
    for symbol, pos in current_positions.items():
        print(f"   {symbol}: {pos['quantity']} ({pos['side']})")

    # Get current prices
    current_prices = {}
    for symbol in SYMBOLS:
        ticker = executor.client.get_symbol_ticker(symbol=symbol)
        current_prices[symbol] = float(ticker["price"])
        print(f"   {symbol} price: ${current_prices[symbol]:,.2f}")

    # Get account balance
    balances = executor.get_account_balance()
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
        value = order["quantity"] * current_prices[order["symbol"]]
        print(f"   {order['side']:4} {order['quantity']:.5f} {order['symbol']} (${value:.2f})")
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
            results = executor.submit_orders(orders)

            # Record trades in safety guard
            for _ in results:
                guard.record_trade()

            # Display results
            print()
            print("✓ Orders submitted:")
            for result in results:
                if result.get("status") == "FILLED":
                    print(f"   ✓ {result['symbol']} {result['side']}: {result['filled_quantity']} @ ${result.get('price', 0):,.2f}")

                    # Update portfolio tracker
                    portfolio.record_trade(
                        symbol=result["symbol"],
                        action=result["side"],
                        quantity=result["filled_quantity"],
                        price=result.get("price", 0),
                        commission=result.get("commission", 0),
                    )
                else:
                    print(f"   ✗ {result['symbol']}: {result.get('error', 'FAILED')}")

            print()

            # Step 9: Show updated portfolio
            print("STEP 9: Updated Portfolio")
            print("-" * 70)

            new_balances = executor.get_account_balance()
            new_positions = executor.get_positions()

            print("Account balances:")
            for asset in ["USDT", "BTC", "ETH"]:
                if asset in new_balances:
                    print(f"   {asset}: {new_balances[asset]:,.8f}")

            print()
            print("Positions:")
            for symbol, pos in new_positions.items():
                print(f"   {symbol}: {pos['quantity']:.5f}")

            print()

            # Portfolio stats
            stats = portfolio.get_stats()
            print("Portfolio stats:")
            print(f"   Total trades: {stats.get('total_trades', 0)}")
            print(f"   Total return: {stats.get('total_return_pct', 0):.2f}%")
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
    print("  4. Fetch current positions from Binance")
    print("  5. Generate rebalancing orders")
    print("  6. Check safety rules (circuit breaker)")
    print("  7. Submit orders via executor")
    print("  8. Track portfolio locally")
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
