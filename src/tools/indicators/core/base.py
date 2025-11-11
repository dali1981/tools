"""
Base classes and specifications for indicators.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, TYPE_CHECKING

from .types import IndicatorType

if TYPE_CHECKING:
    from ..engines.base import ComputeEngine


@dataclass(frozen=True)
class IndicatorSpec:
    """
    Immutable specification for an indicator.

    This represents the "concept" of an indicator - what it computes,
    what inputs it needs, and what outputs it produces. It is completely
    independent of how the computation is performed or what backend is used.

    Attributes:
        name: Unique identifier for this indicator instance (e.g., "SMA_20")
        indicator_type: Category of the indicator (TREND, MOMENTUM, etc.)
        params: Parameters used for computation (e.g., {"period": 20})
        input_fields: List of columns required from input data
        output_fields: List of columns that will be added to output
    """
    name: str
    indicator_type: IndicatorType
    params: Dict[str, Any]
    input_fields: List[str]
    output_fields: List[str]

    def __post_init__(self):
        """Validate the specification."""
        if not self.name:
            raise ValueError("Indicator name cannot be empty")
        if not self.input_fields:
            raise ValueError("Indicator must have at least one input field")
        if not self.output_fields:
            raise ValueError("Indicator must have at least one output field")
        if len(self.output_fields) != 1:
            raise ValueError(
                f"Indicators must have exactly one output field. "
                f"Got {len(self.output_fields)}: {self.output_fields}. "
                f"Multi-output indicators (e.g., MACD) should be split into "
                f"separate indicator classes (e.g., MACDLine, MACDSignal, MACDHistogram)."
            )


class Indicator(ABC):
    """
    Abstract base class for all indicators.

    Indicators are backend-agnostic - they define WHAT to compute but not HOW.
    The actual computation is delegated to a ComputeEngine which handles the
    backend-specific implementation.

    Subclasses must implement:
    - spec property: Returns the IndicatorSpec for this indicator
    - validate_params: Validates indicator parameters
    - compute: Performs the indicator calculation using the provided engine
    """

    @property
    @abstractmethod
    def spec(self) -> IndicatorSpec:
        """
        Return the specification for this indicator.

        Returns:
            IndicatorSpec describing this indicator's inputs, outputs, and parameters
        """
        pass

    @property
    def output_field(self) -> str:
        """
        Get the output field name for this indicator.

        All indicators must have exactly one output field (validated in IndicatorSpec).
        This property provides a clean API to access it without indexing.

        Returns:
            The name of the output column that will be added to the data

        Example:
            >>> rsi = RSI(period=14)
            >>> rsi.output_field
            'rsi_14'
        """
        return self.spec.output_fields[0]

    def get_lookback_bars(self) -> int:
        """
        Get the minimum number of historical bars required for valid computation.

        This method determines how many bars of historical data the indicator needs
        before it can produce valid output. This is used by backtesting systems to
        ensure sufficient data is fetched before the first strategy execution.

        The default implementation checks for a 'period' parameter in the indicator's
        spec. Indicators with different requirements should override this method.

        Returns:
            Number of bars required for valid computation

        Example:
            >>> rsi = RSI(period=14)
            >>> rsi.get_lookback_bars()
            14
            >>> sma = SMA(period=50)
            >>> sma.get_lookback_bars()
            50
            >>> log_return = LogReturn(period=1)
            >>> log_return.get_lookback_bars()
            1

        Note:
            Indicators that don't have a period parameter (e.g., simple transforms)
            return 1 by default, indicating they need at least one bar of data.
        """
        # Check for 'period' attribute first (most common)
        if hasattr(self, 'period'):
            return self.period

        # Check spec params for 'period'
        if 'period' in self.spec.params:
            return self.spec.params['period']

        # Default: minimal lookback for indicators without period
        return 1

    @abstractmethod
    def validate_params(self) -> List[str]:
        """
        Validate indicator parameters.

        This should check all parameters for validity and return a list of
        error messages. If the list is empty, parameters are valid.

        Returns:
            List of error messages (empty if valid)

        Example:
            def validate_params(self):
                errors = []
                if self.period <= 0:
                    errors.append("Period must be positive")
                if self.period > 1000:
                    errors.append("Period is unreasonably large")
                return errors
        """
        pass

    @abstractmethod
    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        """
        Compute the indicator values using the provided engine.

        This method should:
        1. Validate that required fields exist in data
        2. Check for sufficient data points
        3. Call appropriate engine methods to perform computation
        4. Return the computed values in the engine's native format

        Args:
            data: Input data (format depends on engine - DataFrame, Table, etc.)
            engine: ComputeEngine to use for computation

        Returns:
            Computed indicator values (format depends on engine)

        Raises:
            MissingFieldError: If required fields are not in data
            InsufficientDataError: If not enough data points for computation
            IndicatorComputationError: If computation fails
        """
        pass

    def __repr__(self) -> str:
        """String representation of the indicator."""
        return f"{self.__class__.__name__}({self.spec.params})"
