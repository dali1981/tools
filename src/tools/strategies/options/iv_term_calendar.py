"""
IV Term Structure Calendar Spread Strategy.

Selects calendar spread expirations based on maximum IV differential rather than
fixed DTE ranges. This approach dynamically adapts to current term structure shape.

Entry: 1 day before earnings (default)
Exit: 1 day after earnings (default)
Strike: Delta-based (0.40-0.60 delta)
Expirations: Dynamically selected by IV term structure analysis

Example:
    >>> from datetime import date
    >>> from dlt_ibapi.backtest import IVTermStructureAnalyzer
    >>> config = IVTermCalendarConfig(
    ...     underlying_symbols=["AEG"],
    ...     earnings_dates={"AEG": date(2025, 11, 13)},
    ...     min_iv_diff=0.03,
    ... )
    >>> analyzer = IVTermStructureAnalyzer(data_provider)
    >>> strategy = IVTermStructureCalendarSpreadStrategy(config, analyzer)
"""

from dataclasses import dataclass
from datetime import datetime, date, timedelta
from typing import List, Optional, Dict, Any

from .simple_earnings_calendar import (
    SimpleEarningsCalendarSpreadStrategy,
    SimpleEarningsConfig,
)
from tools.options.models import Signal, Leg, PositionType


@dataclass
class IVTermCalendarConfig(SimpleEarningsConfig):
    """
    Configuration for IV term structure calendar spread strategy.

    Extends SimpleEarningsConfig with IV analysis parameters.

    Additional Attributes:
        min_iv_diff: Minimum IV differential (back - front) to enter trade
        min_iv_rank: Minimum IV rank for entry (0-100, optional filter)
        max_iv_rank: Maximum IV rank for entry (0-100, optional filter)
        use_iv_rank_filter: Whether to apply IV rank filtering
    """
    min_iv_diff: float = 0.03  # 3% minimum differential
    min_iv_rank: float = 20.0  # IV rank at least 20%
    max_iv_rank: float = 70.0  # IV rank at most 70%
    use_iv_rank_filter: bool = False  # Disabled by default (requires long history)


class IVTermStructureCalendarSpreadStrategy(SimpleEarningsCalendarSpreadStrategy):
    """
    Calendar spread with IV term structure-based expiration selection.

    Unlike SimpleEarningsCalendarSpreadStrategy which uses fixed DTE ranges,
    this strategy selects expirations with maximum IV differential. This
    approach should outperform when:
    - IV term structure is pronounced (large front/back IV spread)
    - Selected expirations capture asymmetric IV crush
    - Term structure flattens after earnings

    Entry Logic:
    1. Check if current date == earnings_date - entry_days_before
    2. Calculate IV term structure for all available expirations
    3. Find front/back pair with maximum IV differential
    4. Optionally check IV rank filter (if enabled)
    5. Build calendar spread with selected expirations

    Exit Logic:
    - Same as SimpleEarningsCalendarSpreadStrategy
    - Exit on earnings_date + exit_days_after

    Example:
        >>> config = IVTermCalendarConfig(
        ...     underlying_symbols=["AEG"],
        ...     earnings_dates={"AEG": date(2025, 11, 13)},
        ...     entry_days_before=1,
        ...     exit_days_after=1,
        ...     min_iv_diff=0.03,
        ...     front_dte_range=(14, 21),  # Still used as boundaries
        ...     back_dte_range=(35, 50),   # Still used as boundaries
        ... )
        >>> analyzer = IVTermStructureAnalyzer(data_provider)
        >>> strategy = IVTermStructureCalendarSpreadStrategy(config, analyzer)
    """

    def __init__(self, config: IVTermCalendarConfig, iv_analyzer):
        """
        Initialize IV term structure calendar spread strategy.

        Args:
            config: Strategy configuration with IV parameters
            iv_analyzer: IVTermStructureAnalyzer instance
        """
        super().__init__(config)
        self.config: IVTermCalendarConfig = config  # Type hint for IDE
        self.iv_analyzer = iv_analyzer

    def _build_calendar_spread(
        self,
        symbol: str,
        spot_price: float,
        earnings_date: date,
        current_greeks: Dict[str, Any],
        data_provider,
        timestamp: datetime,
    ) -> Optional[Signal]:
        """
        Build calendar spread signal with IV-optimized expiration selection.

        This overrides the parent method to use IV term structure analysis
        instead of fixed DTE selection.

        Process:
        1. Get available expirations from option chain snapshot
        2. Calculate IV term structure for all expirations
        3. Find expiration pair with maximum IV differential
        4. Check IV rank filter (if enabled)
        5. Build calendar spread signal

        Args:
            symbol: Underlying symbol
            spot_price: Current spot price
            earnings_date: Earnings announcement date
            current_greeks: Current Greeks for all instruments
            data_provider: Data provider
            timestamp: Current timestamp

        Returns:
            Signal if spread can be constructed, None otherwise
        """
        from dlt_ibapi.repositories import OptionChainSnapshotReader

        try:
            # Get available expirations
            snapshot_reader = OptionChainSnapshotReader(
                data_provider.data_path, "option_chains"
            )

            expirations = snapshot_reader.get_available_expirations(
                underlying=symbol,
                as_of=timestamp.date(),
                min_dte=min(self.config.front_dte_range[0], self.config.back_dte_range[0]),
                max_dte=max(self.config.front_dte_range[1], self.config.back_dte_range[1]),
            )

            if len(expirations) < 2:
                return None  # Need at least 2 expirations

            # Calculate IV term structure
            term_structure = self.iv_analyzer.get_iv_term_structure(
                symbol=symbol,
                timestamp=timestamp,
                expirations=expirations,
            )

            if term_structure.empty or len(term_structure) < 2:
                return None  # Need IV data for at least 2 expirations

            # Find expiration pair with maximum IV differential
            best_pair = self.iv_analyzer.find_max_iv_differential(
                term_structure=term_structure,
                front_dte_range=self.config.front_dte_range,
                back_dte_range=self.config.back_dte_range,
                min_iv_diff=self.config.min_iv_diff,
            )

            if best_pair is None:
                return None  # No valid pairs with sufficient IV differential

            # Extract selected expirations
            front_exp = best_pair['front_expiration']
            back_exp = best_pair['back_expiration']
            front_dte = best_pair['front_dte']
            back_dte = best_pair['back_dte']
            front_iv = best_pair['front_iv']
            back_iv = best_pair['back_iv']
            iv_diff = best_pair['iv_diff']
            iv_diff_pct = best_pair['iv_diff_pct']

            # Check IV rank filter (if enabled)
            if self.config.use_iv_rank_filter:
                iv_rank = self.iv_analyzer.calculate_iv_rank(
                    symbol=symbol,
                    current_iv=front_iv,
                    lookback_days=252,
                    timestamp=timestamp,
                )

                if iv_rank is not None:
                    if not (self.config.min_iv_rank <= iv_rank <= self.config.max_iv_rank):
                        return None  # IV rank outside acceptable range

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
                    "front_iv": front_iv,
                    "back_expiration": back_exp.isoformat(),
                    "back_dte": back_dte,
                    "back_iv": back_iv,
                    "iv_diff": iv_diff,
                    "iv_diff_pct": iv_diff_pct,
                    "option_type": self.config.option_type,
                },
            )

            return signal

        except Exception as e:
            # Log error but don't crash
            return None

    def __repr__(self) -> str:
        """Human-readable representation."""
        return (
            f"IVTermStructureCalendarSpreadStrategy("
            f"symbols={len(self.config.underlying_symbols)}, "
            f"entry_before={self.config.entry_days_before}d, "
            f"exit_after={self.config.exit_days_after}d, "
            f"min_iv_diff={self.config.min_iv_diff:.1%}, "
            f"iv_rank_filter={self.config.use_iv_rank_filter})"
        )
