"""
Custom exceptions for the execution module.

This module defines exception classes for various error conditions that can
occur during order execution, portfolio management, and streaming operations.
"""


class ExecutionError(Exception):
    """Base exception for execution module errors."""
    pass


class OrderExecutionError(ExecutionError):
    """Raised when order execution fails."""
    pass


class InsufficientBalanceError(ExecutionError):
    """Raised when there is insufficient balance to execute an order."""
    pass


class InvalidOrderError(ExecutionError):
    """Raised when an order is invalid (size, price, etc.)."""
    pass


class ExchangeAPIError(ExecutionError):
    """Raised when an exchange API call fails."""
    pass


class PositionError(ExecutionError):
    """Raised when there is an error with position management."""
    pass


class StreamError(ExecutionError):
    """Raised when there is an error with data streaming."""
    pass


class SafetyViolationError(ExecutionError):
    """Raised when a safety rule is violated (circuit breaker triggered)."""
    pass
