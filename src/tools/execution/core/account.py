"""Account model for exchange account state."""

from pydantic import BaseModel, ConfigDict
from typing import Dict
from datetime import datetime


class Account(BaseModel):
    """
    Immutable snapshot of account state from exchange.

    Populated by querying Exchange.get_account_balance().
    This is a data model only - no business logic.

    Attributes:
        balances: Dictionary mapping asset names to available balances
        exchange: Name of the exchange (e.g., "Binance", "Kraken")
        timestamp: When this snapshot was taken
    """
    model_config = ConfigDict(frozen=True)

    balances: Dict[str, float]  # {"USDT": 1000.0, "BTC": 0.5}
    exchange: str  # "Binance", "Kraken", etc.
    timestamp: datetime

    def get_balance(self, asset: str) -> float:
        """
        Get balance for specific asset.

        Args:
            asset: Asset name (e.g., "USDT", "BTC")

        Returns:
            Balance for the asset, or 0.0 if not found
        """
        return self.balances.get(asset, 0.0)

    @property
    def total_assets(self) -> int:
        """Count of non-zero assets."""
        return len(self.balances)

    def __repr__(self) -> str:
        """Human-readable representation."""
        balance_str = ", ".join(f"{k}={v:.4f}" for k, v in list(self.balances.items())[:5])
        if len(self.balances) > 5:
            balance_str += f", ... (+{len(self.balances) - 5} more)"
        return f"Account(exchange={self.exchange}, {balance_str})"
