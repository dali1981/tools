"""
Trading session orchestrator.

Coordinates the full trading pipeline: Strategy → Factors → Risk → Execution
"""
import logging
from typing import TYPE_CHECKING
from datetime import datetime

from tools.core.models import IterationMetrics, RiskConstraints
from tools.strategies import FactorStrategy
from tools.factors.portfolio import PortfolioConstructor
from tools.risk import PositionSizer
from tools.execution.core.order_generator import OrderGenerator

if TYPE_CHECKING:
    from tools.execution.executors.binance_clean import BinanceExecutor
    from tools.portfolio import PortfolioManager
    from tools.execution.safety.circuit_breaker import SafetyGuard
    from tools.market_data import MarketDataProvider, MarketPriceService

logger = logging.getLogger(__name__)


class TradingSession:
    """
    Orchestrates the complete trading pipeline.

    Flow:
    1. Strategy generates factor signals
    2. PortfolioConstructor converts factors to weights
    3. PositionSizer applies risk constraints
    4. OrderGenerator creates rebalancing orders
    5. Executor submits orders to exchange
    6. PortfolioManager tracks results

    This replaces the bloated run_iteration() function (~200 lines → ~30 lines).

    Example:
        >>> session = TradingSession(
        ...     strategy=strategy,
        ...     risk_constraints=RiskConstraints(max_leverage=1.0, allow_short=False),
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
        historical_data_provider: 'MarketDataProvider',
        price_service: 'MarketPriceService',
        min_notional: float = 10.0,
    ):
        """
        Initialize trading session.

        Args:
            strategy: Strategy for generating signals
            risk_constraints: Risk constraints to apply
            historical_data_provider: Provider for historical OHLCV data
            price_service: Service for fetching live ticker prices
            min_notional: Minimum order value
        """
        self.strategy = strategy
        self.portfolio_constructor = PortfolioConstructor()
        self.position_sizer = PositionSizer(risk_constraints)
        self.order_generator = OrderGenerator(min_notional=min_notional)
        self.risk_constraints = risk_constraints
        self.historical_data_provider = historical_data_provider
        self.price_service = price_service

    def run_iteration(
        self,
        executor: 'BinanceExecutor',
        portfolio: 'PortfolioManager',
        guard: 'SafetyGuard',
        iteration: int,
    ) -> IterationMetrics:
        """
        Execute one complete trading iteration.

        Pipeline:
        Strategy → Factors → Risk → Orders → Execution → Tracking

        Args:
            executor: Exchange executor
            portfolio: Portfolio manager
            guard: Safety guard
            iteration: Current iteration number

        Returns:
            IterationMetrics with complete iteration data

        Raises:
            RuntimeError: If iteration fails
        """
        logger.info(f"Starting iteration {iteration}")

        # Step 1: Get current prices from price service
        prices = self.price_service.get_current_prices(portfolio.symbols)
        portfolio.update_prices(prices)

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
        total_capital = portfolio.get_total_value()
        constrained_weights = self.position_sizer.apply_constraints(
            weights, prices, total_capital
        )
        logger.info(
            f"Applied constraints: gross_leverage={constrained_weights.gross_leverage():.2f}"
        )

        # Step 5: Generate orders
        orders = self.order_generator.generate_orders(
            target_weights=constrained_weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=total_capital,
        )
        logger.info(f"Generated {len(orders)} orders")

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

                # Track portfolio state before trade
                pnl_before = portfolio.realized_pnl

                # Record trade (ExecutionResult has all fields)
                portfolio.record_trade(
                    symbol=result.symbol,
                    action=result.side.value,  # Extract enum value
                    quantity=result.filled_quantity,
                    price=result.average_price,
                    commission=result.commission,
                )

                # Calculate PnL delta
                pnl_after = portfolio.realized_pnl
                trade_pnl = pnl_after - pnl_before

                # Update safety guard
                portfolio_value_after = portfolio.get_total_value()
                guard.record_trade(
                    symbol=order.symbol,
                    pnl=trade_pnl,
                    new_balance=portfolio_value_after,
                )

                orders_executed += 1
                logger.info(
                    f"Executed: {result.side.value} {result.filled_quantity} {result.symbol} "
                    f"@ ${result.average_price:.2f}, PnL: ${trade_pnl:.2f}, "
                    f"Commission: ${result.commission:.2f} {result.commission_asset}"
                )

            except Exception as e:
                logger.error(f"Order failed: {order.symbol} - {e}")
                orders_failed += 1

        # Step 7: Build iteration metrics
        portfolio_stats = portfolio.get_stats()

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

        return metrics
