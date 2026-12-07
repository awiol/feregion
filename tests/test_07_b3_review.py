"""Correction contract probes for the 0.7 beta evidence and geometry review.

Synthetic ASV-shaped payloads test eligibility and preservation, not real ASV
measurement or scientific source authority. Geometry expectations are generated
from the shipped numeric table rather than the rectangle generator under test.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from shapely import box, coverage_union_all
from shapely.geometry import shape

import feregion
from benchmarks import session
from benchmarks.compare_python_versions import BenchmarkComparisonError, render_report
from benchmarks.compare_releases import ReleaseBenchmarkError, compare_reports
from benchmarks.regression import compare_release_evidence
from feregion.geojson import regions_geojson
from feregion.pandas import lookup_dataframe
from tests.test_07_beta_corrections import _record
from tests.test_benchmark_comparison import _report as python_report
from tests.test_benchmark_regression import _report as release_report


@pytest.mark.parametrize("samples", [(), (1000.0, 1000.0), (0.0,), (True,)])
def test_release_gate_rejects_missing_or_incoherent_samples(samples: tuple) -> None:
    """Identity and a passed marker cannot replace a valid timing statistic."""
    before = [_record(n, 1.0, "base") for n in (10_000, 20_000)]
    after = [replace(_record(n, 1.0, "candidate"), samples=samples) for n in (10_000, 20_000)]
    assert not compare_release_evidence(before, after).complete


def test_release_gate_requires_compatible_effective_contracts() -> None:
    """Distinct plan/run IDs are permitted, distinct timing controls are not."""
    before = [_record(n, 1.0, "base") for n in (10_000, 20_000)]
    after = [_record(n, 1.0, "candidate") for n in (10_000, 20_000)]
    changed = [
        replace(item, release_context=replace(item.release_context, contract="other-controls"))
        for item in after
    ]
    assert compare_release_evidence(before, after).complete
    assert not compare_release_evidence(before, changed).complete
    assert not compare_release_evidence(
        before, [replace(item, release_context=None) for item in after]
    ).complete


def test_sealed_sessions_preserve_prior_bytes_and_fail_closed(tmp_path: Path) -> None:
    """Repeated work never overwrites an earlier session; tamper and failures reject."""
    first = session.session_root(tmp_path, "a" * 32)
    second = session.session_root(tmp_path, "b" * 32)
    commits = ["a" * 40, "b" * 40]
    for root in (first, second):
        session.begin(root, campaign_id="release-compare", commits=commits)
        (root / "timings.json").write_text(json.dumps({"session": root.name}))
        session.finish(root, successful=root == first)
    session.verify(first, campaign_id="release-compare", commits=commits)
    with pytest.raises(ValueError, match="not sealed"):
        session.verify(second, campaign_id="release-compare", commits=commits)
    with pytest.raises(FileExistsError):
        session.begin(first, campaign_id="release-compare", commits=commits)
    with pytest.raises(ValueError, match="identifier"):
        session.session_root(tmp_path, "../escape")
    (first / "timings.json").write_text("{}")
    with pytest.raises(ValueError, match="changed"):
        session.verify(first, campaign_id="release-compare", commits=commits)


def test_legacy_release_diagnostic_rejects_same_version_and_load_loss() -> None:
    """A repeatability probe or intersection-only result is not a version comparison."""
    baseline = release_report("base", (100.0, 100.0, 100.0))
    with pytest.raises(ReleaseBenchmarkError, match="distinct"):
        compare_reports(baseline, baseline)
    candidate = release_report("candidate", (100.0, 100.0, 100.0))
    candidate["batch"].pop()
    with pytest.raises(ReleaseBenchmarkError, match="load sets"):
        compare_reports(baseline, candidate)


@pytest.mark.parametrize("rate", [True, "1", 0, float("nan"), float("inf")])
def test_python_diagnostics_reject_invalid_rates(rate: object) -> None:
    """Never turn invalid values into rankings or geometric mean throughput."""
    report = python_report("3.14.1", 1.0)
    report["batch"][0]["median_operations_per_second"] = rate
    with pytest.raises(BenchmarkComparisonError, match="finite positive"):
        render_report({"3.14": report})


def test_python_diagnostics_reject_duplicate_and_inconsistent_workloads() -> None:
    """Reject duplicate loads and a current-schema rate unrelated to its count/time."""
    report = python_report("3.14.1", 1.0)
    report["batch"].append(report["batch"][0])
    with pytest.raises(BenchmarkComparisonError, match="duplicate"):
        render_report({"3.14": report})
    report["batch"].pop()
    report["schema_version"] = 8
    report["batch"][0]["median_seconds"] *= 2
    with pytest.raises(BenchmarkComparisonError, match="elapsed statistic"):
        render_report({"3.14": report})


def _expected_cells(engine: feregion.FlinnEngdahlLookup, level: str) -> dict:
    """Build an independent planar union of individual integer-degree cells.

    The direct table index at each center determines ownership. Coverage union
    uses disjoint individual boxes, not the implementation's row rectangles.
    """
    lon, lat = np.meshgrid(np.arange(-180, 180), np.arange(-90, 90))
    x, y = lon.ravel(), lat.ravel()
    q = (x < 0).astype(int) + 2 * (y < 0).astype(int)
    i = np.abs(np.trunc(y + 0.5)).astype(int)
    j = np.abs(np.trunc(x + 0.5)).astype(int)
    ids = engine.table[q, i, j]
    if level == "seismic":
        crosswalk = engine.seismic_by_geographic
        assert crosswalk is not None
        ids = crosswalk[ids]
    cells = box(x, y, x + 1, y + 1)
    return {int(n): coverage_union_all(cells[ids == n]) for n in np.unique(ids)}


def _assert_cell_union(actual: dict, expected: dict) -> None:
    """Exact region membership and planar area support imply no extra area or overlap."""
    assert actual.keys() == expected.keys()
    for number, geom in actual.items():
        assert geom.is_valid
        assert geom.symmetric_difference(expected[number]).area <= 1e-9, number


@pytest.mark.geo
@pytest.mark.parametrize("level", ["geographic", "seismic"])
@pytest.mark.parametrize("custom", [False, True])
def test_geometry_equals_individual_cell_union(level: str, custom: bool) -> None:
    """Both levels and a custom engine agree with an independent area oracle."""
    engine = feregion.get_default_lookup()
    if custom:
        table = np.ones((4, 91, 181), dtype=np.uint16)
        table[0, 1:4, 1:4] = 2
        table[0, 2, 2] = 1  # hole
        table[3, 10, 10] = 2  # disconnected cell
        engine = feregion.FlinnEngdahlLookup(
            table,
            np.array(["", "A", "B"]),
            np.array([0, 1, 2], dtype=np.uint8),
            np.array(["", "S1", "S2"]),
        )
    expected = _expected_cells(engine, level)
    actual = {
        f["properties"]["number"]: shape(f["geometry"])
        for f in regions_geojson(level=level, lookup=engine)["features"]
    }
    _assert_cell_union(actual, expected)


def test_geometry_oracle_detects_valid_extra_area_with_center_coverage() -> None:
    """A valid expanded cell that covers its center must fail exact union verification."""
    expected = {1: box(0, 0, 1, 1)}
    expanded = {1: box(0, 0, 2, 1)}
    assert expanded[1].is_valid and expanded[1].covers(expected[1].centroid)
    with pytest.raises(AssertionError):
        _assert_cell_union(expanded, expected)


@pytest.mark.parametrize(
    "level,column", [("geographic", "fe_region"), ("seismic", "fe_seismic_region")]
)
@pytest.mark.parametrize("inplace", [False, True])
@pytest.mark.parametrize("empty", [False, True])
def test_pandas_name_dtype_contract(level: str, column: str, inplace: bool, empty: bool) -> None:
    """DEC-069 retains object dtype; run this on every supported pandas environment."""
    frame = pd.DataFrame({"longitude": [12.0], "latitude": [48.0]}, index=[42])
    if empty:
        frame = frame.iloc[:0]
    result = lookup_dataframe(frame, level=level, inplace=inplace, include_names=True)
    assert result[column].dtype == object
    assert result.index.equals(frame.index)
    assert (result is frame) == inplace
    assert len(result[column]) == len(frame)


@pytest.mark.parametrize(
    "level,column", [("geographic", "fe_region"), ("seismic", "fe_seismic_region")]
)
@pytest.mark.parametrize("inplace", [False, True])
def test_pandas_name_assignment_preserves_duplicate_index_order(
    level: str, column: str, inplace: bool
) -> None:
    coordinates = [(12.0, 48.0), (-66.0, -26.0), (12.0, 48.0)]
    frame = pd.DataFrame(coordinates, columns=["longitude", "latitude"], index=[42, 42, 19])
    name_lookup = (
        feregion.lookup_geographic_region
        if level == "geographic"
        else feregion.lookup_seismic_region
    )
    expected = [name_lookup(*pair).name for pair in coordinates]
    assert expected[0] != expected[1]
    result = lookup_dataframe(frame, level=level, inplace=inplace, include_names=True)
    assert (result is frame) == inplace
    assert result.index.tolist() == [42, 42, 19]
    assert result[column].dtype == object
    assert result[column].tolist() == expected
