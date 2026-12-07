"""Discriminating regressions for the corrective 0.7 beta review findings."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from shapely.geometry import shape

import feregion
from benchmarks.asv_suite.contracts import CASES
from benchmarks.campaign import expected_environment_names
from benchmarks.evidence import EvidenceRecord, ReleaseContext, normalize_asv_result
from benchmarks.regression import compare_release_evidence
from feregion.exceptions import (
    CoordinateValueError,
    DataFileError,
    DataFrameColumnError,
    GeoJSONOptionError,
    RegionLevelError,
    RegionNumberError,
)
from feregion.geojson import regions_geojson
from feregion.pandas import lookup_dataframe
from tests.helpers import raises_exact


def test_signed_int8_longitude_minimum_has_correct_region() -> None:
    """The sole in-range signed dtype minimum must not wrap to a negative table index."""
    lon, lat = np.int8(-128), np.int8(48)
    assert feregion.lookup_geographic_number(lon, lat) == 25
    assert feregion.lookup_geographic_number(-128.0, 48.0) == 25
    assert feregion.lookup_geographic_region(lon, lat).number == 25
    assert feregion.lookup_seismic_number(lon, lat) == feregion.geographic_to_seismic_number(25)
    assert feregion.lookup_geographic_numbers(np.array([[lon, lat]])).tolist() == [25]
    assert feregion.lookup_geographic_numbers_from_vectors([lon], [lat]).tolist() == [25]


@pytest.mark.parametrize(
    "dtype",
    [np.int8, np.int16, np.int32, np.int64, np.float16, np.float32, np.float64, np.longdouble],
)
def test_scalar_and_batch_signed_dtype_equivalence(dtype: type) -> None:
    """Verify representative quadrants and signed boundaries in source precision."""
    values = np.array([[-128, 48], [12, 48], [-60, -30], [0, 0], [127, -90]], dtype=dtype)
    expected = feregion.lookup_geographic_numbers(values)
    assert [feregion.lookup_geographic_number(lon, lat) for lon, lat in values] == expected.tolist()
    actual = feregion.lookup_geographic_numbers_from_vectors(values[:, 0], values[:, 1])
    np.testing.assert_array_equal(actual, expected)


def test_engine_inspection_cannot_corrupt_shared_lookup() -> None:
    """Public snapshots cannot change private data, array shape, or hierarchy invariants."""
    engine = feregion.get_default_lookup()
    for name in ("table", "names", "seismic_by_geographic", "seismic_names"):
        view = getattr(engine, name)
        assert not view.flags.writeable
        with pytest.raises(ValueError):
            view.setflags(write=True)
        original_shape = view.shape
        # Same-size resize changes only this disposable view's shape metadata.
        view.resize((view.size, 1), refcheck=False)
        assert view.shape == (view.size, 1)
        assert getattr(engine, name).shape == original_shape
    assert engine.lookup_geographic_number(12, 48) == 543
    assert engine.geographic_number_to_name(543) == "GERMANY"
    assert engine.lookup_seismic_number(12, 48) == 36
    assert feregion.get_default_lookup() is engine


@pytest.mark.parametrize("hidden", [12.0, np.nan, 500.0])
def test_active_coordinate_masks_are_rejected_before_coercion(hidden: float) -> None:
    """Hidden storage is not a scientific observation, even when numerically valid."""
    matrix = np.ma.array([[hidden, 48.0]], mask=[[True, False]])
    with raises_exact(CoordinateValueError, match="masked"):
        feregion.lookup_geographic_numbers(matrix)
    with raises_exact(CoordinateValueError, match="masked"):
        feregion.lookup_seismic_numbers_from_vectors(matrix[:, 0], matrix[:, 1])


def test_all_false_masks_preserve_valid_values() -> None:
    """Unmasked data in a MaskedArray retains the ordinary array contract."""
    matrix = np.ma.array([[12.0, 48.0]], mask=False)
    assert feregion.lookup_geographic_numbers(matrix).tolist() == [543]
    assert feregion.lookup_geographic_numbers_from_vectors(matrix[:, 0], matrix[:, 1]).tolist() == [
        543
    ]
    assert feregion.lookup_geographic_numbers(np.ma.array(np.empty((0, 2)), mask=False)).size == 0


def test_masked_region_identifier_is_not_used() -> None:
    """Region-number conversion must not classify a hidden identifier."""
    ids = np.ma.array([543], mask=[True])
    with raises_exact(RegionNumberError, match="masked"):
        feregion.geographic_numbers_to_names(ids)
    with raises_exact(RegionNumberError, match="masked"):
        feregion.geographic_numbers_to_seismic_numbers(ids)


def test_pandas_partial_multiindex_rejected_without_mutation() -> None:
    """Partial labels that select a frame, not a Series, are schema errors."""
    columns = pd.MultiIndex.from_tuples([("longitude", "x"), ("latitude", "x")])
    frame = pd.DataFrame([[12.0, 48.0]], columns=columns)
    before = frame.copy()
    with raises_exact(DataFrameColumnError):
        lookup_dataframe(frame, inplace=True)
    pd.testing.assert_frame_equal(frame, before)


def test_pandas_unrelated_na_label_and_explicit_empty_output_label() -> None:
    """Resolve actual coordinate positions without evaluating unrelated NA labels."""
    frame = pd.DataFrame([[12.0, 48.0, 3]], columns=["longitude", "latitude", pd.NA])
    result = lookup_dataframe(frame, number_column="", include_names=True)
    assert result[""].tolist() == [543]
    assert result["fe_region"].tolist() == ["GERMANY"]
    assert "" not in frame.columns


@pytest.mark.parametrize("level", ["geographic", "seismic"])
def test_geojson_all_exteriors_and_holes_use_rfc7946_winding(level: str) -> None:
    """Every emitted polygon component obeys the right-hand rule at both levels."""
    for feature in regions_geojson(level=level)["features"]:
        geometry = shape(feature["geometry"])
        polygons = [geometry] if geometry.geom_type == "Polygon" else geometry.geoms
        for polygon in polygons:
            assert polygon.is_valid
            assert polygon.exterior.is_ccw
            assert all(not ring.is_ccw for ring in polygon.interiors)


def test_malformed_owned_options_raise_package_exceptions() -> None:
    """Unhashable levels and malformed properties/constructor shapes stay in their boundary."""
    with raises_exact(RegionLevelError):
        regions_geojson(level=[])
    with raises_exact(GeoJSONOptionError):
        regions_geojson(properties=None)
    with raises_exact(GeoJSONOptionError):
        regions_geojson(properties=[["number"]])
    with raises_exact(DataFileError):
        feregion.FlinnEngdahlLookup([[1], [2, 3]], np.array(["", "ONE"]))


def _record(load: int, seconds: float, revision: str) -> EvidenceRecord:
    """Construct one arithmetically coherent normalized test measurement."""
    return EvidenceRecord(
        case_id="lookup_geographic_numbers",
        case_version=1,
        revision=revision,
        load_size=load,
        result_state="measured",
        correctness_state="passed",
        samples=(seconds,),
        statistic_seconds=seconds,
        operation_count_unit="points",
        operations=load,
        operations_per_second=load / seconds,
        stored_benchmark_version=CASES["lookup_geographic_numbers"].semantic_version_hash,
        machine="host",
        environment="environment",
        campaign_id="release",
        release_context=ReleaseContext(revision, "a" * 64, "b" * 64, "fixture-contract", 1, 1),
    )


def test_release_gate_rejects_duplicate_records_in_both_orders() -> None:
    """A conflict may not be hidden by whichever duplicate happened to appear last."""
    baseline = [_record(n, 1.0, "base") for n in (10_000, 20_000)]
    good = [_record(n, 1.0, "cand") for n in (10_000, 20_000)]
    bad = [_record(n, 2.0, "cand") for n in (10_000, 20_000)]
    for values in (good + bad, bad + good, good + good):
        decision = compare_release_evidence(baseline, values)
        assert not decision.complete
        assert "duplicate" in (decision.reason or "")
    assert compare_release_evidence(baseline, good).complete
    assert compare_release_evidence(baseline, bad).triggered


@pytest.mark.parametrize(
    "field,value",
    [
        ("operations_per_second", float("nan")),
        ("operations_per_second", float("inf")),
        ("operations_per_second", 0),
        ("operations_per_second", True),
        ("statistic_seconds", -1),
        ("statistic_seconds", "1"),
        ("samples", (float("inf"),)),
        ("operations", 1),
        ("machine", None),
        ("environment", ""),
        ("case_version", 2),
        ("stored_benchmark_version", "unmapped"),
    ],
)
def test_invalid_direct_evidence_cannot_complete_gate(field: str, value: object) -> None:
    """Validate even caller-created records, not only normalized ASV input."""
    baseline = [_record(n, 1.0, "base") for n in (10_000, 20_000)]
    candidate = [replace(_record(n, 1.0, "cand"), **{field: value}) for n in (10_000, 20_000)]
    assert not compare_release_evidence(baseline, candidate).complete


@pytest.mark.parametrize("value", [0, -1, float("inf"), True, "1"])
def test_asv_normalization_rejects_invalid_measured_statistics(value: object) -> None:
    """Only positive finite numeric durations can become measured records."""
    with pytest.raises(ValueError, match="timing statistic"):
        normalize_asv_result(
            case_id="lookup_geographic_numbers",
            case_version=1,
            revision="base",
            campaign_id="release",
            result={"result": value},
            load_size=10_000,
        )


def test_supported_python_profile_retains_lock_derived_strata() -> None:
    """Do not pretend the predecessor lock used one NumPy version on all interpreters."""
    environments = expected_environment_names("python-supported")
    assert len(environments) == 5
    assert "uv-py3.11-numpy2.4.6-pandas3.0.6" in environments
    assert "uv-py3.15-numpy2.5.2-pandas3.0.6" in environments


def test_current_documentation_python_examples_execute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Execute each standalone Python task without inherited imports or hidden input."""
    root = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(tmp_path)
    for relative in ("README.md", "docs/user-guide.md", "docs/whats-new.md"):
        blocks = re.findall(r"```python\n(.*?)```", (root / relative).read_text(), re.DOTALL)
        for index, block in enumerate(blocks, 1):
            exec(compile(block, f"{relative}:snippet-{index}", "exec"), {})


def test_required_source_reproduction_cannot_skip(monkeypatch: pytest.MonkeyPatch) -> None:
    """A required CI oracle must fail explicitly if the pinned source disappears."""
    import tests.test_source_reproduction as source_tests

    def missing(_path: Path) -> None:
        raise FileNotFoundError("missing pinned fixture")

    monkeypatch.setattr(source_tests, "verify_source_dir", missing)
    monkeypatch.setenv("FEREGION_REQUIRE_REFERENCE", "1")
    with pytest.raises(pytest.fail.Exception, match="missing pinned fixture"):
        source_tests.require_source_data()
