"""
Portfolio manager - pure state (positions + cash).

No recording, no metrics, no persistence. Just state tracking.

Supports both equity and options positions:
- Equity: symbol → quantity (simple positions)
- Options: position_id → Position (multi-leg spreads with Greeks)
"""

import logging
from typing import Dict, List, Optional
from datetime import date, datetime

from tools.portfolio.base import Portfolio
from tools.core.models import Positions

logger = logging.getLogger(__name__)


class PortfolioManager(Portfolio):
    """
    Portfolio manager for multi-symbol trading.

    Pure state: positions + cash. That's it.
    - No trade recording (use TradeRecorder)
    - No PnL computation (use PnLCalculator)
    - No SQLite persistence (use TradeRecorder)

    Example:
        >>> portfolio = PortfolioManager(initial_cash=10000, symbols=["BTCUSDT", "ETHUSDT"])
        >>>
        >>> # Update position (quantity only - no entry price tracking)
        >>> portfolio.update_position("BTCUSDT", 0.1)
        >>> portfolio.cash -= (0.1 * 67000 + commission)
        >>>
        >>> # Get value
        >>> prices = {"BTCUSDT": 68000, "ETHUSDT": 3500}
        >>> total_value = portfolio.value(prices)
    """

    def __init__(self, initial_cash: float, symbols: List[str]):
        """
        Initialize portfolio manager.

        Args:
            initial_cash: Starting cash balance (USD)
            symbols: List of trading symbols
        """
        self.initial_cash = initial_cash
        self.cash = initial_cash
        self.symbols = symbols

        # Equity positions: structured collection (symbol → quantity)
        self.positions = Positions(symbols)

        # Options positions: multi-leg positions with Greeks
        self.option_positions: Dict[str, "Position"] = {}  # position_id → Position

        logger.info(
            f"Initialized PortfolioManager (cash=${initial_cash:,.2f}, {len(symbols)} symbols)"
        )

    def value(self, prices: Dict[str, float]) -> float:
        """
        Get total portfolio value.

        Args:
            prices: Market prices for all symbols

        Returns:
            Total value (cash + positions)
        """
        position_val = self.position_value(prices)
        return self.cash + position_val

    def position_value(self, prices: Dict[str, float]) -> float:
        """
        Get total position value (excluding cash).

        Args:
            prices: Market prices for all symbols

        Returns:
            Total position value
        """
        return sum(
            qty * prices.get(symbol, 0.0)
            for symbol, qty in self.positions.items()
            if qty > 0
        )

    def update_position(self, symbol: str, quantity: float):
        """
        Update position directly (called by executor).

        Args:
            symbol: Trading symbol
            quantity: New position quantity (0 to close)
        """
        try:
            self.positions.update(symbol, quantity)
            logger.debug(f"Updated position: {symbol} = {quantity:.8f}")
        except ValueError as e:
            logger.warning(f"Failed to update position: {e}")

    def get_position(self, symbol: str) -> float:
        """Get current position quantity for a symbol."""
        return self.positions.get(symbol)

    def reset(self):
        """Reset portfolio to initial state (for testing)."""
        self.cash = self.initial_cash
        self.positions.reset()
        self.option_positions.clear()
        logger.info("Reset portfolio to initial state")

    # ========================================================================
    # Options Position Management
    # ========================================================================

    def update_option_position(self, position: "Position") -> None:
        """
        Add or update an options position.

        Args:
            position: Options position to add/update
        """
        self.option_positions[position.position_id] = position
        logger.debug(
            f"Updated option position: {position.position_id} "
            f"({position.position_type.value}, {len(position.legs)} legs)"
        )

    def close_option_position(self, position_id: str) -> Optional["Position"]:
        """
        Close and remove an options position.

        Args:
            position_id: ID of position to close

        Returns:
            Closed position or None if not found
        """
        position = self.option_positions.pop(position_id, None)
        if position:
            logger.debug(f"Closed option position: {position_id}")
        return position

    def get_option_position(self, position_id: str) -> Optional["Position"]:
        """
        Get an options position by ID.

        Args:
            position_id: Position ID

        Returns:
            Position or None if not found
        """
        return self.option_positions.get(position_id)

    def portfolio_greeks(self, option_greeks: Dict[str, "Greeks"]) -> "Greeks":
        """
        Calculate aggregate portfolio Greeks across all option positions.

        Args:
            option_greeks: Current Greeks for each option instrument

        Returns:
            Aggregated portfolio Greeks
        """
        # Import here to avoid circular dependency
        try:
            from tools.options.models import Greeks
        except ImportError:
            logger.warning("tools.options not installed, cannot calculate Greeks")
            return None

        if not self.option_positions:
            return Greeks.zero()

        total_greeks = None

        for position in self.option_positions.values():
            # Update position Greeks from current market data
            position.update_greeks(option_greeks)

            if position.current_greeks:
                if total_greeks is None:
                    total_greeks = position.current_greeks
                else:
                    total_greeks = total_greeks + position.current_greeks

        return total_greeks if total_greeks is not None else Greeks.zero()

    def close_expired_positions(self, current_date: date) -> List["Position"]:
        """
        Auto-close positions at or past expiration.

        Args:
            current_date: Current date

        Returns:
            List of closed positions
        """
        expired = []

        for position_id in list(self.option_positions.keys()):
            position = self.option_positions[position_id]

            if position.expiration.date() <= current_date:
                closed = self.close_option_position(position_id)
                if closed:
                    expired.append(closed)
                    logger.info(
                        f"Auto-closed expired position: {position_id} "
                        f"(expired {position.expiration.date()})"
                    )

        return expired

    def options_value(
        self,
        option_prices: Dict[str, float],
        option_greeks: Optional[Dict[str, "Greeks"]] = None,
    ) -> float:
        """
        Calculate total value of options positions.

        Args:
            option_prices: Current market prices for option instruments
            option_greeks: Optional current Greeks for each instrument

        Returns:
            Total unrealized P&L from all options positions
        """
        if not self.option_positions:
            return 0.0

        total_value = 0.0

        for position in self.option_positions.values():
            pnl = position.mark_to_market(option_prices, option_greeks)
            total_value += pnl

        return total_value

    def total_value(
        self,
        equity_prices: Dict[str, float],
        option_prices: Optional[Dict[str, float]] = None,
        option_greeks: Optional[Dict[str, "Greeks"]] = None,
    ) -> float:
        """
        Calculate total portfolio value including both equity and options.

        Args:
            equity_prices: Market prices for equity symbols
            option_prices: Market prices for option instruments
            option_greeks: Current Greeks for option instruments

        Returns:
            Total portfolio value (cash + equity + options P&L)
        """
        equity_val = self.position_value(equity_prices)
        options_val = 0.0

        if option_prices and self.option_positions:
            options_val = self.options_value(option_prices, option_greeks)

        return self.cash + equity_val + options_val
