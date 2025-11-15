"""
Trading pipeline executor for backtests.

Executes the Strategy → Factors → Risk → Orders pipeline at a single timestamp.

Supports two pipeline types:
1. Equity: Strategy → Factors → Risk → Orders
2. Options: Strategy → Signals (spreads)

Single Responsibility: Execute trading pipeline for one rebalancing event.
"""

import logging
from typing import List, Dict, Union, Optional, Any, TYPE_CHECKING
from datetime import datetime

from tools.strategies.base import Strategy
from tools.factors.portfolio.constructor import PortfolioConstructor
from tools.risk.position_sizer import PositionSizer
from tools.risk.volatility_estimator import VolatilityEstimates
from tools.execution.core.order_generator import OrderGenerator
from tools.portfolio import PortfolioManager
from tools.core.models import Order

if TYPE_CHECKING:
    from tools.market_data import LiveMarketDataProvider, HistoricalMarketDataProvider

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
        data_provider: Union["LiveMarketDataProvider", "HistoricalMarketDataProvider"],
        interval: str,
        lookback_bars: int,
        # Options-specific parameters (optional)
        option_prices: Optional[Dict[str, float]] = None,
        option_greeks: Optional[Dict[str, "Greeks"]] = None,
        option_chain_provider: Optional[Any] = None,
        # Risk management parameters
        volatility_estimates: Optional[VolatilityEstimates] = None,
    ) -> Union[List[Order], List["Signal"]]:
        """
        Execute trading pipeline at a single timestamp.

        Supports two pipeline types:

        Equity Pipeline:
            1. Strategy.generate_signals() → StrategyResult
            2. PortfolioConstructor.construct_portfolio() → PortfolioWeights
            3. PositionSizer.apply_constraints() → PortfolioWeights (constrained)
            4. OrderGenerator.generate_orders() → List[Order]

        Options Pipeline:
            1. OptionsStrategy.generate_signals() → List[Signal]
            2. Return signals directly (no weight construction)

        Args:
            timestamp: Current timestamp
            portfolio: Portfolio state
            prices: Current market prices (equity)
            data_provider: Market data provider for strategy
            interval: Data interval
            lookback_bars: Lookback bars for strategy
            option_prices: Current option prices (for options strategies)
            option_greeks: Current Greeks (for options strategies)
            option_chain_provider: Option chain provider (for options strategies)
            volatility_estimates: Pre-computed volatility estimates (optional, for risk management)

        Returns:
            List[Order] for equity strategies, List[Signal] for options strategies
        """
        logger.debug(f"Executing pipeline at {timestamp}")

        # Check if this is an options strategy
        is_options_strategy = hasattr(self.strategy, 'is_options_strategy') and \
                             self.strategy.is_options_strategy

        if is_options_strategy:
            # Options pipeline path
            return self._execute_options_pipeline(
                timestamp=timestamp,
                portfolio=portfolio,
                data_provider=data_provider,
                option_chain_provider=option_chain_provider,
                option_prices=option_prices or {},
                option_greeks=option_greeks or {},
                lookback_bars=lookback_bars,
            )
        else:
            # Equity pipeline path (existing logic)
            return self._execute_equity_pipeline(
                timestamp=timestamp,
                portfolio=portfolio,
                prices=prices,
                data_provider=data_provider,
                interval=interval,
                lookback_bars=lookback_bars,
                volatility_estimates=volatility_estimates,
            )

    def _execute_equity_pipeline(
        self,
        timestamp: datetime,
        portfolio: PortfolioManager,
        prices: Dict[str, float],
        data_provider: Union["LiveMarketDataProvider", "HistoricalMarketDataProvider"],
        interval: str,
        lookback_bars: int,
        volatility_estimates: Optional[VolatilityEstimates] = None,
    ) -> List[Order]:
        """
        Execute equity factor strategy pipeline.

        Pipeline:
            Strategy → Signals → Weights → Risk → Orders
        """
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

        # 3. Apply risk constraints (with optional volatility targeting)
        capital = portfolio.value(prices)
        constrained_weights = self.position_sizer.apply_constraints(
            weights, prices, capital, volatility_estimates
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

    def _execute_options_pipeline(
        self,
        timestamp: datetime,
        portfolio: PortfolioManager,
        data_provider: Union["LiveMarketDataProvider", "HistoricalMarketDataProvider"],
        option_chain_provider: Optional[Any],
        option_prices: Dict[str, float],
        option_greeks: Dict[str, "Greeks"],
        lookback_bars: int,
    ) -> List["Signal"]:
        """
        Execute options strategy pipeline.

        Pipeline:
            OptionsStrategy → Signals (multi-leg spreads)

        Returns signals directly - no weight construction needed.
        """
        # Calculate portfolio Greeks for risk management
        portfolio_greeks_val = portfolio.portfolio_greeks(option_greeks)

        # Generate signals using OptionsStrategy
        try:
            signals = self.strategy.generate_signals(
                data_provider=data_provider,
                option_chain_provider=option_chain_provider,
                current_greeks=option_greeks,
                portfolio_greeks=portfolio_greeks_val,
                timestamp=timestamp,
                lookback_bars=lookback_bars,
            )
        except Exception as e:
            logger.warning(f"Options strategy failed at {timestamp}: {e}")
            return []

        if signals:
            logger.debug(
                f"  Generated {len(signals)} option signals at {timestamp}"
            )

        return signals
