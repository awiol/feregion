"""0.7 deprecation contract: actionable warnings without changing FE semantics.

The historical generic geographic callables and Region alias remain usable. These
regressions distinguish a warning at the caller boundary from the underlying
canonical numerical/validation behavior, which is tested independently.
"""

from __future__ import annotations

import dataclasses
import pickle
import subprocess
import sys
import warnings

import numpy as np
import pytest

import feregion
from feregion.exceptions import CoordinateRangeError, CoordinateShapeError, RegionNumberError

CALLS = [
    ("lookup_number", "lookup_geographic_number", (12.0, 48.0)),
    ("lookup_region", "lookup_geographic_region", (12.0, 48.0)),
    ("lookup_numbers", "lookup_geographic_numbers", (np.asarray([[12.0, 48.0]]),)),
    ("number_to_name", "geographic_number_to_name", (543,)),
    ("numbers_to_names", "geographic_numbers_to_names", (np.asarray([543]),)),
]


def _assert_same_result(actual: object, expected: object) -> None:
    """Compare NumPy-valued and scalar-valued results without shape coercion."""
    if isinstance(expected, np.ndarray):
        assert isinstance(actual, np.ndarray)
        assert actual.shape == expected.shape
        assert actual.dtype == expected.dtype
        np.testing.assert_array_equal(actual, expected)
    else:
        assert actual == expected
        assert type(actual) is type(expected)


@pytest.mark.parametrize("legacy,canonical,args", CALLS)
@pytest.mark.parametrize("engine_scoped", [False, True])
def test_callable_alias_warns_once_at_external_call_and_preserves_result(
    legacy: str, canonical: str, args: tuple[object, ...], engine_scoped: bool
) -> None:
    """Each of the ten aliases warns once and dispatches to its geographic counterpart."""
    owner = feregion.get_default_lookup() if engine_scoped else feregion
    expected = getattr(owner, canonical)(*args)
    with warnings.catch_warnings(record=True) as issued:
        warnings.simplefilter("always", DeprecationWarning)
        observed = getattr(owner, legacy)(*args)
    assert len(issued) == 1
    record = issued[0]
    assert record.category is DeprecationWarning
    assert legacy in str(record.message)
    assert canonical in str(record.message)
    assert record.filename == __file__
    _assert_same_result(observed, expected)


@pytest.mark.parametrize("engine_scoped", [False, True])
def test_suppressible_alias_still_works_and_warning_as_error_detects_it(
    engine_scoped: bool,
) -> None:
    """Standard filters can hide the notice, while strict applications can reject it."""
    owner = feregion.get_default_lookup() if engine_scoped else feregion
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        assert owner.lookup_number(12.0, 48.0) == 543
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        with pytest.raises(DeprecationWarning, match="lookup_geographic_number"):
            owner.lookup_number(12.0, 48.0)
        assert owner.lookup_geographic_number(12.0, 48.0) == 543


@pytest.mark.parametrize("engine_scoped", [False, True])
@pytest.mark.parametrize(
    "legacy,canonical,args,error",
    [
        ("lookup_number", "lookup_geographic_number", (181.0, 0.0), CoordinateRangeError),
        ("lookup_numbers", "lookup_geographic_numbers", ([12, 48],), CoordinateShapeError),
        ("number_to_name", "geographic_number_to_name", (172,), RegionNumberError),
    ],
)
def test_legacy_invalid_input_retains_canonical_error(
    legacy: str,
    canonical: str,
    args: tuple[object, ...],
    error: type[Exception],
    engine_scoped: bool,
) -> None:
    """The compatibility route never masks validation failures with another exception."""
    owner = feregion.get_default_lookup() if engine_scoped else feregion
    with pytest.raises(error):
        getattr(owner, canonical)(*args)
    with pytest.warns(DeprecationWarning, match=canonical), pytest.raises(error):
        getattr(owner, legacy)(*args)


def test_region_alias_keeps_class_identity_and_dataclass_pickling() -> None:
    """Deprecating the name must not introduce a proxy class or change value semantics."""
    import feregion.types as types

    with pytest.warns(DeprecationWarning, match="GeographicRegion"):
        root_region = feregion.Region
    with pytest.warns(DeprecationWarning, match="GeographicRegion"):
        type_region = types.Region
    assert "Region" in dir(feregion)
    assert "Region" in dir(types)
    assert root_region is type_region is feregion.GeographicRegion
    instance = root_region(543, "GERMANY")
    assert isinstance(instance, type_region)
    assert dataclasses.is_dataclass(instance)
    assert pickle.loads(pickle.dumps(instance)) == instance
    assert not hasattr(instance, "__dict__")


@pytest.mark.parametrize(
    "import_stmt",
    [
        "from feregion import Region",
        "from feregion.types import Region",
        "from feregion import *",
        "from feregion.types import *",
    ],
)
def test_region_import_warns_once_from_external_frame(import_stmt: str) -> None:
    """Direct and star imports warn once at the importer's line, not at importlib internals."""
    code = (
        "import warnings\n"
        "with warnings.catch_warnings(record=True) as found:\n"
        "    warnings.simplefilter('always', DeprecationWarning)\n"
        f"    {import_stmt}\n"
        "assert len(found) == 1, [(str(x.message), x.filename) for x in found]\n"
        "assert found[0].filename == '<string>'\n"
        "assert found[0].lineno == 4\n"
    )
    proc = subprocess.run([sys.executable, "-c", code], text=True, capture_output=True, check=False)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_canonical_matrix_split_and_seismic_paths_are_warning_free() -> None:
    """No change to the canonical ownership kernel is signaled as a deprecation."""
    coordinates = np.asarray([[12.0, 48.0], [-60.0, -30.0]])
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        np.testing.assert_array_equal(
            feregion.lookup_geographic_numbers(coordinates),
            feregion.lookup_geographic_numbers_from_vectors(coordinates[:, 0], coordinates[:, 1]),
        )
        np.testing.assert_array_equal(
            feregion.lookup_seismic_numbers(coordinates),
            feregion.lookup_seismic_numbers_from_vectors(coordinates[:, 0], coordinates[:, 1]),
        )
