"""
Multi-Strategy Ensemble

Combines multiple strategies (single-asset or multi-asset) into a unified portfolio.
Supports four combination modes:
1. EqualCapital: Divide capital equally across strategies
2. WeightedCapital: User-specified allocation percentages
3. SeparateAccounts: Independent portfolios (analysis only)
4. SignalAggregation: Combine signals before weight generation
"""

import logging
from datetime import datetime
from enum import Enum
from typing import Union

import numpy as np

from tools.core.models import PortfolioWeights, StrategyResult, StrategySignal
from tools.market_data import HistoricalMarketDataProvider, LiveMarketDataProvider
from tools.strategies.base import Strategy

logger = logging.getLogger(__name__)


class EnsembleMode(str, Enum):
    """Modes for combining multiple strategies."""

    EQUAL_CAPITAL = "equal_capital"
    """Divide capital equally: each strategy gets 1/N of total capital"""

    WEIGHTED_CAPITAL = "weighted_capital"
    """User-specified allocation: strategies weighted by allocation percentages"""

    SEPARATE_ACCOUNTS = "separate_accounts"
    """Independent portfolios: run separately, combine for analysis only"""

    SIGNAL_AGGREGATION = "signal_aggregation"
    """Combine signals first: average signals before generating weights"""


class MultiStrategyEnsemble(Strategy):
    """
    Ensemble of multiple strategies with configurable combination modes.

    This meta-strategy combines outputs from multiple underlying strategies
    into a unified portfolio. It can handle both single-asset and multi-asset
    strategies, and supports four different combination modes.

    Args:
        strategies: List of Strategy instances to combine
        mode: Combination mode (default: EQUAL_CAPITAL)
        allocation_weights: Required for WEIGHTED_CAPITAL mode
                           List of weights (must sum to 1.0)
                           Length must match len(strategies)

    Example:
        >>> # Equal capital allocation
        >>> ensemble = MultiStrategyEnsemble(
        ...     strategies=[btc_strategy, eth_strategy, sol_strategy],
        ...     mode=EnsembleMode.EQUAL_CAPITAL
        ... )
        >>>
        >>> # Weighted allocation
        >>> ensemble = MultiStrategyEnsemble(
        ...     strategies=[btc_strategy, eth_strategy, sol_strategy],
        ...     mode=EnsembleMode.WEIGHTED_CAPITAL,
        ...     allocation_weights=[0.5, 0.3, 0.2]
        ... )
        >>>
        >>> # Generate combined signals
        >>> result = ensemble.generate_signals(data_provider, lookback_bars=100)
    """

    def __init__(
        self,
        strategies: list[Strategy],
        mode: EnsembleMode = EnsembleMode.EQUAL_CAPITAL,
        allocation_weights: list[float] | None = None,
    ):
        """
        Initialize multi-strategy ensemble.

        Args:
            strategies: List of Strategy instances (must be non-empty)
            mode: Combination mode
            allocation_weights: Required for WEIGHTED_CAPITAL mode
                               Must sum to 1.0 (within tolerance)

        Raises:
            ValueError: If strategies is empty
            ValueError: If WEIGHTED_CAPITAL mode but no weights provided
            ValueError: If weights don't sum to 1.0
            ValueError: If weights length doesn't match strategies length
        """
        if not strategies:
            raise ValueError("Must provide at least one strategy")

        self._strategies = strategies
        self._mode = mode
        self._allocation_weights = allocation_weights

        # Validate weighted mode
        if mode == EnsembleMode.WEIGHTED_CAPITAL:
            if allocation_weights is None:
                raise ValueError(
                    "allocation_weights required for WEIGHTED_CAPITAL mode"
                )
            if len(allocation_weights) != len(strategies):
                raise ValueError(
                    f"allocation_weights length ({len(allocation_weights)}) "
                    f"must match strategies length ({len(strategies)})"
                )
            weight_sum = sum(allocation_weights)
            if not np.isclose(weight_sum, 1.0, atol=1e-6):
                raise ValueError(
                    f"allocation_weights must sum to 1.0, got {weight_sum:.6f}"
                )

        # Collect all unique symbols across strategies
        self._all_symbols = self._collect_all_symbols()

    def _collect_all_symbols(self) -> list[str]:
        """Collect unique symbols across all strategies."""
        symbols_set = set()
        for strategy in self._strategies:
            symbols_set.update(strategy.symbols)
        return sorted(symbols_set)

    @property
    def symbols(self) -> list[str]:
        """Return all unique symbols across all strategies."""
        return self._all_symbols

    def generate_signals(
        self,
        data_provider: Union[LiveMarketDataProvider, HistoricalMarketDataProvider],
        **kwargs
    ) -> StrategyResult:
        """
        Generate combined signals from all strategies.

        Behavior depends on mode:

        EQUAL_CAPITAL / WEIGHTED_CAPITAL:
        - Generate signals from each strategy
        - Scale signals by allocation weight
        - Combine into single StrategyResult

        SEPARATE_ACCOUNTS:
        - Generate signals from each strategy
        - Return as-is (downstream must handle multiple portfolios)

        SIGNAL_AGGREGATION:
        - Generate signals from each strategy
        - Average overlapping signals (same symbol)
        - Return combined StrategyResult

        Args:
            data_provider: Market data provider
            **kwargs: Passed to each strategy's generate_signals()

        Returns:
            StrategyResult with combined signals

        Raises:
            RuntimeError: If any strategy fails to generate signals
        """
        # Generate signals from all strategies
        strategy_results = []
        for i, strategy in enumerate(self._strategies):
            try:
                result = strategy.generate_signals(data_provider, **kwargs)
                strategy_results.append(result)
            except Exception as e:
                raise RuntimeError(
                    f"Strategy {i} ({strategy.__class__.__name__}) failed: {e}"
                ) from e

        # Combine based on mode
        if self._mode == EnsembleMode.EQUAL_CAPITAL:
            return self._combine_equal_capital(strategy_results)
        elif self._mode == EnsembleMode.WEIGHTED_CAPITAL:
            return self._combine_weighted_capital(strategy_results)
        elif self._mode == EnsembleMode.SEPARATE_ACCOUNTS:
            return self._combine_separate_accounts(strategy_results)
        elif self._mode == EnsembleMode.SIGNAL_AGGREGATION:
            return self._combine_signal_aggregation(strategy_results)
        else:
            raise ValueError(f"Unknown ensemble mode: {self._mode}")

    def _combine_equal_capital(
        self, strategy_results: list[StrategyResult]
    ) -> StrategyResult:
        """
        Combine signals with equal capital allocation.

        Each strategy's signals are scaled by 1/N.

        Args:
            strategy_results: List of StrategyResult from each strategy

        Returns:
            Combined StrategyResult with scaled signals
        """
        n = len(strategy_results)
        weight_per_strategy = 1.0 / n

        combined_signals = {}
        for result in strategy_results:
            for symbol, signal in result.signals.items():
                # Scale signal by allocation weight
                scaled_signal = StrategySignal(
                    symbol=signal.symbol,
                    factor_value=signal.factor_value * weight_per_strategy,
                    timestamp=signal.timestamp,
                    metadata={
                        **(signal.metadata or {}),
                        "ensemble_weight": weight_per_strategy,
                        "original_signal": signal.factor_value
                    }
                )
                combined_signals[symbol] = scaled_signal

        return StrategyResult(
            timestamp=datetime.now(),
            signals=combined_signals
        )

    def _combine_weighted_capital(
        self, strategy_results: list[StrategyResult]
    ) -> StrategyResult:
        """
        Combine signals with user-specified allocation weights.

        Each strategy's signals are scaled by their allocation weight.

        Args:
            strategy_results: List of StrategyResult from each strategy

        Returns:
            Combined StrategyResult with weighted signals
        """
        combined_signals = {}
        for i, result in enumerate(strategy_results):
            weight = self._allocation_weights[i]
            for symbol, signal in result.signals.items():
                # Scale signal by allocation weight
                scaled_signal = StrategySignal(
                    symbol=signal.symbol,
                    factor_value=signal.factor_value * weight,
                    timestamp=signal.timestamp,
                    metadata={
                        **(signal.metadata or {}),
                        "ensemble_weight": weight,
                        "original_signal": signal.factor_value
                    }
                )
                combined_signals[symbol] = scaled_signal

        return StrategyResult(
            timestamp=datetime.now(),
            signals=combined_signals
        )

    def _combine_separate_accounts(
        self, strategy_results: list[StrategyResult]
    ) -> StrategyResult:
        """
        Combine signals for separate accounts (no scaling).

        Signals are returned as-is. Downstream analysis can handle
        multiple independent portfolios.

        Args:
            strategy_results: List of StrategyResult from each strategy

        Returns:
            Combined StrategyResult with all signals unmodified
        """
        combined_signals = {}
        for i, result in enumerate(strategy_results):
            for symbol, signal in result.signals.items():
                # No scaling, just add metadata
                combined_signal = StrategySignal(
                    symbol=signal.symbol,
                    factor_value=signal.factor_value,
                    timestamp=signal.timestamp,
                    metadata={
                        **(signal.metadata or {}),
                        "strategy_index": i,
                        "separate_account": True
                    }
                )
                combined_signals[symbol] = combined_signal

        return StrategyResult(
            timestamp=datetime.now(),
            signals=combined_signals
        )

    def _combine_signal_aggregation(
        self, strategy_results: list[StrategyResult]
    ) -> StrategyResult:
        """
        Combine signals via averaging (for overlapping symbols).

        For symbols present in multiple strategies:
        - Average their signal values
        - Include metadata about number of strategies

        For symbols present in only one strategy:
        - Use signal as-is

        Args:
            strategy_results: List of StrategyResult from each strategy

        Returns:
            Combined StrategyResult with averaged signals
        """
        # Collect signals by symbol
        signals_by_symbol: dict[str, list[float]] = {}
        metadata_by_symbol: dict[str, list[dict]] = {}

        for result in strategy_results:
            for symbol, signal in result.signals.items():
                if symbol not in signals_by_symbol:
                    signals_by_symbol[symbol] = []
                    metadata_by_symbol[symbol] = []

                signals_by_symbol[symbol].append(signal.factor_value)
                metadata_by_symbol[symbol].append(signal.metadata or {})

        # Average signals for each symbol
        combined_signals = {}
        for symbol, signal_values in signals_by_symbol.items():
            avg_signal = np.mean(signal_values)

            # Aggregate metadata
            aggregated_metadata = {
                "num_strategies": len(signal_values),
                "signal_values": signal_values,
                "signal_std": float(np.std(signal_values)),
                "signal_min": float(np.min(signal_values)),
                "signal_max": float(np.max(signal_values))
            }

            combined_signal = StrategySignal(
                symbol=symbol,
                factor_value=avg_signal,
                timestamp=datetime.now(),
                metadata=aggregated_metadata
            )
            combined_signals[symbol] = combined_signal

        return StrategyResult(
            timestamp=datetime.now(),
            signals=combined_signals
        )

    def get_required_lookback(self) -> int:
        """
        Return the maximum lookback required across all strategies.

        Returns:
            Maximum lookback period from all strategies
        """
        return max(strategy.get_required_lookback() for strategy in self._strategies)
