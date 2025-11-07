"""
WebSocket Connection Monitor

Monitors WebSocket connection health and triggers reconnection when needed.

Example:
    >>> from tools.streaming.connection import ConnectionMonitor
    >>>
    >>> monitor = ConnectionMonitor(max_reconnects=5, timeout=30)
    >>> monitor.record_heartbeat()
    >>> should_reconnect, reason = monitor.should_reconnect()
"""

import logging
from datetime import datetime
from typing import Dict

logger = logging.getLogger(__name__)


class ConnectionMonitor:
    """
    Monitors WebSocket connections and triggers reconnection.

    Tracks heartbeats and determines when reconnection is needed
    based on timeout and maximum reconnection attempts.

    Example:
        >>> monitor = ConnectionMonitor(max_reconnects=5, timeout=30)
        >>> monitor.record_heartbeat()
        >>> should_reconnect, reason = monitor.should_reconnect()
        >>> if should_reconnect:
        ...     # Trigger reconnection logic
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
            max_reconnects: Maximum reconnection attempts before giving up
            timeout: Connection timeout in seconds
            heartbeat_interval: Expected heartbeat interval in seconds
        """
        self.max_reconnects = max_reconnects
        self.timeout = timeout
        self.heartbeat_interval = heartbeat_interval

        self.reconnect_count = 0
        self.last_heartbeat = datetime.now()
        self.connected = True

    def record_heartbeat(self):
        """
        Record successful heartbeat.

        Resets the heartbeat timer and marks connection as healthy.
        """
        self.last_heartbeat = datetime.now()
        self.connected = True

    def should_reconnect(self) -> tuple[bool, str]:
        """
        Check if reconnection is needed.

        Returns:
            Tuple of (should_reconnect: bool, reason: str)
            - should_reconnect: True if reconnection is needed
            - reason: Human-readable reason for reconnection decision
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
        """
        Reset reconnection counter after successful reconnection.

        Call this after a successful reconnection to reset the attempt counter.
        """
        self.reconnect_count = 0
        logger.info("Connection monitor reset")

    def get_stats(self) -> Dict:
        """
        Get connection statistics.

        Returns:
            Dictionary containing:
            - connected: Current connection status
            - reconnect_count: Number of reconnection attempts
            - last_heartbeat: ISO format timestamp of last heartbeat
            - seconds_since_heartbeat: Time since last heartbeat
        """
        return {
            "connected": self.connected,
            "reconnect_count": self.reconnect_count,
            "last_heartbeat": self.last_heartbeat.isoformat(),
            "seconds_since_heartbeat": (datetime.now() - self.last_heartbeat).total_seconds(),
        }
