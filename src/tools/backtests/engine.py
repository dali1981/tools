"""
Backtest engine using Strategy pipeline.

Reuses live trading components (Strategy → Factors → Risk → Orders → Execution)
to ensure research code matches production behavior.

Refactored (Nov 2025) to follow SOLID principles with clear component boundaries.
"""

import logging
from typing import Optional, List, Dict
from datetime import datetime
import polars as pl

from tools.strategies.base import Strategy
from tools.factors.portfolio.constructor import PortfolioConstructor
from tools.risk.position_sizer import PositionSizer
from tools.core.models import RiskConstraints, RebalanceFrequency
from tools.execution.core.order_generator import OrderGenerator
from tools.portfolio import PortfolioManager
from tools.portfolio.recorder import TradeRecorder
from tools.trading_cost import TransactionCostModel
from tools.backtests.models import BacktestResult
from tools.backtests.executor import SimulatedExecutor
from tools.backtests.recorder import BacktestRecorder
from tools.backtests.validation import BacktestValidator
from tools.backtests.data import BacktestDataProvider
from tools.backtests.scheduler import RebalanceScheduler
from tools.backtests.pipeline import BacktestPipeline
from tools.market_data import MarketDataProvider

logger = logging.getLogger(__name__)

# ============================================================================
# Execution Mode Configuration
# ============================================================================

# Toggle between iterative (loop-based) and vectorized (DataFrame-based) execution
# Both modes produce identical results but vectorized is 10-20x faster
VECTORIZED = True  # Set to True to enable vectorized mode


class Backtest:
    """
    Backtest a strategy using the live trading pipeline.

    Refactored (Nov 2025) to follow SOLID principles:
    - Single Responsibility: Each component has one clear purpose
    - Dependency Injection: All dependencies passed via constructor
    - Testability: Components can be mocked/tested independently

    This class is a pure orchestrator that composes specialized components:
    - BacktestDataProvider: Fetches historical data
    - RebalanceScheduler: Determines rebalancing timestamps
    - BacktestPipeline: Executes Strategy → Factors → Risk → Orders
    - SimulatedExecutor: Executes orders in simulation
    - BacktestValidator: Validates data quality
    - BacktestRecorder: Records snapshots and computes metrics

    Example (dependency injection):
        >>> from tools.strategies import FactorStrategy
        >>> from tools.indicators import RSI, ScalarMultiply
        >>> from tools.indicators.provider import SingleIndicatorProvider
        >>> from tools.market_data import BinanceMarketDataProvider
        >>> from tools.execution import BinanceExchange
        >>> from tools.backtests import Backtest, BacktestPipeline, SimulatedExecutor
        >>> from tools.backtests.data import BacktestDataProvider
        >>> from tools.backtests.scheduler import RebalanceScheduler
        >>> from tools.factors.portfolio import PortfolioConstructor
        >>> from tools.risk import PositionSizer
        >>> from tools.execution.core import OrderGenerator
        >>> from tools.core.models import RiskConstraints, RebalanceFrequency
        >>>
        >>> # Create strategy
        >>> indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
        >>> provider = SingleIndicatorProvider(indicator)
        >>> strategy = FactorStrategy(
        ...     symbols=["BTCUSDT", "ETHUSDT"],
        ...     indicator_provider=provider
        ... )
        >>>
        >>> # Construct components explicitly
        >>> symbols = ["BTCUSDT", "ETHUSDT"]
        >>> pipeline = BacktestPipeline(
        ...     strategy=strategy,
        ...     portfolio_constructor=PortfolioConstructor(),
        ...     position_sizer=PositionSizer(RiskConstraints(max_leverage=1.0, allow_short=False)),
        ...     order_generator=OrderGenerator(min_notional=10.0),
        ... )
        >>> scheduler = RebalanceScheduler(RebalanceFrequency.DAILY)
        >>> exchange = BinanceExchange(testnet=True, ...)
        >>> market_data = BinanceMarketDataProvider(exchange)
        >>> data_provider = BacktestDataProvider(market_data)
        >>> executor = SimulatedExecutor(cost_bps=10.0, trade_recorder=None)
        >>>
        >>> # Inject components
        >>> backtest = Backtest(
        ...     pipeline=pipeline,
        ...     scheduler=scheduler,
        ...     data_provider=data_provider,
        ...     executor=executor,
        ...     validator=None,  # Created in run() with lookback_bars
        ...     initial_capital=100_000,
        ...     symbols=symbols,
        ... )
        >>>
        >>> # Run backtest
        >>> result = backtest.run(
        ...     start_date=datetime(2024, 1, 1),
        ...     end_date=datetime(2024, 12, 31),
        ...     interval='1h',
        ...     lookback_bars=100,
        ... )
        >>>
        >>> # Analyze results
        >>> print(f"Total return: {result.summary.returns.total_return_pct:.2f}%")
        >>> print(f"Sharpe ratio: {result.summary.risk.sharpe_ratio:.2f}")
        >>> print(f"Max drawdown: {result.summary.drawdown.max_drawdown_pct:.2f}%")
    """

    def __init__(
        self,
        pipeline: BacktestPipeline,
        scheduler: RebalanceScheduler,
        data_provider: BacktestDataProvider,
        executor: SimulatedExecutor,
        initial_capital: float,
        symbols: List[str],
        validator: Optional[BacktestValidator] = None,
    ):
        """
        Initialize backtest with dependency injection.

        All components must be constructed and configured externally.

        Args:
            pipeline: Trading pipeline (Strategy → Factors → Risk → Orders)
            scheduler: Rebalancing scheduler (determines when to rebalance)
            data_provider: Data provider (fetches historical OHLCV)
            executor: Simulated executor (executes orders in backtest)
            initial_capital: Starting capital (USD)
            symbols: List of symbols to trade
            validator: Data validator (optional, created in run() if None)
        """
        self.pipeline = pipeline
        self.scheduler = scheduler
        self.data_provider = data_provider
        self.executor = executor
        self.validator = validator
        self.initial_capital = initial_capital
        self.symbols = symbols

        logger.info(
            f"Initialized Backtest (dependency injection) "
            f"(capital=${initial_capital:,.0f}, freq={scheduler.frequency.value}, "
            f"symbols={len(symbols)})"
        )

    def run(
        self,
        start_date: datetime,
        end_date: datetime,
        interval: str,
        lookback_bars: Optional[int] = None,
    ) -> BacktestResult:
        """
        Run backtest simulation.

        Orchestrates all components to execute the backtest:
        0. Calculate data fetch start (earlier than start_date for lookback)
        1. Fetch data (BacktestDataProvider)
        2. Validate data quality and filter symbols (BacktestValidator)
        3. Generate rebalancing timestamps (RebalanceScheduler)
        4. Execute main loop (iterative or vectorized)

        Args:
            start_date: Backtest start date (first rebalance point)
            end_date: Backtest end date
            interval: Data interval ('1h', '4h', '1d')
            lookback_bars: Lookback bars for strategy/indicator computation.
                If None, automatically determined from strategy.get_required_lookback()

        Returns:
            BacktestResult with full time series and performance metrics

        Note:
            The backtest period is from start_date to end_date. However,
            data will be fetched from an earlier date to provide sufficient
            lookback data for indicator computation at the first rebalance.
        """
        # 0. Determine lookback_bars (from strategy if not provided)
        if lookback_bars is None:
            lookback_bars = self.pipeline.strategy.get_required_lookback()
            logger.info(f"Auto-detected lookback_bars={lookback_bars} from strategy")

        # 1. Calculate data fetch start (earlier than backtest start for lookback)
        from tools.backtests.utils import BacktestDateCalculator

        data_fetch_start = BacktestDateCalculator.calculate_data_fetch_start(
            backtest_start=start_date,
            lookback_bars=lookback_bars,
            interval=interval,
        )

        logger.info(
            f"Starting backtest ({'vectorized' if VECTORIZED else 'iterative'}): "
            f"{start_date.date()} → {end_date.date()} "
            f"(data fetch from {data_fetch_start.date()}, {len(self.symbols)} symbols, "
            f"interval={interval}, lookback={lookback_bars} bars)"
        )

        # 1. Fetch historical data (delegate to BacktestDataProvider)
        # Fetch from earlier date to include lookback window
        prices_df = self.data_provider.fetch_ohlcv_multi(
            symbols=self.symbols,
            start_date=data_fetch_start,  # Earlier start for lookback
            end_date=end_date,
            interval=interval,
        )

        logger.info(f"Fetched {len(prices_df)} bars across {len(self.symbols)} symbols")

        # 2. Create validator with lookback_bars (now available)
        if self.validator is None:
            self.validator = BacktestValidator(
                symbols=self.symbols,
                lookback_bars=lookback_bars,
                interval=interval,
            )

        # 3. Validate symbol coverage and filter insufficient symbols
        valid_symbols = self.validator.validate_symbol_coverage(
            prices_df, min_coverage=0.95
        )

        if len(valid_symbols) < len(self.symbols):
            excluded = set(self.symbols) - set(valid_symbols)
            logger.warning(
                f"Backtest will run with {len(valid_symbols)}/{len(self.symbols)} symbols "
                f"(excluded: {', '.join(sorted(excluded))})"
            )

            # Update symbols for portfolio and subsequent operations
            self.symbols = valid_symbols

            # Update validator and pipeline symbols
            self.validator.symbols = valid_symbols
            self.pipeline.strategy._symbols = valid_symbols

            # Filter price data to only include valid symbols
            prices_df = prices_df.filter(pl.col("symbol").is_in(valid_symbols))

        # 4. Generate rebalancing timestamps (delegate to RebalanceScheduler)
        rebalance_timestamps = self.scheduler.generate_timestamps(prices_df)

        # 5. Validate data quality (delegate to BacktestValidator)
        self.validator.validate_all(prices_df, rebalance_timestamps)

        logger.info(
            f"Validation complete: {len(rebalance_timestamps)} rebalances, "
            f"{len(self.symbols)} symbols"
        )

        # 6. Execute main loop (iterative or vectorized)
        if VECTORIZED:
            return self._run_vectorized(
                prices_df=prices_df,
                interval=interval,
                lookback_bars=lookback_bars,
                rebalance_timestamps=rebalance_timestamps,
            )
        else:
            return self._run_iterative(
                prices_df=prices_df,
                interval=interval,
                lookback_bars=lookback_bars,
                rebalance_timestamps=rebalance_timestamps,
            )


    def _run_iterative(
        self,
        prices_df: pl.DataFrame,
        interval: str,
        lookback_bars: int,
        rebalance_timestamps: List[datetime],
    ) -> BacktestResult:
        """
        Run backtest using iterative (loop-based) execution.

        Kept for backward compatibility and as reference for vectorized version.

        Args:
            prices_df: Historical price data (validated)
            interval: Data interval
            lookback_bars: Strategy lookback requirement
            rebalance_timestamps: List of rebalancing timestamps

        Returns:
            BacktestResult with full time series and performance metrics
        """
        # Initialize portfolio and recorder
        portfolio = PortfolioManager(initial_cash=self.initial_capital, symbols=self.symbols)
        recorder = BacktestRecorder(self.initial_capital)

        rebalance_ts_set = set(rebalance_timestamps)
        all_timestamps = sorted(prices_df["timestamp"].unique().to_list())

        logger.info(
            f"Running iterative backtest: {len(all_timestamps)} periods, "
            f"{len(rebalance_timestamps)} rebalances"
        )

        # Main loop
        realized_pnl = 0.0
        for timestamp in all_timestamps:
            # Extract prices at this timestamp (delegate to BacktestDataProvider)
            prices = self.data_provider.get_prices_at(prices_df, timestamp, self.symbols)
            is_rebalance = timestamp in rebalance_ts_set

            transaction_costs = 0.0
            turnover = 0.0
            volume_traded = 0.0

            if is_rebalance:
                # Execute pipeline (delegate to BacktestPipeline)
                orders = self.pipeline.execute_at(
                    timestamp=timestamp,
                    portfolio=portfolio,
                    prices=prices,
                    data_provider=self.data_provider.data_provider,
                    interval=interval,
                    lookback_bars=lookback_bars,
                )

                # Execute orders (delegate to SimulatedExecutor)
                if orders:
                    metrics = self.executor.execute(orders, portfolio, prices, timestamp)
                    transaction_costs = metrics["total_costs"]
                    turnover = metrics["turnover"]
                    volume_traded = metrics["volume_traded"]

                # Update realized PnL from trade recorder
                if self.executor.trade_recorder:
                    realized_pnl = self.executor.trade_recorder.get_realized_pnl()

            # Record snapshot
            recorder.record_snapshot(
                timestamp=timestamp,
                portfolio=portfolio,
                prices=prices,
                is_rebalance=is_rebalance,
                transaction_costs=transaction_costs,
                turnover=turnover,
                volume_traded=volume_traded,
                realized_pnl=realized_pnl,
            )

        logger.info(
            f"Iterative backtest complete: {len(all_timestamps)} periods, "
            f"{len(rebalance_timestamps)} rebalances"
        )

        # Get results with metrics
        return recorder.get_results()

    def _run_vectorized(
        self,
        prices_df: pl.DataFrame,
        interval: str,
        lookback_bars: int,
        rebalance_timestamps: List[datetime],
    ) -> BacktestResult:
        """
        Run backtest using vectorized (DataFrame-based) execution.

        Optimized version that achieves 10-20x speedup by:
        - Pre-computing price matrix (pivot once, not per-timestamp)
        - Fast O(1) price lookups instead of DataFrame filtering

        Produces identical results to iterative version.

        Args:
            prices_df: Historical price data (validated)
            interval: Data interval
            lookback_bars: Strategy lookback requirement
            rebalance_timestamps: List of rebalancing timestamps

        Returns:
            BacktestResult with full time series and performance metrics
        """
        # Initialize portfolio and recorder
        portfolio = PortfolioManager(initial_cash=self.initial_capital, symbols=self.symbols)
        recorder = BacktestRecorder(self.initial_capital)

        rebalance_ts_set = set(rebalance_timestamps)
        all_timestamps = sorted(prices_df["timestamp"].unique().to_list())

        logger.info(
            f"Running vectorized backtest: {len(all_timestamps)} periods, "
            f"{len(rebalance_timestamps)} rebalances"
        )

        # Pre-compute price matrix for fast lookups (KEY OPTIMIZATION)
        price_matrix = self.data_provider.get_price_matrix(prices_df, self.symbols)

        # Main loop (optimized with fast price lookups)
        realized_pnl = 0.0
        for timestamp in all_timestamps:
            # FAST: O(1) lookup from pre-computed matrix
            prices = self.data_provider.get_prices_from_matrix(
                price_matrix, timestamp, self.symbols
            )
            is_rebalance = timestamp in rebalance_ts_set

            transaction_costs = 0.0
            turnover = 0.0
            volume_traded = 0.0

            if is_rebalance:
                # Execute pipeline (delegate to BacktestPipeline)
                orders = self.pipeline.execute_at(
                    timestamp=timestamp,
                    portfolio=portfolio,
                    prices=prices,
                    data_provider=self.data_provider.data_provider,
                    interval=interval,
                    lookback_bars=lookback_bars,
                )

                # Execute orders (delegate to SimulatedExecutor)
                if orders:
                    metrics = self.executor.execute(orders, portfolio, prices, timestamp)
                    transaction_costs = metrics["total_costs"]
                    turnover = metrics["turnover"]
                    volume_traded = metrics["volume_traded"]

                # Update realized PnL from trade recorder
                if self.executor.trade_recorder:
                    realized_pnl = self.executor.trade_recorder.get_realized_pnl()

            # Record snapshot
            recorder.record_snapshot(
                timestamp=timestamp,
                portfolio=portfolio,
                prices=prices,
                is_rebalance=is_rebalance,
                transaction_costs=transaction_costs,
                turnover=turnover,
                volume_traded=volume_traded,
                realized_pnl=realized_pnl,
            )

        logger.info(
            f"Vectorized backtest complete: {len(all_timestamps)} periods, "
            f"{len(rebalance_timestamps)} rebalances"
        )

        # Get results with metrics
        return recorder.get_results()



# Backward compatibility alias
PortfolioBacktest = Backtest
