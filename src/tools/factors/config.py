"""
Configuration for factor analysis and backtesting.

This module contains the single source of truth for:
- Data paths
- Available symbols
- Default parameters

Generated from actual MinIO warehouse contents.
"""

# ==============================================================================
# Data Paths
# ==============================================================================

# Default table path for liquid_100_5m dataset
DEFAULT_TABLE_PATH = 's3://binance-data/warehouse/liquid_100_5m'

# Local example data paths (for testing without S3/MinIO)
LOCAL_EXAMPLES_DIR = 'examples'
LOCAL_PARQUET_FILES = {
    'btcusdt_100k': 'examples/btcusdt_fractional_indicators_100k.parquet',
    'btcusdt_normalized': 'examples/btcusdt_normalized_bars.parquet',
}

# Default MinIO endpoint
DEFAULT_ENDPOINT_URL = 'http://localhost:9000'

# Default credentials (change for production!)
DEFAULT_ACCESS_KEY = 'minioadmin'
DEFAULT_SECRET_KEY = 'minioadmin'

# ==============================================================================
# Available Symbols
# ==============================================================================
# Auto-generated from MinIO warehouse on 2025-11-04
# Total: 101 symbols (100 regular + 1INCHUSDT with underscore prefix)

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

# Note: 1INCHUSDT exists as '_1_inchusdt_5m' in MinIO but is excluded from this list
# due to the leading underscore causing filesystem issues. It can be accessed directly
# if needed, but is not included in the standard symbol selection.

# ==============================================================================
# Helper Functions
# ==============================================================================

def get_symbols(n: int = None) -> list:
    """
    Get N symbols from available symbols.

    Args:
        n: Number of symbols to return. If None, returns all available symbols.

    Returns:
        List of symbol names

    Raises:
        ValueError: If n is invalid
    """
    if n is None:
        return AVAILABLE_SYMBOLS.copy()

    if n < 1:
        raise ValueError(f"n must be at least 1, got {n}")

    if n > len(AVAILABLE_SYMBOLS):
        raise ValueError(
            f"n must be at most {len(AVAILABLE_SYMBOLS)}, got {n}. "
            f"Only {len(AVAILABLE_SYMBOLS)} symbols available."
        )

    return AVAILABLE_SYMBOLS[:n]


def get_default_loader_config():
    """
    Get default configuration for S3Loader.

    Returns:
        Dict with default S3Loader parameters
    """
    return {
        'table_path': DEFAULT_TABLE_PATH,
        'endpoint_url': DEFAULT_ENDPOINT_URL,
        'access_key': DEFAULT_ACCESS_KEY,
        'secret_key': DEFAULT_SECRET_KEY,
    }
