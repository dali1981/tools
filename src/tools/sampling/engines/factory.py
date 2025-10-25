"""
Factory for creating sampling engines.
"""
from typing import Union

from .base import SamplingEngine
from .pandas_engine import PandasSamplingEngine
from .polars_engine import PolarsSamplingEngine
from .arrow_engine import ArrowSamplingEngine
from ..core.types import BackendType
from ..exceptions import UnsupportedBackendError


class SamplingEngineFactory:
    """
    Factory for creating sampling engines based on backend type.

    This provides a centralized way to create engines and handles
    backend availability checking.
    """

    _engines = {
        BackendType.PANDAS: PandasSamplingEngine,
        BackendType.POLARS: PolarsSamplingEngine,
        BackendType.ARROW: ArrowSamplingEngine,
    }

    @classmethod
    def create(cls, backend: Union[str, BackendType]) -> SamplingEngine:
        """
        Create a sampling engine for the specified backend.

        Args:
            backend: Backend type ('pandas', 'polars', 'arrow') or BackendType enum

        Returns:
            Concrete SamplingEngine instance

        Raises:
            UnsupportedBackendError: If backend is not supported or not installed

        Example:
            engine = SamplingEngineFactory.create('pandas')
            engine = SamplingEngineFactory.create(BackendType.POLARS)
        """
        # Convert string to BackendType if needed
        if isinstance(backend, str):
            try:
                backend = BackendType(backend.lower())
            except ValueError:
                raise UnsupportedBackendError(
                    f"Unknown backend: '{backend}'. "
                    f"Supported backends: {[b.value for b in BackendType]}"
                )

        # Check if backend is supported
        if backend not in cls._engines:
            raise UnsupportedBackendError(
                f"Backend {backend.value} is not supported. "
                f"Supported backends: {[b.value for b in BackendType]}"
            )

        # Try to create the engine
        engine_class = cls._engines[backend]

        try:
            return engine_class()
        except ImportError as e:
            # Backend library not installed
            install_cmd = {
                BackendType.PANDAS: "pip install pandas",
                BackendType.POLARS: "pip install polars",
                BackendType.ARROW: "pip install pyarrow",
            }
            raise UnsupportedBackendError(
                f"Backend {backend.value} is not available. "
                f"Install it with: {install_cmd[backend]}"
            ) from e

    @classmethod
    def available_backends(cls) -> list[str]:
        """
        Get a list of available backends.

        Returns:
            List of backend names that can be used

        Example:
            backends = SamplingEngineFactory.available_backends()
            # ['pandas', 'polars', 'arrow']
        """
        available = []
        for backend in BackendType:
            try:
                cls.create(backend)
                available.append(backend.value)
            except UnsupportedBackendError:
                pass
        return available
