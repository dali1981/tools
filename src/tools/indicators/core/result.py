"""
Result types for indicator computations.
"""
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class IndicatorResult:
    """
    Container for indicator computation results.

    This provides a standardized way to return computation results along with
    metadata about the computation.

    Attributes:
        values: The computed indicator values (format depends on backend)
        metadata: Additional information about the computation
        schema: Optional schema information (primarily for Arrow backend)
    """
    values: Any
    metadata: Dict[str, Any]
    schema: Optional[Any] = None

    def __post_init__(self):
        """Validate that metadata is provided."""
        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a dictionary")
