"""Pre-existing filesystem redirection must not authorize managed evidence writes."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmarks import campaign, evidence_bundle, history_projection, release_workflow, session
from benchmarks.asv_suite import environment, state
from benchmarks.report_publication import stage_site
from tests import test_07_b4_history as hist


def _link(path: Path, target: Path, *, directory: bool = False) -> None:
    """Set up a pre-existing redirect; skip if the platform cannot create one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.symlink_to(target, target_is_directory=directory)
    except OSError as exc:
        pytest.skip(f"symbolic links unavailable: {exc}")


def _campaign() -> campaign.Campaign:
    return campaign.Campaign.from_toml(Path("benchmarks/campaigns/smoke.toml"))


def test_report_record_parent_redirect_is_rejected_before_render(tmp_path, monkeypatch):
    """N01: report success must not write a rebuild record outside the repository."""
    repo, commit = hist._repository(tmp_path)
    hist._result(repo / ".asv/results", commit, 1.0)
    outside = tmp_path / "outside"
    outside.mkdir()
    _link(repo / ".asv/feregion-reports", outside, directory=True)
    old = repo / ".asv/html"
    old.mkdir()
    (old / "index.html").write_text("previous")
    calls = []

    def publisher(command):
        calls.append(command)
        config = json.loads(Path(command[command.index("--config") + 1]).read_text())
        html = Path(config["html_dir"])
        html.mkdir(parents=True)
        (html / "index.html").write_text("new")
        return 0

    monkeypatch.setattr(release_workflow, "_PROJECT_ROOT", repo)
    monkeypatch.setattr(release_workflow, "_run", publisher)
    assert release_workflow.build_report() == 2
    assert not calls and not list(outside.iterdir())
    assert (old / "index.html").read_text() == "previous"
    assert not (repo / ".asv/feregion-measurement.lock").exists()


def test_run_record_never_opens_predictable_temporary_symlink(tmp_path):
    """N01: a pre-existing .tmp symlink must not overwrite another file."""
    selected = _campaign()
    revision = campaign.ResolvedRevision("HEAD", "a" * 40)
    plan = tmp_path / ".asv/feregion-plans/smoke/plan.json"
    plan.parent.mkdir(parents=True)
    plan.write_text("{}")
    path = tmp_path / ".asv/feregion-runs" / selected.campaign_id / f"{revision.commit}.json"
    sentinel = tmp_path / "external"
    sentinel.write_bytes(b"unchanged")
    temporary = path.with_suffix(".tmp")
    _link(temporary, sentinel)
    observed = campaign._write_run_record(
        selected,
        revision,
        repository=tmp_path,
        returncode=0,
        append_samples=False,
        plan_path=plan,
        plan_sha256="b" * 64,
        tool_versions={"asv_version": "0.6.6", "asv_runner_version": "0.3.1"},
    )
    assert observed == path
    assert sentinel.read_bytes() == b"unchanged"
    assert temporary.is_symlink() and not path.is_symlink()
    assert json.loads(path.read_text())["commit"] == revision.commit


@pytest.mark.parametrize("family", ["feregion-state", "feregion-environments"])
def test_worker_records_reject_parent_redirect(tmp_path, monkeypatch, family):
    """The isolated ASV worker validates its own destination, not only operator paths."""
    monkeypatch.setenv("ASV_CONF_DIR", str(tmp_path))
    monkeypatch.setenv("ASV_COMMIT", "a" * 40)
    monkeypatch.setenv("ASV_ENV_NAME", "uv-py3.12-test")
    monkeypatch.delenv("FEREGION_BENCHMARK_EVIDENCE_ROOT", raising=False)
    outside = tmp_path / "outside"
    outside.mkdir()
    _link(tmp_path / ".asv" / family, outside, directory=True)
    with pytest.raises(ValueError, match="unsafe evidence path"):
        if family == "feregion-state":
            state.record_state("lookup_geographic_numbers", 100, "correctness_passed")
        else:
            environment._write_environment_record(
                environment.EnvironmentVerification(
                    True, "uv-py3.12-test", {}, {}, "0.3.1", {}, 0, "", True, None
                )
            )
    assert not list(outside.iterdir())


@pytest.mark.parametrize("kind", ["commit", "environment", "override"])
def test_worker_dynamic_paths_cannot_escape_namespace(tmp_path, monkeypatch, kind):
    """Malformed path components and an external worker override fail before mkdir."""
    monkeypatch.setenv("ASV_CONF_DIR", str(tmp_path))
    monkeypatch.setenv("ASV_COMMIT", "../escape" if kind == "commit" else "a" * 40)
    monkeypatch.setenv("ASV_ENV_NAME", "../escape" if kind == "environment" else "uv-test")
    monkeypatch.delenv("FEREGION_BENCHMARK_EVIDENCE_ROOT", raising=False)
    if kind == "override":
        monkeypatch.setenv("FEREGION_BENCHMARK_EVIDENCE_ROOT", str(tmp_path / "outside"))
    with pytest.raises(ValueError, match="unsafe evidence path"):
        state.record_state("lookup_geographic_numbers", 100, "correctness_passed")
    assert not (tmp_path / ".asv").exists()
    assert not (tmp_path / "outside").exists()


@pytest.mark.parametrize("destination", ["results", "html", "env", "state", "result-leaf"])
def test_delegated_asv_writer_rejects_redirect_before_subprocess(
    tmp_path, monkeypatch, destination
):
    """Native ASV may mutate a whole tree; check relevant pre-existing entries first."""
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / ".asv"
    if destination == "result-leaf":
        target = outside / "payload"
        target.write_bytes(b"unchanged")
        _link(root / "results/host/file.json", target)
    else:
        path = {
            "results": root / "results",
            "html": root / "html",
            "env": tmp_path / campaign.ASV_ENV_DIR,
            "state": root / "feregion-state",
        }[destination]
        _link(path, outside, directory=True)
    # Ensure baseline could actually reach the stub subprocess.
    constraints = tmp_path / campaign.RUNNER_CONSTRAINTS
    constraints.parent.mkdir(parents=True)
    constraints.write_text("asv-runner==0.3.1\n")
    calls = []
    monkeypatch.setattr(campaign.subprocess, "run", lambda *a, **k: calls.append(a))
    with pytest.raises(ValueError, match="unsafe evidence path"):
        campaign._run_asv(_campaign(), ["run", "HEAD"], repository=tmp_path)
    assert not calls
    assert not list(tmp_path.glob(".asv-campaign-*"))
    if destination == "result-leaf":
        assert target.read_bytes() == b"unchanged"
    else:
        assert not list(outside.iterdir())


def test_run_record_hardlink_not_overwritten(tmp_path):
    """Existing hardlinks are not valid mutable evidence destinations."""
    selected = _campaign()
    revision = campaign.ResolvedRevision("HEAD", "a" * 40)
    path = tmp_path / ".asv/feregion-runs" / selected.campaign_id / f"{revision.commit}.json"
    path.parent.mkdir(parents=True)
    sentinel = tmp_path / "external"
    sentinel.write_bytes(b"unchanged")
    try:
        os.link(sentinel, path)
    except OSError as exc:
        pytest.skip(f"hard links unavailable: {exc}")
    with pytest.raises(ValueError, match="unsafe evidence path"):
        campaign._write_run_record(
            selected,
            revision,
            repository=tmp_path,
            returncode=0,
            append_samples=False,
            plan_path=tmp_path / "plan.json",
            plan_sha256="b" * 64,
            tool_versions={},
        )
    assert path.read_bytes() == sentinel.read_bytes() == b"unchanged"


def test_session_finish_rejects_linked_receipt_before_manifest_change(tmp_path):
    """Do not create a qualifying seal in a redirected terminal receipt location."""
    root = session.session_root(tmp_path, "a" * 32)
    session.begin(root, campaign_id="release-compare", commits=["a" * 40])
    manifest = root / "session.json"
    before = manifest.read_bytes()
    target = tmp_path / "external"
    _link(root / "success.json", target)
    with pytest.raises(ValueError):
        session.finish(root, successful=True)
    assert manifest.read_bytes() == before and not target.exists()


def test_projection_parent_redirect_rejected_before_output(tmp_path):
    """A caller-selected projection cannot silently write through a linked parent."""
    hist._result(tmp_path / ".asv/results", "a" * 40, 1.0)
    outside = tmp_path / "outside"
    outside.mkdir()
    _link(tmp_path / "redirect", outside, directory=True)
    with pytest.raises(ValueError, match="unsafe evidence path"):
        history_projection.project_history_groups(tmp_path, tmp_path / "redirect/projection")
    assert not list(outside.iterdir())


def test_export_output_redirect_and_source_overlap_rejected(tmp_path, monkeypatch):
    """An explicit output path is not permission to overwrite retained source evidence."""
    monkeypatch.setattr(evidence_bundle, "PROJECT_ROOT", tmp_path)
    hist._result(tmp_path / ".asv/results", "a" * 40, 1.0)
    retained = tmp_path / ".asv/results/benchmarks.json"
    original = retained.read_bytes()
    outside = tmp_path / "outside"
    outside.mkdir()
    _link(tmp_path / "redirect", outside, directory=True)
    with pytest.raises(ValueError, match="unsafe evidence path"):
        evidence_bundle.create_bundle(tmp_path / "redirect/export.zip")
    with pytest.raises(evidence_bundle.EvidenceBundleError, match="overlaps"):
        evidence_bundle.create_bundle(retained)
    assert not list(outside.iterdir()) and retained.read_bytes() == original


def test_publication_rejects_unsafe_site_before_creating_marker(tmp_path):
    """An invalid rendered tree must not acquire a marker or a publication commit."""
    repo, _ = hist._repository(tmp_path)
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("index")
    outside = tmp_path / "external"
    outside.write_bytes(b"unchanged")
    _link(site / "linked.html", outside)
    with pytest.raises(ValueError):
        stage_site(repo, site)
    assert not (site / ".nojekyll").exists()
    assert outside.read_bytes() == b"unchanged"


def test_rebuild_record_direct_entry_rejects_redirect(tmp_path, monkeypatch):
    """Preflight is not a substitute for validation at the actual writer boundary."""
    monkeypatch.setattr(release_workflow, "_PROJECT_ROOT", tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    _link(tmp_path / ".asv/feregion-reports", outside, directory=True)
    with pytest.raises(ValueError, match="unsafe evidence path"):
        release_workflow._record_report_rebuild(
            returncode=0,
            started_at=datetime.now(UTC),
            projection={},
            source_evidence={},
            render_attempts=[],
        )
    assert not list(outside.iterdir())


def test_atomic_record_write_failure_preserves_previous_bytes(tmp_path, monkeypatch):
    """Replacement errors preserve previous contents and remove only our temporary file."""
    from benchmarks.asv_suite.managed_paths import write_text

    path = tmp_path / "record.json"
    path.write_text("previous")
    unrelated = tmp_path / "record.tmp"
    unrelated.write_text("unrelated")

    def fail(*args, **kwargs):
        raise OSError("injected replacement failure")

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match="injected"):
        write_text(path, "new")
    assert path.read_text() == "previous" and unrelated.read_text() == "unrelated"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["record.json", "record.tmp"]


def test_projection_cannot_create_output_inside_sealed_source(tmp_path):
    """Reject output overlap before changing a sealed source's inventory."""
    root = hist._sealed(tmp_path, "a", "a" * 40, 1.0)
    before = session._inventory(root)
    with pytest.raises(ValueError, match="overlaps"):
        history_projection.project_history_groups(tmp_path, root / "derived")
    assert session._inventory(root) == before


@pytest.mark.parametrize("family", ["state", "environment"])
def test_worker_ignores_predictable_temporary_symlink(tmp_path, monkeypatch, family):
    """Worker sidecars use their own exclusive temporary file and preserve sentinels."""
    monkeypatch.setenv("ASV_CONF_DIR", str(tmp_path))
    monkeypatch.setenv("ASV_COMMIT", "a" * 40)
    monkeypatch.setenv("ASV_ENV_NAME", "uv-test")
    monkeypatch.delenv("FEREGION_BENCHMARK_EVIDENCE_ROOT", raising=False)
    sentinel = tmp_path / "external"
    sentinel.write_bytes(b"unchanged")
    if family == "state":
        path = state.state_path("lookup_geographic_numbers", 100)
    else:
        path = environment._environment_record_path("uv-test")
    assert path is not None
    old_temporary = path.with_suffix(".tmp")
    _link(old_temporary, sentinel)
    if family == "state":
        state.record_state("lookup_geographic_numbers", 100, "correctness_passed")
    else:
        environment._write_environment_record(
            environment.EnvironmentVerification(
                True, "uv-test", {}, {}, "0.3.1", {}, 0, "", True, None
            )
        )
    assert sentinel.read_bytes() == b"unchanged"
    assert old_temporary.is_symlink() and path.is_file() and not path.is_symlink()


def test_explicit_normalized_output_rejects_redirect_and_retained_destination(tmp_path):
    """The explicit check destination does not grant access to a sealed/raw result."""
    selected = campaign.Campaign.from_toml(Path("benchmarks/campaigns/release-compare.toml"))
    revisions = (
        campaign.ResolvedRevision("baseline", "a" * 40),
        campaign.ResolvedRevision("HEAD", "b" * 40),
    )
    outside = tmp_path / "outside"
    outside.mkdir()
    _link(tmp_path / "redirect", outside, directory=True)
    with pytest.raises(ValueError, match="unsafe evidence path"):
        campaign.check_release_campaign(
            selected,
            repository=tmp_path,
            resolved_revisions=revisions,
            output=tmp_path / "redirect/check.json",
        )
    with pytest.raises(ValueError, match="outside retained ASV"):
        campaign.check_release_campaign(
            selected,
            repository=tmp_path,
            resolved_revisions=revisions,
            output=tmp_path / ".asv/results/check.json",
        )
    assert not list(outside.iterdir()) and not (tmp_path / ".asv").exists()
    decision, path = campaign.check_release_campaign(
        selected,
        repository=tmp_path,
        resolved_revisions=revisions,
        output=outside / "check.json",
    )
    assert not decision.complete and path.is_file()


def test_plan_and_run_root_override_cannot_escape_asv(tmp_path):
    """Direct managed record helpers enforce the same root boundary as the wrapper."""
    selected = _campaign()
    revision = campaign.ResolvedRevision("HEAD", "a" * 40)
    outside = tmp_path / "outside"
    with pytest.raises(ValueError, match="unsafe evidence path"):
        campaign._write_plan_record(
            selected,
            repository=tmp_path,
            resolved_revisions=(revision,),
            source_config=Path("benchmarks/campaigns/smoke.toml"),
            append_samples=False,
            tool_versions={},
            evidence_root=outside,
        )
    with pytest.raises(ValueError, match="unsafe evidence path"):
        campaign._write_run_record(
            selected,
            revision,
            repository=tmp_path,
            returncode=0,
            append_samples=False,
            plan_path=tmp_path / "plan.json",
            plan_sha256="b" * 64,
            tool_versions={},
            evidence_root=outside,
        )
    assert not outside.exists()


def test_lock_parent_redirect_cannot_create_or_remove_external_lock(tmp_path):
    """The managed lock is exclusive and belongs to the repository, not a linked directory."""
    outside = tmp_path / "outside"
    outside.mkdir()
    lock = outside / "feregion-measurement.lock"
    lock.write_bytes(b"other writer")
    _link(tmp_path / ".asv", outside, directory=True)
    with (
        pytest.raises(ValueError, match="unsafe evidence path"),
        campaign._diagnostic_lock(tmp_path),
    ):
        pytest.fail("unsafe lock acquired")
    assert lock.read_bytes() == b"other writer"


def test_diagnostic_outputs_remain_available_but_cannot_redirect(tmp_path):
    """Legacy explicit diagnostic outputs preserve ordinary output behavior and reject aliases."""
    from benchmarks.asv_suite.managed_paths import write_diagnostic_output

    ordinary = tmp_path / "ordinary.json"
    write_diagnostic_output(ordinary, "old", repository=tmp_path)
    write_diagnostic_output(ordinary, "new", repository=tmp_path)
    assert ordinary.read_text() == "new"
    _link(tmp_path / "link.json", ordinary)
    with pytest.raises(ValueError, match="unsafe evidence path"):
        write_diagnostic_output(tmp_path / "link.json", "wrong", repository=tmp_path)
    with pytest.raises(ValueError, match="outside retained ASV"):
        write_diagnostic_output(tmp_path / ".asv/results/a.json", "wrong", repository=tmp_path)
    assert ordinary.read_text() == "new" and not (tmp_path / ".asv").exists()


def test_report_extension_does_not_modify_linked_native_asset(tmp_path):
    """The additive ASV publisher checks its whole derived destination before mutation."""
    from benchmarks.reporting import install_report_extension

    html = tmp_path / "html"
    html.mkdir()
    (html / "index.html").write_text("not a real template")
    outside = tmp_path / "external"
    outside.write_bytes(b"unchanged")
    _link(html / "feregion-report.js", outside)
    with pytest.raises(ValueError, match="unsafe evidence path"):
        install_report_extension(html)
    assert outside.read_bytes() == b"unchanged"


def test_native_cache_accepts_normal_interpreter_symlinks(tmp_path, monkeypatch):
    """A trusted virtualenv interior is not incorrectly treated as retained evidence."""
    cache = tmp_path / campaign.ASV_ENV_DIR / "hash/bin"
    cache.mkdir(parents=True)
    interpreter = tmp_path / "interpreter"
    interpreter.write_bytes(b"trusted interpreter")
    _link(cache / "python", interpreter)
    constraints = tmp_path / campaign.RUNNER_CONSTRAINTS
    constraints.parent.mkdir(parents=True)
    constraints.write_text("asv-runner==0.3.1\n")
    calls = []

    def invoke(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(campaign.subprocess, "run", invoke)
    assert campaign._run_asv(_campaign(), ["run", "HEAD"], repository=tmp_path) == 0
    assert len(calls) == 1 and interpreter.read_bytes() == b"trusted interpreter"


def test_session_writer_requires_canonical_session_root(tmp_path):
    """Private session entry points cannot grant arbitrary destination ownership."""
    with pytest.raises(ValueError, match="unsafe evidence path"):
        session.begin(tmp_path / "other", campaign_id="release", commits=["a" * 40])
    assert not (tmp_path / "other").exists()


def test_worker_cannot_use_report_workspace_for_measurement(tmp_path, monkeypatch):
    """Being under .asv is insufficient to own a measurement namespace."""
    monkeypatch.setenv("ASV_CONF_DIR", str(tmp_path))
    monkeypatch.setenv("ASV_COMMIT", "a" * 40)
    monkeypatch.setenv("ASV_ENV_NAME", "uv-test")
    override = tmp_path / ".asv/html"
    monkeypatch.setenv("FEREGION_BENCHMARK_EVIDENCE_ROOT", str(override))
    with pytest.raises(ValueError, match="invalid measurement root"):
        state.record_state("lookup_geographic_numbers", 100, "correctness_passed")
    assert not override.exists()
