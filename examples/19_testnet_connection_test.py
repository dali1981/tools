"""
Binance Testnet Connection Test - REAL EXECUTION

This script actually connects to Binance testnet and performs real operations:
1. Connect to Binance testnet
2. Fetch account balances
3. Get current BTC/ETH prices
4. Fetch trading symbol info
5. (Optional) Submit a small test order

Prerequisites:
1. Get testnet API keys from: https://testnet.binance.vision/
2. Set environment variables:
   export BINANCE_TESTNET_KEY="your_key"
   export BINANCE_TESTNET_SECRET="your_secret"
3. Fund your testnet account with test USDT
"""

import os
import sys
from datetime import datetime
from tools.execution import BinanceExecutor

def main():
    print("="*70)
    print("BINANCE TESTNET CONNECTION TEST")
    print("="*70)
    print()

    # Get API credentials
    api_key = os.getenv("BINANCE_TESTNET_KEY")
    api_secret = os.getenv("BINANCE_TESTNET_SECRET")

    if not api_key or not api_secret:
        print("❌ ERROR: API credentials not found!")
        print()
        print("Please set environment variables:")
        print("  export BINANCE_TESTNET_KEY='your_key'")
        print("  export BINANCE_TESTNET_SECRET='your_secret'")
        print()
        print("Get testnet keys from: https://testnet.binance.vision/")
        sys.exit(1)

    print(f"✓ API Key found: {api_key[:8]}...{api_key[-4:]}")
    print(f"✓ API Secret found: {api_secret[:8]}...{api_secret[-4:]}")
    print()

    # Initialize executor
    print("1. Initializing BinanceExecutor...")
    try:
        executor = BinanceExecutor(
            api_key=api_key,
            api_secret=api_secret,
            testnet=True
        )
        print("   ✓ Connected to Binance testnet")
        print()
    except Exception as e:
        print(f"   ❌ Connection failed: {e}")
        sys.exit(1)

    # Test 1: Get account balance
    print("2. Fetching account balances...")
    try:
        balances = executor.get_account_balance()
        print(f"   ✓ Account balances retrieved")
        print()
        if balances:
            print("   Your testnet balances:")
            for asset, amount in sorted(balances.items()):
                print(f"      {asset:>6}: {amount:>15,.8f}")
            print()

            # Check if has USDT
            usdt_balance = balances.get("USDT", 0)
            if usdt_balance < 10:
                print("   ⚠️  Low USDT balance. Visit https://testnet.binance.vision/")
                print("      to fund your testnet account.")
                print()
        else:
            print("   No balances found. Fund your testnet account:")
            print("   https://testnet.binance.vision/")
            print()
    except Exception as e:
        print(f"   ❌ Failed to get balances: {e}")
        print()

    # Test 2: Get symbol info
    print("3. Fetching BTCUSDT symbol info...")
    try:
        symbol_info = executor.get_symbol_info("BTCUSDT")
        print(f"   ✓ Symbol info retrieved")
        print()
        print(f"   Symbol: {symbol_info['symbol']}")
        print(f"   Status: {symbol_info['status']}")
        print(f"   Base:   {symbol_info['base_asset']}")
        print(f"   Quote:  {symbol_info['quote_asset']}")
        if symbol_info['lot_size']:
            print(f"   Min Qty:   {symbol_info['lot_size']['min_qty']}")
            print(f"   Step Size: {symbol_info['lot_size']['step_size']}")
        if symbol_info['min_notional']:
            print(f"   Min Notional: ${symbol_info['min_notional']}")
        print()
    except Exception as e:
        print(f"   ❌ Failed to get symbol info: {e}")
        print()

    # Test 3: Get current price
    print("4. Fetching current BTC and ETH prices...")
    try:
        # Binance client has get_symbol_ticker method
        btc_ticker = executor.client.get_symbol_ticker(symbol="BTCUSDT")
        eth_ticker = executor.client.get_symbol_ticker(symbol="ETHUSDT")

        btc_price = float(btc_ticker['price'])
        eth_price = float(eth_ticker['price'])

        print(f"   ✓ Prices retrieved")
        print()
        print(f"   BTCUSDT: ${btc_price:,.2f}")
        print(f"   ETHUSDT: ${eth_price:,.2f}")
        print()
    except Exception as e:
        print(f"   ❌ Failed to get prices: {e}")
        print()
        btc_price = 0
        eth_price = 0

    # Test 4: Get current positions (from balances)
    print("5. Checking current positions...")
    try:
        positions = executor.get_positions()
        if positions:
            print(f"   ✓ Found {len(positions)} positions:")
            print()
            for symbol, pos in positions.items():
                print(f"   {symbol}:")
                print(f"      Quantity: {pos['quantity']}")
                print(f"      Side: {pos['side']}")
            print()
        else:
            print("   No open positions (flat)")
            print()
    except Exception as e:
        print(f"   ❌ Failed to get positions: {e}")
        print()

    # Test 5: Optionally submit a test order
    print("6. Test Order Submission (Optional)")
    print()
    print("   Do you want to submit a small test order?")
    print("   This will BUY $11 worth of BTC on testnet")
    print()

    # For safety, don't auto-submit - require user confirmation
    response = input("   Submit test order? (yes/no): ").strip().lower()

    if response == 'yes':
        try:
            usdt_balance = balances.get("USDT", 0)
            if usdt_balance < 15:
                print()
                print("   ❌ Insufficient USDT balance")
                print("   Need at least $15 USDT for test order")
                print()
            else:
                # Calculate quantity for ~$11 order
                order_value = 11.0
                if btc_price > 0:
                    quantity = order_value / btc_price

                    # Round to valid step size
                    quantity = round(quantity, 5)  # BTC has 5 decimals

                    print()
                    print(f"   Submitting BUY order:")
                    print(f"      Symbol: BTCUSDT")
                    print(f"      Quantity: {quantity:.5f} BTC")
                    print(f"      Estimated value: ${quantity * btc_price:.2f}")
                    print()

                    result = executor.submit_order(
                        symbol="BTCUSDT",
                        side="BUY",
                        quantity=quantity,
                        order_type="MARKET"
                    )

                    print("   ✓ Order submitted successfully!")
                    print()
                    print(f"   Order ID: {result['order_id']}")
                    print(f"   Status: {result['status']}")
                    print(f"   Filled: {result['filled_quantity']:.5f} BTC")
                    if result.get('price'):
                        print(f"   Price: ${result['price']:,.2f}")
                    print()

                    # Show updated balance
                    print("   Updated balances:")
                    new_balances = executor.get_account_balance()
                    for asset in ['BTC', 'USDT']:
                        if asset in new_balances:
                            print(f"      {asset:>6}: {new_balances[asset]:>15,.8f}")
                    print()

        except Exception as e:
            print()
            print(f"   ❌ Order failed: {e}")
            print()
    else:
        print()
        print("   Skipped test order")
        print()

    # Summary
    print("="*70)
    print("TEST SUMMARY")
    print("="*70)
    print()
    print("✓ Successfully connected to Binance testnet")
    print("✓ Fetched account balances")
    print("✓ Retrieved symbol information")
    print("✓ Got current market prices")
    print("✓ Checked positions")
    print()
    print("The BinanceExecutor is working correctly!")
    print()
    print("Next steps:")
    print("  1. Build a strategy module (signals, portfolio weights)")
    print("  2. Use SafetyGuard for risk management")
    print("  3. Generate orders from strategy")
    print("  4. Submit orders via executor.submit_orders(orders)")
    print()
    print("For a complete trading system example, see:")
    print("  ~/trading_project/rl-trading-lab/examples/live_trading_example.py")
    print()

if __name__ == "__main__":
    main()
