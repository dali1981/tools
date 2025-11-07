"""
Live Trading Execution Loop (Refactored)

Continuous live trading system using the new architecture:
Strategy → Factors → Risk → Execution

This demonstrates the clean separation of concerns:
- tools.strategies: FactorStrategy generates signals
- tools.factors.portfolio: PortfolioConstructor converts factors to weights
- tools.risk: PositionSizer applies constraints
- tools.execution: TradingSession orchestrates everything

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
import csv
from datetime import datetime

from tools import setup_logging
from tools.strategies import FactorStrategy
from tools.core.models import RiskConstraints
from tools.execution import BinanceExchange, ExecutionEngine, SafetyGuard, TradingSession
from tools.execution.utils import ensure_usdt_balance, liquidate_all_positions
from tools.portfolio import PortfolioManager
from tools.market_data import BinanceMarketDataProvider, BinanceMarketPriceService
from tools.indicators import RSI, ScalarMultiply
from tools.indicators.provider import SingleIndicatorProvider


# ============================================================================
# CONFIGURATION
# ============================================================================

SYMBOLS = ["BTCUSDT", "ETHUSDT"]
# INITIAL_CAPITAL = 1000.0
INITIAL_CAPITAL = 30.0
REBALANCE_INTERVAL_SECONDS = 300  # 5 minutes
RSI_PERIOD = 14

# SafetyGuard mode
FRESH_START_MODE = True  # True = fresh start each run (testnet)
                         # False = restore state across runs (production)


# ============================================================================
# CSV LOGGING
# ============================================================================

def init_iteration_csv():
    """Initialize CSV file for iteration summary logging."""
    csv_path = 'iteration_summary.csv'

    if not os.path.exists(csv_path):
        with open(csv_path, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                'timestamp', 'iteration', 'total_value', 'cash', 'pnl', 'returns',
                'orders_generated', 'orders_executed', 'orders_failed',
                'btc_factor', 'eth_factor', 'btc_weight', 'eth_weight',
                'btc_price', 'eth_price'
            ])

    return csv_path


def log_iteration_to_csv(csv_path, metrics):
    """Log iteration metrics to CSV."""
    with open(csv_path, 'a', newline='') as f:
        writer = csv.writer(f)
        row = metrics.to_csv_row()
        writer.writerow([
            row['timestamp'],
            row['iteration'],
            row['total_value'],
            row['cash'],
            row['pnl'],
            row['returns'],
            row['orders_generated'],
            row['orders_executed'],
            row['orders_failed'],
            row.get('btc_factor', 0),
            row.get('eth_factor', 0),
            row.get('btc_weight', 0),
            row.get('eth_weight', 0),
            row.get('btc_price', 0),
            row.get('eth_price', 0),
        ])


# ============================================================================
# MAIN TRADING LOOP
# ============================================================================

def main():
    """Main entry point for live trading loop."""
    # Setup logging
    logger = setup_logging(
        log_file="live_trading.log",
        error_log_file="live_trading_errors.log"
    )

    logger.info("="*70)
    logger.info("LIVE TRADING EXECUTION LOOP (REFACTORED)")
    logger.info("="*70)
    logger.info(f"Symbols: {SYMBOLS}")
    logger.info(f"Initial Capital: ${INITIAL_CAPITAL:,.2f}")
    logger.info(f"Rebalance Interval: {REBALANCE_INTERVAL_SECONDS}s")
    logger.info(f"Strategy: Inverted RSI({RSI_PERIOD}) cross-sectional ranking")

    # Get API credentials
    api_key = os.getenv("BINANCE_TESTNET_KEY")
    api_secret = os.getenv("BINANCE_TESTNET_SECRET")

    if not api_key or not api_secret:
        logger.error("❌ ERROR: API credentials not found!")
        logger.error("Set environment variables:")
        logger.error("  export BINANCE_TESTNET_KEY='your_key'")
        logger.error("  export BINANCE_TESTNET_SECRET='your_secret'")
        sys.exit(1)

    # ========================================================================
    # PHASE 1: PRE-RUN SETUP
    # ========================================================================
    logger.info("="*70)
    logger.info("PHASE 1: PRE-RUN SETUP")
    logger.info("="*70)

    exchange = BinanceExchange(
        api_key=api_key,
        api_secret=api_secret,
        testnet=True
    )

    engine = ExecutionEngine(exchange)

    portfolio = PortfolioManager(
        initial_balance=INITIAL_CAPITAL,  # Placeholder, will update after USDT verification
        symbols=SYMBOLS
    )

    # Create indicator provider (inverted RSI for mean reversion)
    indicator = ScalarMultiply(RSI(period=RSI_PERIOD, field='close'), -1.0)
    indicator_provider = SingleIndicatorProvider(indicator)

    strategy = FactorStrategy(
        symbols=SYMBOLS,
        indicator_provider=indicator_provider,
    )

    risk_constraints = RiskConstraints(
        max_leverage=1.0,  # Spot trading: no leverage
        allow_short=False,  # Spot trading: can't short
        max_position_pct=0.95,
        min_position_value=10.0,
    )

    # Initialize data services
    historical_data = BinanceMarketDataProvider(exchange)
    price_service = BinanceMarketPriceService(exchange)

    session = TradingSession(
        strategy=strategy,
        risk_constraints=risk_constraints,
        historical_data_provider=historical_data,
        price_service=price_service,
        min_notional=10.0,
    )

    logger.info("✓ Components initialized (SafetyGuard pending):")
    logger.info(f"  - BinanceExchange (testnet)")
    logger.info(f"  - PortfolioManager (${INITIAL_CAPITAL:,.2f} placeholder)")
    logger.info(f"  - FactorStrategy (RSI {RSI_PERIOD})")
    logger.info(f"  - RiskConstraints (max_leverage=1.0, no shorts)")
    logger.info(f"  - MarketDataProvider (historical OHLCV)")
    logger.info(f"  - MarketPriceService (live prices)")
    logger.info(f"  - TradingSession (orchestrator)")

    # Ensure sufficient USDT balance (setup phase - not monitored by SafetyGuard)
    try:
        ensure_usdt_balance(
            exchange=exchange,
            engine=engine,
            initial_capital=INITIAL_CAPITAL,
            symbols=SYMBOLS
        )
    except ValueError as e:
        logger.error(f"❌ ERROR: {e}")
        logger.error("Please fund your testnet account and try again.")
        sys.exit(1)

    # ========================================================================
    # PHASE 2: STRATEGY EXECUTION
    # ========================================================================
    logger.info("="*70)
    logger.info("PHASE 2: STRATEGY EXECUTION")
    logger.info("="*70)

    # Initialize SafetyGuard with initial capital
    guard = SafetyGuard(
        initial_balance=INITIAL_CAPITAL,
        max_drawdown=0.20,
        max_trades_per_hour=20,
        min_balance_threshold=5.0,  # Allow trading down to $5 (testnet)
        drawdown_from_peak=False,
        restore_state=not FRESH_START_MODE,  # Fresh start for testnet
    )

    logger.info("✓ SafetyGuard initialized:")
    logger.info(f"  - Initial balance: ${INITIAL_CAPITAL:,.2f}")
    logger.info(f"  - Min balance threshold: $5.00")
    logger.info(f"  - Max drawdown: 20%")
    logger.info(f"  - Fresh start mode: {'ON' if FRESH_START_MODE else 'OFF'}")
    logger.info(f"  - State: {guard.get_state().value}")

    # Initialize CSV logging
    csv_path = init_iteration_csv()
    logger.info(f"Iteration summary CSV: {csv_path}")
    logger.info("Press Ctrl+C to stop trading")

    # Main trading loop
    iteration = 0
    liquidated = False  # Track if liquidation already occurred

    try:
        while True:
            iteration += 1
            logger.info("="*70)
            logger.info(f"ITERATION #{iteration} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            logger.info("="*70)

            try:
                # Run complete iteration via session
                metrics = session.run_iteration(
                    executor=engine,
                    portfolio=portfolio,
                    guard=guard,
                    iteration=iteration,
                    exchange=exchange,
                )

                # Log summary
                logger.info("Iteration summary:")
                logger.info(f"  Portfolio value: ${metrics.portfolio_value:,.2f}")
                logger.info(f"  Cash: ${metrics.cash_balance:,.2f}")
                logger.info(f"  Returns: {metrics.returns:.2f}%")
                logger.info(f"  Orders: {metrics.orders_executed}/{metrics.orders_generated}")

                # Log safety status
                guard_stats = guard.get_stats()
                proximity = guard.get_threshold_proximity()
                logger.info("Safety status:")
                logger.info(f"  Circuit breaker: {guard_stats['state'].upper()}")
                logger.info(
                    f"  Drawdown: {guard_stats['drawdown_pct']:.1f}% / "
                    f"{guard.max_drawdown*100:.1f}% "
                    f"({proximity['drawdown_pct']*100:.0f}% used)"
                )
                logger.info(
                    f"  Consecutive losses: {guard_stats['consecutive_losses']} / "
                    f"{guard.max_consecutive_losses}"
                )
                logger.info(
                    f"  Trades this hour: {guard_stats['trades_last_hour']} / "
                    f"{guard.max_trades_per_hour}"
                )

                # Warn if violations occurred
                if guard_stats['violations'] > 0:
                    logger.warning(f"⚠️  Total violations: {guard_stats['violations']}")
                    if guard_stats['last_violation']:
                        last = guard_stats['last_violation']
                        logger.warning(f"   Last: {last['reason']} at {last['timestamp']}")

                # Log to CSV
                log_iteration_to_csv(csv_path, metrics)

                # Record portfolio snapshot
                portfolio.record_snapshot()

            except Exception as e:
                logger.error(f"Iteration failed: {e}")
                logger.exception("Full traceback:")

            logger.info(f"Sleeping {REBALANCE_INTERVAL_SECONDS}s until next rebalance...")
            time.sleep(REBALANCE_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        logger.info("\n" + "="*70)
        logger.info("SHUTDOWN REQUESTED (Ctrl+C)")
        logger.info("="*70)

    finally:
        # Liquidate all positions to USDT (on any exit)
        if not liquidated:
            try:
                liquidate_all_positions(
                    portfolio=portfolio,
                    engine=engine,
                    price_service=price_service
                )
                liquidated = True
            except Exception as e:
                logger.error(f"Error during liquidation: {e}")
                logger.exception("Full traceback:")

        # Display final statistics
        logger.info("="*70)
        logger.info("FINAL STATISTICS")
        logger.info("="*70)
        logger.info(f"  Total iterations: {iteration}")
        logger.info(f"  Final value: ${portfolio.get_total_value():,.2f}")
        logger.info(f"  Total return: {portfolio.get_returns()*100:+.2f}%")
        logger.info(f"  Total trades: {portfolio.total_trades}")
        logger.info("="*70)
        logger.info("Trading loop stopped gracefully")


if __name__ == "__main__":
    main()
