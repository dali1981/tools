"""
Executor for computing indicators using engines.
"""
from typing import Any, Union, List

from .core.base import Indicator
from .engines.base import ComputeEngine
from .engines.factory import EngineFactory
from .exceptions import IndicatorValidationError


class IndicatorExecutor:
    """
    Executor for computing indicators.

    This class bridges indicators with computation engines, handling validation
    and orchestrating the computation process.

    Example:
        # Create executor with default pandas engine
        executor = IndicatorExecutor()

        # Compute indicator
        sma = SMA(period=20)
        df_with_sma = executor.compute(sma, df)

        # Use different engine
        executor_polars = IndicatorExecutor(engine='polars')
        df_with_sma = executor_polars.compute(sma, polars_df)
    """

    def __init__(self, engine: Union[str, ComputeEngine] = 'pandas'):
        """
        Initialize the executor with a computation engine.

        Args:
            engine: Either a backend name ('pandas', 'polars', 'arrow') or a
                    ComputeEngine instance

        Raises:
            UnsupportedBackendError: If the specified backend is not available
        """
        if isinstance(engine, str):
            self.engine = EngineFactory.create(engine)
        elif isinstance(engine, ComputeEngine):
            self.engine = engine
        else:
            raise TypeError(
                f"engine must be a string or ComputeEngine instance, got {type(engine).__name__}"
            )

    def validate_indicator(self, indicator: Indicator) -> None:
        """
        Validate indicator parameters.

        Args:
            indicator: Indicator to validate

        Raises:
            IndicatorValidationError: If validation fails
        """
        errors = indicator.validate_params()
        if errors:
            error_msg = "\n".join(f"  - {error}" for error in errors)
            raise IndicatorValidationError(
                f"Indicator validation failed for {indicator.__class__.__name__}:\n{error_msg}"
            )

    def compute(self, indicator: Indicator, data: Any, validate: bool = True) -> Any:
        """
        Compute a single indicator.

        Args:
            indicator: Indicator to compute
            data: Input data (format depends on engine)
            validate: Whether to validate indicator parameters (default: True)

        Returns:
            Data with indicator column added

        Raises:
            IndicatorValidationError: If validation fails
            MissingFieldError: If required fields are missing
            InsufficientDataError: If not enough data points
            IndicatorComputationError: If computation fails

        Example:
            sma = SMA(period=20, field='close')
            df_with_sma = executor.compute(sma, df)
        """
        # Validate indicator parameters
        if validate:
            self.validate_indicator(indicator)

        # Compute indicator values using the indicator's compute method
        indicator_values = indicator.compute(data, self.engine)

        # Get output column name from spec
        output_col = indicator.spec.output_fields[0]

        # Add indicator values to data
        return self.engine.add_column(data, output_col, indicator_values)

    def compute_multiple(
        self,
        indicators: List[Indicator],
        data: Any,
        validate: bool = True
    ) -> Any:
        """
        Compute multiple indicators sequentially.

        Indicators are computed in the order provided, which allows later indicators
        to depend on earlier ones (e.g., MACD Signal depends on MACD Line).

        Args:
            indicators: List of indicators to compute
            data: Input data
            validate: Whether to validate indicator parameters (default: True)

        Returns:
            Data with all indicator columns added

        Raises:
            IndicatorValidationError: If any validation fails
            MissingFieldError: If required fields are missing
            InsufficientDataError: If not enough data points
            IndicatorComputationError: If any computation fails

        Example:
            indicators = [
                SMA(period=20),
                EMA(period=12),
                RSI(period=14),
            ]
            df_with_indicators = executor.compute_multiple(indicators, df)
        """
        result = data

        for indicator in indicators:
            result = self.compute(indicator, result, validate=validate)

        return result

    def get_engine_type(self) -> str:
        """
        Get the type of engine being used.

        Returns:
            Engine type name
        """
        return self.engine.__class__.__name__.replace('Engine', '').lower()

    def __repr__(self) -> str:
        """String representation of the executor."""
        return f"IndicatorExecutor(engine={self.get_engine_type()})"
