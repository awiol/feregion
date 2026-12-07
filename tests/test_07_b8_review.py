"""Counterexamples from the consolidated b7 review and their positive controls."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

import feregion._resources as resources
from benchmarks import campaign, history_projection, release_workflow, session
from benchmarks.report_publication import stage_site
from feregion.exceptions import DataFileError
from tests import test_07_b4_history as hist
from tests.helpers import raises_exact


@pytest.mark.parametrize(
    "field,value",
    [
        ("state", "failed"),
        ("campaign_id", "other"),
        ("commits", ["b" * 40]),
        ("session_id", "b" * 32),
        ("files", {}),
    ],
)
def test_manifest_identity_bound_to_terminal_success(tmp_path, field, value):
    """A valid payload and self-consistent caller identities cannot repair a changed manifest."""
    root = hist._sealed(tmp_path, "a", "a" * 40, 1.0)
    manifest = root / "session.json"
    data = json.loads(manifest.read_text())
    data[field] = value
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        session.verify(root, campaign_id=data["campaign_id"], commits=data["commits"])
    with pytest.raises(ValueError):
        history_projection.project_history_groups(tmp_path, tmp_path / "projection")


def test_failed_manifest_edit_never_qualifies_or_enters_history(tmp_path):
    """A failed session lacks independently written terminal-success evidence."""
    commit = "a" * 40
    root = session.session_root(tmp_path, "a" * 32)
    session.begin(root, campaign_id="release-compare", commits=[commit])
    hist._result(root / "results", commit, 1.0)
    session.finish(root, successful=False)
    hist._result(tmp_path / ".asv/results", commit, 2.0)
    path = root / "session.json"
    data = json.loads(path.read_text())
    data["state"] = "sealed"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        session.verify(root, campaign_id="release-compare", commits=[commit])
    report = history_projection.project_history_groups(tmp_path, tmp_path / "projection")
    assert report["excluded_sessions"] == [{"session": root.name, "state": "unconfirmed-terminal"}]
    assert {row["source"] for row in report["results"]} == {"diagnostic"}


def test_legacy_session_is_diagnostic_not_resealed(tmp_path):
    """Retain legacy measurements without inventing terminal-success proof."""
    root = hist._sealed(tmp_path, "a", "a" * 40, 1.0)
    manifest = root / "session.json"
    payload = json.loads(manifest.read_text())
    payload["schema_version"] = 1
    manifest.write_text(json.dumps(payload))
    receipt = root / "success.json"
    receipt.unlink()
    original = manifest.read_bytes()
    with pytest.raises(ValueError):
        session.verify(root, campaign_id="release-compare", commits=["a" * 40])
    report = history_projection.project_history_groups(tmp_path, tmp_path / "projection")
    assert report["results"][0]["source"] == f"legacy-session-{root.name}"
    assert manifest.read_bytes() == original and not receipt.exists()


def test_sealed_revision_must_belong_to_invocation(tmp_path):
    """A consistent checksum inventory cannot authorize an undeclared result revision."""
    root = session.session_root(tmp_path, "a" * 32)
    session.begin(root, campaign_id="release-compare", commits=["a" * 40])
    hist._result(root / "results", "b" * 40, 1.0)
    session.finish(root, successful=True)
    with pytest.raises(ValueError, match="revision"):
        history_projection.project_history_groups(tmp_path, tmp_path / "projection")


@pytest.mark.parametrize(
    "kind", ["missing", "extra", "result-count", "sample-count", "bad-value", "unknown-column"]
)
def test_projector_rejects_inconsistent_rows(tmp_path, kind):
    """Reject malformed mandatory fields and cardinality before native report installation."""
    root = tmp_path / ".asv/results"
    hist._result(root, "a" * 40, 1.0)
    path = next((root / "host").glob("a*.json"))
    result = json.loads(path.read_text())
    row = result["results"]["lookup"]
    if kind == "missing":
        result["result_columns"] = ["version", "params", "result", "samples"]
        result["results"]["lookup"] = ["1", [["10000"]]]
    elif kind == "extra":
        row.extend([None, None])
    elif kind == "result-count":
        row[0] = [1.0, 2.0]
    elif kind == "sample-count":
        row[3] = [[1.0], [2.0]]
    elif kind == "bad-value":
        row[0] = ["1.0"]
    else:
        result["result_columns"].append("unknown")
    path.write_text(json.dumps(result))
    with pytest.raises(ValueError):
        history_projection.project_history_groups(tmp_path, tmp_path / "projection")


@pytest.mark.parametrize(
    "result,samples",
    [(None, None), ([float("nan")], [None]), ([1.0], [[1.0]]), ([1.0], [[[1.0], [1.0]]])],
)
def test_sparse_and_compact_native_rows_remain_reportable(tmp_path, result, samples):
    """ASV v2 compresses trailing nulls and represents unavailable timings explicitly."""
    root = tmp_path / ".asv/results"
    hist._result(root, "a" * 40, 1.0)
    path = next((root / "host").glob("a*.json"))
    raw = json.loads(path.read_text())
    raw["result_columns"].append("profile")
    raw["results"]["lookup"] = [result, [["10000"]], "1", samples]
    path.write_text(json.dumps(raw))
    report = history_projection.project_history_groups(tmp_path, tmp_path / "projection")
    assert len(report["results"]) == 1


@pytest.mark.parametrize("field", ["pretty_source", "pretty_name", "code"])
def test_conflicting_descriptions_preserve_separate_catalogs(tmp_path, field):
    """A shared benchmark key must not inherit a conflicting source's description."""
    commit = "a" * 40
    hist._result(tmp_path / ".asv/results", commit, 1.0)
    root = session.session_root(tmp_path, "a" * 32)
    session.begin(root, campaign_id="release-compare", commits=[commit])
    hist._result(root / "results", commit, 2.0)
    for path, label in (
        (tmp_path / ".asv/results/benchmarks.json", "one"),
        (root / "results/benchmarks.json", "two"),
    ):
        data = json.loads(path.read_text())
        data["lookup"][field] = label
        path.write_text(json.dumps(data))
    session.finish(root, successful=True)
    report = history_projection.project_history_groups(tmp_path, tmp_path / "projection")
    assert len(report["groups"]) == 2


@pytest.mark.parametrize(
    "identity",
    ["", "../escaped", "/root", "a/b", "a\\b", "con", "LPT1", "a..b", "a_", "a--b", "con.txt"],
)
def test_invalid_campaign_id_rejected_at_construction(identity):
    """Direct and TOML-derived campaign identities cannot escape their storage namespace."""
    source = campaign.Campaign.from_toml(Path("benchmarks/campaigns/smoke.toml"))
    with pytest.raises(ValueError, match="campaign identifier"):
        replace(source, campaign_id=identity)


@pytest.mark.parametrize(
    "name", ["fe_table.npy", "fe_names.npy", "fe_seismic_by_geographic.npy", "fe_seismic_names.npy"]
)
def test_wrong_numpy_container_is_exact_package_error(tmp_path, monkeypatch, name):
    """A disguised archive is rejected and a subsequent valid retry can populate the cache."""
    shutil.copytree(Path("src/feregion/data"), tmp_path / "data")
    path = tmp_path / "data" / name
    original = path.read_bytes()
    with path.open("wb") as stream:
        np.savez(stream, bogus=np.array([1]))
    resources._reset_packaged_assets_cache_for_testing()
    monkeypatch.setattr(resources, "files", lambda _: tmp_path)
    try:
        with raises_exact(DataFileError, match="format"):
            resources.load_packaged_assets()
        assert resources._assets is None
        path.write_bytes(original)
        assert resources.load_packaged_assets()[0].shape == (4, 91, 181)
    finally:
        resources._reset_packaged_assets_cache_for_testing()


def test_unscoped_report_rejected_before_asv(monkeypatch):
    """Only the managed grouped workflow owns the combined HTML destination."""
    calls = []
    monkeypatch.setattr(
        campaign,
        "resolve_revisions",
        lambda *args, **kwargs: (campaign.ResolvedRevision("HEAD", "a" * 40),),
    )
    monkeypatch.setattr(campaign, "_run_asv", lambda *args, **kwargs: calls.append(args) or 0)
    with pytest.raises(SystemExit, match="release_workflow report"):
        campaign.main(["report", "benchmarks/campaigns/smoke.toml"])
    assert not calls


def test_diagnostic_lock_respects_existing_writer(tmp_path):
    """Report readers cannot run through another managed writer's lock."""
    lock = tmp_path / ".asv/feregion-measurement.lock"
    lock.parent.mkdir()
    lock.write_text("active writer")
    with pytest.raises(SystemExit, match="lock exists"), campaign._diagnostic_lock(tmp_path):
        pytest.fail("unexpected lock acquisition")
    assert lock.read_text() == "active writer"


def test_record_failure_reports_installed_effect(tmp_path, monkeypatch, capsys):
    """A failed rebuild-record write must not be described as a failed render."""
    repo, commit = hist._repository(tmp_path)
    hist._result(repo / ".asv/results", commit, 1.0)
    monkeypatch.setattr(release_workflow, "_PROJECT_ROOT", repo)
    target = repo / ".asv/html"
    target.mkdir()
    (target / "index.html").write_text("previous")

    def publisher(command):
        config = json.loads(Path(command[command.index("--config") + 1]).read_text())
        output = Path(config["html_dir"])
        output.mkdir()
        (output / "index.html").write_text("new")
        return 0

    def fail(**kwargs):
        raise OSError("record unavailable")

    monkeypatch.setattr(release_workflow, "_run", publisher)
    monkeypatch.setattr(release_workflow, "_record_report_rebuild", fail)
    assert release_workflow.build_report() == 2
    assert (target / "index.html").read_text() == "new"
    assert "New combined history report installed" in capsys.readouterr().err


@pytest.mark.parametrize("filemode", ["false", "true"])
def test_stage_site_preserves_executable_mode(tmp_path, filemode):
    """Repository filemode settings must not cause a different staged publication tree."""
    repo, commit = hist._repository(tmp_path)
    subprocess.run(["git", "config", "core.filemode", filemode], cwd=repo, check=True)
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("index")
    script = site / "helper.sh"
    script.write_text("#!/bin/sh\nexit 0\n")
    script.chmod(0o755)
    first = stage_site(repo, site)
    mode = subprocess.check_output(["git", "ls-tree", first, "helper.sh"], cwd=repo)
    assert mode.startswith(b"100755 ")
    assert stage_site(repo, site) == first
    assert (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() == commit
    )


def test_maintained_campaign_ids_remain_supported():
    """Every maintained campaign, including dotted historical versions, still loads."""
    for path in Path("benchmarks/campaigns").glob("*.toml"):
        campaign.Campaign.from_toml(path)


@pytest.mark.parametrize(
    "level,number,name",
    [
        ("geographic", "fe_number", "fe_region"),
        ("seismic", "fe_seismic_number", "fe_seismic_region"),
    ],
)
def test_cli_empty_labels_preserve_existing_defaults(tmp_path, level, number, name):
    """CSV empty output selectors choose defaults, unlike explicit pandas labels."""
    from feregion.cli import main

    source = tmp_path / "input.csv"
    source.write_text("longitude,latitude\n12,48\n")
    output = tmp_path / "output.csv"
    args = ["csv", str(source), "-o", str(output), "--include-names", "--level", level]
    assert main(args) == 0
    expected = output.read_bytes()
    assert main([*args, "--number-column", "", "--name-column", ""]) == 0
    assert output.read_bytes() == expected
    assert expected.decode().splitlines()[0] == f"longitude,latitude,{number},{name}"
    source.write_text(f"longitude,latitude,{number}\n12,48,0\n")
    assert main([*args, "--number-column", ""]) == 2
    assert output.read_bytes() == expected


def test_plan_rejects_symlinked_namespace(tmp_path):
    """Valid campaign names do not authorize writes through redirected evidence directories."""
    cfg = Path("benchmarks/campaigns/smoke.toml")
    selected = campaign.Campaign.from_toml(cfg)
    namespace = tmp_path / ".asv/feregion-plans"
    namespace.parent.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    namespace.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="unsafe evidence path"):
        campaign._write_plan_record(
            selected,
            repository=tmp_path,
            resolved_revisions=(campaign.ResolvedRevision("HEAD", "a" * 40),),
            source_config=cfg,
            append_samples=False,
            tool_versions={"asv_version": "0.6.6", "asv_runner_version": "0.3.1"},
        )
    assert not list(outside.iterdir())
