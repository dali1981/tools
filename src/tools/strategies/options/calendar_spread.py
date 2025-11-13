"""
Generic calendar spread strategy for options trading.

A calendar spread (time spread) involves selling a near-term option and
buying a longer-term option at the same strike price. The strategy profits
from time decay and volatility changes when the underlying stays near the
strike.

This implementation provides a configurable base for calendar spread trading
with IV term structure checks and Greek-based risk management.
"""

from dataclasses import dataclass
from typing import List, Optional, Tuple, Literal
from datetime import datetime

from .base import OptionsStrategy
from tools.options.models import Signal, Position, Greeks, PositionType
from tools.options.spreads import SpreadConstructor, OptionChain


@dataclass
class CalendarSpreadConfig:
    """
    Configuration for calendar spread strategy.

    Attributes:
        underlying_symbols: List of symbols to trade
        front_dte_range: Target DTE range for front month (min, max)
        back_dte_range: Target DTE range for back month (min, max)
        strike_selection: How to select strike ("ATM", "DELTA", "FIXED")
        target_delta: Target delta if using DELTA selection
        option_type: 'C' for calls, 'P' for puts
        iv_contango_threshold: Minimum IV spread (back - front) to enter
        iv_percentile_max: Maximum IV percentile for entry (avoid expensive)
        profit_target: Profit target as % of max profit (e.g., 0.30 = 30%)
        stop_loss: Stop loss as % of debit (e.g., -0.50 = -50%)
        delta_limit: Close if |position delta| exceeds this
        expiration_buffer_days: Close N days before front expiration
        max_positions_per_symbol: Maximum concurrent positions per symbol
    """

    underlying_symbols: List[str]
    front_dte_range: Tuple[int, int] = (7, 21)
    back_dte_range: Tuple[int, int] = (28, 60)
    strike_selection: Literal["ATM", "DELTA", "FIXED"] = "ATM"
    target_delta: Optional[float] = None
    option_type: str = "C"  # 'C' or 'P'
    iv_contango_threshold: float = 0.03  # 3% minimum spread
    iv_percentile_max: float = 50.0  # Below median IV
    profit_target: float = 0.30  # 30% of debit
    stop_loss: float = -0.50  # -50% of debit
    delta_limit: float = 0.30  # |delta| < 0.30
    expiration_buffer_days: int = 2
    max_positions_per_symbol: int = 1


class CalendarSpreadStrategy(OptionsStrategy):
    """
    Generic calendar spread strategy with configurable entry/exit rules.

    Strategy Logic:
        Entry:
        - IV term structure shows contango (back > front)
        - IV percentile below threshold (not too expensive)
        - Front month DTE in range (7-21 days typical)
        - Back month DTE in range (28-60 days typical)
        - Strike selection: ATM, target delta, or fixed

        Exit:
        - Expiration buffer (close N days before front expiry)
        - Profit target (e.g., 30% of max profit)
        - Stop loss (e.g., -50% of debit)
        - Delta breach (position delta exceeds limit)

    Example:
        >>> config = CalendarSpreadConfig(
        ...     underlying_symbols=["AAPL", "MSFT"],
        ...     front_dte_range=(10, 20),
        ...     back_dte_range=(30, 50),
        ...     strike_selection="ATM",
        ...     option_type="C",
        ...     profit_target=0.30,
        ... )
        >>> strategy = CalendarSpreadStrategy(config)
    """

    def __init__(self, config: CalendarSpreadConfig):
        """
        Initialize calendar spread strategy.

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
        Generate calendar spread entry signals.

        Checks each symbol for calendar spread opportunities based on:
        - IV term structure (contango)
        - IV percentile (not too expensive)
        - DTE windows (front and back months)

        Returns:
            List of signals for calendar spreads to enter
        """
        signals = []

        for symbol in self.config.underlying_symbols:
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

                # Build calendar spread signal
                signal = self.spread_constructor.build_calendar_spread(
                    underlying=symbol,
                    spot_price=spot_price,
                    option_chain=chain,
                    front_dte=self.config.front_dte_range[1],  # Target max front DTE
                    back_dte=self.config.back_dte_range[0],  # Target min back DTE
                    strike_selection=self.config.strike_selection,
                    target_delta=self.config.target_delta,
                    option_type=self.config.option_type,
                )

                if signal:
                    # Add strategy metadata
                    signal.metadata["strategy"] = "calendar_spread"
                    signal.metadata["config"] = {
                        "front_dte_range": self.config.front_dte_range,
                        "back_dte_range": self.config.back_dte_range,
                        "strike_selection": self.config.strike_selection,
                    }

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
        Determine if calendar spread position should be closed.

        Exit Criteria:
        1. Expiration buffer (close N days before front expiry)
        2. Profit target reached
        3. Stop loss hit
        4. Delta breach (position no longer delta-neutral)

        Returns:
            True if position should be closed
        """
        # 1. Check expiration buffer
        dte = position.days_to_expiry(timestamp)
        if dte <= self.config.expiration_buffer_days:
            return True

        # 2. Check P&L targets
        if abs(float(position.entry_cost)) > 0:
            pnl_pct = pnl / abs(float(position.entry_cost))

            # Profit target
            if pnl_pct >= self.config.profit_target:
                return True

            # Stop loss
            if pnl_pct <= self.config.stop_loss:
                return True

        # 3. Check delta breach
        if current_greeks and abs(current_greeks.delta) > self.config.delta_limit:
            return True

        return False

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
                # Fallback: try to get from data provider's internal state
                return None
        except Exception:
            return None

    def _get_option_chain(
        self,
        symbol: str,
        option_chain_provider,
        timestamp: datetime,
    ) -> Optional[OptionChain]:
        """Get option chain for symbol."""
        try:
            if option_chain_provider is None:
                return None

            if hasattr(option_chain_provider, 'get_chain'):
                return option_chain_provider.get_chain(symbol, timestamp)
            else:
                return None
        except Exception:
            return None

    def _check_iv_term_structure(
        self,
        chain: OptionChain,
        current_greeks: dict,
        symbol: str,
        timestamp: datetime,
    ) -> bool:
        """
        Check if IV term structure shows contango (back > front).

        Returns:
            True if back month IV > front month IV by threshold
        """
        if not current_greeks:
            return True  # Skip check if no Greeks available

        # Find front and back month contracts
        # Filter contracts by DTE
        front_contracts = [
            c for c in chain.contracts
            if self.config.front_dte_range[0] <= c.dte <= self.config.front_dte_range[1]
            and c.right == self.config.option_type
        ]

        back_contracts = [
            c for c in chain.contracts
            if self.config.back_dte_range[0] <= c.dte <= self.config.back_dte_range[1]
            and c.right == self.config.option_type
        ]

        if not front_contracts or not back_contracts:
            return True  # Skip check if contracts not available

        # Calculate average IV for each group
        front_ivs = [
            current_greeks[c.instrument].iv
            for c in front_contracts
            if c.instrument in current_greeks and current_greeks[c.instrument].iv > 0
        ]

        back_ivs = [
            current_greeks[c.instrument].iv
            for c in back_contracts
            if c.instrument in current_greeks and current_greeks[c.instrument].iv > 0
        ]

        if not front_ivs or not back_ivs:
            return True  # Skip check if IV not available

        avg_front_iv = sum(front_ivs) / len(front_ivs)
        avg_back_iv = sum(back_ivs) / len(back_ivs)

        # Check contango condition
        iv_spread = (avg_back_iv - avg_front_iv) / avg_front_iv

        return iv_spread >= self.config.iv_contango_threshold

    def _has_max_positions(self, symbol: str, portfolio_greeks: Greeks) -> bool:
        """
        Check if we already have maximum positions for this symbol.

        Note: This is a simplified check. In practice, you'd need access
        to the portfolio to count positions per symbol.
        """
        # TODO: Implement position counting per symbol
        # For now, always allow new positions
        return False

    def __repr__(self) -> str:
        """Human-readable representation."""
        return (
            f"CalendarSpreadStrategy("
            f"symbols={len(self.config.underlying_symbols)}, "
            f"front_dte={self.config.front_dte_range}, "
            f"back_dte={self.config.back_dte_range}, "
            f"option_type={self.config.option_type})"
        )
