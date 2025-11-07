"""
Data loaders for multi-asset data.

DEPRECATED: This module is deprecated. Use tools.market_data.DeltaLakeMarketDataProvider instead.

For Delta Lake data loading:
    from tools.market_data import DeltaLakeMarketDataProvider

    provider = DeltaLakeMarketDataProvider(
        table_path="s3://bucket/warehouse/data",
        endpoint_url="http://localhost:9000",
        access_key="minioadmin",
        secret_key="minioadmin"
    )
    df = provider.get_ohlcv("BTCUSDT", interval="5m", limit=100)
"""
import warnings
from .s3_loader import S3Loader as _S3Loader


class S3Loader(_S3Loader):
    """
    DEPRECATED: Use tools.market_data.DeltaLakeMarketDataProvider instead.

    This class is maintained for backward compatibility but will be removed
    in a future version.
    """

    def __init__(self, *args, **kwargs):
        warnings.warn(
            "S3Loader is deprecated and will be removed in a future version. "
            "Use tools.market_data.DeltaLakeMarketDataProvider instead:\n"
            "    from tools.market_data import DeltaLakeMarketDataProvider\n"
            "    provider = DeltaLakeMarketDataProvider(table_path=..., endpoint_url=...)",
            DeprecationWarning,
            stacklevel=2
        )
        super().__init__(*args, **kwargs)


__all__ = ["S3Loader"]
