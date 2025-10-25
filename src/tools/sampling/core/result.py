"""
Result types for sampling operations.
"""
from dataclasses import dataclass
from typing import Any, Dict, Optional
from datetime import datetime

from .types import SamplerType, BackendType


@dataclass
class SamplerResult:
    """
    Result of a sampling operation.

    This captures metadata about the sampling process for tracking and debugging.

    Attributes:
        sampler_name: Name of the sampler that produced this result
        sampler_type: Type of sampler (INFORMATION_DRIVEN, TIME_BASED, etc.)
        backend: Backend used for computation
        input_rows: Number of rows in input data
        output_rows: Number of rows in output data
        compression_ratio: Ratio of input to output rows
        params: Parameters used for sampling
        timestamp: When the sampling was performed
        metadata: Additional sampler-specific metadata
    """
    sampler_name: str
    sampler_type: SamplerType
    backend: BackendType
    input_rows: int
    output_rows: int
    compression_ratio: float
    params: Dict[str, Any]
    timestamp: datetime
    metadata: Optional[Dict[str, Any]] = None

    def __post_init__(self):
        """Validate the result."""
        if self.input_rows < 0:
            raise ValueError("input_rows cannot be negative")
        if self.output_rows < 0:
            raise ValueError("output_rows cannot be negative")
        if self.input_rows > 0 and self.output_rows == 0:
            raise ValueError("Sampling produced no output rows")

    def __repr__(self) -> str:
        """String representation."""
        return (
            f"SamplerResult(sampler={self.sampler_name}, "
            f"backend={self.backend.value}, "
            f"input={self.input_rows}, "
            f"output={self.output_rows}, "
            f"compression={self.compression_ratio:.2f}x)"
        )
