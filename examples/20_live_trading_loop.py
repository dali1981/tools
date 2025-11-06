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
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler
import polars as pl
import pandas as pd
import csv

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
# LOGGING CONFIGURATION
# ============================================================================

def setup_logging():
    """Configure structured logging with file handlers and rotation."""
    # Create logger
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)

    # Clear any existing handlers
    logger.handlers = []

    # Console handler (INFO level)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_format = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # File handler with rotation (DEBUG level)
    file_handler = RotatingFileHandler(
        'live_trading.log',
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5
    )
    file_handler.setLevel(logging.DEBUG)
    file_format = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    file_handler.setFormatter(file_format)
    logger.addHandler(file_handler)

    # Error file handler (ERROR level only)
    error_handler = RotatingFileHandler(
        'live_trading_errors.log',
        maxBytes=5*1024*1024,  # 5MB
        backupCount=3
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(file_format)
    logger.addHandler(error_handler)

    return logger


# ============================================================================
# CSV LOGGING FOR ITERATION SUMMARY
# ============================================================================

def init_iteration_csv():
    """Initialize CSV file for iteration summary logging."""
    csv_path = 'iteration_summary.csv'

    # Check if file exists
    file_exists = os.path.exists(csv_path)

    if not file_exists:
        # Create with headers
        with open(csv_path, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                'timestamp', 'iteration', 'total_value', 'cash', 'pnl', 'returns',
                'orders_generated', 'orders_executed', 'orders_failed',
                'btc_factor', 'eth_factor', 'btc_weight', 'eth_weight',
                'btc_price', 'eth_price'
            ])

    return csv_path


def log_iteration_to_csv(csv_path, iteration_data):
    """Append iteration summary to CSV file."""
    with open(csv_path, 'a', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([
            iteration_data['timestamp'],
            iteration_data['iteration'],
            iteration_data['total_value'],
            iteration_data['cash'],
            iteration_data['pnl'],
            iteration_data['returns'],
            iteration_data['orders_generated'],
            iteration_data['orders_executed'],
            iteration_data['orders_failed'],
            iteration_data.get('btc_factor', 0),
            iteration_data.get('eth_factor', 0),
            iteration_data.get('btc_weight', 0),
            iteration_data.get('eth_weight', 0),
            iteration_data.get('btc_price', 0),
            iteration_data.get('eth_price', 0),
        ])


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

def run_iteration(executor, portfolio, guard, strategy, iteration, logger, csv_path):
    """Execute one trading iteration."""
    logger.info("="*70)
    logger.info(f"ITERATION #{iteration} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("="*70)

    # Initialize iteration data for CSV logging
    iteration_data = {
        'timestamp': datetime.now().isoformat(),
        'iteration': iteration,
        'orders_generated': 0,
        'orders_executed': 0,
        'orders_failed': 0,
    }

    try:
        # Step 1: Fetch market data via strategy
        logger.info("1. Fetching market data...")
        df = strategy.fetch_data(executor, LOOKBACK_BARS)
        logger.info(f"   ✓ Fetched {len(df)} bars for {len(SYMBOLS)} symbols")
        logger.debug(f"   Data shape: {df.shape}")

        # Step 2: Compute factor values
        logger.info("2. Computing factor values...")
        factors = strategy.compute_factor(df)

        # Store factor values for CSV
        factor_dict = {}
        for row in factors.iter_rows(named=True):
            factor_str = f"{row['factor_value']:.2f}" if row['factor_value'] != 0.0 else "N/A"
            logger.info(f"   {row['symbol']}: Factor={factor_str}")
            logger.debug(f"   {row['symbol']}: Factor value={row['factor_value']}")

            # Store in dict for CSV (using lowercase symbol keys)
            key = row['symbol'].lower().replace('usdt', '')
            factor_dict[f'{key}_factor'] = row['factor_value']

        iteration_data.update(factor_dict)

        # Step 3: Generate target weights via ranking
        logger.info("3. Ranking and generating weights...")
        target_weights = strategy.rank_and_weight(factors)

        # Store weights for CSV
        weight_dict = {}
        if target_weights:
            # Calculate gross leverage for display
            gross_leverage = sum(abs(w) for w in target_weights.values())
            logger.info(f"   Gross leverage: {gross_leverage:.2f}")

            for symbol, weight in target_weights.items():
                if weight > 0:
                    position_type = "LONG"
                elif weight < 0:
                    position_type = "SHORT"
                else:
                    position_type = "FLAT"
                logger.info(f"   {symbol}: {weight:+.2%} ({position_type})")
                logger.debug(f"   {symbol}: Weight={weight}")

                # Store in dict for CSV
                key = symbol.lower().replace('usdt', '')
                weight_dict[f'{key}_weight'] = weight
        else:
            logger.info("   No positions generated")

        iteration_data.update(weight_dict)

        # Step 4: Get current prices and update portfolio
        logger.info("4. Fetching current prices...")
        current_prices = {}
        price_dict = {}
        for symbol in SYMBOLS:
            ticker = executor.client.get_symbol_ticker(symbol=symbol)
            current_prices[symbol] = float(ticker["price"])
            logger.info(f"   {symbol}: ${current_prices[symbol]:,.2f}")

            # Store in dict for CSV
            key = symbol.lower().replace('usdt', '')
            price_dict[f'{key}_price'] = current_prices[symbol]

        iteration_data.update(price_dict)

        portfolio.update_prices(current_prices)
        portfolio_value = portfolio.get_total_value()
        logger.info(f"   Strategy Value: ${portfolio_value:,.2f}")
        logger.info(f"   Cash: ${portfolio.cash_balance:,.2f}")
        logger.info(f"   P&L: {portfolio.get_returns()*100:+.2f}%")

        # Store portfolio metrics for CSV
        iteration_data.update({
            'total_value': portfolio_value,
            'cash': portfolio.cash_balance,
            'pnl': portfolio.realized_pnl,
            'returns': portfolio.get_returns(),
        })

        # Step 5: Generate orders
        logger.info("5. Generating orders...")
        orders = generate_orders(
            portfolio.positions,
            target_weights,
            current_prices,
            portfolio_value
        )

        iteration_data['orders_generated'] = len(orders)

        if not orders:
            logger.info("   No rebalancing needed")
            # Record snapshot even if no orders
            portfolio.record_snapshot()
            # Log to CSV
            log_iteration_to_csv(csv_path, iteration_data)
            return True

        for order in orders:
            value = order["quantity"] * current_prices[order["symbol"]]
            logger.info(f"   {order['side']:4} {order['quantity']:.5f} {order['symbol']} (${value:.2f})")
            logger.debug(f"   Order details: {order}")

        # Step 6: Check safety
        logger.info("6. Safety checks...")
        # Note: Balance is tracked by SafetyGuard via record_trade(), not manually updated

        if orders:
            can_trade, reason = guard.can_trade(orders[0]["symbol"])
            if not can_trade:
                logger.warning(f"   ✗ Circuit breaker: {reason}")
                # Log to CSV with failure
                log_iteration_to_csv(csv_path, iteration_data)
                return False

        logger.info("   ✓ All checks passed")

        # Step 7: Submit orders (with confirmation in first iteration only)
        logger.info("7. Submitting orders...")
        if iteration == 1:
            response = input(f"\nSubmit {len(orders)} orders? (yes/no): ").strip().lower()
            if response != "yes":
                logger.info("   Skipped - will auto-submit in future iterations")
                log_iteration_to_csv(csv_path, iteration_data)
                return True

        results = executor.submit_orders(orders)

        # Count successes and failures
        executed = 0
        failed = 0

        for result in results:
            if result.get("status") == "FILLED":
                logger.info(f"   ✓ {result['symbol']} {result['side']}: {result['filled_quantity']:.5f}")
                logger.debug(f"   Commission: {result.get('commission', 0)}")
                executed += 1

                # Track portfolio state before trade for PnL calculation
                pnl_before = portfolio.realized_pnl

                # Record trade in portfolio
                portfolio.record_trade(
                    symbol=result["symbol"],
                    action=result["side"],
                    quantity=result["filled_quantity"],
                    price=result.get("price", 0),
                    commission=result.get("commission", 0),
                )

                # Calculate actual PnL from this trade
                pnl_after = portfolio.realized_pnl
                trade_pnl = pnl_after - pnl_before

                # Update portfolio value after trade
                updated_portfolio_value = portfolio.get_total_value()

                # Record trade in safety guard with actual PnL
                guard.record_trade(
                    symbol=result["symbol"],
                    pnl=trade_pnl,
                    new_balance=updated_portfolio_value,
                )
            else:
                logger.error(f"   ✗ {result['symbol']}: {result.get('error', 'FAILED')}")
                failed += 1

        iteration_data['orders_executed'] = executed
        iteration_data['orders_failed'] = failed

        # Record portfolio snapshot
        snapshot_id = portfolio.record_snapshot()
        logger.debug(f"   Recorded portfolio snapshot #{snapshot_id}")

        # Log iteration summary to CSV
        log_iteration_to_csv(csv_path, iteration_data)

        return True

    except Exception as e:
        logger.error(f"   ✗ Iteration failed: {e}")
        logger.exception("Full traceback:")
        # Log failed iteration to CSV
        log_iteration_to_csv(csv_path, iteration_data)
        return False


def main():
    """Main entry point for live trading loop."""
    # Setup logging first
    logger = setup_logging()

    logger.info("="*70)
    logger.info("LIVE TRADING EXECUTION LOOP")
    logger.info("="*70)
    logger.info(f"Symbols: {SYMBOLS}")
    logger.info(f"Initial Capital: ${INITIAL_CAPITAL:,.2f}")
    logger.info(f"Rebalance Interval: {REBALANCE_INTERVAL_SECONDS}s ({REBALANCE_INTERVAL_SECONDS/60:.1f} min)")
    logger.info(f"Strategy: Inverted RSI({RSI_PERIOD}) cross-sectional ranking")

    # Initialize CSV logging
    csv_path = init_iteration_csv()
    logger.info(f"Iteration summary CSV: {csv_path}")

    # Get API credentials
    api_key = os.getenv("BINANCE_TESTNET_KEY")
    api_secret = os.getenv("BINANCE_TESTNET_SECRET")

    if not api_key or not api_secret:
        logger.error("❌ ERROR: API credentials not found!")
        logger.error("Set environment variables:")
        logger.error("  export BINANCE_TESTNET_KEY='your_key'")
        logger.error("  export BINANCE_TESTNET_SECRET='your_secret'")
        logger.error("Get testnet keys: https://testnet.binance.vision/")
        sys.exit(1)

    # Initialize components
    logger.info("Initializing trading components...")
    executor = BinanceExecutor(api_key=api_key, api_secret=api_secret, testnet=True)
    portfolio = PortfolioManager(initial_balance=INITIAL_CAPITAL, symbols=SYMBOLS)
    guard = SafetyGuard(
        initial_balance=INITIAL_CAPITAL,
        max_drawdown=0.20,
        max_trades_per_hour=20
    )
    strategy = FactorStrategy(
        symbols=SYMBOLS,
        rsi_period=RSI_PERIOD,
        max_leverage=1.0,  # Spot trading: no leverage
        allow_short=False,  # Spot trading: can't short
    )
    logger.info("✓ Executor, Portfolio, SafetyGuard, FactorStrategy initialized")
    logger.info(f"  Strategy: Inverted RSI({RSI_PERIOD}) cross-sectional ranking")
    logger.info(f"  Constraints: max_leverage=1.0, allow_short=False (spot trading)")
    logger.info("Press Ctrl+C to stop trading")

    # Main trading loop
    iteration = 0
    try:
        while True:
            iteration += 1
            success = run_iteration(executor, portfolio, guard, strategy, iteration, logger, csv_path)

            if not success:
                logger.warning("⚠️  Iteration failed, waiting for next cycle...")

            logger.info(f"Sleeping {REBALANCE_INTERVAL_SECONDS}s until next rebalance...")
            time.sleep(REBALANCE_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        logger.info("\n" + "="*70)
        logger.info("SHUTDOWN REQUESTED")
        logger.info("="*70)
        logger.info("Final statistics:")
        logger.info(f"  Total iterations: {iteration}")
        logger.info(f"  Final value: ${portfolio.get_total_value():,.2f}")
        logger.info(f"  Total return: {portfolio.get_returns()*100:+.2f}%")
        logger.info(f"  Total trades: {portfolio.total_trades}")
        logger.info("Trading loop stopped gracefully")


if __name__ == "__main__":
    main()
