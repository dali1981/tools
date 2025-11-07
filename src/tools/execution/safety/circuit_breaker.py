"""
Safety guards and circuit breakers for live trading.

Implements multiple layers of protection to prevent catastrophic losses
and ensure safe operation of the trading system.
"""

import logging
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from enum import Enum
import sqlite3
from pathlib import Path

logger = logging.getLogger(__name__)


class CircuitBreakerState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"  # Normal operation
    OPEN = "open"      # Trading halted
    MANUAL = "manual"  # Manually triggered stop


class SafetyGuard:
    """
    Comprehensive safety guard system for live trading.

    Monitors multiple risk metrics and triggers circuit breakers
    when safety thresholds are exceeded.

    Example:
        >>> guard = SafetyGuard(
        ...     max_drawdown=0.20,
        ...     max_trades_per_hour=10,
        ...     initial_balance=10000
        ... )
        >>>
        >>> # Check if trading is allowed
        >>> if guard.can_trade("BTCUSDT"):
        ...     # Execute trade
        ...     guard.record_trade("BTCUSDT", -50)  # Lost $50
        >>>
        >>> # Check circuit breaker state
        >>> print(guard.get_state())
    """

    def __init__(
        self,
        max_drawdown: float = 0.20,
        max_trades_per_hour: int = 20,
        max_trades_per_day: int = 100,
        initial_balance: float = 10000.0,
        min_balance_threshold: float = 100.0,
        max_consecutive_losses: int = 5,
        max_position_pct: float = 0.95,
        enable_circuit_breaker: bool = True,
        drawdown_from_peak: bool = False,
        restore_state: bool = True,
        db_path: str = "safety_metrics.db",
    ):
        """
        Initialize safety guard.

        Args:
            max_drawdown: Maximum allowed drawdown (0-1)
            max_trades_per_hour: Maximum trades per hour
            max_trades_per_day: Maximum trades per day
            initial_balance: Starting balance
            min_balance_threshold: Minimum balance before stopping
            max_consecutive_losses: Stop after this many consecutive losses
            max_position_pct: Maximum % of balance in positions
            enable_circuit_breaker: Enable automatic circuit breaker
            drawdown_from_peak: If True, calculate drawdown from peak balance.
                               If False (default), calculate from initial balance.
            restore_state: If True (default), restore circuit breaker state from database
            db_path: Path to SQLite database for metrics persistence
        """
        self.max_drawdown = max_drawdown
        self.max_trades_per_hour = max_trades_per_hour
        self.max_trades_per_day = max_trades_per_day
        self.initial_balance = initial_balance
        self.current_balance = initial_balance
        self.min_balance_threshold = min_balance_threshold
        self.max_consecutive_losses = max_consecutive_losses
        self.max_position_pct = max_position_pct
        self.enable_circuit_breaker = enable_circuit_breaker
        self.drawdown_from_peak = drawdown_from_peak

        # State tracking
        self.state = CircuitBreakerState.CLOSED
        self.consecutive_losses = 0
        self.peak_balance = initial_balance
        self.trade_history: List[Dict] = []

        # Per-symbol tracking
        self.symbol_trade_counts: Dict[str, List[datetime]] = {}

        # Violation tracking
        self.violations: List[Dict] = []

        # Database persistence
        self.db_path = Path(db_path)
        self._init_database()

        # Restore state from previous runs if enabled
        if restore_state:
            self._restore_state()

        logger.info(
            f"Initialized SafetyGuard (max_dd={max_drawdown*100}%, "
            f"max_trades_hour={max_trades_per_hour}, "
            f"drawdown_from={'peak' if drawdown_from_peak else 'initial'}, "
            f"state={self.state.value}, db={db_path})"
        )

    def _init_database(self):
        """Initialize SQLite database for safety metrics persistence."""
        with sqlite3.connect(self.db_path) as conn:
            # Circuit breaker violations table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS violations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    balance REAL NOT NULL,
                    drawdown REAL NOT NULL,
                    consecutive_losses INTEGER NOT NULL,
                    state TEXT NOT NULL
                )
            """)

            # Safety trades table (persistent trade history)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS safety_trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    pnl REAL NOT NULL,
                    balance REAL NOT NULL,
                    consecutive_losses INTEGER NOT NULL,
                    drawdown REAL NOT NULL,
                    peak_balance REAL NOT NULL
                )
            """)

            conn.commit()

        logger.info(f"Initialized safety metrics database: {self.db_path}")

    def _restore_state(self):
        """
        Restore circuit breaker state from database.

        Loads the most recent state and metrics from the database to maintain
        continuity across script restarts.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                # Get most recent violation to check circuit breaker state
                violation = conn.execute("""
                    SELECT state, balance, consecutive_losses, timestamp
                    FROM violations
                    ORDER BY timestamp DESC
                    LIMIT 1
                """).fetchone()

                if violation:
                    state_str, balance, consec_losses, timestamp = violation

                    # Restore circuit breaker state
                    if state_str == "open":
                        self.state = CircuitBreakerState.OPEN
                        logger.warning(
                            f"Restored circuit breaker state: OPEN "
                            f"(last violation: {timestamp})"
                        )
                    elif state_str == "manual":
                        self.state = CircuitBreakerState.MANUAL
                        logger.warning(
                            f"Restored circuit breaker state: MANUAL "
                            f"(last stop: {timestamp})"
                        )

                # Get most recent trade metrics to restore balance tracking
                trade = conn.execute("""
                    SELECT balance, consecutive_losses, peak_balance
                    FROM safety_trades
                    ORDER BY timestamp DESC
                    LIMIT 1
                """).fetchone()

                if trade:
                    balance, consec_losses, peak_balance = trade
                    self.current_balance = balance
                    self.consecutive_losses = consec_losses
                    self.peak_balance = peak_balance
                    logger.debug(
                        f"Restored metrics: balance=${balance:.2f}, "
                        f"peak=${peak_balance:.2f}, "
                        f"consecutive_losses={consec_losses}"
                    )

        except sqlite3.Error as e:
            logger.error(f"Failed to restore state from database: {e}")
            # Continue with default initialization

    def can_trade(self, symbol: str) -> tuple[bool, str]:
        """
        Check if trading is allowed for a symbol.

        Args:
            symbol: Trading symbol

        Returns:
            Tuple of (allowed, reason)
        """
        # Check circuit breaker state
        if self.state != CircuitBreakerState.CLOSED:
            return False, f"Circuit breaker is {self.state.value}"

        # Check balance threshold
        if self.current_balance < self.min_balance_threshold:
            reason = f"Balance ${self.current_balance:.2f} below threshold ${self.min_balance_threshold:.2f}"
            self._trigger_circuit_breaker(reason)
            return False, reason

        # Check drawdown
        current_drawdown = self.get_drawdown()
        if current_drawdown > self.max_drawdown:
            reason = f"Drawdown {current_drawdown*100:.1f}% exceeds max {self.max_drawdown*100:.1f}%"
            self._trigger_circuit_breaker(reason)
            return False, reason

        # Check consecutive losses
        if self.consecutive_losses >= self.max_consecutive_losses:
            reason = f"Consecutive losses ({self.consecutive_losses}) exceeded max ({self.max_consecutive_losses})"
            self._trigger_circuit_breaker(reason)
            return False, reason

        # Check trade rate limits
        now = datetime.now()

        # Initialize symbol tracking
        if symbol not in self.symbol_trade_counts:
            self.symbol_trade_counts[symbol] = []

        # Clean old trades (older than 1 day)
        self.symbol_trade_counts[symbol] = [
            ts for ts in self.symbol_trade_counts[symbol]
            if now - ts < timedelta(days=1)
        ]

        # Check hourly limit
        recent_hour = [
            ts for ts in self.symbol_trade_counts[symbol]
            if now - ts < timedelta(hours=1)
        ]
        if len(recent_hour) >= self.max_trades_per_hour:
            return False, f"Hourly trade limit reached ({len(recent_hour)}/{self.max_trades_per_hour})"

        # Check daily limit
        recent_day = self.symbol_trade_counts[symbol]
        if len(recent_day) >= self.max_trades_per_day:
            return False, f"Daily trade limit reached ({len(recent_day)}/{self.max_trades_per_day})"

        # Threshold proximity warnings (warn at 80%)
        current_drawdown = self.get_drawdown()
        if current_drawdown > self.max_drawdown * 0.8 and current_drawdown < self.max_drawdown:
            logger.warning(
                f"⚠️  Drawdown approaching limit: {current_drawdown*100:.1f}% "
                f"(max: {self.max_drawdown*100:.1f}%)"
            )

        if self.consecutive_losses >= self.max_consecutive_losses * 0.8 and self.consecutive_losses < self.max_consecutive_losses:
            logger.warning(
                f"⚠️  Consecutive losses approaching limit: {self.consecutive_losses} "
                f"(max: {self.max_consecutive_losses})"
            )

        # Warn for trade rate limits (at 80% of limit)
        if len(recent_hour) >= self.max_trades_per_hour * 0.8:
            logger.warning(
                f"⚠️  {symbol}: Hourly trade limit approaching: {len(recent_hour)}/{self.max_trades_per_hour}"
            )

        if len(recent_day) >= self.max_trades_per_day * 0.8:
            logger.warning(
                f"⚠️  {symbol}: Daily trade limit approaching: {len(recent_day)}/{self.max_trades_per_day}"
            )

        return True, "OK"

    def record_trade(
        self,
        symbol: str,
        pnl: float,
        new_balance: float,
        trade_details: Optional[Dict] = None,
    ):
        """
        Record a trade and update safety metrics.

        Persists trade data to database for historical analysis.

        Args:
            symbol: Trading symbol
            pnl: Trade PnL (can be negative)
            new_balance: Updated portfolio balance
            trade_details: Optional trade details for logging
        """
        # Update balance
        self.current_balance = new_balance
        self.peak_balance = max(self.peak_balance, new_balance)

        # Track consecutive losses
        if pnl < 0:
            self.consecutive_losses += 1
        else:
            self.consecutive_losses = 0

        # Record trade timestamp
        if symbol not in self.symbol_trade_counts:
            self.symbol_trade_counts[symbol] = []
        self.symbol_trade_counts[symbol].append(datetime.now())

        # Calculate drawdown
        drawdown = self.get_drawdown()

        # Log trade to in-memory history
        trade_record = {
            "timestamp": datetime.now().isoformat(),
            "symbol": symbol,
            "pnl": pnl,
            "balance": new_balance,
            "consecutive_losses": self.consecutive_losses,
            **(trade_details or {}),
        }
        self.trade_history.append(trade_record)

        # Persist trade to database
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO safety_trades (
                    timestamp, symbol, pnl, balance, consecutive_losses,
                    drawdown, peak_balance
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                symbol,
                pnl,
                new_balance,
                self.consecutive_losses,
                drawdown,
                self.peak_balance
            ))
            conn.commit()

        logger.info(
            f"Recorded trade: {symbol} PnL=${pnl:.2f} "
            f"Balance=${new_balance:.2f} "
            f"ConsecLosses={self.consecutive_losses} "
            f"Drawdown={drawdown:.2%}"
        )

    def get_drawdown(self) -> float:
        """
        Calculate current drawdown.

        Returns:
            Drawdown as a fraction (0.0 to 1.0)

        Note:
            - If drawdown_from_peak=True: Calculates from peak balance reached
            - If drawdown_from_peak=False (default): Calculates from initial balance

            Example:
                Portfolio: $1000 → $1200 → $960
                - From peak: (1200 - 960) / 1200 = 20.0%
                - From initial: (1000 - 960) / 1000 = 4.0%
        """
        if self.drawdown_from_peak:
            # Calculate drawdown from peak balance (more conservative)
            if self.peak_balance == 0:
                return 0.0
            return max(0.0, (self.peak_balance - self.current_balance) / self.peak_balance)
        else:
            # Calculate drawdown from initial balance (less conservative)
            if self.initial_balance == 0:
                return 0.0
            return max(0.0, (self.initial_balance - self.current_balance) / self.initial_balance)

    def check_position_size(self, position_value: float) -> tuple[bool, str]:
        """
        Check if position size is within limits.

        Args:
            position_value: Total value of position

        Returns:
            Tuple of (allowed, reason)
        """
        if self.current_balance == 0:
            return False, "Zero balance"

        position_pct = position_value / self.current_balance

        if position_pct > self.max_position_pct:
            return False, f"Position {position_pct*100:.1f}% exceeds max {self.max_position_pct*100:.1f}%"

        return True, "OK"

    def _trigger_circuit_breaker(self, reason: str):
        """
        Trigger circuit breaker and halt trading.

        Persists violation to database for audit trail.
        """
        if not self.enable_circuit_breaker:
            logger.warning(f"Circuit breaker disabled, would trigger: {reason}")
            return

        self.state = CircuitBreakerState.OPEN
        drawdown = self.get_drawdown()

        violation = {
            "timestamp": datetime.now().isoformat(),
            "reason": reason,
            "balance": self.current_balance,
            "drawdown": drawdown,
            "consecutive_losses": self.consecutive_losses,
        }
        self.violations.append(violation)

        # Persist violation to database
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO violations (
                    timestamp, reason, balance, drawdown,
                    consecutive_losses, state
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                reason,
                self.current_balance,
                drawdown,
                self.consecutive_losses,
                self.state.value
            ))
            conn.commit()

        logger.critical(f"🚨 CIRCUIT BREAKER TRIGGERED: {reason}")
        logger.critical(f"   Balance: ${self.current_balance:.2f}")
        logger.critical(f"   Drawdown: {drawdown*100:.1f}%")
        logger.critical(f"   Consecutive losses: {self.consecutive_losses}")

        # Log recent trade history that led to trigger
        if self.trade_history:
            logger.critical(f"   Recent trades leading to trigger:")
            recent_trades = self.trade_history[-5:]  # Last 5 trades
            for trade in recent_trades:
                pnl_sign = "+" if trade.get("pnl", 0) > 0 else ""
                logger.critical(
                    f"     - {trade.get('timestamp', 'N/A')}: {trade.get('symbol', 'N/A')} "
                    f"PnL={pnl_sign}${trade.get('pnl', 0):.2f} "
                    f"Balance=${trade.get('balance', 0):.2f}"
                )

    def manual_stop(self, reason: str = "Manual stop"):
        """Manually trigger circuit breaker."""
        self.state = CircuitBreakerState.MANUAL

        violation = {
            "timestamp": datetime.now().isoformat(),
            "reason": reason,
            "balance": self.current_balance,
            "type": "manual",
        }
        self.violations.append(violation)

        logger.warning(f"🛑 Manual stop triggered: {reason}")

    def reset(self, require_manual: bool = False, reason: str = "Manual reset"):
        """
        Reset circuit breaker to CLOSED state.

        Args:
            require_manual: If True, only allow reset when in MANUAL state.
                          If False (default), allow reset from any state.
            reason: Reason for reset (logged to database)

        Returns:
            True if reset successful, False otherwise

        Example:
            >>> # Reset after fixing issue
            >>> guard.reset(reason="Fixed configuration issue")
            >>>
            >>> # Only reset manual stops
            >>> guard.reset(require_manual=True, reason="Manual override cleared")
        """
        if require_manual and self.state != CircuitBreakerState.MANUAL:
            logger.error(
                f"Cannot reset circuit breaker: state is {self.state.value}, "
                f"not MANUAL (use require_manual=False to force reset)"
            )
            return False

        old_state = self.state.value
        self.state = CircuitBreakerState.CLOSED
        self.consecutive_losses = 0

        # Log reset to database
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO violations (
                    timestamp, reason, balance, drawdown,
                    consecutive_losses, state
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                f"RESET: {reason} (from {old_state})",
                self.current_balance,
                self.get_drawdown(),
                0,  # Reset consecutive losses
                self.state.value
            ))
            conn.commit()

        logger.warning(
            f"✅ Circuit breaker RESET: {old_state} → CLOSED (reason: {reason})"
        )
        return True

    def get_state(self) -> CircuitBreakerState:
        """Get current circuit breaker state."""
        return self.state

    def get_stats(self) -> Dict:
        """Get safety statistics."""
        # Calculate trade counts
        now = datetime.now()
        all_trades = []
        for trades in self.symbol_trade_counts.values():
            all_trades.extend(trades)

        trades_last_hour = len([
            ts for ts in all_trades if now - ts < timedelta(hours=1)
        ])
        trades_today = len([
            ts for ts in all_trades if now - ts < timedelta(days=1)
        ])

        return {
            "state": self.state.value,
            "balance": self.current_balance,
            "peak_balance": self.peak_balance,
            "drawdown": self.get_drawdown(),
            "drawdown_pct": self.get_drawdown() * 100,
            "consecutive_losses": self.consecutive_losses,
            "trades_last_hour": trades_last_hour,
            "trades_today": trades_today,
            "violations": len(self.violations),
            "last_violation": self.violations[-1] if self.violations else None,
        }

    def get_violations(self) -> List[Dict]:
        """Get all safety violations."""
        return self.violations.copy()

    def get_threshold_proximity(self) -> Dict[str, float]:
        """
        Get how close we are to each circuit breaker threshold.

        Returns values from 0.0 (far from limit) to 1.0+ (at or exceeding limit).
        Values > 0.8 indicate approaching danger zone.

        Returns:
            Dict mapping threshold name to proximity ratio:
            - drawdown_pct: Current drawdown / max_drawdown
            - consecutive_losses_pct: Current losses / max_consecutive_losses
            - hourly_trades_pct: Trades last hour / max_trades_per_hour (per symbol avg)
            - daily_trades_pct: Trades today / max_trades_per_day (per symbol avg)

        Example:
            >>> proximity = guard.get_threshold_proximity()
            >>> if proximity["drawdown_pct"] > 0.8:
            >>>     print("Warning: Approaching drawdown limit!")
        """
        # Calculate trade counts
        now = datetime.now()
        all_trades = []
        for trades in self.symbol_trade_counts.values():
            all_trades.extend(trades)

        trades_last_hour = len([
            ts for ts in all_trades if now - ts < timedelta(hours=1)
        ])
        trades_today = len([
            ts for ts in all_trades if now - ts < timedelta(days=1)
        ])

        # Calculate number of active symbols (with any trades)
        active_symbols = len([s for s in self.symbol_trade_counts.values() if s])
        active_symbols = max(1, active_symbols)  # Avoid division by zero

        # Calculate proximity ratios (0.0 = safe, 1.0 = at limit, >1.0 = exceeded)
        return {
            "drawdown_pct": self.get_drawdown() / self.max_drawdown if self.max_drawdown > 0 else 0.0,
            "consecutive_losses_pct": self.consecutive_losses / self.max_consecutive_losses if self.max_consecutive_losses > 0 else 0.0,
            "hourly_trades_pct": (trades_last_hour / active_symbols) / self.max_trades_per_hour if self.max_trades_per_hour > 0 else 0.0,
            "daily_trades_pct": (trades_today / active_symbols) / self.max_trades_per_day if self.max_trades_per_day > 0 else 0.0,
        }


class ConnectionMonitor:
    """
    Monitors WebSocket connections and triggers reconnection.

    Example:
        >>> monitor = ConnectionMonitor(max_reconnects=5, timeout=30)
        >>> monitor.record_heartbeat()
        >>> if monitor.should_reconnect():
        ...     # Reconnect WebSocket
    """

    def __init__(
        self,
        max_reconnects: int = 5,
        timeout: int = 30,
        heartbeat_interval: int = 10,
    ):
        """
        Initialize connection monitor.

        Args:
            max_reconnects: Maximum reconnection attempts
            timeout: Connection timeout in seconds
            heartbeat_interval: Expected heartbeat interval
        """
        self.max_reconnects = max_reconnects
        self.timeout = timeout
        self.heartbeat_interval = heartbeat_interval

        self.reconnect_count = 0
        self.last_heartbeat = datetime.now()
        self.connected = True

    def record_heartbeat(self):
        """Record successful heartbeat."""
        self.last_heartbeat = datetime.now()
        self.connected = True

    def should_reconnect(self) -> tuple[bool, str]:
        """
        Check if reconnection is needed.

        Returns:
            Tuple of (should_reconnect, reason)
        """
        now = datetime.now()
        time_since_heartbeat = (now - self.last_heartbeat).total_seconds()

        if time_since_heartbeat > self.timeout:
            if self.reconnect_count >= self.max_reconnects:
                return True, f"Max reconnects ({self.max_reconnects}) exceeded"

            self.reconnect_count += 1
            return True, f"Timeout ({time_since_heartbeat:.0f}s > {self.timeout}s)"

        return False, "OK"

    def reset_reconnects(self):
        """Reset reconnection counter after successful reconnection."""
        self.reconnect_count = 0
        logger.info("Connection monitor reset")

    def get_stats(self) -> Dict:
        """Get connection statistics."""
        return {
            "connected": self.connected,
            "reconnect_count": self.reconnect_count,
            "last_heartbeat": self.last_heartbeat.isoformat(),
            "seconds_since_heartbeat": (datetime.now() - self.last_heartbeat).total_seconds(),
        }
