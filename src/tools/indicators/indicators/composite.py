"""
Composite indicators that combine other indicator outputs.

These indicators perform arithmetic operations on pre-computed fields OR
inline-computed indicators, allowing flexible composition.
"""
from typing import Any, List, Union, TYPE_CHECKING
from ..core.base import Indicator, IndicatorSpec
from ..core.types import IndicatorType

if TYPE_CHECKING:
    from ..engines.base import ComputeEngine


def _resolve_source(
    source: Union[str, Indicator],
    data: Any,
    engine: "ComputeEngine"
) -> tuple[Any, str]:
    """
    Resolve a source to (data_with_field, field_name).

    If source is a string, return (data, source).
    If source is an Indicator, compute it inline and return (data_with_temp_field, temp_field_name).
    """
    if isinstance(source, str):
        # Source is a field name
        engine.validate_fields(data, [source])
        return data, source
    else:
        # Source is an Indicator - compute inline
        indicator_values = source.compute(data, engine)
        temp_field = f"_temp_{source.spec.output_fields[0]}"
        data_with_temp = engine.add_column(data, temp_field, indicator_values)
        return data_with_temp, temp_field


def _get_source_name(source: Union[str, Indicator]) -> str:
    """Get a name for the source (for spec naming)."""
    if isinstance(source, str):
        return source
    else:
        return source.spec.name


class ScalarMultiply(Indicator):
    """
    Multiply a field or indicator by a scalar: source * scalar.

    Args:
        source: Field name (str) or Indicator object
        scalar: Scalar value to multiply by

    Examples:
        # With field name
        scaled = ScalarMultiply(field='rsi_14', scalar=2.0)

        # With indicator (direct composition)
        scaled_rsi = ScalarMultiply(RSI(period=14, field='close'), 2.0)

        # Negate an indicator
        neg_momentum = ScalarMultiply(Momentum(period=10, field='close'), -1.0)
    """

    def __init__(self, source: Union[str, Indicator], scalar: float):
        self.source = source
        self.scalar = scalar
        self._source_is_indicator = not isinstance(source, str)

    @property
    def spec(self) -> IndicatorSpec:
        source_name = _get_source_name(self.source)
        # If source is indicator, use its input fields; otherwise use the field name
        if self._source_is_indicator:
            input_fields = self.source.spec.input_fields
        else:
            input_fields = [source_name]

        return IndicatorSpec(
            name=f"ScalarMul_{source_name}_{self.scalar}",
            indicator_type=IndicatorType.STATISTICAL,
            params={"source": source_name, "scalar": self.scalar},
            input_fields=input_fields,
            output_fields=[f"scalar_mul_{source_name}_{self.scalar}"]
        )

    def validate_params(self) -> List[str]:
        return []

    def get_lookback_bars(self) -> int:
        """
        Delegate to wrapped indicator if source is an indicator.

        Returns the lookback requirement of the wrapped indicator,
        since ScalarMultiply doesn't add any additional lookback requirement.
        """
        if isinstance(self.source, Indicator):
            return self.source.get_lookback_bars()
        return 1  # Field reference has no lookback requirement

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        data_with_field, field_name = _resolve_source(self.source, data, engine)
        return engine.multiply_scalar(data_with_field, field_name, self.scalar)


class Negate(Indicator):
    """
    Negate a field or indicator: -source.

    This is an alias for ScalarMultiply(source, -1.0).

    Args:
        source: Field name (str) or Indicator object

    Examples:
        # With field name
        neg_rsi = Negate(field='rsi_14')

        # With indicator (direct composition)
        neg_rsi = Negate(RSI(period=14, field='close'))
    """

    def __init__(self, source: Union[str, Indicator]):
        self.source = source
        self._source_is_indicator = not isinstance(source, str)

    @property
    def spec(self) -> IndicatorSpec:
        source_name = _get_source_name(self.source)
        # If source is indicator, use its input fields; otherwise use the field name
        if self._source_is_indicator:
            input_fields = self.source.spec.input_fields
        else:
            input_fields = [source_name]

        return IndicatorSpec(
            name=f"Negate_{source_name}",
            indicator_type=IndicatorType.STATISTICAL,
            params={"source": source_name},
            input_fields=input_fields,
            output_fields=[f"negate_{source_name}"]
        )

    def validate_params(self) -> List[str]:
        return []

    def get_lookback_bars(self) -> int:
        """Delegate to wrapped indicator if source is an indicator."""
        if isinstance(self.source, Indicator):
            return self.source.get_lookback_bars()
        return 1  # Field reference has no lookback requirement

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        data_with_field, field_name = _resolve_source(self.source, data, engine)
        return engine.multiply_scalar(data_with_field, field_name, -1.0)


class Minus(Indicator):
    """
    Subtract one field/indicator from another: source1 - source2.

    Args:
        source1: First source (field name or Indicator)
        source2: Second source (field name or Indicator)

    Examples:
        # With field names
        diff = Minus(field1='log_return_5', field2='log_return_1')

        # With indicators (direct composition)
        diff = Minus(
            LogReturn(field='close', period=5),
            LogReturn(field='close', period=1)
        )

        # Mixed
        diff = Minus(LogReturn(field='close', period=5), field2='log_return_1')
    """

    def __init__(self, source1: Union[str, Indicator], source2: Union[str, Indicator]):
        self.source1 = source1
        self.source2 = source2
        self._source1_is_indicator = not isinstance(source1, str)
        self._source2_is_indicator = not isinstance(source2, str)

    @property
    def spec(self) -> IndicatorSpec:
        name1 = _get_source_name(self.source1)
        name2 = _get_source_name(self.source2)

        # Collect input fields from both sources
        input_fields = []
        if self._source1_is_indicator:
            input_fields.extend(self.source1.spec.input_fields)
        else:
            input_fields.append(name1)
        if self._source2_is_indicator:
            input_fields.extend(self.source2.spec.input_fields)
        else:
            input_fields.append(name2)

        return IndicatorSpec(
            name=f"Minus_{name1}_{name2}",
            indicator_type=IndicatorType.STATISTICAL,
            params={"source1": name1, "source2": name2},
            input_fields=input_fields,
            output_fields=[f"minus_{name1}_{name2}"]
        )

    def validate_params(self) -> List[str]:
        return []

    def get_lookback_bars(self) -> int:
        """Return maximum lookback required by either source."""
        lookback1 = self.source1.get_lookback_bars() if isinstance(self.source1, Indicator) else 1
        lookback2 = self.source2.get_lookback_bars() if isinstance(self.source2, Indicator) else 1
        return max(lookback1, lookback2)

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        data_with_field1, field1 = _resolve_source(self.source1, data, engine)
        data_with_field2, field2 = _resolve_source(self.source2, data_with_field1, engine)
        return engine.subtract_columns(data_with_field2, field1, field2)


class Plus(Indicator):
    """
    Add two fields/indicators: source1 + source2.

    Args:
        source1: First source (field name or Indicator)
        source2: Second source (field name or Indicator)

    Examples:
        # With field names
        sum_ind = Plus(field1='sma_10', field2='sma_20')

        # With indicators (direct composition)
        sum_ind = Plus(SMA(period=10, field='close'), SMA(period=20, field='close'))
    """

    def __init__(self, source1: Union[str, Indicator], source2: Union[str, Indicator]):
        self.source1 = source1
        self.source2 = source2
        self._source1_is_indicator = not isinstance(source1, str)
        self._source2_is_indicator = not isinstance(source2, str)

    @property
    def spec(self) -> IndicatorSpec:
        name1 = _get_source_name(self.source1)
        name2 = _get_source_name(self.source2)

        # Collect input fields from both sources
        input_fields = []
        if self._source1_is_indicator:
            input_fields.extend(self.source1.spec.input_fields)
        else:
            input_fields.append(name1)
        if self._source2_is_indicator:
            input_fields.extend(self.source2.spec.input_fields)
        else:
            input_fields.append(name2)

        return IndicatorSpec(
            name=f"Plus_{name1}_{name2}",
            indicator_type=IndicatorType.STATISTICAL,
            params={"source1": name1, "source2": name2},
            input_fields=input_fields,
            output_fields=[f"plus_{name1}_{name2}"]
        )

    def validate_params(self) -> List[str]:
        return []

    def get_lookback_bars(self) -> int:
        """Return maximum lookback required by either source."""
        lookback1 = self.source1.get_lookback_bars() if isinstance(self.source1, Indicator) else 1
        lookback2 = self.source2.get_lookback_bars() if isinstance(self.source2, Indicator) else 1
        return max(lookback1, lookback2)

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        data_with_field1, field1 = _resolve_source(self.source1, data, engine)
        data_with_field2, field2 = _resolve_source(self.source2, data_with_field1, engine)
        return engine.add_columns(data_with_field2, field1, field2)


class Times(Indicator):
    """
    Multiply two fields/indicators: source1 * source2.

    Args:
        source1: First source (field name or Indicator)
        source2: Second source (field name or Indicator)

    Examples:
        # With field names
        product = Times(field1='rsi_14', field2='close')

        # With indicators (direct composition)
        product = Times(RSI(period=14, field='close'), SMA(period=20, field='close'))
    """

    def __init__(self, source1: Union[str, Indicator], source2: Union[str, Indicator]):
        self.source1 = source1
        self.source2 = source2
        self._source1_is_indicator = not isinstance(source1, str)
        self._source2_is_indicator = not isinstance(source2, str)

    @property
    def spec(self) -> IndicatorSpec:
        name1 = _get_source_name(self.source1)
        name2 = _get_source_name(self.source2)

        # Collect input fields from both sources
        input_fields = []
        if self._source1_is_indicator:
            input_fields.extend(self.source1.spec.input_fields)
        else:
            input_fields.append(name1)
        if self._source2_is_indicator:
            input_fields.extend(self.source2.spec.input_fields)
        else:
            input_fields.append(name2)

        return IndicatorSpec(
            name=f"Times_{name1}_{name2}",
            indicator_type=IndicatorType.STATISTICAL,
            params={"source1": name1, "source2": name2},
            input_fields=input_fields,
            output_fields=[f"times_{name1}_{name2}"]
        )

    def validate_params(self) -> List[str]:
        return []

    def get_lookback_bars(self) -> int:
        """Return maximum lookback required by either source."""
        lookback1 = self.source1.get_lookback_bars() if isinstance(self.source1, Indicator) else 1
        lookback2 = self.source2.get_lookback_bars() if isinstance(self.source2, Indicator) else 1
        return max(lookback1, lookback2)

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        data_with_field1, field1 = _resolve_source(self.source1, data, engine)
        data_with_field2, field2 = _resolve_source(self.source2, data_with_field1, engine)
        return engine.multiply_columns(data_with_field2, field1, field2)


class Divide(Indicator):
    """
    Divide one field/indicator by another: source1 / source2.

    Args:
        source1: Numerator (field name or Indicator)
        source2: Denominator (field name or Indicator)

    Examples:
        # With field names
        ratio = Divide(field1='sma_10', field2='sma_20')

        # With indicators (direct composition)
        ratio = Divide(SMA(period=10, field='close'), SMA(period=20, field='close'))

    Note:
        Division by zero will raise an error.
    """

    def __init__(self, source1: Union[str, Indicator], source2: Union[str, Indicator]):
        self.source1 = source1
        self.source2 = source2
        self._source1_is_indicator = not isinstance(source1, str)
        self._source2_is_indicator = not isinstance(source2, str)

    @property
    def spec(self) -> IndicatorSpec:
        name1 = _get_source_name(self.source1)
        name2 = _get_source_name(self.source2)

        # Collect input fields from both sources
        input_fields = []
        if self._source1_is_indicator:
            input_fields.extend(self.source1.spec.input_fields)
        else:
            input_fields.append(name1)
        if self._source2_is_indicator:
            input_fields.extend(self.source2.spec.input_fields)
        else:
            input_fields.append(name2)

        return IndicatorSpec(
            name=f"Divide_{name1}_{name2}",
            indicator_type=IndicatorType.STATISTICAL,
            params={"source1": name1, "source2": name2},
            input_fields=input_fields,
            output_fields=[f"divide_{name1}_{name2}"]
        )

    def validate_params(self) -> List[str]:
        return []

    def get_lookback_bars(self) -> int:
        """Return maximum lookback required by either source."""
        lookback1 = self.source1.get_lookback_bars() if isinstance(self.source1, Indicator) else 1
        lookback2 = self.source2.get_lookback_bars() if isinstance(self.source2, Indicator) else 1
        return max(lookback1, lookback2)

    def compute(self, data: Any, engine: "ComputeEngine") -> Any:
        data_with_field1, field1 = _resolve_source(self.source1, data, engine)
        data_with_field2, field2 = _resolve_source(self.source2, data_with_field1, engine)
        return engine.divide_columns(data_with_field2, field1, field2)
