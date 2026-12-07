"""Optional pandas adapter for Flinn-Engdahl lookup."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal, cast

import numpy as np
import numpy.typing as npt

from ._default import get_default_lookup
from .core import FlinnEngdahlLookup
from .exceptions import (
    CoordinateTypeError,
    DataFrameColumnError,
    DataFrameTypeError,
    PandasDependencyError,
    RegionLevelError,
)

if TYPE_CHECKING:
    import pandas as pd

RegionLevel = Literal["geographic", "seismic"]


def lookup_dataframe(
    frame: pd.DataFrame,
    *,
    longitude_column: str = "longitude",
    latitude_column: str = "latitude",
    level: RegionLevel = "geographic",
    number_column: str | None = None,
    include_names: bool = False,
    name_column: str | None = None,
    inplace: bool = False,
    lookup: FlinnEngdahlLookup | None = None,
) -> pd.DataFrame:
    """Add FE geographical or seismic region data to a pandas DataFrame.

    Args:
        frame: Input pandas DataFrame.
        longitude_column: Column containing longitude values.
        latitude_column: Column containing latitude values.
        level: ``"geographic"`` for geographical regions or ``"seismic"`` for
            seismic regions.
        number_column: Output number column. The level-specific default is
            ``fe_number`` for geographical lookup and ``fe_seismic_number`` for
            seismic lookup.
        include_names: Add the packaged region name when true.
        name_column: Output name column. The level-specific default is
            ``fe_region`` or ``fe_seismic_region``.
        inplace: Update and return ``frame`` instead of a copy.
        lookup: Optional explicit lookup engine.

    Returns:
        The annotated copy, or ``frame`` itself when ``inplace`` is true.

    Raises:
        RegionLevelError: If ``level`` is not supported.
        DataFrameTypeError: If ``frame`` is not a pandas DataFrame.
        DataFrameColumnError: If coordinate selection or output schema is invalid.
        PandasDependencyError: If pandas is not installed.
        CoordinateTypeError: If a coordinate column is not numeric.
        CoordinateValueError: If a coordinate contains a non-finite value.
        CoordinateRangeError: If a coordinate is outside the supported coordinate range.
    """

    try:
        import pandas as pd
        from pandas.api.types import is_bool_dtype, is_numeric_dtype
    except ImportError as exc:  # pragma: no cover - packaging boundary
        raise PandasDependencyError(
            "pandas support requires the optional 'pandas' dependency"
        ) from exc

    if not isinstance(level, str) or level not in {"geographic", "seismic"}:
        raise RegionLevelError("level must be 'geographic' or 'seismic'")
    resolved_number_column = (
        number_column
        if number_column is not None
        else ("fe_number" if level == "geographic" else "fe_seismic_number")
    )
    resolved_name_column = (
        name_column
        if name_column is not None
        else ("fe_region" if level == "geographic" else "fe_seismic_region")
    )

    if not isinstance(frame, pd.DataFrame):
        raise DataFrameTypeError("frame must be a pandas DataFrame")
    if any(not isinstance(column, str) for column in (longitude_column, latitude_column)):
        raise DataFrameColumnError("coordinate column selectors must be strings")
    if longitude_column == latitude_column:
        raise DataFrameColumnError("longitude and latitude columns must be different")
    if isinstance(frame.columns, pd.MultiIndex):
        raise DataFrameColumnError("coordinate selectors require flat column labels")
    positions = []
    for column in (longitude_column, latitude_column):
        try:
            position = frame.columns.get_loc(column)
        except KeyError as exc:
            raise DataFrameColumnError(f"missing coordinate columns: {column}") from exc
        if not isinstance(position, (int, np.integer)):
            raise DataFrameColumnError(f"coordinate column label must be unique: {column}")
        positions.append(int(position))

    _validate_output_columns(
        frame,
        longitude_column=longitude_column,
        latitude_column=latitude_column,
        number_column=resolved_number_column,
        include_names=include_names,
        name_column=resolved_name_column,
    )

    for column, position in zip((longitude_column, latitude_column), positions, strict=True):
        dtype = frame.iloc[:, position].dtype
        if is_bool_dtype(dtype) or not is_numeric_dtype(dtype):
            raise CoordinateTypeError(f"DataFrame column {column!r} must be numeric")

    longitude = _coordinate_values(frame.iloc[:, positions[0]])
    latitude = _coordinate_values(frame.iloc[:, positions[1]])
    engine = lookup if lookup is not None else get_default_lookup()
    numbers: npt.NDArray[np.uint16] | npt.NDArray[np.uint8]
    if level == "geographic":
        numbers = engine.lookup_geographic_numbers_from_vectors(longitude, latitude)
    else:
        numbers = engine.lookup_seismic_numbers_from_vectors(longitude, latitude)
    name_series = None
    if include_names:
        names = _trusted_name_values(engine, numbers, level=level)
        # pandas 3 can infer string dtype from an object ndarray during assignment.
        name_series = pd.Series(names, index=frame.index, dtype=object)
    target = frame if inplace else frame.copy()
    target[resolved_number_column] = numbers
    if name_series is not None:
        target[resolved_name_column] = name_series
    return target


def _trusted_name_values(
    engine: FlinnEngdahlLookup,
    numbers: npt.NDArray[Any],
    *,
    level: RegionLevel,
) -> npt.NDArray[Any]:
    """Gather pandas-ready object names for identifiers produced by ``engine``.

    The caller must supply region numbers produced by the same engine lookup in
    the current operation. Engine construction already proves that those active
    geographical and seismic identifiers have names, so repeating public vector
    validation and materializing a fixed-width Unicode result is unnecessary.
    pandas stores the existing name columns as object dtype; gathering from a
    small object name table preserves that representation directly.
    """

    if level == "geographic":
        names = engine._names
    else:
        _, names = engine._require_seismic_data()
    return cast(npt.NDArray[Any], np.asarray(names, dtype=object)[numbers])


def _coordinate_values(series: pd.Series[Any]) -> npt.NDArray[Any]:
    """Return numeric coordinate values in a NumPy dtype accepted by core validation."""

    values = np.asarray(series.to_numpy(copy=False))
    if values.dtype.kind != "O":
        return values
    numpy_dtype = getattr(series.dtype, "numpy_dtype", None)
    if numpy_dtype is not None and not series.isna().any():
        return np.asarray(series.to_numpy(dtype=numpy_dtype, copy=False))
    return np.asarray(series.to_numpy(dtype=np.float64, na_value=np.nan, copy=False))


def _validate_output_columns(
    frame: pd.DataFrame,
    *,
    longitude_column: str,
    latitude_column: str,
    number_column: str,
    include_names: bool,
    name_column: str,
) -> None:
    """Reject output names that would overwrite or collapse DataFrame fields."""

    if not isinstance(number_column, str) or (include_names and not isinstance(name_column, str)):
        raise DataFrameColumnError("output column labels must be strings")
    coordinate_columns = {longitude_column, latitude_column}
    if number_column in coordinate_columns:
        raise DataFrameColumnError("region-number column must differ from coordinate columns")
    if number_column in frame.columns:
        raise DataFrameColumnError(f"output column already exists: {number_column}")
    if not include_names:
        return
    if name_column == number_column:
        raise DataFrameColumnError("region-number and region-name columns must be different")
    if name_column in coordinate_columns:
        raise DataFrameColumnError("region-name column must differ from coordinate columns")
    if name_column in frame.columns:
        raise DataFrameColumnError(f"output column already exists: {name_column}")
