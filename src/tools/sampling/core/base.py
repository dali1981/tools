"""
Base classes and specifications for samplers.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, TYPE_CHECKING

from .types import SamplerType

if TYPE_CHECKING:
    from ..engines.base import SamplingEngine


@dataclass(frozen=True)
class SamplerSpec:
    """
    Immutable specification for a sampler.

    This represents the "concept" of a sampler - what it does,
    what inputs it needs, and what outputs it produces. It is completely
    independent of how the sampling is performed or what backend is used.

    Attributes:
        name: Unique identifier for this sampler instance (e.g., "DollarVolumeBars_100000")
        sampler_type: Category of the sampler (INFORMATION_DRIVEN, TIME_BASED, etc.)
        params: Parameters used for sampling (e.g., {"threshold": 100000})
        required_fields: List of columns required from input data
        output_fields: List of columns that will be in the output
        aggregation_map: Mapping of input fields to aggregation methods
    """
    name: str
    sampler_type: SamplerType
    params: Dict[str, Any]
    required_fields: List[str]
    output_fields: List[str]
    aggregation_map: Dict[str, str]

    def __post_init__(self):
        """Validate the specification."""
        if not self.name:
            raise ValueError("Sampler name cannot be empty")
        if not self.required_fields:
            raise ValueError("Sampler must have at least one required field")
        if not self.output_fields:
            raise ValueError("Sampler must have at least one output field")


class Sampler(ABC):
    """
    Abstract base class for all samplers.

    Samplers are backend-agnostic - they define WHAT to sample but not HOW.
    The actual computation is delegated to a SamplingEngine which handles the
    backend-specific implementation.

    Subclasses must implement:
    - spec property: Returns the SamplerSpec for this sampler
    - validate_params: Validates sampler parameters
    - sample: Performs the sampling using the provided engine
    """

    @property
    @abstractmethod
    def spec(self) -> SamplerSpec:
        """
        Return the specification for this sampler.

        Returns:
            SamplerSpec describing this sampler's inputs, outputs, and parameters
        """
        pass

    @abstractmethod
    def validate_params(self) -> List[str]:
        """
        Validate sampler parameters.

        This should check all parameters for validity and return a list of
        error messages. If the list is empty, parameters are valid.

        Returns:
            List of error messages (empty if valid)

        Example:
            def validate_params(self):
                errors = []
                if self.threshold <= 0:
                    errors.append("Threshold must be positive")
                return errors
        """
        pass

    @abstractmethod
    def apply(self, data: Any, engine: "SamplingEngine") -> Any:
        """
        Apply the sampler using the provided engine.

        This method should:
        1. Validate that required fields exist in data
        2. Check for sufficient data points
        3. Call appropriate engine methods to perform the operation
        4. Return the transformed/aggregated data in the engine's native format

        Args:
            data: Input data (format depends on engine - DataFrame, Table, etc.)
            engine: SamplingEngine to use for computation

        Returns:
            Transformed/aggregated data (format depends on engine)

        Raises:
            MissingFieldError: If required fields are not in data
            InsufficientDataError: If not enough data points
            SamplingError: If operation fails
        """
        pass

    def __repr__(self) -> str:
        """String representation of the sampler."""
        return f"{self.__class__.__name__}({self.spec.params})"
