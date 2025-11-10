"""
Trading pipeline executor for backtests.

Executes the Strategy → Factors → Risk → Orders pipeline at a single timestamp.

Single Responsibility: Execute trading pipeline for one rebalancing event.
"""

import logging
from typing import List, Dict
from datetime import datetime

from tools.strategies.base import Strategy
from tools.factors.portfolio.constructor import PortfolioConstructor
from tools.risk.position_sizer import PositionSizer
from tools.execution.core.order_generator import OrderGenerator
from tools.portfolio import PortfolioManager
from tools.market_data import MarketDataProvider
from tools.core.models import Order

logger = logging.getLogger(__name__)


class BacktestPipeline:
    """
    Executes the trading pipeline for a single rebalancing event.

    Pipeline flow:
        1. Strategy → generates signals (factor values)
        2. PortfolioConstructor → converts signals to weights
        3. PositionSizer → applies risk constraints
        4. OrderGenerator → converts target weights to orders

    Single Responsibility: Execute one iteration of the trading pipeline.

    Example:
        >>> from tools.strategies import FactorStrategy
        >>> from tools.factors.portfolio import PortfolioConstructor
        >>> from tools.risk import PositionSizer
        >>> from tools.execution.core import OrderGenerator
        >>> from tools.core.models import RiskConstraints
        >>>
        >>> pipeline = BacktestPipeline(
        ...     strategy=strategy,
        ...     portfolio_constructor=PortfolioConstructor(),
        ...     position_sizer=PositionSizer(RiskConstraints(...)),
        ...     order_generator=OrderGenerator(min_notional=10.0)
        ... )
        >>>
        >>> orders = pipeline.execute_at(
        ...     timestamp=datetime.now(),
        ...     portfolio=portfolio,
        ...     prices=prices,
        ...     data_provider=data_provider,
        ...     interval='1h',
        ...     lookback_bars=100
        ... )
    """

    def __init__(
        self,
        strategy: Strategy,
        portfolio_constructor: PortfolioConstructor,
        position_sizer: PositionSizer,
        order_generator: OrderGenerator,
    ):
        """
        Initialize trading pipeline.

        Args:
            strategy: Trading strategy
            portfolio_constructor: Converts signals to portfolio weights
            position_sizer: Applies risk constraints to weights
            order_generator: Converts target weights to orders
        """
        self.strategy = strategy
        self.portfolio_constructor = portfolio_constructor
        self.position_sizer = position_sizer
        self.order_generator = order_generator

    def execute_at(
        self,
        timestamp: datetime,
        portfolio: PortfolioManager,
        prices: Dict[str, float],
        data_provider: MarketDataProvider,
        interval: str,
        lookback_bars: int,
    ) -> List[Order]:
        """
        Execute trading pipeline at a single timestamp.

        Pipeline:
            1. Strategy.generate_signals() → StrategyResult
            2. PortfolioConstructor.construct_portfolio() → PortfolioWeights
            3. PositionSizer.apply_constraints() → PortfolioWeights (constrained)
            4. OrderGenerator.generate_orders() → List[Order]

        Args:
            timestamp: Current timestamp
            portfolio: Portfolio state
            prices: Current market prices
            data_provider: Market data provider for strategy
            interval: Data interval
            lookback_bars: Lookback bars for strategy

        Returns:
            List of orders to execute (empty if strategy fails or no signals)
        """
        logger.debug(f"Executing pipeline at {timestamp}")

        # 1. Generate signals using Strategy
        try:
            strategy_result = self.strategy.generate_signals(
                data_provider=data_provider,
                lookback_bars=lookback_bars,
                interval=interval,
            )
        except Exception as e:
            logger.warning(f"Strategy failed at {timestamp}: {e}")
            return []

        if not strategy_result or not strategy_result.signals:
            logger.debug(f"No signals generated at {timestamp}")
            return []

        # 2. Construct portfolio weights (cross-sectional ranking)
        weights = self.portfolio_constructor.construct_portfolio(strategy_result)

        # 3. Apply risk constraints
        capital = portfolio.value(prices)
        constrained_weights = self.position_sizer.apply_constraints(
            weights, prices, capital
        )

        # 4. Generate orders (delta from current positions)
        orders = self.order_generator.generate_orders(
            target_weights=constrained_weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=capital,
        )

        if orders:
            logger.debug(
                f"  Generated {len(orders)} orders "
                f"(capital=${capital:,.2f})"
            )

        return orders
