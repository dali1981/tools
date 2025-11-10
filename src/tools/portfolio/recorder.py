"""
Trade recorder for SQLite persistence.

Handles trade recording and history queries. Optional component - can pass None for no recording.
"""

import logging
import sqlite3
from typing import List, Dict, Optional
from datetime import datetime
from pathlib import Path
import pandas as pd

logger = logging.getLogger(__name__)


class TradeRecorder:
    """
    Records trades to SQLite database.

    Handles trade persistence and provides query methods for trade history.
    Optional component - can be omitted for in-memory backtests.
    """

    def __init__(self, db_path: str = "trades.db"):
        """
        Initialize trade recorder.

        Args:
            db_path: Path to SQLite database (use ":memory:" for in-memory)
        """
        self.db_path = Path(db_path) if db_path != ":memory:" else ":memory:"
        self._init_database()

        logger.info(f"Initialized TradeRecorder: {self.db_path}")

    def _init_database(self):
        """Initialize SQLite database with trades table."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    action TEXT NOT NULL,
                    quantity REAL NOT NULL,
                    price REAL NOT NULL,
                    value REAL NOT NULL,
                    commission REAL NOT NULL,
                    pnl REAL,
                    cash_after REAL NOT NULL
                )
            """)
            conn.commit()

    def record(
        self,
        symbol: str,
        action: str,
        quantity: float,
        price: float,
        commission: float,
        cash_after: float,
        pnl: Optional[float] = None,
        timestamp: Optional[datetime] = None,
    ) -> Dict:
        """
        Record a trade to database.

        Args:
            symbol: Trading symbol
            action: "BUY" or "SELL"
            quantity: Trade quantity
            price: Execution price
            commission: Trading commission
            cash_after: Cash balance after trade
            pnl: Realized PnL (for SELL only)
            timestamp: Trade timestamp (defaults to now)

        Returns:
            Trade record dictionary
        """
        if timestamp is None:
            timestamp = datetime.now()

        value = quantity * price

        trade_record = {
            "timestamp": timestamp.isoformat(),
            "symbol": symbol,
            "action": action,
            "quantity": quantity,
            "price": price,
            "value": value,
            "commission": commission,
            "pnl": pnl,
            "cash_after": cash_after,
        }

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO trades
                (timestamp, symbol, action, quantity, price, value, commission, pnl, cash_after)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    trade_record["timestamp"],
                    trade_record["symbol"],
                    trade_record["action"],
                    trade_record["quantity"],
                    trade_record["price"],
                    trade_record["value"],
                    trade_record["commission"],
                    trade_record["pnl"],
                    trade_record["cash_after"],
                ),
            )
            conn.commit()

        logger.debug(
            f"Recorded {action}: {quantity:.8f} {symbol} @ ${price:.2f} "
            f"(cash=${cash_after:.2f})"
        )

        return trade_record

    def get_trade_history(self, limit: int = 100) -> pd.DataFrame:
        """
        Get recent trade history.

        Args:
            limit: Maximum number of trades to return

        Returns:
            DataFrame with trade history (newest first)
        """
        with sqlite3.connect(self.db_path) as conn:
            query = f"""
                SELECT * FROM trades
                ORDER BY timestamp DESC
                LIMIT {limit}
            """
            df = pd.read_sql_query(query, conn)

        if not df.empty:
            df["timestamp"] = pd.to_datetime(df["timestamp"])

        return df

    def get_realized_pnl(self) -> float:
        """
        Get total realized PnL from all trades.

        Returns:
            Total realized PnL
        """
        with sqlite3.connect(self.db_path) as conn:
            result = conn.execute(
                "SELECT SUM(pnl) as total_pnl FROM trades WHERE pnl IS NOT NULL"
            ).fetchone()

        return result[0] if result[0] is not None else 0.0

    def get_total_commission(self) -> float:
        """
        Get total commission paid across all trades.

        Returns:
            Total commission
        """
        with sqlite3.connect(self.db_path) as conn:
            result = conn.execute("SELECT SUM(commission) as total FROM trades").fetchone()

        return result[0] if result[0] is not None else 0.0

    def get_trade_count(self) -> int:
        """
        Get total number of trades.

        Returns:
            Trade count
        """
        with sqlite3.connect(self.db_path) as conn:
            result = conn.execute("SELECT COUNT(*) as count FROM trades").fetchone()

        return result[0] if result[0] is not None else 0
