"""
Factory for creating computation engines.
"""
from typing import Union

from .base import ComputeEngine
from .pandas_engine import PandasEngine
from .polars_engine import PolarsEngine
from .arrow_engine import ArrowEngine
from ..core.types import BackendType
from ..exceptions import UnsupportedBackendError


class EngineFactory:
    """
    Factory for creating computation engines.

    This provides a convenient way to create engines by name,
    with automatic validation of backend availability.
    """

    @staticmethod
    def create(backend: Union[str, BackendType] = "pandas") -> ComputeEngine:
        """
        Create a computation engine for the specified backend.

        Args:
            backend: Backend type ("pandas", "polars", or "arrow")

        Returns:
            ComputeEngine instance for the specified backend

        Raises:
            UnsupportedBackendError: If the backend is not available

        Example:
            engine = EngineFactory.create("pandas")
            engine = EngineFactory.create(BackendType.POLARS)
        """
        # Convert BackendType to string if needed
        if isinstance(backend, BackendType):
            backend = backend.value

        backend = backend.lower()

        if backend == "pandas":
            try:
                return PandasEngine()
            except ImportError as e:
                raise UnsupportedBackendError(
                    f"Pandas backend is not available. "
                    f"Install pandas: pip install pandas"
                ) from e

        elif backend == "polars":
            try:
                return PolarsEngine()
            except ImportError as e:
                raise UnsupportedBackendError(
                    f"Polars backend is not available. "
                    f"Install polars: pip install polars"
                ) from e

        elif backend == "arrow":
            try:
                return ArrowEngine()
            except ImportError as e:
                raise UnsupportedBackendError(
                    f"Arrow backend is not available. "
                    f"Install pyarrow: pip install pyarrow"
                ) from e

        else:
            raise UnsupportedBackendError(
                f"Unknown backend: '{backend}'. "
                f"Supported backends: pandas, polars, arrow"
            )

    @staticmethod
    def available_backends() -> list[str]:
        """
        Get list of available backends.

        Returns:
            List of backend names that are currently available

        Example:
            backends = EngineFactory.available_backends()
            # ['pandas', 'polars', 'arrow']
        """
        available = []

        # Check pandas
        try:
            import pandas
            available.append("pandas")
        except ImportError:
            pass

        # Check polars
        try:
            import polars
            available.append("polars")
        except ImportError:
            pass

        # Check pyarrow
        try:
            import pyarrow
            available.append("arrow")
        except ImportError:
            pass

        return available

    @staticmethod
    def is_available(backend: Union[str, BackendType]) -> bool:
        """
        Check if a backend is available.

        Args:
            backend: Backend type to check

        Returns:
            True if backend is available, False otherwise

        Example:
            if EngineFactory.is_available("polars"):
                engine = EngineFactory.create("polars")
        """
        if isinstance(backend, BackendType):
            backend = backend.value

        return backend.lower() in EngineFactory.available_backends()
