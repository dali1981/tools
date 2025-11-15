"""
Single-Asset Strategy

Implements a strategy that trades a single asset with dynamic allocation
between cash and the asset based on:
1. Custom indicator-to-weight mapping function
2. Target risk level (via volatility targeting)
3. Asset realized volatility

Supports long, short, and cash positions (weight ∈ [-1, 1]).
"""

from datetime import datetime
from typing import Callable, Union

from tools.core.models import StrategyResult, StrategySignal
from tools.indicators import IndicatorProvider
from tools.market_data import HistoricalMarketDataProvider, LiveMarketDataProvider
from tools.strategies.base import Strategy


class SingleAssetStrategy(Strategy):
    """
    Single-asset strategy with custom signal-to-weight mapping.

    This strategy operates on a single symbol and generates allocation signals
    based on an indicator value transformed by a user-defined signal mapper.

    The strategy's responsibility is ONLY to generate factor signals.
    Weight calculation and risk management are handled downstream by:
    - SingleAssetWeightsCalculator: Applies signal mapper to get raw weights
    - PositionSizer: Applies volatility targeting and risk constraints

    Args:
        symbol: Trading symbol (e.g., "BTCUSDT")
        indicator_provider: Provider for computing technical indicators
        signal_mapper: Optional callable that maps indicator value → raw weight
                      If None, indicator value is used directly as the signal
                      Signature: (indicator_value: float) -> float

    Example:
        >>> # RSI contrarian strategy
        >>> def rsi_contrarian(rsi_value):
        ...     # RSI > 70 → short, RSI < 30 → long
        ...     return (50 - rsi_value) / 50
        >>>
        >>> indicator = RSI(period=14)
        >>> provider = SingleIndicatorProvider(indicator)
        >>> strategy = SingleAssetStrategy(
        ...     symbol="BTCUSDT",
        ...     indicator_provider=provider,
        ...     signal_mapper=rsi_contrarian
        ... )
        >>>
        >>> # Generate signals
        >>> result = strategy.generate_signals(data_provider, lookback_bars=100)
        >>> # result.signals["BTCUSDT"].factor_value is the raw signal
        >>>
        >>> # Convert to weights downstream
        >>> weights_calc = SingleAssetWeightsCalculator()
        >>> weights = weights_calc.construct_portfolio(result)
        >>>
        >>> # Apply volatility targeting
        >>> constraints = RiskConstraints.for_volatility_targeting(target_volatility=0.15)
        >>> sizer = PositionSizer(constraints)
        >>> final_weights = sizer.apply_constraints(weights, prices, capital, vol_estimates)
    """

    def __init__(
        self,
        symbol: str,
        indicator_provider: IndicatorProvider,
        signal_mapper: Callable[[float], float] | None = None,
    ):
        """
        Initialize single-asset strategy.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            indicator_provider: Provider for computing technical indicators
            signal_mapper: Optional function to transform indicator → signal
                          If None, uses identity mapping (indicator value = signal)
        """
        self._symbol = symbol
        self._indicator_provider = indicator_provider
        self._signal_mapper = signal_mapper or (lambda x: x)

    @property
    def symbols(self) -> list[str]:
        """Return the single trading symbol."""
        return [self._symbol]

    def generate_signals(
        self,
        data_provider: Union[LiveMarketDataProvider, HistoricalMarketDataProvider],
        **kwargs
    ) -> StrategyResult:
        """
        Generate strategy signal for the single asset.

        Process:
        1. Fetch historical OHLCV data for the symbol
        2. Compute indicator value via IndicatorProvider
        3. Apply signal mapper (if provided)
        4. Return signal wrapped in StrategyResult

        Args:
            data_provider: Market data provider (Live or Historical)
            **kwargs: Strategy-specific parameters
                     - lookback_bars: Number of bars to fetch (required)
                     - interval: Time interval (default: "1h")
                     - Other params passed to indicator computation

        Returns:
            StrategyResult containing the signal for the single symbol

        Raises:
            RuntimeError: If signal generation fails
            ValueError: If lookback_bars not provided
        """
        # Extract parameters
        lookback_bars = kwargs.get("lookback_bars")
        if lookback_bars is None:
            raise ValueError("lookback_bars is required for single-asset strategy")

        interval = kwargs.get("interval", "1h")

        try:
            # Compute indicator value via provider
            values = self._indicator_provider.get_values(
                symbols=[self._symbol],
                data_provider=data_provider,
                lookback_bars=lookback_bars,
                interval=interval
            )

            indicator_value = values[self._symbol]

            # Apply signal mapper
            signal_value = self._signal_mapper(indicator_value)

            # Wrap in StrategySignal
            signal = StrategySignal(
                symbol=self._symbol,
                factor_value=signal_value,
                timestamp=datetime.now(),
                metadata={
                    "indicator_value": indicator_value,
                    "lookback_bars": lookback_bars,
                    "interval": interval
                }
            )

            return StrategyResult(
                timestamp=datetime.now(),
                signals={self._symbol: signal},
                metadata={
                    "strategy": self.__class__.__name__,
                    "num_symbols": 1
                }
            )

        except Exception as e:
            raise RuntimeError(
                f"Failed to generate signal for {self._symbol}: {e}"
            ) from e

    def get_required_lookback(self) -> int:
        """
        Return the minimum number of bars required for the indicator.

        Returns:
            Minimum lookback period from the indicator provider
        """
        return self._indicator_provider.get_required_lookback()
