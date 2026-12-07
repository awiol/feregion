"""Optional GeoJSON generation from the shared one-degree FE cell grid."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

import numpy as np

from ._default import _is_default_lookup_instance, get_default_lookup
from .core import FlinnEngdahlLookup
from .exceptions import GeoJSONDependencyError, GeoJSONOptionError, RegionLevelError

RegionLevel = Literal["geographic", "seismic"]
LabelMode = Literal["number", "name", "number-name"]

_GEOGRAPHIC_PROPERTIES = (
    "number",
    "name",
    "geographic_number",
    "geographic_name",
    "seismic_number",
    "seismic_name",
)
_SEISMIC_PROPERTIES = (
    "number",
    "name",
    "seismic_number",
    "seismic_name",
    "geographic_regions",
)
_DEFAULT_PROPERTIES = ("number", "name")


def regions_geojson(
    *,
    level: RegionLevel = "geographic",
    properties: Sequence[str] = _DEFAULT_PROPERTIES,
    label: LabelMode | None = None,
    include_metadata: bool = True,
    lookup: FlinnEngdahlLookup | None = None,
) -> dict[str, Any]:
    """Return area-equivalent FE geographical or seismic geometry as GeoJSON.

    Args:
        level: Geometry level. With the packaged lookup, ``"geographic"``
            produces the 754 active FE geographical regions and ``"seismic"``
            produces the 50 parent seismic regions. With an explicit lookup,
            feature populations follow that engine's active ownership grid and
            hierarchy.
        properties: Feature properties to include. ``number`` and ``name`` are
            relative to ``level``. Geographical features may expose their
            seismic parent fields. Seismic features may expose one
            ``geographic_regions`` list containing ``number``/``name`` objects
            for active geographical children. An empty sequence produces
            geometry-only features.
        label: Optional convenience ``label`` property for human-facing map
            renderers. The supported values use the current level's number,
            name, or ``"<number> <name>"`` combination.
        include_metadata: Include one collection-level ``feregion`` metadata
            object. The packaged default engine identifies the FE-1995 scheme and
            revision. Other explicit engines leave those provenance fields null
            while retaining engine-independent coordinate and boundary semantics.
            Disable metadata for a smaller machine-oriented payload.
        lookup: Optional lookup engine. Explicit custom engines are supported.
            Seismic output requires an engine with seismic hierarchy data.

    Returns:
        A GeoJSON FeatureCollection. Numeric point lookup remains authoritative
        on exact integer cell boundaries.

    Raises:
        RegionLevelError: If ``level`` is unsupported.
        GeoJSONOptionError: If a property or label option is invalid.
        GeoJSONDependencyError: If Shapely is not installed.
        SeismicDataUnavailableError: If seismic output is requested from an
            explicit lookup engine without hierarchy data.
    """

    if not isinstance(level, str) or level not in {"geographic", "seismic"}:
        raise RegionLevelError("level must be 'geographic' or 'seismic'")
    selected_properties = _validate_properties(level, properties)
    if label is not None and (
        not isinstance(label, str) or label not in {"number", "name", "number-name"}
    ):
        raise GeoJSONOptionError("label must be None, 'number', 'name', or 'number-name'")

    try:
        from shapely.geometry import MultiPolygon, Polygon, box, mapping
        from shapely.geometry.polygon import orient
        from shapely.ops import unary_union
    except ImportError as exc:
        raise GeoJSONDependencyError(
            "GeoJSON generation requires the optional 'geo' dependency"
        ) from exc

    engine = lookup if lookup is not None else get_default_lookup()
    numbers = _cell_number_grid(engine, level)

    rectangles: dict[int, list[Any]] = defaultdict(list)
    for row_index, latitude in enumerate(range(-90, 90)):
        row = numbers[row_index]
        start = 0
        for end in range(1, 361):
            if end == 360 or row[end] != row[start]:
                number = int(row[start])
                rectangles[number].append(box(-180 + start, latitude, -180 + end, latitude + 1))
                start = end

    features: list[dict[str, Any]] = []
    for number in sorted(rectangles):
        geometry = unary_union(rectangles[number])
        if isinstance(geometry, Polygon):
            geometry = orient(geometry, sign=1.0)
        elif isinstance(geometry, MultiPolygon):
            geometry = MultiPolygon([orient(part, sign=1.0) for part in geometry.geoms])
        feature_properties = _feature_properties(
            engine,
            level=level,
            number=number,
            selected=selected_properties,
            label=label,
        )
        features.append(
            {
                "type": "Feature",
                "properties": feature_properties,
                "geometry": mapping(geometry),
            }
        )

    document: dict[str, Any] = {"type": "FeatureCollection", "features": features}
    if include_metadata:
        document["feregion"] = _collection_metadata(engine, level)
    return document


def _collection_metadata(engine: FlinnEngdahlLookup, level: RegionLevel) -> dict[str, Any]:
    """Return truthful collection metadata for the supplied lookup engine."""

    packaged = _is_default_lookup_instance(engine)
    return {
        "scheme": "Flinn-Engdahl" if packaged else None,
        "revision": "1995" if packaged else None,
        "level": level,
        "coordinate_convention": "WGS84 geographic degrees by package convention",
        "crs_transformation": "none",
        "boundary_model": "area-equivalent 1-degree cells",
        "boundary_semantics": "numeric lookup is authoritative on exact cell boundaries",
    }


def _cell_number_grid(engine: FlinnEngdahlLookup, level: RegionLevel) -> np.ndarray:
    """Resolve the global one-degree cell grid at one FE hierarchy level."""

    longitudes = np.arange(-180.0, 180.0, dtype=np.float64) + 0.5
    latitudes = np.arange(-90.0, 90.0, dtype=np.float64) + 0.5
    longitude_grid, latitude_grid = np.meshgrid(longitudes, latitudes)
    coordinates = np.column_stack((longitude_grid.ravel(), latitude_grid.ravel()))
    geographic = engine.lookup_geographic_numbers(coordinates)
    if level == "geographic":
        return geographic.reshape(180, 360)
    return engine.geographic_numbers_to_seismic_numbers(geographic).reshape(180, 360)


def _properties_for_level(level: RegionLevel) -> tuple[str, ...]:
    """Return the stable property vocabulary for one GeoJSON geometry level."""

    if level == "geographic":
        return _GEOGRAPHIC_PROPERTIES
    return _SEISMIC_PROPERTIES


def _validate_properties(level: RegionLevel, properties: Sequence[str]) -> tuple[str, ...]:
    """Validate property names while preserving caller-specified order."""

    if isinstance(properties, str):
        raise GeoJSONOptionError("GeoJSON properties must be a sequence of names")
    try:
        selected = tuple(properties)
    except TypeError as exc:
        raise GeoJSONOptionError("GeoJSON properties must be a sequence of names") from exc
    if any(not isinstance(name, str) for name in selected):
        raise GeoJSONOptionError("GeoJSON property names must be strings")
    if len(set(selected)) != len(selected):
        raise GeoJSONOptionError("GeoJSON properties must not contain duplicates")
    allowed = _properties_for_level(level)
    unsupported = [name for name in selected if name not in allowed]
    if unsupported:
        raise GeoJSONOptionError(
            f"unsupported {level} GeoJSON properties: {', '.join(map(str, unsupported))}"
        )
    return selected


def _feature_properties(
    engine: FlinnEngdahlLookup,
    *,
    level: RegionLevel,
    number: int,
    selected: tuple[str, ...],
    label: LabelMode | None,
) -> dict[str, Any]:
    """Build only requested semantic properties for one feature.

    Expensive cross-level collections are resolved only when the caller asks
    for them. This keeps compact machine-oriented GeoJSON generation compact
    in both output and intermediate work.
    """

    result: dict[str, Any] = {}
    need_name = label in {"name", "number-name"}

    if level == "geographic":
        geographic_name: str | None = None
        seismic_number: int | None = None
        seismic_name: str | None = None

        for field in selected:
            if field in {"number", "geographic_number"}:
                result[field] = number
            elif field in {"name", "geographic_name"}:
                if geographic_name is None:
                    geographic_name = engine.geographic_number_to_name(number)
                result[field] = geographic_name
            elif field == "seismic_number":
                if seismic_number is None:
                    seismic_number = engine.geographic_to_seismic_number(number)
                result[field] = seismic_number
            elif field == "seismic_name":
                if seismic_number is None:
                    seismic_number = engine.geographic_to_seismic_number(number)
                if seismic_name is None:
                    seismic_name = engine.seismic_number_to_name(seismic_number)
                result[field] = seismic_name

        if need_name and geographic_name is None:
            geographic_name = engine.geographic_number_to_name(number)
        current_name = geographic_name
    else:
        current_seismic_name: str | None = None
        geographic_regions: list[dict[str, int | str]] | None = None

        for field in selected:
            if field in {"number", "seismic_number"}:
                result[field] = number
            elif field in {"name", "seismic_name"}:
                if current_seismic_name is None:
                    current_seismic_name = engine.seismic_number_to_name(number)
                result[field] = current_seismic_name
            elif field == "geographic_regions":
                if geographic_regions is None:
                    child_numbers = engine._active_geographic_numbers_for_seismic(number)
                    child_names = engine.geographic_numbers_to_names(child_numbers)
                    geographic_regions = [
                        {"number": int(child_number), "name": str(child_name)}
                        for child_number, child_name in zip(child_numbers, child_names, strict=True)
                    ]
                result[field] = geographic_regions

        if need_name and current_seismic_name is None:
            current_seismic_name = engine.seismic_number_to_name(number)
        current_name = current_seismic_name

    if label == "number":
        result["label"] = str(number)
    elif label == "name":
        assert current_name is not None
        result["label"] = current_name
    elif label == "number-name":
        assert current_name is not None
        result["label"] = f"{number} {current_name}"
    return result


def write_regions_geojson(
    path: str | Path,
    *,
    level: RegionLevel = "geographic",
    properties: Sequence[str] = _DEFAULT_PROPERTIES,
    label: LabelMode | None = None,
    include_metadata: bool = True,
    lookup: FlinnEngdahlLookup | None = None,
    indent: int | None = None,
) -> None:
    """Write configured one-degree-cell-union FE geometry as UTF-8 GeoJSON.

    Args:
        path: Destination filesystem path. Existing content is replaced by
            ``Path.write_text``; this function does not claim atomic publication.
        level: Geometry level, either ``"geographic"`` or ``"seismic"``.
        properties: Ordered feature-property names valid for the selected level.
        label: Optional convenience label representation.
        include_metadata: Include the collection-level ``feregion`` metadata
            foreign member when true.
        lookup: Explicit lookup engine, or ``None`` for the packaged default.
        indent: Optional JSON indentation passed to :func:`json.dumps`.

    Returns:
        ``None`` after the complete UTF-8 document has been written.

    Raises:
        RegionLevelError: If ``level`` is unsupported.
        GeoJSONOptionError: If a property or label option is unsupported or
            duplicated.
        GeoJSONDependencyError: If Shapely is unavailable.
        SeismicDataUnavailableError: If seismic output is requested from an
            engine without hierarchy data.
        OSError: If the destination cannot be written.
    """

    destination = Path(path)
    destination.write_text(
        json.dumps(
            regions_geojson(
                level=level,
                properties=properties,
                label=label,
                include_metadata=include_metadata,
                lookup=lookup,
            ),
            indent=indent,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
