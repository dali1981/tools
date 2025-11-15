"""
Simple Earnings Calendar Spread Strategy.

Enters calendar spreads N days before earnings and exits M days after,
capturing IV crush effect with fixed DTE ranges and delta-based strike selection.

Entry: 1 day before earnings (default)
Exit: 1 day after earnings (default)
Strike: Delta-based (0.40-0.60 delta)
Expirations: Fixed DTE ranges (14-21 front, 35-50 back)

Example:
    >>> from datetime import date
    >>> config = SimpleEarningsConfig(
    ...     underlying_symbols=["AEG"],
    ...     earnings_dates={"AEG": date(2025, 11, 13)},
    ...     entry_days_before=1,
    ...     exit_days_after=1,
    ... )
    >>> strategy = SimpleEarningsCalendarSpreadStrategy(config)
"""

from dataclasses import dataclass
from datetime import datetime, date, timedelta
from typing import List, Optional, Dict, Tuple, Any

from .base import OptionsStrategy
from tools.options.models import Signal, Position, Greeks, Leg, PositionType
from tools.options.spreads import SpreadConstructor, OptionChain

@dataclass
class SimpleEarningsConfig:
    """
    Configuration for simple earnings calendar spread strategy.

    Attributes:
        underlying_symbols: List of symbols to trade
        earnings_dates: Dict mapping symbol → earnings announcement date
        entry_days_before: Days before earnings to enter (default: 1)
        exit_days_after: Days after earnings to exit (default: 1)
        target_delta: Delta range for strike selection (min, max)
        front_dte_range: DTE range for front month (min, max)
        back_dte_range: DTE range for back month (min, max)
        option_type: 'C' for calls, 'P' for puts
        max_positions_per_symbol: Maximum concurrent positions per symbol
    """
    underlying_symbols: List[str]
    earnings_dates: Dict[str, date]
    entry_days_before: int = 1
    exit_days_after: int = 1
    target_delta: Tuple[float, float] = (0.40, 0.60)
    front_dte_range: Tuple[int, int] = (14, 21)
    back_dte_range: Tuple[int, int] = (35, 50)
    option_type: str = "C"  # Calls
    max_positions_per_symbol: int = 1


class SimpleEarningsCalendarSpreadStrategy(OptionsStrategy):
    """
    Simple earnings calendar spread strategy.

    This strategy enters calendar spreads a fixed number of days before
    earnings announcements and exits a fixed number of days after. It uses:
    - Delta-based strike selection (0.40-0.60 delta typical)
    - Fixed DTE ranges for front (14-21) and back (35-50) expirations
    - Simple timing: enter before, exit after earnings

    The strategy profits from:
    1. IV expansion before earnings (benefits position)
    2. IV crush after earnings (front leg loses more value than back)
    3. Time decay differential (theta harvest)

    Entry Logic:
        - Check if current date == earnings_date - entry_days_before
        - Find ATM strike closest to current spot price
        - Filter expirations by DTE ranges
        - Build calendar spread signal

    Exit Logic:
        - Check if current date == earnings_date + exit_days_after
        - Close all positions for that symbol

    Example:
        >>> config = SimpleEarningsConfig(
        ...     underlying_symbols=["AEG"],
        ...     earnings_dates={"AEG": date(2025, 11, 13)},
        ...     entry_days_before=1,  # Enter Nov 12
        ...     exit_days_after=1,    # Exit Nov 14
        ... )
        >>> strategy = SimpleEarningsCalendarSpreadStrategy(config)
    """

    def __init__(self, config: SimpleEarningsConfig):
        """
        Initialize simple earnings calendar spread strategy.

        Args:
            config: Strategy configuration
        """
        self.config = config
        self.spread_constructor = SpreadConstructor()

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
        Generate calendar spread entry signals on specified entry date.

        Checks each symbol to see if today is the entry date (earnings_date -
        entry_days_before). If so, builds a calendar spread with:
        - Delta-based strike selection
        - Fixed DTE ranges for front/back legs

        Args:
            data_provider: Market data provider (equity prices, option prices)
            option_chain_provider: Option chain provider (not used - we fetch from data provider)
            current_greeks: Current Greeks for all instruments
            portfolio_greeks: Portfolio-level Greeks
            timestamp: Current timestamp
            lookback_bars: Historical bars for analysis (not used)

        Returns:
            List of signals for calendar spreads to enter
        """
        signals = []
        current_date = timestamp.date()

        for symbol in self.config.underlying_symbols:
            # Check if symbol has earnings date
            if symbol not in self.config.earnings_dates:
                continue

            earnings_date = self.config.earnings_dates[symbol]

            # Check if today is entry date
            entry_date = earnings_date - timedelta(days=self.config.entry_days_before)
            if current_date != entry_date:
                continue

            # Check if we already have max positions for this symbol
            if self._has_max_positions(symbol, portfolio_greeks):
                continue

            try:
                # Get current spot price
                spot_price = self._get_spot_price(symbol, data_provider, timestamp)
                if spot_price is None:
                    continue

                # Build calendar spread signal
                signal = self._build_calendar_spread(
                    symbol=symbol,
                    spot_price=spot_price,
                    earnings_date=earnings_date,
                    current_greeks=current_greeks,
                    data_provider=data_provider,
                    timestamp=timestamp,
                )

                if signal:
                    # Add earnings metadata
                    signal.metadata["strategy"] = "simple_earnings_calendar"
                    signal.metadata["earnings_date"] = earnings_date.isoformat()
                    signal.metadata["entry_days_before"] = self.config.entry_days_before
                    signal.metadata["exit_days_after"] = self.config.exit_days_after
                    signal.metadata["entry_date"] = entry_date.isoformat()
                    signal.metadata["planned_exit_date"] = (
                        earnings_date + timedelta(days=self.config.exit_days_after)
                    ).isoformat()

                    signals.append(signal)

            except Exception as e:
                # Log but don't crash entire strategy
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
        Determine if position should be closed on specified exit date.

        Exits positions on earnings_date + exit_days_after.

        Args:
            position: Current position
            current_greeks: Current position Greeks
            pnl: Current P&L
            timestamp: Current timestamp

        Returns:
            True if position should be closed
        """
        # Check if this position has earnings date metadata
        if "earnings_date" not in position.metadata:
            return False  # No earnings metadata, don't exit

        earnings_date_str = position.metadata["earnings_date"]
        earnings_date = datetime.fromisoformat(earnings_date_str).date()

        # Calculate exit date
        exit_date = earnings_date + timedelta(days=self.config.exit_days_after)

        # Check if today is exit date
        return timestamp.date() >= exit_date

    # ========================================================================
    # Helper Methods
    # ========================================================================

    def _get_spot_price(
        self,
        symbol: str,
        data_provider,
        timestamp: datetime,
    ) -> Optional[float]:
        """Get current spot price for underlying."""
        try:
            if hasattr(data_provider, 'get_latest_price'):
                return data_provider.get_latest_price(symbol, timestamp)
            else:
                return None
        except Exception:
            return None

    def _build_calendar_spread(
        self,
        symbol: str,
        spot_price: float,
        earnings_date: date,
        current_greeks: Dict[str, Greeks],
        data_provider,
        timestamp: datetime,
    ) -> Optional[Signal]:
        """
        Build calendar spread signal with delta-based strike selection.

        Process:
        1. Find ATM strike (closest to spot price)
        2. Get available expirations from option bars reader
        3. Filter expirations by DTE ranges
        4. Select front expiration (14-21 DTE)
        5. Select back expiration (35-50 DTE)
        6. Build calendar spread: SELL front, BUY back

        Args:
            symbol: Underlying symbol
            spot_price: Current spot price
            earnings_date: Earnings announcement date
            current_greeks: Current Greeks for all instruments
            data_provider: Data provider (for accessing option bars reader)
            timestamp: Current timestamp

        Returns:
            Signal if spread can be constructed, None otherwise
        """
        # Access option bars reader from data provider
        if not hasattr(data_provider, 'option_bars_reader'):
            return None

        option_bars_reader = data_provider.option_bars_reader

        try:
            # Get available expirations from option bars
            # Note: This requires the reader to have a method to list expirations
            # We'll use the option chain snapshot approach as fallback
            from dlt_ibapi.repositories import OptionChainSnapshotReader

            snapshot_reader = OptionChainSnapshotReader(
                data_provider.data_path, "option_chains"
            )

            # Get expirations available on or near current date
            expirations = snapshot_reader.get_available_expirations(
                underlying=symbol,
                as_of=timestamp.date(),
                min_dte=min(self.config.front_dte_range[0], self.config.back_dte_range[0]),
                max_dte=max(self.config.front_dte_range[1], self.config.back_dte_range[1]),
            )

            if len(expirations) < 2:
                return None  # Need at least 2 expirations

            # Calculate DTE for each expiration
            expirations_with_dte = [
                (exp, (exp - timestamp.date()).days) for exp in expirations
            ]

            # Filter front month candidates (14-21 DTE)
            front_candidates = [
                (exp, dte) for exp, dte in expirations_with_dte
                if self.config.front_dte_range[0] <= dte <= self.config.front_dte_range[1]
            ]

            # Filter back month candidates (35-50 DTE)
            back_candidates = [
                (exp, dte) for exp, dte in expirations_with_dte
                if self.config.back_dte_range[0] <= dte <= self.config.back_dte_range[1]
            ]

            if not front_candidates or not back_candidates:
                return None  # Need both front and back expirations

            # Select front expiration (closest to middle of DTE range)
            front_target = (self.config.front_dte_range[0] + self.config.front_dte_range[1]) // 2
            front_exp, front_dte = min(
                front_candidates, key=lambda x: abs(x[1] - front_target)
            )

            # Select back expiration (closest to middle of DTE range)
            back_target = (self.config.back_dte_range[0] + self.config.back_dte_range[1]) // 2
            back_exp, back_dte = min(
                back_candidates, key=lambda x: abs(x[1] - back_target)
            )

            # Find ATM strike
            strikes = snapshot_reader.get_strikes_for_expiry(
                underlying=symbol,
                as_of=timestamp.date(),
                expiration=front_exp,  # Use front expiration
            )

            if not strikes:
                return None

            # Find strike closest to spot price
            atm_strike = min(strikes, key=lambda k: abs(k - spot_price))

            # Build instrument identifiers
            # Format: "SYMBOL-YYMMDD-STRIKE-RIGHT"
            front_instrument = self._make_instrument_id(
                symbol, front_exp, atm_strike, self.config.option_type
            )
            back_instrument = self._make_instrument_id(
                symbol, back_exp, atm_strike, self.config.option_type
            )

            # Get option prices
            option_prices = data_provider.get_option_prices(
                [front_instrument, back_instrument], timestamp
            )

            if front_instrument not in option_prices or back_instrument not in option_prices:
                return None  # Need prices for both legs

            # Get Greeks (optional, for validation)
            greeks = data_provider.get_greeks(
                [front_instrument, back_instrument], timestamp
            )

            # Build signal
            signal = Signal(
                timestamp=timestamp,
                position_type=PositionType.CALENDAR_SPREAD,
                legs=[
                    Leg(
                        instrument=front_instrument,
                        quantity=-1,  # SELL front leg
                        entry_price=option_prices[front_instrument],
                        expiration=front_exp,
                        strike=atm_strike,
                        right=self.config.option_type,
                        underlying=symbol,
                    ),
                    Leg(
                        instrument=back_instrument,
                        quantity=1,  # BUY back leg
                        entry_price=option_prices[back_instrument],
                        expiration=back_exp,
                        strike=atm_strike,
                        right=self.config.option_type,
                        underlying=symbol,
                    ),
                ],
                metadata={
                    "underlying": symbol,
                    "strike": atm_strike,
                    "spot_price": spot_price,
                    "front_expiration": front_exp.isoformat(),
                    "front_dte": front_dte,
                    "back_expiration": back_exp.isoformat(),
                    "back_dte": back_dte,
                    "option_type": self.config.option_type,
                },
            )

            return signal

        except Exception as e:
            # Log error but don't crash
            return None

    def _make_instrument_id(
        self, symbol: str, expiration: date, strike: float, right: str
    ) -> str:
        """
        Create instrument identifier.

        Format: "SYMBOL-YYMMDD-STRIKE-RIGHT"
        Example: "AEG-251128-6.50-C"
        """
        exp_str = expiration.strftime("%y%m%d")
        return f"{symbol}-{exp_str}-{strike}-{right}"

    def _has_max_positions(self, symbol: str, portfolio_greeks: Greeks) -> bool:
        """
        Check if we already have maximum positions for this symbol.

        Note: This is a simplified check. In practice, you'd need access
        to the portfolio to count positions per symbol.

        Args:
            symbol: Symbol to check
            portfolio_greeks: Portfolio-level Greeks

        Returns:
            True if at max positions
        """
        # TODO: Implement position counting per symbol
        # For now, always allow new positions
        return False

    def __repr__(self) -> str:
        """Human-readable representation."""
        return (
            f"SimpleEarningsCalendarSpreadStrategy("
            f"symbols={len(self.config.underlying_symbols)}, "
            f"entry_before={self.config.entry_days_before}d, "
            f"exit_after={self.config.exit_days_after}d, "
            f"front_dte={self.config.front_dte_range}, "
            f"back_dte={self.config.back_dte_range})"
        )
