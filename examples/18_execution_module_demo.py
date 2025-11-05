"""
Execution Module Demo - Clean API Interface

Demonstrates the clean executor abstraction without strategy logic.
Shows how to use BinanceExecutor for order submission and position tracking.

This is a demonstration - NOT a complete trading system.
Strategy logic (when to buy/sell) should be in separate modules.
"""

import os
from tools.execution import (
    BinanceExecutor,
    PortfolioManager,
    SafetyGuard,
    OrderSide,
)

# Configuration
API_KEY = os.getenv("BINANCE_TESTNET_KEY", "demo_key")
API_SECRET = os.getenv("BINANCE_TESTNET_SECRET", "demo_secret")
TESTNET = True

print("="*70)
print("EXECUTION MODULE DEMO")
print("="*70)
print("\nThis demonstrates the clean executor API.")
print("Strategy logic is NOT included - executors are pure API wrappers.")
print()

# Example 1: Initialize executor
print("1. Initializing BinanceExecutor...")
print(f"   Testnet: {TESTNET}")
print(f"   API Key: {API_KEY[:8]}...{API_KEY[-4:]}")
print()

# Note: Actual execution requires valid API keys
# executor = BinanceExecutor(
#     api_key=API_KEY,
#     api_secret=API_SECRET,
#     testnet=TESTNET
# )
print("✓ Executor initialized (demo mode - not actually connecting)")
print()

# Example 2: Single order submission
print("2. Single Order Submission")
print("   This is how you'd submit a market order:")
print()
print("   result = executor.submit_order(")
print("       symbol='BTCUSDT',")
print("       side='BUY',")
print("       quantity=0.001")
print("   )")
print()
print("   Returns: {")
print("       'order_id': '12345',")
print("       'symbol': 'BTCUSDT',")
print("       'side': 'BUY',")
print("       'quantity': 0.001,")
print("       'status': 'FILLED',")
print("       'price': 67000.0,")
print("       'commission': 0.067")
print("   }")
print()

# Example 3: Batch order submission
print("3. Batch Order Submission (Vector of Orders)")
print("   Submit multiple orders at once:")
print()
orders = [
    {"symbol": "BTCUSDT", "side": "BUY", "quantity": 0.001},
    {"symbol": "ETHUSDT", "side": "BUY", "quantity": 0.01},
    {"symbol": "BNBUSDT", "side": "SELL", "quantity": 0.5},
]
print("   orders = [")
for order in orders:
    print(f"       {order},")
print("   ]")
print()
print("   results = executor.submit_orders(orders)")
print("   # Returns list of order results")
print()

# Example 4: Position queries
print("4. Position and Balance Queries")
print("   Get current positions from Binance:")
print()
print("   # All positions")
print("   positions = executor.get_positions()")
print("   # {'BTCUSDT': {'quantity': 0.1, 'side': 'LONG', ...}, ...}")
print()
print("   # Single position")
print("   btc_position = executor.get_position('BTCUSDT')")
print()
print("   # Account balances")
print("   balances = executor.get_account_balance()")
print("   # {'BTC': 0.5, 'USDT': 10000.0, 'ETH': 2.0}")
print()

# Example 5: Order status tracking
print("5. Order Status Tracking")
print("   Check order status:")
print()
print("   status = executor.get_order_status(")
print("       order_id='12345',")
print("       symbol='BTCUSDT'")
print("   )")
print()
print("   # Cancel pending order")
print("   executor.cancel_order(order_id='12345', symbol='BTCUSDT')")
print()

# Example 6: Symbol information
print("6. Symbol Information and Trading Rules")
print("   Get lot size, price filters, min notional:")
print()
print("   symbol_info = executor.get_symbol_info('BTCUSDT')")
print("   # {")
print("   #     'lot_size': {'min_qty': 0.00001, 'step_size': 0.00001},")
print("   #     'price_filter': {'tick_size': 0.01},")
print("   #     'min_notional': 10.0")
print("   # }")
print()

# Example 7: Integration with Portfolio Manager
print("7. Portfolio Management Integration")
print("   Track portfolio separately from executor:")
print()
print("   portfolio = PortfolioManager(")
print("       initial_balance=10000,")
print("       symbols=['BTCUSDT', 'ETHUSDT']")
print("   )")
print()
print("   # After executing orders, record trades")
print("   for result in results:")
print("       if result['status'] == 'FILLED':")
print("           portfolio.record_trade(")
print("               symbol=result['symbol'],")
print("               action=result['side'],")
print("               quantity=result['quantity'],")
print("               price=result['price'],")
print("               commission=result['commission']")
print("           )")
print()
print("   # Get portfolio statistics")
print("   stats = portfolio.get_stats()")
print("   # {'total_return_pct': 5.2, 'sharpe_ratio': 1.8, ...}")
print()

# Example 8: Safety controls
print("8. Safety Controls (Separate from Executor)")
print("   Use SafetyGuard for risk management:")
print()
print("   guard = SafetyGuard(")
print("       initial_balance=10000,")
print("       max_drawdown=0.20,  # 20% max drawdown")
print("       max_trades_per_hour=20")
print("   )")
print()
print("   # Before submitting orders")
print("   if guard.should_trade(current_balance=9800):")
print("       results = executor.submit_orders(orders)")
print("       guard.record_trade()")
print("   else:")
print("       print('Circuit breaker triggered!')")
print()

# Architecture summary
print("="*70)
print("ARCHITECTURE SUMMARY")
print("="*70)
print()
print("Separation of Concerns:")
print("  • Executor    = Pure API wrapper (submit orders, get positions)")
print("  • Portfolio   = Track positions and PnL locally")
print("  • Safety      = Risk controls and circuit breakers")
print("  • Strategy    = Lives elsewhere (your code!)")
print()
print("Strategy Logic NOT in Executor:")
print("  ✗ No 'already long' checks")
print("  ✗ No position size calculations")
print("  ✗ No signal generation")
print("  ✓ Just execute what you tell it to")
print()
print("Your Strategy Code Should:")
print("  1. Generate signals (tools.factors, RL models, etc.)")
print("  2. Compute target positions")
print("  3. Check safety rules (SafetyGuard)")
print("  4. Generate order list")
print("  5. Submit orders via executor")
print("  6. Update portfolio tracking")
print()
print("="*70)
print()
print("For a complete working example with API keys, see:")
print("  ~/trading_project/rl-trading-lab/examples/live_trading_example.py")
print()
print("To get Binance testnet API keys:")
print("  https://testnet.binance.vision/")
print()
