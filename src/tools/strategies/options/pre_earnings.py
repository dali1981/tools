"""
Pre-earnings calendar spread strategy.

This strategy enters calendar spreads specifically around earnings announcements,
capturing IV expansion before earnings while avoiding the actual event risk.

Strategy timing:
- Enter: 7-30 days before earnings announcement
- Exit: 1-2 days before earnings (avoid event risk)
- Front month expires after earnings
- Back month expires well after earnings

The strategy profits from:
1. Time decay differential between front and back months
2. IV expansion as earnings approaches (benefits back month more)
3. Avoiding the actual earnings volatility crush
"""

from dataclasses import dataclass
from typing import List, Optional, Tuple, Any
from datetime import datetime, date, timedelta

from .calendar_spread import CalendarSpreadStrategy, CalendarSpreadConfig
from tools.options.models import Signal, Position, Greeks


@dataclass
class PreEarningsConfig(CalendarSpreadConfig):
    """
    Configuration for pre-earnings calendar spread strategy.

    Extends CalendarSpreadConfig with earnings-specific parameters.

    Additional Attributes:
        entry_window: Days before earnings to enter (min, max)
        exit_buffer: Days before earnings to exit (avoid event)
        require_earnings_data: Only trade symbols with confirmed earnings
    """

    entry_window: Tuple[int, int] = (7, 30)  # Enter 7-30 days before
    exit_buffer: int = 1  # Exit 1 day before earnings
    require_earnings_data: bool = True


class PreEarningsCalendarSpreadStrategy(CalendarSpreadStrategy):
    """
    Calendar spread strategy that times entries around earnings announcements.

    This strategy extends the generic calendar spread by:
    1. Filtering universe to symbols with upcoming earnings
    2. Timing entries based on days until earnings
    3. Selecting expirations relative to earnings date
    4. Exiting before earnings announcement to avoid event risk

    Entry Logic:
        - Earnings announcement in 7-30 days
        - Front month expires AFTER earnings
        - Back month expires well AFTER earnings
        - IV term structure shows contango
        - Standard calendar spread criteria

    Exit Logic:
        - 1-2 days before earnings announcement (priority exit)
        - Standard profit target, stop loss, delta breach
        - Expiration buffer

    Example:
        >>> from tools.options.models import PositionType
        >>> config = PreEarningsConfig(
        ...     underlying_symbols=["AAPL", "MSFT", "GOOGL"],
        ...     entry_window=(10, 25),
        ...     exit_buffer=2,
        ...     front_dte_range=(14, 25),
        ...     back_dte_range=(35, 60),
        ...     option_type="C",
        ... )
        >>> strategy = PreEarningsCalendarSpreadStrategy(config, earnings_provider)
    """

    def __init__(
        self,
        config: PreEarningsConfig,
        earnings_calendar_provider: Any,
    ):
        """
        Initialize pre-earnings calendar spread strategy.

        Args:
            config: Strategy configuration with earnings parameters
            earnings_calendar_provider: Provider for earnings calendar data
                Must implement: get_upcoming_earnings(days_ahead, timestamp)
        """
        super().__init__(config)
        self.config: PreEarningsConfig = config  # Type hint for IDE
        self.earnings_provider = earnings_calendar_provider

    def generate_signals(
        self,
        data_provider,
        option_chain_provider,
        current_greeks,
        portfolio_greeks,
        timestamp,
        lookback_bars=252,
    ) -> List[Signal]:
        """
        Generate calendar spread signals for symbols with upcoming earnings.

        Filters universe to only symbols with earnings announcements in the
        entry window, then applies standard calendar spread logic with
        earnings-adjusted expiration selection.

        Returns:
            List of signals for earnings-timed calendar spreads
        """
        # Get upcoming earnings
        upcoming_earnings = self._get_upcoming_earnings(timestamp)

        if not upcoming_earnings:
            return []

        signals = []

        for earnings_event in upcoming_earnings:
            symbol = earnings_event.get('symbol')
            earnings_date = earnings_event.get('earnings_date')

            if not symbol or not earnings_date:
                continue

            # Check if symbol is in our universe
            if symbol not in self.config.underlying_symbols:
                continue

            # Calculate days until earnings
            if isinstance(earnings_date, str):
                earnings_date = datetime.fromisoformat(earnings_date).date()

            days_until = (earnings_date - timestamp.date()).days

            # Check if within entry window
            if not (self.config.entry_window[0] <= days_until <= self.config.entry_window[1]):
                continue

            # Check if we already have max positions for this symbol
            if self._has_max_positions(symbol, portfolio_greeks):
                continue

            try:
                # Get current spot price
                spot_price = self._get_spot_price(symbol, data_provider, timestamp)
                if spot_price is None:
                    continue

                # Get option chain
                chain = self._get_option_chain(symbol, option_chain_provider, timestamp)
                if chain is None or len(chain) == 0:
                    continue

                # Check IV term structure
                if not self._check_iv_term_structure(
                    chain, current_greeks, symbol, timestamp
                ):
                    continue

                # Calculate target DTEs relative to earnings
                # Front month should expire AFTER earnings (capture event)
                # Back month should expire well AFTER earnings
                min_front_dte = days_until + 2  # At least 2 days after earnings
                min_back_dte = days_until + 14  # At least 2 weeks after

                # Build earnings-adjusted calendar spread
                signal = self._build_earnings_spread(
                    symbol=symbol,
                    spot_price=spot_price,
                    chain=chain,
                    earnings_date=earnings_date,
                    days_until=days_until,
                    min_front_dte=min_front_dte,
                    min_back_dte=min_back_dte,
                    current_greeks=current_greeks,
                )

                if signal:
                    # Add earnings metadata
                    signal.metadata["strategy"] = "pre_earnings_calendar"
                    signal.metadata["earnings_date"] = earnings_date.isoformat()
                    signal.metadata["days_to_earnings"] = days_until
                    signal.metadata["earnings_time"] = earnings_event.get("earnings_time", "Unknown")

                    signals.append(signal)

            except Exception as e:
                # Log but don't crash
                continue

        return signals

    def should_exit_position(
        self,
        position: Position,
        current_greeks: Greeks,
        pnl: float,
        timestamp: datetime,
    ) -> bool:
        """
        Determine if position should be closed, prioritizing earnings exit.

        Exit priority:
        1. Earnings buffer (HIGHEST PRIORITY - avoid event risk)
        2. Standard profit target
        3. Standard stop loss
        4. Delta breach
        5. Expiration buffer

        Returns:
            True if position should be closed
        """
        # Check if this position has earnings date metadata
        if "earnings_date" in position.metadata:
            earnings_date_str = position.metadata["earnings_date"]

            if isinstance(earnings_date_str, str):
                earnings_date = datetime.fromisoformat(earnings_date_str).date()
            else:
                earnings_date = earnings_date_str

            # Calculate days until earnings
            days_until = (earnings_date - timestamp.date()).days

            # Priority exit: Close before earnings announcement
            if days_until <= self.config.exit_buffer:
                return True

        # Fall back to standard calendar spread exit logic
        return super().should_exit_position(position, current_greeks, pnl, timestamp)

    # ========================================================================
    # Helper Methods
    # ========================================================================

    def _get_upcoming_earnings(self, timestamp: datetime) -> List[dict]:
        """
        Get earnings announcements in the entry window.

        Returns:
            List of earnings events with symbol, date, time
        """
        if self.earnings_provider is None:
            return []

        try:
            max_days_ahead = self.config.entry_window[1]

            if hasattr(self.earnings_provider, 'get_upcoming_earnings'):
                return self.earnings_provider.get_upcoming_earnings(
                    days_ahead=max_days_ahead,
                    timestamp=timestamp,
                )
            else:
                return []

        except Exception:
            return []

    def _build_earnings_spread(
        self,
        symbol: str,
        spot_price: float,
        chain,
        earnings_date: date,
        days_until: int,
        min_front_dte: int,
        min_back_dte: int,
        current_greeks: dict,
    ) -> Optional[Signal]:
        """
        Build calendar spread with earnings-adjusted expirations.

        Front month: Expires after earnings (captures event)
        Back month: Expires well after earnings (longer-dated protection)

        Returns:
            Signal if spread can be constructed, None otherwise
        """
        # Use spread constructor with adjusted DTEs
        signal = self.spread_constructor.build_calendar_spread(
            underlying=symbol,
            spot_price=spot_price,
            option_chain=chain,
            front_dte=min_front_dte + 7,  # Target ~1 week after earnings
            back_dte=min_back_dte + 7,    # Target ~3 weeks after earnings
            strike_selection=self.config.strike_selection,
            target_delta=self.config.target_delta,
            option_type=self.config.option_type,
        )

        return signal

    def __repr__(self) -> str:
        """Human-readable representation."""
        return (
            f"PreEarningsCalendarSpreadStrategy("
            f"symbols={len(self.config.underlying_symbols)}, "
            f"entry_window={self.config.entry_window}, "
            f"exit_buffer={self.config.exit_buffer}, "
            f"option_type={self.config.option_type})"
        )
