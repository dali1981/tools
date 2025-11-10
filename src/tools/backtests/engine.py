"""
Backtest engine using Strategy pipeline.

Reuses live trading components (Strategy → Factors → Risk → Orders → Execution)
to ensure research code matches production behavior.
"""

import logging
from typing import Optional, List, Dict
from datetime import datetime, timedelta
import polars as pl

from tools.strategies.base import Strategy
from tools.factors.portfolio.constructor import PortfolioConstructor
from tools.risk.position_sizer import PositionSizer
from tools.core.models import RiskConstraints, RebalanceFrequency
from tools.execution.core.order_generator import OrderGenerator
from tools.portfolio import PortfolioManager
from tools.portfolio.recorder import TradeRecorder
from tools.trading_cost import TransactionCostModel, ConstantSpread
from tools.backtests.models import BacktestResult
from tools.backtests.executor import SimulatedExecutor
from tools.backtests.recorder import BacktestRecorder
from tools.market_data import MarketDataProvider

logger = logging.getLogger(__name__)


class Backtest:
    """
    Backtest a strategy using the live trading pipeline.

    Simulates trading by running the complete Strategy → Factors → Risk → Orders
    pipeline at each rebalancing point, ensuring research results match production.

    Args:
        strategy: Trading strategy to backtest
        risk_constraints: Risk management constraints
        rebalancing_freq: Rebalancing frequency (RebalanceFrequency enum)
        cost_model: Transaction cost model (default: 10 bps constant spread)
        initial_capital: Starting portfolio value
        min_notional: Minimum order size (USD)
        record_trades: Whether to record trades to database

    Example:
        >>> from tools.strategies import FactorStrategy
        >>> from tools.indicators import RSI, ScalarMultiply
        >>> from tools.indicators.provider import SingleIndicatorProvider
        >>> from tools.market_data import BinanceMarketDataProvider
        >>> from tools.execution import BinanceExchange
        >>> from tools.backtests import Backtest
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
        >>> # Create backtest
        >>> backtest = Backtest(
        ...     strategy=strategy,
        ...     risk_constraints=RiskConstraints(max_leverage=1.0, allow_short=False),
        ...     rebalancing_freq=RebalanceFrequency.DAILY,
        ...     initial_capital=100_000,
        ... )
        >>>
        >>> # Run backtest
        >>> exchange = BinanceExchange(testnet=True, ...)
        >>> data_provider = BinanceMarketDataProvider(exchange)
        >>> result = backtest.run(
        ...     data_provider=data_provider,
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
        strategy: Strategy,
        risk_constraints: RiskConstraints,
        rebalancing_freq: RebalanceFrequency = RebalanceFrequency.DAILY,
        cost_model: Optional[TransactionCostModel] = None,
        initial_capital: float = 100_000.0,
        min_notional: float = 10.0,
        record_trades: bool = False,
    ):
        """
        Initialize backtest engine.

        Args:
            strategy: Trading strategy
            risk_constraints: Risk constraints (leverage, shorts, position limits)
            rebalancing_freq: Rebalancing frequency (RebalanceFrequency enum)
            cost_model: Transaction cost model (default: 10 bps constant spread)
            initial_capital: Starting capital
            min_notional: Minimum order size (USD)
            record_trades: Whether to record trades to database
        """
        self.strategy = strategy
        self.risk_constraints = risk_constraints
        self.rebalancing_freq = rebalancing_freq
        self.initial_capital = initial_capital
        self.min_notional = min_notional

        # Extract cost_bps from cost_model (default: 10 bps)
        if cost_model is not None:
            # For now, assume constant spread model
            # TODO: Support more complex cost models by averaging or extracting representative bps
            cost_bps = 10.0  # Fallback default
            if hasattr(cost_model, 'spread') and cost_model.spread is not None:
                if hasattr(cost_model.spread, 'spread_bps'):
                    cost_bps = cost_model.spread.spread_bps
        else:
            cost_bps = 10.0  # Default constant cost

        # Components (dependency injection)
        self.portfolio_constructor = PortfolioConstructor()
        self.position_sizer = PositionSizer(risk_constraints)
        self.order_generator = OrderGenerator(min_notional=min_notional)

        # Trade recorder (optional)
        trade_recorder = TradeRecorder(db_path=":memory:") if record_trades else None
        self.executor = SimulatedExecutor(cost_bps=cost_bps, trade_recorder=trade_recorder)

        logger.info(
            f"Initialized Backtest "
            f"(capital=${initial_capital:,.0f}, freq={rebalancing_freq.value}, "
            f"symbols={len(strategy.symbols)})"
        )

    def run(
        self,
        data_provider: MarketDataProvider,
        start_date: datetime,
        end_date: datetime,
        interval: str,
        lookback_bars: int,
    ) -> BacktestResult:
        """
        Run backtest simulation.

        Args:
            data_provider: Market data provider
            start_date: Start date
            end_date: End date
            interval: Data interval ('1h', '4h', '1d')
            lookback_bars: Lookback bars for strategy

        Returns:
            BacktestResult with full time series and performance metrics
        """
        symbols = self.strategy.symbols

        logger.info(
            f"Starting backtest: {start_date.date()} → {end_date.date()} "
            f"({len(symbols)} symbols, interval={interval})"
        )

        # Fetch historical data
        logger.info(f"Fetching historical data for {len(symbols)} symbols...")
        prices_df = self._fetch_data(data_provider, symbols, start_date, end_date, interval)

        if prices_df.is_empty():
            raise ValueError(
                f"No data returned for symbols={symbols}, "
                f"interval={interval}, dates={start_date} to {end_date}"
            )

        logger.info(f"Fetched {len(prices_df)} bars across {len(symbols)} symbols")

        # Validate data quality and filter symbols with incomplete data
        valid_symbols = self._validate_data(prices_df, symbols, min_coverage=0.95)

        if len(valid_symbols) < len(symbols):
            excluded = set(symbols) - set(valid_symbols)
            logger.warning(
                f"Backtest will run with {len(valid_symbols)}/{len(symbols)} symbols "
                f"(excluded: {', '.join(sorted(excluded))})"
            )

            if not valid_symbols:
                raise ValueError(
                    "No symbols passed data quality validation. "
                    "All symbols have incomplete data coverage."
                )

            # Update symbols for portfolio and subsequent operations
            symbols = valid_symbols

            # Update strategy symbols to match validated set
            # Note: Modifying strategy state, but necessary for rebalancing logic
            self.strategy._symbols = valid_symbols

            # Filter price data to only include valid symbols
            prices_df = prices_df.filter(pl.col("symbol").is_in(valid_symbols))

        # Initialize portfolio and recorder with validated symbols
        portfolio = PortfolioManager(initial_cash=self.initial_capital, symbols=symbols)
        recorder = BacktestRecorder(self.initial_capital)

        # Get rebalancing timestamps
        rebalance_timestamps = set(self._get_rebalance_timestamps(prices_df))
        all_timestamps = sorted(prices_df["timestamp"].unique().to_list())

        logger.info(
            f"Running backtest: {len(all_timestamps)} periods, {len(rebalance_timestamps)} rebalances"
        )

        # Main loop (CLEAN!)
        realized_pnl = 0.0
        for timestamp in all_timestamps:
            prices = self._get_prices(prices_df, timestamp, symbols)
            is_rebalance = timestamp in rebalance_timestamps

            transaction_costs = 0.0
            turnover = 0.0
            volume_traded = 0.0

            if is_rebalance:
                metrics = self._rebalance(
                    portfolio, prices, data_provider, timestamp, interval, lookback_bars
                )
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

        logger.info(f"Backtest complete: {len(all_timestamps)} periods, {len(rebalance_timestamps)} rebalances")

        # Get results with metrics
        return recorder.get_results()

    def _rebalance(
        self,
        portfolio: PortfolioManager,
        prices: Dict[str, float],
        data_provider: MarketDataProvider,
        timestamp: datetime,
        interval: str,
        lookback_bars: int,
    ) -> Dict:
        """
        Rebalancing logic: Strategy → Factors → Risk → Orders → Execute.

        Args:
            portfolio: Portfolio state
            prices: Current market prices
            data_provider: Market data provider
            timestamp: Current timestamp
            interval: Data interval
            lookback_bars: Lookback bars for strategy

        Returns:
            Dict with execution metrics
        """
        logger.debug(f"Rebalancing at {timestamp}")

        # 1. Generate signals using Strategy
        try:
            strategy_result = self.strategy.generate_signals(
                data_provider=data_provider,
                lookback_bars=lookback_bars,
                interval=interval,
            )
        except Exception as e:
            logger.warning(f"Strategy failed at {timestamp}: {e}")
            return {"total_costs": 0.0, "turnover": 0.0, "volume_traded": 0.0}

        if not strategy_result or not strategy_result.signals:
            return {"total_costs": 0.0, "turnover": 0.0, "volume_traded": 0.0}

        # 2. Construct portfolio weights (cross-sectional ranking)
        weights = self.portfolio_constructor.construct_portfolio(strategy_result)

        # 3. Apply risk constraints
        capital = portfolio.value(prices)
        constrained_weights = self.position_sizer.apply_constraints(weights, prices, capital)

        # 4. Generate orders (delta from current positions)
        orders = self.order_generator.generate_orders(
            target_weights=constrained_weights,
            portfolio=portfolio,
            prices=prices,
            total_capital=capital,
        )

        # 5. Execute orders (simulated)
        if orders:
            metrics = self.executor.execute(orders, portfolio, prices, timestamp)
            logger.debug(
                f"  Executed {len(orders)} orders "
                f"(costs=${metrics['total_costs']:.2f}, turnover={metrics['turnover']:.2%})"
            )
            return metrics

        return {"total_costs": 0.0, "turnover": 0.0, "volume_traded": 0.0}

    def _fetch_data(
        self,
        data_provider: MarketDataProvider,
        symbols: List[str],
        start_date: datetime,
        end_date: datetime,
        interval: str,
    ) -> pl.DataFrame:
        """
        Fetch OHLCV data for multiple symbols.

        Note: MarketDataProvider.get_ohlcv() only supports (symbol, interval, limit).
        We fetch with large limit and filter by date range afterward.
        """
        # Calculate required bars for date range
        # Rough estimate: 1h = 24 bars/day, 5m = 288 bars/day, 1d = 1 bar/day
        days = (end_date - start_date).days + 1
        interval_bars_per_day = {
            "1m": 1440,
            "5m": 288,
            "15m": 96,
            "1h": 24,
            "4h": 6,
            "1d": 1,
        }
        bars_per_day = interval_bars_per_day.get(interval.lower(), 24)
        limit = max(days * bars_per_day, 1000)  # At least 1000 bars

        dfs = []

        for symbol in symbols:
            try:
                df = data_provider.get_ohlcv(
                    symbol=symbol,
                    interval=interval,
                    limit=limit,
                )

                if df is not None and not df.is_empty():
                    # Filter by date range
                    df = df.filter(
                        (pl.col("timestamp") >= start_date) &
                        (pl.col("timestamp") <= end_date)
                    )

                    if "symbol" not in df.columns:
                        df = df.with_columns(pl.lit(symbol).alias("symbol"))

                    if not df.is_empty():
                        dfs.append(df)

            except Exception as e:
                logger.error(f"Failed to fetch data for {symbol}: {e}")

        return pl.concat(dfs, how="vertical") if dfs else pl.DataFrame()

    def _validate_data(
        self,
        prices_df: pl.DataFrame,
        symbols: List[str],
        min_coverage: float = 0.95,
    ) -> List[str]:
        """
        Validate data quality and filter symbols with incomplete data.

        Args:
            prices_df: Historical price data
            symbols: List of symbols to validate
            min_coverage: Minimum data coverage required (0.0 to 1.0)

        Returns:
            List of symbols with sufficient data coverage
        """
        if prices_df.is_empty():
            return []

        # Get total number of timestamps
        total_timestamps = prices_df["timestamp"].n_unique()

        valid_symbols = []
        excluded_symbols = []

        for symbol in symbols:
            symbol_df = prices_df.filter(pl.col("symbol") == symbol)
            symbol_timestamps = len(symbol_df)

            coverage = symbol_timestamps / total_timestamps if total_timestamps > 0 else 0.0

            if coverage >= min_coverage:
                valid_symbols.append(symbol)
            else:
                excluded_symbols.append((symbol, coverage))
                logger.warning(
                    f"Excluding {symbol}: {coverage:.1%} data coverage "
                    f"({symbol_timestamps}/{total_timestamps} bars)"
                )

        if excluded_symbols:
            logger.info(
                f"Data validation: {len(valid_symbols)}/{len(symbols)} symbols passed "
                f"(min coverage: {min_coverage:.0%})"
            )

        return valid_symbols

    def _get_rebalance_timestamps(self, prices_df: pl.DataFrame) -> List[datetime]:
        """
        Determine rebalancing timestamps based on frequency.

        Args:
            prices_df: DataFrame with timestamp column

        Returns:
            List of timestamps where rebalancing should occur
        """
        all_timestamps = sorted(prices_df["timestamp"].unique().to_list())

        if not all_timestamps:
            return []

        # Use enum's to_timedelta() method to get frequency interval
        freq_delta = self.rebalancing_freq.to_timedelta()

        rebalance_timestamps = []
        last_rebalance = all_timestamps[0]
        rebalance_timestamps.append(last_rebalance)

        for ts in all_timestamps[1:]:
            if (ts - last_rebalance) >= freq_delta:
                rebalance_timestamps.append(ts)
                last_rebalance = ts

        return rebalance_timestamps

    def _get_prices(
        self,
        prices_df: pl.DataFrame,
        timestamp: datetime,
        symbols: List[str],
    ) -> Dict[str, float]:
        """Extract close prices for all symbols at given timestamp."""
        df_at_ts = prices_df.filter(pl.col("timestamp") == timestamp)

        prices = {}
        for symbol in symbols:
            symbol_df = df_at_ts.filter(pl.col("symbol") == symbol)

            if not symbol_df.is_empty():
                prices[symbol] = float(symbol_df["close"][0])
            else:
                logger.warning(f"Missing price for {symbol} at {timestamp}")
                prices[symbol] = 0.0

        return prices


# Backward compatibility alias
PortfolioBacktest = Backtest
