"""
Multi-backend sampling library for trading data.

This library provides tools for resampling and aggregating trading data:
- Information-driven bars (dollar volume, volume, tick)
- Time-based aggregation (daily stats, downsampling)
- Multi-backend support (pandas, polars, pyarrow)

Architecture:
- **Samplers**: Backend-agnostic sampler implementations
- **Engines**: Backend-specific computation implementations
- **Executor**: Orchestrates sampler execution

Example:
    from tools.sampling import DollarVolumeBars, SamplerExecutor

    # Create sampler
    sampler = DollarVolumeBars(threshold=100000)

    # Execute with pandas backend
    executor = SamplerExecutor(backend='pandas')
    bars = executor.sample(sampler, tick_data)

    # Time-based aggregation for daily stats
    from tools.sampling import TimeAggregator

    daily_sampler = TimeAggregator(
        frequency='1D',
        aggregation_map={
            'returns': 'mean',
            'returns_std': 'std',
            'volume': 'sum',
        }
    )
    daily_stats = executor.sample(daily_sampler, intraday_data)
"""

# Core abstractions
from .core import (
    Sampler,
    SamplerSpec,
    SamplerResult,
    SamplerType,
    AggregationMethod,
    BackendType,
)

# Engines
from .engines import (
    SamplingEngine,
    PandasSamplingEngine,
    PolarsSamplingEngine,
    ArrowSamplingEngine,
    SamplingEngineFactory,
)

# Executor
from .executor import SamplerExecutor

# Samplers
from .samplers import (
    # Information-driven bars
    DollarVolumeBars,
    VolumeBars,
    TickBars,
    # Time-based aggregation
    TimeAggregator,
    GroupedAggregator,
    GroupedZScore,
)

# Exceptions
from .exceptions import (
    SamplingError,
    SamplingValidationError,
    SamplingComputationError,
    InsufficientDataError,
    MissingFieldError,
    UnsupportedBackendError,
    EngineCompatibilityError,
    SamplerNotFoundError,
)

__version__ = "0.1.0"

__all__ = [
    # Core
    "Sampler",
    "SamplerSpec",
    "SamplerResult",
    "SamplerType",
    "AggregationMethod",
    "BackendType",
    # Engines
    "SamplingEngine",
    "PandasSamplingEngine",
    "PolarsSamplingEngine",
    "ArrowSamplingEngine",
    "SamplingEngineFactory",
    # Executor
    "SamplerExecutor",
    # Information-Driven Samplers
    "DollarVolumeBars",
    "VolumeBars",
    "TickBars",
    # Time-Based Samplers
    "TimeAggregator",
    "GroupedAggregator",
    "GroupedZScore",
    # Exceptions
    "SamplingError",
    "SamplingValidationError",
    "SamplingComputationError",
    "InsufficientDataError",
    "MissingFieldError",
    "UnsupportedBackendError",
    "EngineCompatibilityError",
    "SamplerNotFoundError",
]
