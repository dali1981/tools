"""
Symbol selection utilities for multi-asset portfolios.

Provides functions to select N symbols from the liquid_100 dataset.
"""
from typing import List

# Available symbols from liquid_100_5m dataset
# Auto-generated from MinIO warehouse on 2025-11-04
# Total: 100 symbols
AVAILABLE_SYMBOLS = [
    'AAVEUSDT', 'ADAUSDT', 'ALGOUSDT', 'ANKRUSDT', 'APEUSDT',
    'APTUSDT', 'ARBUSDT', 'ARUSDT', 'ATOMUSDT', 'AVAXUSDT',
    'AXSUSDT', 'BALUSDT', 'BANDUSDT', 'BATUSDT', 'BCHUSDT',
    'BEAMXUSDT', 'BNBUSDT', 'BONKUSDT', 'BTCUSDT', 'CAKEUSDT',
    'CELOUSDT', 'CHZUSDT', 'COMPUSDT', 'CRVUSDT', 'DASHUSDT',
    'DGBUSDT', 'DOGEUSDT', 'DOTUSDT', 'DYDXUSDT', 'EGLDUSDT',
    'ENJUSDT', 'EOSUSDT', 'ETCUSDT', 'ETHUSDT', 'FILUSDT',
    'FLOKIUSDT', 'FLOWUSDT', 'FLUXUSDT', 'FTMUSDT', 'GALAUSDT',
    'GMXUSDT', 'GRTUSDT', 'HBARUSDT', 'ICPUSDT', 'ICXUSDT',
    'IMXUSDT', 'INJUSDT', 'IOTAUSDT', 'KNCUSDT', 'KSMUSDT',
    'LDOUSDT', 'LINKUSDT', 'LSKUSDT', 'LTCUSDT', 'MANAUSDT',
    'MANTAUSDT', 'METISUSDT', 'MKRUSDT', 'NEARUSDT', 'NEOUSDT',
    'ONEUSDT', 'ONTUSDT', 'OPUSDT', 'ORDIUSDT', 'PENDLEUSDT',
    'PEPEUSDT', 'POLYXUSDT', 'QNTUSDT', 'QTUMUSDT', 'RDNTUSDT',
    'RENDERUSDT', 'RLCUSDT', 'ROSEUSDT', 'RUNEUSDT', 'RVNUSDT',
    'SANDUSDT', 'SCRTUSDT', 'SCUSDT', 'SHIBUSDT', 'SKLUSDT',
    'SNXUSDT', 'SOLUSDT', 'STRKUSDT', 'STXUSDT', 'SUIUSDT',
    'SUSHIUSDT', 'THETAUSDT', 'TONUSDT', 'TRXUSDT', 'UNIUSDT',
    'VETUSDT', 'WANUSDT', 'WAXPUSDT', 'WIFUSDT', 'XLMUSDT',
    'XRPUSDT', 'YFIUSDT', 'ZECUSDT', 'ZILUSDT', 'ZRXUSDT',
]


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

        # Use with DeltaLakeMarketDataProvider
        from tools.factors import get_liquid_100_symbols
        from tools.market_data import DeltaLakeMarketDataProvider

        provider = DeltaLakeMarketDataProvider(
            table_path="s3://binance-data/warehouse/liquid_100_5m",
            endpoint_url="http://localhost:9000"
        )
        symbols = get_liquid_100_symbols(50)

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
