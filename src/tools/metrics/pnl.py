"""
PnL calculation utilities.

Computes PnL from portfolio state and trade history.
"""

from typing import Dict
from tools.portfolio import PortfolioManager


class PnLCalculator:
    """
    Calculate PnL from portfolio state.

    Static methods for computing unrealized, realized, and total PnL.
    """

    @staticmethod
    def unrealized_pnl(portfolio: PortfolioManager, prices: Dict[str, float]) -> float:
        """
        Calculate unrealized PnL from open positions.

        Args:
            portfolio: Portfolio with current positions
            prices: Current market prices

        Returns:
            Unrealized PnL
        """
        pnl = 0.0

        for symbol in portfolio.positions:
            quantity = portfolio.positions[symbol]
            if quantity > 0:
                entry_price = portfolio.entry_prices[symbol]
                current_price = prices.get(symbol, 0.0)
                pnl += (current_price - entry_price) * quantity

        return pnl

    @staticmethod
    def total_pnl(
        portfolio: PortfolioManager,
        prices: Dict[str, float],
        realized_pnl: float,
    ) -> float:
        """
        Calculate total PnL (realized + unrealized).

        Args:
            portfolio: Portfolio with current positions
            prices: Current market prices
            realized_pnl: Realized PnL from closed positions

        Returns:
            Total PnL
        """
        unrealized = PnLCalculator.unrealized_pnl(portfolio, prices)
        return realized_pnl + unrealized
