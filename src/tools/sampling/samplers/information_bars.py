"""
Information-driven bar samplers.

These samplers create bars based on information flow rather than fixed time intervals:
- DollarVolumeBars: Sample when cumulative dollar volume reaches threshold
- VolumeBars: Sample when cumulative volume reaches threshold
- TickBars: Sample every N ticks
"""
from typing import Any, Dict, List

from ..core.base import Sampler, SamplerSpec
from ..core.types import SamplerType
from ..engines.base import SamplingEngine
from ..exceptions import SamplingValidationError


class DollarVolumeBars(Sampler):
    """
    Create bars sampled by dollar volume.

    A new bar is created each time cumulative dollar volume (price × volume)
    reaches the threshold. This provides information-driven sampling where bars
    are denser during high-activity periods and sparser during low-activity periods.

    Args:
        threshold: Dollar volume threshold for creating a new bar
        price_field: Name of price column (default: 'price')
        volume_field: Name of volume column (default: 'volume')

    Example:
        # Create bars every $100,000 of dollar volume
        sampler = DollarVolumeBars(threshold=100000)
        bars = executor.sample(sampler, tick_data)
    """

    def __init__(
        self,
        threshold: float,
        price_field: str = 'price',
        volume_field: str = 'volume',
    ):
        self.threshold = threshold
        self.price_field = price_field
        self.volume_field = volume_field

        # Validate parameters on initialization
        errors = self.validate_params()
        if errors:
            raise SamplingValidationError(
                f"Invalid parameters for DollarVolumeBars: {'; '.join(errors)}"
            )

    @property
    def spec(self) -> SamplerSpec:
        """Return the specification for this sampler."""
        return SamplerSpec(
            name=f"DollarVolumeBars_{int(self.threshold)}",
            sampler_type=SamplerType.INFORMATION_DRIVEN,
            params={
                "threshold": self.threshold,
                "price_field": self.price_field,
                "volume_field": self.volume_field,
            },
            required_fields=[self.price_field, self.volume_field],
            output_fields=["bar_id", "open", "high", "low", "close", "volume"],
            aggregation_map={
                self.price_field: "ohlc",
                self.volume_field: "sum",
            },
        )

    def validate_params(self) -> List[str]:
        """Validate sampler parameters."""
        errors = []

        if self.threshold <= 0:
            errors.append("Threshold must be positive")

        if not self.price_field:
            errors.append("Price field cannot be empty")

        if not self.volume_field:
            errors.append("Volume field cannot be empty")

        return errors

    def apply(self, data: Any, engine: SamplingEngine) -> Any:
        """
        Apply dollar volume sampling using the provided engine.

        Args:
            data: Input tick data with price and volume
            engine: SamplingEngine to use for computation

        Returns:
            OHLCV bars sampled by dollar volume
        """
        # Validate required fields exist
        engine.validate_fields(data, [self.price_field, self.volume_field])

        # Check for sufficient data
        if engine.get_length(data) == 0:
            from ..exceptions import InsufficientDataError
            raise InsufficientDataError("Cannot apply sampler to empty data")

        # Delegate to engine for backend-specific implementation
        return engine.accumulate_information_bars(
            data=data,
            price_field=self.price_field,
            volume_field=self.volume_field,
            threshold=self.threshold,
            bar_type='dollar_volume',
        )


class VolumeBars(Sampler):
    """
    Create bars sampled by volume.

    A new bar is created each time cumulative volume reaches the threshold.
    This provides volume-based sampling independent of price.

    Args:
        threshold: Volume threshold for creating a new bar
        price_field: Name of price column (default: 'price')
        volume_field: Name of volume column (default: 'volume')

    Example:
        # Create bars every 10,000 units of volume
        sampler = VolumeBars(threshold=10000)
        bars = executor.sample(sampler, tick_data)
    """

    def __init__(
        self,
        threshold: float,
        price_field: str = 'price',
        volume_field: str = 'volume',
    ):
        self.threshold = threshold
        self.price_field = price_field
        self.volume_field = volume_field

        # Validate parameters on initialization
        errors = self.validate_params()
        if errors:
            raise SamplingValidationError(
                f"Invalid parameters for VolumeBars: {'; '.join(errors)}"
            )

    @property
    def spec(self) -> SamplerSpec:
        """Return the specification for this sampler."""
        return SamplerSpec(
            name=f"VolumeBars_{int(self.threshold)}",
            sampler_type=SamplerType.INFORMATION_DRIVEN,
            params={
                "threshold": self.threshold,
                "price_field": self.price_field,
                "volume_field": self.volume_field,
            },
            required_fields=[self.price_field, self.volume_field],
            output_fields=["bar_id", "open", "high", "low", "close", "volume"],
            aggregation_map={
                self.price_field: "ohlc",
                self.volume_field: "sum",
            },
        )

    def validate_params(self) -> List[str]:
        """Validate sampler parameters."""
        errors = []

        if self.threshold <= 0:
            errors.append("Threshold must be positive")

        if not self.price_field:
            errors.append("Price field cannot be empty")

        if not self.volume_field:
            errors.append("Volume field cannot be empty")

        return errors

    def apply(self, data: Any, engine: SamplingEngine) -> Any:
        """
        Apply volume sampling using the provided engine.

        Args:
            data: Input tick data with price and volume
            engine: SamplingEngine to use for computation

        Returns:
            OHLCV bars sampled by volume
        """
        # Validate required fields exist
        engine.validate_fields(data, [self.price_field, self.volume_field])

        # Check for sufficient data
        if engine.get_length(data) == 0:
            from ..exceptions import InsufficientDataError
            raise InsufficientDataError("Cannot apply sampler to empty data")

        # Delegate to engine for backend-specific implementation
        return engine.accumulate_information_bars(
            data=data,
            price_field=self.price_field,
            volume_field=self.volume_field,
            threshold=self.threshold,
            bar_type='volume',
        )


class TickBars(Sampler):
    """
    Create bars sampled by tick count.

    A new bar is created every N ticks. This provides the simplest form
    of information-driven sampling.

    Args:
        threshold: Number of ticks per bar
        price_field: Name of price column (default: 'price')
        volume_field: Name of volume column (default: 'volume')

    Example:
        # Create bars every 100 ticks
        sampler = TickBars(threshold=100)
        bars = executor.sample(sampler, tick_data)
    """

    def __init__(
        self,
        threshold: int,
        price_field: str = 'price',
        volume_field: str = 'volume',
    ):
        self.threshold = threshold
        self.price_field = price_field
        self.volume_field = volume_field

        # Validate parameters on initialization
        errors = self.validate_params()
        if errors:
            raise SamplingValidationError(
                f"Invalid parameters for TickBars: {'; '.join(errors)}"
            )

    @property
    def spec(self) -> SamplerSpec:
        """Return the specification for this sampler."""
        return SamplerSpec(
            name=f"TickBars_{self.threshold}",
            sampler_type=SamplerType.INFORMATION_DRIVEN,
            params={
                "threshold": self.threshold,
                "price_field": self.price_field,
                "volume_field": self.volume_field,
            },
            required_fields=[self.price_field, self.volume_field],
            output_fields=["bar_id", "open", "high", "low", "close", "volume"],
            aggregation_map={
                self.price_field: "ohlc",
                self.volume_field: "sum",
            },
        )

    def validate_params(self) -> List[str]:
        """Validate sampler parameters."""
        errors = []

        if not isinstance(self.threshold, int):
            errors.append("Threshold must be an integer")

        if self.threshold <= 0:
            errors.append("Threshold must be positive")

        if not self.price_field:
            errors.append("Price field cannot be empty")

        if not self.volume_field:
            errors.append("Volume field cannot be empty")

        return errors

    def apply(self, data: Any, engine: SamplingEngine) -> Any:
        """
        Apply tick sampling using the provided engine.

        Args:
            data: Input tick data with price and volume
            engine: SamplingEngine to use for computation

        Returns:
            OHLCV bars sampled by tick count
        """
        # Validate required fields exist
        engine.validate_fields(data, [self.price_field, self.volume_field])

        # Check for sufficient data
        if engine.get_length(data) == 0:
            from ..exceptions import InsufficientDataError
            raise InsufficientDataError("Cannot apply sampler to empty data")

        # Delegate to engine for backend-specific implementation
        return engine.accumulate_information_bars(
            data=data,
            price_field=self.price_field,
            volume_field=self.volume_field,
            threshold=float(self.threshold),
            bar_type='tick',
        )
