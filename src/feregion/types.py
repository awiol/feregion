"""Small public value types for Flinn-Engdahl region levels."""

import warnings
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any


@dataclass(frozen=True, slots=True)
class GeographicRegion:
    """Immutable geographical-region value returned by scalar lookup.

    Attributes:
        number: Active Flinn-Engdahl geographical-region identifier.
        name: Packaged name associated with ``number``.
    """

    number: int
    name: str


@dataclass(frozen=True, slots=True)
class SeismicRegion:
    """Immutable seismic-region value returned by scalar lookup.

    Attributes:
        number: Flinn-Engdahl seismic-region identifier.
        name: Packaged seismic-region name associated with ``number``.
    """

    number: int
    name: str


# Keep the static type alias while handling runtime access through __getattr__.
# A proxy class would change equality, isinstance, dataclass and pickling behavior.
if TYPE_CHECKING:
    Region = GeographicRegion


def __getattr__(name: str) -> Any:
    """Warn on a legacy type-alias import without changing the runtime class."""
    if name == "Region":
        warnings.warn(
            "feregion.types.Region is deprecated; use feregion.types.GeographicRegion instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return GeographicRegion
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    """Keep the deprecated ``Region`` spelling discoverable to callers."""
    return sorted(set(globals()) | {"Region"})


__all__ = ["GeographicRegion", "Region", "SeismicRegion"]
