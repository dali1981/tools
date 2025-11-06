"""
Live Trading Execution Loop

Continuous live trading system that:
1. Fetches real market data from Binance
2. Generates RSI mean reversion signals
3. Computes target portfolio weights
4. Checks safety rules
5. Rebalances portfolio via live orders
6. Runs continuously with configurable interval

This demonstrates:
- tools.execution (BinanceExecutor for live trading)
- tools.indicators (RSI signal generation)
- SafetyGuard (risk management and circuit breakers)
- PortfolioManager (independent position tracking)

Prerequisites:
1. Set environment variables:
   export BINANCE_TESTNET_KEY="your_key"
   export BINANCE_TESTNET_SECRET="your_secret"
2. Fund testnet account: https://testnet.binance.vision/
3. Press Ctrl+C to stop the trading loop gracefully
"""

import os
import sys
import time
from datetime import datetime
import polars as pl
import pandas as pd

from tools.execution import (
    BinanceExecutor,
    PortfolioManager,
    SafetyGuard,
    FactorStrategy,
)


# ============================================================================
# CONFIGURATION
# ============================================================================

SYMBOLS = ["BTCUSDT", "ETHUSDT"]
INITIAL_CAPITAL = 1000.0
REBALANCE_INTERVAL_SECONDS = 300  # 5 minutes (matches backtest)
LOOKBACK_BARS = 100  # Number of 1h bars for RSI calculation
RSI_PERIOD = 14  # RSI period for factor


# ============================================================================
# STRATEGY LOGIC (ENCAPSULATED)
# ============================================================================
# All factor computation and weight generation is now handled by FactorStrategy


# ============================================================================
# ORDER GENERATION
# ============================================================================

def generate_orders(strategy_positions, target_weights, current_prices, portfolio_value):
    """Generate rebalancing orders."""
    orders = []

    for symbol in target_weights.keys():
        current_qty = strategy_positions.get(symbol, {}).get("quantity", 0.0)
        target_weight = target_weights.get(symbol, 0.0)
        price = current_prices.get(symbol, 0.0)

        if price == 0:
            continue

        target_qty = (portfolio_value * target_weight) / price
        delta_qty = target_qty - current_qty

        if abs(delta_qty * price) < 10:  # Min $10 order
            continue

        orders.append({
            "symbol": symbol,
            "side": "BUY" if delta_qty > 0 else "SELL",
            "quantity": abs(delta_qty),
        })

    return orders


# ============================================================================
# MAIN TRADING LOOP
# ============================================================================

def run_iteration(executor, portfolio, guard, strategy, iteration):
    """Execute one trading iteration."""
    print(f"\n{'='*70}")
    print(f"ITERATION #{iteration} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*70}\n")

    try:
        # Step 1: Fetch market data via strategy
        print("1. Fetching market data...")
        df = strategy.fetch_data(executor, LOOKBACK_BARS)
        print(f"   ✓ Fetched {len(df)} bars for {len(SYMBOLS)} symbols")

        # Step 2: Compute factor values
        print("\n2. Computing factor values...")
        factors = strategy.compute_factor(df)
        for row in factors.iter_rows(named=True):
            factor_str = f"{row['factor_value']:.2f}" if row['factor_value'] != 0.0 else "N/A"
            print(f"   {row['symbol']}: Factor={factor_str}")

        # Step 3: Generate target weights via ranking
        print("\n3. Ranking and generating weights...")
        target_weights = strategy.rank_and_weight(factors)
        if target_weights:
            for symbol, weight in target_weights.items():
                position_type = "LONG" if weight > 0 else "SHORT"
                print(f"   {symbol}: {weight:+.2%} ({position_type})")
        else:
            print("   No positions generated")

        # Step 4: Get current prices and update portfolio
        print("\n4. Fetching current prices...")
        current_prices = {}
        for symbol in SYMBOLS:
            ticker = executor.client.get_symbol_ticker(symbol=symbol)
            current_prices[symbol] = float(ticker["price"])
            print(f"   {symbol}: ${current_prices[symbol]:,.2f}")

        portfolio.update_prices(current_prices)
        portfolio_value = portfolio.get_total_value()
        print(f"\n   Strategy Value: ${portfolio_value:,.2f}")
        print(f"   Cash: ${portfolio.cash_balance:,.2f}")
        print(f"   P&L: {portfolio.get_returns()*100:+.2f}%")

        # Step 5: Generate orders
        print("\n5. Generating orders...")
        orders = generate_orders(
            portfolio.positions,
            target_weights,
            current_prices,
            portfolio_value
        )

        if not orders:
            print("   No rebalancing needed")
            return True

        for order in orders:
            value = order["quantity"] * current_prices[order["symbol"]]
            print(f"   {order['side']:4} {order['quantity']:.5f} {order['symbol']} (${value:.2f})")

        # Step 6: Check safety
        print("\n6. Safety checks...")
        guard.current_balance = portfolio_value

        if orders:
            can_trade, reason = guard.can_trade(orders[0]["symbol"])
            if not can_trade:
                print(f"   ✗ Circuit breaker: {reason}")
                return False

        print("   ✓ All checks passed")

        # Step 7: Submit orders (with confirmation in first iteration only)
        print("\n7. Submitting orders...")
        if iteration == 1:
            response = input(f"\nSubmit {len(orders)} orders? (yes/no): ").strip().lower()
            if response != "yes":
                print("   Skipped - will auto-submit in future iterations")
                return True

        results = executor.submit_orders(orders)

        for result in results:
            if result.get("status") == "FILLED":
                print(f"   ✓ {result['symbol']} {result['side']}: {result['filled_quantity']:.5f}")

                portfolio.record_trade(
                    symbol=result["symbol"],
                    action=result["side"],
                    quantity=result["filled_quantity"],
                    price=result.get("price", 0),
                    commission=result.get("commission", 0),
                )

                guard.record_trade(
                    symbol=result["symbol"],
                    pnl=0.0,
                    new_balance=portfolio_value,
                )
            else:
                print(f"   ✗ {result['symbol']}: {result.get('error', 'FAILED')}")

        return True

    except Exception as e:
        print(f"\n   ✗ Iteration failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Main entry point for live trading loop."""
    print("="*70)
    print("LIVE TRADING EXECUTION LOOP")
    print("="*70)
    print()
    print(f"Symbols: {SYMBOLS}")
    print(f"Initial Capital: ${INITIAL_CAPITAL:,.2f}")
    print(f"Rebalance Interval: {REBALANCE_INTERVAL_SECONDS}s ({REBALANCE_INTERVAL_SECONDS/60:.1f} min)")
    print(f"Strategy: Inverted RSI({RSI_PERIOD}) cross-sectional ranking")
    print()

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

    # Initialize components
    print("Initializing trading components...")
    executor = BinanceExecutor(api_key=api_key, api_secret=api_secret, testnet=True)
    portfolio = PortfolioManager(initial_balance=INITIAL_CAPITAL, symbols=SYMBOLS)
    guard = SafetyGuard(
        initial_balance=INITIAL_CAPITAL,
        max_drawdown=0.20,
        max_trades_per_hour=20
    )
    strategy = FactorStrategy(symbols=SYMBOLS, rsi_period=RSI_PERIOD)
    print("✓ Executor, Portfolio, SafetyGuard, FactorStrategy initialized")
    print(f"  Strategy: Inverted RSI({RSI_PERIOD}) cross-sectional ranking")
    print()
    print("Press Ctrl+C to stop trading")
    print()

    # Main trading loop
    iteration = 0
    try:
        while True:
            iteration += 1
            success = run_iteration(executor, portfolio, guard, strategy, iteration)

            if not success:
                print("\n⚠️  Iteration failed, waiting for next cycle...")

            print(f"\nSleeping {REBALANCE_INTERVAL_SECONDS}s until next rebalance...")
            time.sleep(REBALANCE_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        print("\n\n" + "="*70)
        print("SHUTDOWN REQUESTED")
        print("="*70)
        print()
        print("Final statistics:")
        print(f"  Total iterations: {iteration}")
        print(f"  Final value: ${portfolio.get_total_value():,.2f}")
        print(f"  Total return: {portfolio.get_returns()*100:+.2f}%")
        print(f"  Total trades: {portfolio.total_trades}")
        print()
        print("Trading loop stopped gracefully")


if __name__ == "__main__":
    main()
