"""
Live Trading: 5-Minute Mean Reversion Strategy

Ultra-high-frequency mean reversion using 1-period log returns.
WARNING: This strategy demonstrates extreme transaction cost sensitivity!

Strategy:
- Compute 1-period log returns on 5-minute bars
- Invert signal: Recent losers → long, Recent winners → short
- Rebalance every 5 minutes (288 times per day)
- Expected result: High gross alpha, severe cost drag

Architecture: Strategy → Factors → Risk → Execution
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

COST WARNING:
With 288 rebalances per day and ~100% turnover per rebalance:
- At 10 bps fees: You'll lose ~29% of capital per day
- At 2.5 bps fees (VIP 5): You might break even
- This is for educational purposes - understanding cost impact!
"""

import os
import sys
import time
import csv
from datetime import datetime
from dotenv import load_dotenv

from tools import setup_logging
from tools.strategies import FactorStrategy
from tools.core.models import RiskConstraints
from tools.execution import BinanceExchange, ExecutionEngine, SafetyGuard, TradingSession
from tools.execution.utils import ensure_usdt_balance, liquidate_all_positions
from tools.portfolio import PortfolioManager
from tools.market_data import BinanceMarketDataProvider, BinanceMarketPriceService
from tools.indicators import LogReturn, ScalarMultiply
from tools.indicators.provider import SingleIndicatorProvider


# ============================================================================
# CONFIGURATION
# ============================================================================

SYMBOLS = ["BTCUSDT", "ETHUSDT"]
INITIAL_CAPITAL = 30.0
REBALANCE_INTERVAL_SECONDS = 300  # 5 minutes = 288 rebalances/day
LOGRETURN_PERIOD = 1  # 1-bar returns (previous bar)

# SafetyGuard mode
FRESH_START_MODE = True  # True = fresh start each run (testnet)
                         # False = restore state across runs (production)


# ============================================================================
# CSV LOGGING
# ============================================================================

def init_iteration_csv():
    """Initialize CSV file for iteration summary logging."""
    csv_path = 'iteration_summary_5min.csv'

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
    # Load environment variables from .env file
    load_dotenv()

    # Setup logging
    logger = setup_logging(
        log_file="live_trading_5min.log",
        error_log_file="live_trading_5min_errors.log"
    )

    logger.info("="*70)
    logger.info("LIVE TRADING: 5-MINUTE MEAN REVERSION STRATEGY")
    logger.info("="*70)
    logger.info(f"Symbols: {SYMBOLS}")
    logger.info(f"Initial Capital: ${INITIAL_CAPITAL:,.2f}")
    logger.info(f"Rebalance Interval: {REBALANCE_INTERVAL_SECONDS}s ({288*REBALANCE_INTERVAL_SECONDS//86400} times/day)")
    logger.info(f"Strategy: Inverted LogReturn({LOGRETURN_PERIOD}) - Mean reversion on 1-period returns")
    logger.warning("⚠️  WARNING: High-frequency strategy - expect severe transaction cost drag!")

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
        initial_cash=INITIAL_CAPITAL,  # Placeholder, will update after USDT verification
        symbols=SYMBOLS
    )

    # Create indicator provider (inverted LogReturn for mean reversion)
    # Negative log returns → buy losers, sell winners
    indicator = ScalarMultiply(LogReturn(field='close', period=LOGRETURN_PERIOD), -1.0)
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
    logger.info(f"  - FactorStrategy (LogReturn period={LOGRETURN_PERIOD}, inverted)")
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

        # Get final portfolio value
        try:
            prices = price_service.get_current_prices(portfolio.symbols)
            final_value = portfolio.value(prices)
            total_return = (final_value / portfolio.initial_cash - 1) * 100
            logger.info(f"  Final value: ${final_value:,.2f}")
            logger.info(f"  Total return: {total_return:+.2f}%")
        except Exception as e:
            logger.warning(f"  Could not calculate final value: {e}")
            logger.info(f"  Cash balance: ${portfolio.cash:,.2f}")

        logger.info("="*70)
        logger.info("Trading loop stopped gracefully")


if __name__ == "__main__":
    main()
