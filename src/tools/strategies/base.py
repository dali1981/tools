"""
Base Strategy Interface

Defines the contract that all trading strategies must follow.
"""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Union

from tools.core.models import StrategyResult

if TYPE_CHECKING:
    from tools.market_data import LiveMarketDataProvider, HistoricalMarketDataProvider


class Strategy(ABC):
    """
    Abstract base class for trading strategies.

    A strategy's responsibility is to:
    1. Receive market data from a MarketDataProvider (Live or Historical)
    2. Compute factor values for each symbol
    3. Return factor values as StrategyResult

    A strategy does NOT:
    - Generate weights (that's the factors module)
    - Apply risk constraints (that's the risk module)
    - Execute orders (that's the execution module)

    UPDATED: Now accepts Union[LiveMarketDataProvider, HistoricalMarketDataProvider]
    to support both live trading and backtesting.

    Example:
        >>> class MyStrategy(Strategy):
        ...     def __init__(self, symbols, my_params):
        ...         self.symbols = symbols
        ...         self.my_params = my_params
        ...
        ...     def generate_signals(self, data_provider, **kwargs):
        ...         # Fetch data (works with both Live and Historical providers)
        ...         df = data_provider.get_ohlcv_multi(self.symbols, ...)
        ...         # Compute factors
        ...         factors = self._compute_my_factor(df)
        ...         # Return signals
        ...         return self._build_result(factors)
    """

    @abstractmethod
    def generate_signals(
        self,
        data_provider: Union["LiveMarketDataProvider", "HistoricalMarketDataProvider"],
        **kwargs
    ) -> StrategyResult:
        """
        Generate strategy signals (factor values) for all symbols.

        This is the primary interface method. All strategies must implement this.

        Args:
            data_provider: Either LiveMarketDataProvider or HistoricalMarketDataProvider
                          Live: fetches recent bars via limit (for live trading)
                          Historical: wrapper provides compatibility via BacktestDataProvider
            **kwargs: Strategy-specific parameters (e.g., lookback_bars, interval)

        Returns:
            StrategyResult containing factor values for each symbol

        Raises:
            RuntimeError: If signal generation fails
        """
        pass

    @property
    @abstractmethod
    def symbols(self) -> list[str]:
        """
        Return the list of symbols this strategy trades.

        Returns:
            List of trading symbols (e.g., ["BTCUSDT", "ETHUSDT"])
        """
        pass

    @abstractmethod
    def get_required_lookback(self) -> int:
        """
        Return the minimum number of bars required for this strategy.

        This is used by Backtest to determine how much historical data to fetch
        and validate data sufficiency before execution.

        Returns:
            Minimum number of bars required (e.g., 100 for a 100-period indicator)

        Example:
            >>> strategy = FactorStrategy(symbols, indicator_provider)
            >>> strategy.get_required_lookback()
            100  # If using 100-period RSI
        """
        pass