"""
Executor for running samplers.
"""
from typing import Any, List, Union
from datetime import datetime

from .core.base import Sampler
from .core.result import SamplerResult
from .core.types import BackendType
from .engines.factory import SamplingEngineFactory
from .engines.base import SamplingEngine
from .exceptions import (
    SamplingValidationError,
    UnsupportedBackendError,
)


class SamplerExecutor:
    """
    Orchestrates sampler execution with backend engines.

    The executor provides a high-level interface for applying samplers:
    1. Creates the appropriate engine for the backend
    2. Applies samplers and returns results
    3. Tracks execution metadata

    Args:
        backend: Backend to use ('pandas', 'polars', or 'arrow'). Defaults to 'pandas'.
        engine: Optional pre-configured engine instance (overrides backend)

    Example:
        # Using default pandas backend
        executor = SamplerExecutor()
        bars = executor.apply(DollarVolumeBars(100000), tick_data)

        # Using polars backend
        executor = SamplerExecutor(backend='polars')
        bars = executor.apply(sampler, pl_dataframe)

        # Apply multiple samplers
        samplers = [
            DollarVolumeBars(100000),
            VolumeBars(10000),
        ]
        results = executor.apply_multiple(samplers, tick_data)
    """

    def __init__(
        self,
        backend: Union[str, BackendType] = 'pandas',
        engine: SamplingEngine = None,
    ):
        """
        Initialize the executor.

        Args:
            backend: Backend type to use
            engine: Optional pre-configured engine (overrides backend)
        """
        if engine is not None:
            self.engine = engine
            # Infer backend from engine type
            if hasattr(engine, '__class__'):
                engine_name = engine.__class__.__name__
                if 'Pandas' in engine_name:
                    self.backend = BackendType.PANDAS
                elif 'Polars' in engine_name:
                    self.backend = BackendType.POLARS
                elif 'Arrow' in engine_name:
                    self.backend = BackendType.ARROW
                else:
                    self.backend = BackendType.PANDAS
        else:
            # Create engine from backend
            if isinstance(backend, str):
                backend = BackendType(backend.lower())
            self.backend = backend
            self.engine = SamplingEngineFactory.create(backend)

    def apply(self, sampler: Sampler, data: Any) -> Any:
        """
        Apply a sampler to the data.

        Args:
            sampler: Sampler to apply
            data: Input data (format depends on backend)

        Returns:
            Transformed/aggregated data (format depends on backend)

        Raises:
            SamplingValidationError: If sampler parameters are invalid
            MissingFieldError: If required fields are missing
            InsufficientDataError: If not enough data
            SamplingComputationError: If operation fails

        Example:
            executor = SamplerExecutor()
            sampler = DollarVolumeBars(threshold=100000)
            bars = executor.apply(sampler, tick_data)
        """
        # Validate sampler parameters
        errors = sampler.validate_params()
        if errors:
            raise SamplingValidationError(
                f"Sampler validation failed: {'; '.join(errors)}"
            )

        # Execute sampling
        result = sampler.apply(data, self.engine)

        return result

    def apply_with_metadata(
        self,
        sampler: Sampler,
        data: Any,
    ) -> tuple[Any, SamplerResult]:
        """
        Apply a sampler and return both the result and metadata.

        Args:
            sampler: Sampler to apply
            data: Input data

        Returns:
            Tuple of (transformed_data, sampler_result)

        Example:
            executor = SamplerExecutor()
            bars, metadata = executor.apply_with_metadata(sampler, tick_data)
            print(f"Compression ratio: {metadata.compression_ratio:.2f}x")
        """
        # Get input length
        input_rows = self.engine.get_length(data)

        # Record start time
        start_time = datetime.now()

        # Execute sampling
        result_data = self.apply(sampler, data)

        # Get output length
        output_rows = self.engine.get_length(result_data)

        # Compute compression ratio
        compression_ratio = input_rows / output_rows if output_rows > 0 else 0

        # Create result metadata
        metadata = SamplerResult(
            sampler_name=sampler.spec.name,
            sampler_type=sampler.spec.sampler_type,
            backend=self.backend,
            input_rows=input_rows,
            output_rows=output_rows,
            compression_ratio=compression_ratio,
            params=sampler.spec.params,
            timestamp=start_time,
        )

        return result_data, metadata

    def apply_multiple(
        self,
        samplers: List[Sampler],
        data: Any,
    ) -> List[Any]:
        """
        Apply multiple samplers sequentially on the same data.

        Each sampler is applied to the original data independently.

        Args:
            samplers: List of samplers to apply
            data: Input data

        Returns:
            List of transformed data results (one per sampler)

        Example:
            executor = SamplerExecutor()
            samplers = [
                DollarVolumeBars(100000),
                VolumeBars(10000),
                TickBars(100),
            ]
            results = executor.apply_multiple(samplers, tick_data)
            dv_bars, vol_bars, tick_bars = results
        """
        results = []

        for sampler in samplers:
            result = self.apply(sampler, data)
            results.append(result)

        return results

    def apply_chain(
        self,
        samplers: List[Sampler],
        data: Any,
    ) -> Any:
        """
        Apply multiple samplers in a chain (pipeline).

        Each sampler is applied to the output of the previous sampler,
        allowing for multi-stage processing pipelines.

        Args:
            samplers: List of samplers to apply in order
            data: Input data

        Returns:
            Final transformed data after all samplers

        Example:
            executor = SamplerExecutor()
            # First create dollar volume bars, then aggregate to daily
            samplers = [
                DollarVolumeBars(100000),
                TimeAggregator(
                    frequency='1D',
                    aggregation_map={
                        'close': 'last',
                        'volume': 'sum',
                        'high': 'max',
                        'low': 'min',
                    },
                ),
            ]
            daily_bars = executor.apply_chain(samplers, tick_data)
        """
        result = data

        for sampler in samplers:
            result = self.apply(sampler, result)

        return result

    def get_backend(self) -> BackendType:
        """
        Get the current backend type.

        Returns:
            BackendType enum value
        """
        return self.backend

    def change_backend(self, backend: Union[str, BackendType]) -> None:
        """
        Change the backend engine.

        Args:
            backend: New backend to use

        Example:
            executor = SamplerExecutor(backend='pandas')
            # ... do some work with pandas ...
            executor.change_backend('polars')
            # ... now using polars ...
        """
        if isinstance(backend, str):
            backend = BackendType(backend.lower())

        self.backend = backend
        self.engine = SamplingEngineFactory.create(backend)

    @staticmethod
    def available_backends() -> List[str]:
        """
        Get list of available backends.

        Returns:
            List of backend names that are installed and available

        Example:
            backends = SamplerExecutor.available_backends()
            print(f"Available backends: {backends}")
        """
        return SamplingEngineFactory.available_backends()
