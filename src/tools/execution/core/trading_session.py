"""
Trading session orchestrator.

Coordinates the full trading pipeline: Strategy → Factors → Risk → Execution
"""
import logging
from typing import TYPE_CHECKING, Dict, Optional
from datetime import datetime

from tools.core.models import IterationMetrics, RiskConstraints, OrderSide
from tools.strategies import FactorStrategy
from tools.factors.portfolio import PortfolioConstructor
from tools.risk import PositionSizer
from tools.execution.core.order_generator import OrderGenerator
from tools.execution.core.symbol_info import SymbolInfo

if TYPE_CHECKING:
    from tools.execution.executors.binance_clean import BinanceExecutor
    from tools.execution.exchange import Exchange
    from tools.execution.engines import ExecutionEngine
    from tools.portfolio import PortfolioManager
    from tools.execution.safety.circuit_breaker import SafetyGuard
    from tools.market_data import LiveMarketDataProvider, MarketPriceService

logger = logging.getLogger(__name__)


class TradingSession:
    """
    Orchestrates the complete trading pipeline for live trading.

    Flow:
    1. Strategy generates factor signals
    2. PortfolioConstructor converts factors to weights
    3. PositionSizer applies risk constraints
    4. OrderGenerator creates rebalancing orders
    5. Executor submits orders to exchange
    6. PortfolioManager tracks results

    This replaces the bloated run_iteration() function (~200 lines → ~30 lines).

    UPDATED: Now uses LiveMarketDataProvider for historical data (fetches recent bars).

    Example:
        >>> from tools.market_data import BinanceMarketDataProvider
        >>> historical_data = BinanceMarketDataProvider(exchange)
        >>> session = TradingSession(
        ...     strategy=strategy,
        ...     risk_constraints=RiskConstraints(max_leverage=1.0, allow_short=False),
        ...     historical_data_provider=historical_data,
        ...     price_service=price_service,
        ... )
        >>> metrics = session.run_iteration(
        ...     executor=executor,
        ...     portfolio=portfolio,
        ...     guard=guard,
        ... )
    """

    def __init__(
        self,
        strategy: FactorStrategy,
        risk_constraints: RiskConstraints,
        historical_data_provider: 'LiveMarketDataProvider',
        price_service: 'MarketPriceService',
        min_notional: float = 10.0,
    ):
        """
        Initialize trading session.

        Args:
            strategy: Strategy for generating signals
            risk_constraints: Risk constraints to apply
            historical_data_provider: LiveMarketDataProvider for fetching recent bars
                                     (used for indicator computation)
            price_service: Service for fetching live ticker prices
            min_notional: Minimum order value

        CHANGED: historical_data_provider now typed as LiveMarketDataProvider.
        This ensures live trading uses live data sources.
        """
        self.strategy = strategy
        self.portfolio_constructor = PortfolioConstructor()
        self.position_sizer = PositionSizer(risk_constraints)
        self.order_generator = OrderGenerator(min_notional=min_notional)
        self.risk_constraints = risk_constraints
        self.historical_data_provider = historical_data_provider
        self.price_service = price_service

        # Track startup validation
        self._balance_validated = False
        self._symbol_infos: Optional[Dict[str, SymbolInfo]] = None

    def run_iteration(
        self,
        executor: 'ExecutionEngine',
        portfolio: 'PortfolioManager',
        guard: 'SafetyGuard',
        iteration: int,
        exchange: Optional['Exchange'] = None,
    ) -> IterationMetrics:
        """
        Execute one complete trading iteration.

        Pipeline:
        Strategy → Factors → Risk → Orders → Execution → Tracking

        Args:
            executor: ExecutionEngine for order submission (or legacy BinanceExecutor)
            portfolio: Portfolio manager
            guard: Safety guard
            iteration: Current iteration number
            exchange: Exchange interface (auto-detected from executor if not provided)

        Returns:
            IterationMetrics with complete iteration data

        Raises:
            RuntimeError: If iteration fails

        Note:
            On first iteration, validates startup balance and fetches symbol info.
        """
        logger.info(f"Starting iteration {iteration}")

        # Auto-detect exchange from executor
        if exchange is None:
            if hasattr(executor, 'exchange'):
                exchange = executor.exchange
            else:
                logger.warning(
                    "No exchange provided and could not auto-detect. "
                    "Symbol info will not be used for precision rounding."
                )

        # First iteration: validate balance and fetch symbol info
        if iteration == 1 and not self._balance_validated:
            if exchange is not None and hasattr(executor, 'validate_startup_balance'):
                logger.info("Validating startup balance...")
                account = executor.validate_startup_balance(portfolio.initial_cash)
                logger.info(
                    f"Balance validated: {account.get_balance('USDT'):.2f} USDT available"
                )
                self._balance_validated = True

            # Fetch symbol info for all symbols
            if exchange is not None:
                logger.info(f"Fetching symbol info for {len(portfolio.symbols)} symbols...")
                self._symbol_infos = exchange.get_exchange_info(portfolio.symbols)
                logger.info(f"Loaded symbol info for {len(self._symbol_infos)} symbols")
            else:
                logger.warning("No exchange available - using default precision")

        # Step 1: Get current prices from price service
        prices = self.price_service.get_current_prices(portfolio.symbols)

        # Step 2: Generate strategy signals (factors) using historical data
        strategy_result = self.strategy.generate_signals(
            data_provider=self.historical_data_provider,
            lookback_bars=100,
            interval="1h"
        )
        logger.info(
            f"Generated {len(strategy_result.signals)} factor signals"
        )

        # Step 3: Convert factors to weights
        weights = self.portfolio_constructor.construct_portfolio(strategy_result)
        logger.info(
            f"Constructed portfolio: gross_leverage={weights.gross_leverage():.2f}"
        )

        # Step 4: Apply risk constraints
        total_capital = portfolio.value(prices)
        constrained_weights = self.position_sizer.apply_constraints(
            weights, prices, total_capital
        )
        logger.info(
            f"Applied constraints: gross_leverage={constrained_weights.gross_leverage():.2f}"
        )

        # Step 5: Generate orders (with symbol info for precision rounding)
        orders = self.order_generator.generate_orders(
            target_weights=constrained_weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
            symbol_infos=self._symbol_infos,  # Pass exchange-specific precision
        )
        logger.info(f"Generated {len(orders)} orders")

        # Log SafetyGuard metrics before order execution
        guard_stats = guard.get_stats()
        logger.info("SafetyGuard status:")
        logger.info(f"  - State: {guard_stats['state'].upper()}")
        logger.info(f"  - Drawdown: {guard_stats['drawdown_pct']:.1f}%")
        logger.info(f"  - Consecutive losses: {guard_stats['consecutive_losses']}")
        logger.info(f"  - Trades (hour/day): {guard_stats['trades_last_hour']}/{guard_stats['trades_today']}")

        # Step 6: Execute orders
        orders_executed = 0
        orders_failed = 0

        for order in orders:
            # Safety check
            can_trade, reason = guard.can_trade(order.symbol)
            if not can_trade:
                logger.warning(f"Trade blocked: {reason}")
                orders_failed += 1
                continue

            try:
                # Submit order - now returns ExecutionResult
                result = executor.submit_order(order)

                # Check if filled
                if not result.is_filled:
                    logger.warning(
                        f"Order not filled: {result.status.value} "
                        f"({result.fill_percentage:.1f}% filled)"
                    )
                    orders_failed += 1
                    continue

                # Update portfolio position and cash manually
                if result.side == OrderSide.BUY:
                    # Buying: increase position, decrease cash
                    current_position = portfolio.get_position(result.symbol) or 0
                    portfolio.update_position(result.symbol, current_position + result.filled_quantity)
                    portfolio.cash -= (result.filled_quantity * result.average_price + result.commission)
                else:
                    # Selling: decrease position, increase cash
                    current_position = portfolio.get_position(result.symbol) or 0
                    portfolio.update_position(result.symbol, current_position - result.filled_quantity)
                    portfolio.cash += (result.filled_quantity * result.average_price - result.commission)

                # Update safety guard
                portfolio_value_after = portfolio.value(prices)
                trade_pnl = 0  # Simple tracking - just record the trade
                guard.record_trade(
                    symbol=order.symbol,
                    pnl=trade_pnl,
                    new_balance=portfolio_value_after,
                )

                orders_executed += 1
                logger.info(
                    f"Executed: {result.side.value} {result.filled_quantity} {result.symbol} "
                    f"@ ${result.average_price:.2f}, "
                    f"Commission: ${result.commission:.2f} {result.commission_asset}"
                )

            except Exception as e:
                logger.error(f"Order failed: {order.symbol} - {e}")
                orders_failed += 1

        # Step 7: Build iteration metrics
        # Manually create portfolio stats since PortfolioManager is simple
        from tools.core.models import PortfolioStats, PositionStats

        position_value = portfolio.position_value(prices)
        total_value = portfolio.value(prices)
        total_pnl = total_value - portfolio.initial_cash
        returns = (total_value / portfolio.initial_cash - 1) if portfolio.initial_cash > 0 else 0.0

        # Create PositionStats for each symbol
        positions = {}
        for symbol in portfolio.symbols:
            quantity = portfolio.get_position(symbol) or 0.0
            current_price = prices.get(symbol, 0.0)

            positions[symbol] = PositionStats(
                quantity=quantity,
                entry_price=current_price,  # Not tracked, use current
                current_price=current_price,
                value=quantity * current_price,
                unrealized_pnl=0.0,  # Not tracked
                unrealized_pnl_pct=0.0,  # Not tracked
            )

        active_positions = sum(1 for pos in positions.values() if pos.quantity > 0)

        portfolio_stats = PortfolioStats(
            initial_balance=portfolio.initial_cash,
            cash_balance=portfolio.cash,
            position_value=position_value,
            total_value=total_value,
            realized_pnl=0.0,  # Not tracked in simple PortfolioManager
            unrealized_pnl=0.0,  # Not tracked
            total_pnl=total_pnl,
            returns=returns,
            drawdown=0.0,  # Not tracked
            total_commission=0.0,  # Not tracked
            total_trades=0,  # Not tracked
            active_positions=active_positions,
            positions=positions,
        )

        metrics = IterationMetrics.from_iteration(
            iteration=iteration,
            portfolio_stats=portfolio_stats,
            strategy_result=strategy_result,
            constrained_weights=constrained_weights,
            prices=prices,
            orders_generated=len(orders),
            orders_executed=orders_executed,
            orders_failed=orders_failed,
        )

        logger.info(
            f"Iteration {iteration} complete: "
            f"value=${metrics.portfolio_value:,.2f}, "
            f"returns={metrics.returns:.2f}%, "
            f"orders={orders_executed}/{len(orders)}"
        )

        # Warn if approaching circuit breaker thresholds
        proximity = guard.get_threshold_proximity()
        approaching_thresholds = {k: v for k, v in proximity.items() if v > 0.8}
        if approaching_thresholds:
            logger.warning("⚠️  Circuit breaker thresholds approaching:")
            for threshold_name, proximity_pct in approaching_thresholds.items():
                logger.warning(f"  - {threshold_name}: {proximity_pct*100:.0f}% used")

        return metrics
