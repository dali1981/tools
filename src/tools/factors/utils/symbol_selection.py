"""
Symbol selection utilities for multi-asset portfolios.

Provides functions to select N symbols from the liquid_100 dataset.
Symbols are loaded from the config module which reflects actual MinIO data.
"""
from typing import List
from ..config import AVAILABLE_SYMBOLS


def get_liquid_100_symbols(n: int = None) -> List[str]:
    """
    Get N symbols from the liquid_100_5m dataset.

    Args:
        n: Number of symbols to return. If None, returns all available symbols.
           Valid options: any number from 1 to len(AVAILABLE_SYMBOLS)
           Common choices: 20, 50, 100

    Returns:
        List of symbol names (e.g., ['BTCUSDT', 'ETHUSDT', ...])

    Raises:
        ValueError: If n is invalid

    Example:
        # Get all available symbols
        symbols = get_liquid_100_symbols()

        # Get first 20 symbols
        symbols = get_liquid_100_symbols(20)

        # Use with S3Loader
        from tools.factors import S3Loader, get_liquid_100_symbols
        from tools.factors.config import DEFAULT_TABLE_PATH

        data_loader = S3Loader(
            table_path=DEFAULT_TABLE_PATH,
            symbols=get_liquid_100_symbols(50),
            ...
        )

    Note:
        The symbol list is auto-generated from actual MinIO data.
        Run examples/list_available_symbols.py to regenerate if data changes.
    """
    if n is None:
        return AVAILABLE_SYMBOLS.copy()

    if n < 1:
        raise ValueError(f"n must be at least 1, got {n}")

    if n > len(AVAILABLE_SYMBOLS):
        raise ValueError(
            f"n must be at most {len(AVAILABLE_SYMBOLS)}, got {n}. "
            f"Only {len(AVAILABLE_SYMBOLS)} symbols available in MinIO."
        )

    return AVAILABLE_SYMBOLS[:n]
