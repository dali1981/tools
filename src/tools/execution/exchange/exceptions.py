"""Exchange-specific exceptions."""


class ExchangeAPIError(Exception):
    """Base exception for exchange API errors."""
    pass


class InsufficientBalanceError(ExchangeAPIError):
    """Raised when account has insufficient balance for an operation."""
    pass


class InvalidOrderError(ExchangeAPIError):
    """Raised when order parameters are invalid."""
    pass


class RateLimitError(ExchangeAPIError):
    """Raised when exchange rate limit is exceeded."""
    pass
