"""
Base class for options trading strategies.

Provides abstract interface for options strategies that generate multi-leg
spread signals and manage position lifecycles.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from datetime import datetime

from tools.options.models import Signal, Position, Greeks


class OptionsStrategy(ABC):
    """
    Abstract base class for options trading strategies.

    Options strategies differ from equity strategies in several ways:
    - Generate multi-leg spread signals (not scalar factors)
    - Manage position lifecycles (entry, exit, adjustment)
    - Track Greeks for risk management
    - Handle expiration dates

    Subclasses must implement:
    - generate_signals(): Create new spread signals
    - should_exit_position(): Determine when to close positions

    Example:
        >>> class MyCalendarSpread(OptionsStrategy):
        ...     def generate_signals(self, ...):
        ...         # Build calendar spread signals
        ...         return signals
        ...
        ...     def should_exit_position(self, position, ...):
        ...         # Check profit target, stop loss, expiration
        ...         return should_close
    """

    # Flag for pipeline to detect options strategy
    is_options_strategy = True

    @abstractmethod
    def generate_signals(
        self,
        data_provider: Any,
        option_chain_provider: Any,
        current_greeks: Dict[str, Greeks],
        portfolio_greeks: Greeks,
        timestamp: datetime,
        lookback_bars: int = 252,
    ) -> List[Signal]:
        """
        Generate options signals (spreads to enter).

        This method is called by the backtest engine at each rebalancing
        timestamp. It should analyze market conditions and return signals
        for new positions to enter.

        Args:
            data_provider: Market data provider (underlying prices, bars, etc.)
            option_chain_provider: Provider for option chains
            current_greeks: Current Greeks for all option instruments
            portfolio_greeks: Aggregated portfolio Greeks
            timestamp: Current backtest timestamp
            lookback_bars: Historical data lookback window

        Returns:
            List of signals (spreads to enter)
                - Empty list if no opportunities
                - Each signal contains legs and metadata

        Example:
            >>> def generate_signals(self, data_provider, option_chain_provider, ...):
            ...     signals = []
            ...
            ...     # Check for setup conditions
            ...     for symbol in self.symbols:
            ...         spot = data_provider.get_latest_price(symbol)
            ...         chain = option_chain_provider.get_chain(symbol, timestamp)
            ...
            ...         # Build calendar spread if conditions met
            ...         if self._meets_entry_criteria(spot, chain):
            ...             signal = self._build_calendar_spread(symbol, spot, chain)
            ...             signals.append(signal)
            ...
            ...     return signals
        """
        pass

    @abstractmethod
    def should_exit_position(
        self,
        position: Position,
        current_greeks: Greeks,
        pnl: float,
        timestamp: datetime,
    ) -> bool:
        """
        Determine if a position should be closed.

        This method is called for each open position at each timestamp.
        It should check exit criteria like profit targets, stop losses,
        expiration buffers, and Greeks breaches.

        Args:
            position: The position to evaluate
            current_greeks: Current Greeks for this position
            pnl: Current unrealized profit/loss (dollars)
            timestamp: Current timestamp

        Returns:
            True if position should be closed, False otherwise

        Example:
            >>> def should_exit_position(self, position, current_greeks, pnl, timestamp):
            ...     # Check expiration buffer
            ...     dte = position.days_to_expiry(timestamp)
            ...     if dte <= 2:
            ...         return True  # Close 2 days before expiry
            ...
            ...     # Check profit target
            ...     pnl_pct = pnl / abs(float(position.entry_cost))
            ...     if pnl_pct >= 0.30:  # 30% profit
            ...         return True
            ...
            ...     # Check stop loss
            ...     if pnl_pct <= -0.50:  # -50% loss
            ...         return True
            ...
            ...     # Check delta breach
            ...     if abs(current_greeks.delta) > 0.30:
            ...         return True
            ...
            ...     return False
        """
        pass

    def generate_exit_signals(
        self,
        portfolio_positions: Dict[str, Position],
        option_prices: Dict[str, float],
        option_greeks: Dict[str, Greeks],
        timestamp: datetime,
    ) -> List[str]:
        """
        Generate exit signals for existing positions.

        This is a helper method that evaluates all portfolio positions
        and returns a list of position IDs that should be closed.

        Args:
            portfolio_positions: Current open positions
            option_prices: Current option prices
            option_greeks: Current option Greeks
            timestamp: Current timestamp

        Returns:
            List of position IDs to close

        Note:
            This method has a default implementation that calls
            should_exit_position() for each position. Subclasses
            can override if custom logic is needed.
        """
        positions_to_close = []

        for position_id, position in portfolio_positions.items():
            # Calculate current P&L
            pnl = position.mark_to_market(option_prices, option_greeks)

            # Update position Greeks
            position.update_greeks(option_greeks)

            # Check if position should be closed
            if self.should_exit_position(
                position=position,
                current_greeks=position.current_greeks,
                pnl=pnl,
                timestamp=timestamp,
            ):
                positions_to_close.append(position_id)

        return positions_to_close

    def filter_signals_by_risk(
        self,
        signals: List[Signal],
        portfolio_greeks: Greeks,
        max_portfolio_delta: float = 1.0,
        max_portfolio_vega: float = 1000.0,
    ) -> List[Signal]:
        """
        Filter signals based on portfolio risk limits.

        This helper method checks if adding each signal would exceed
        portfolio Greeks limits. Only signals that keep portfolio within
        limits are retained.

        Args:
            signals: Candidate signals
            portfolio_greeks: Current portfolio Greeks
            max_portfolio_delta: Maximum absolute portfolio delta
            max_portfolio_vega: Maximum absolute portfolio vega

        Returns:
            Filtered list of signals that respect risk limits
        """
        filtered = []

        for signal in signals:
            # Estimate signal Greeks (would need to be calculated properly)
            # For now, skip signals if portfolio already at limits
            if abs(portfolio_greeks.delta) >= max_portfolio_delta:
                continue
            if abs(portfolio_greeks.vega) >= max_portfolio_vega:
                continue

            filtered.append(signal)

        return filtered

    def __repr__(self) -> str:
        """Human-readable representation."""
        return f"{self.__class__.__name__}()"
