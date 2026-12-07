"""Discriminating tests for the combined-history reporting boundary (not live ASV)."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from benchmarks import evidence_bundle, history_projection, release_workflow, session
from benchmarks.report_publication import stage_site


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _result(root: Path, commit: str, value: float, *, case_version: str = "1") -> None:
    """Create a minimal ASV v2-layout fixture, not measured evidence."""
    _write(
        root / "benchmarks.json",
        {
            "version": 2,
            "lookup": {
                "name": "lookup",
                "type": "time",
                "unit": "seconds",
                "version": case_version,
                "params": [["10000"]],
                "param_names": ["size"],
            },
        },
    )
    _write(root / "host" / "machine.json", {"version": 1, "machine": "host", "cpu": "test"})
    _write(
        root / "host" / f"{commit[:8]}-env.json",
        {
            "version": 2,
            "commit_hash": commit,
            "env_name": "env",
            "date": 1,
            "params": {"machine": "host", "python": "3.12"},
            "python": "3.12",
            "requirements": {},
            "env_vars": {},
            "result_columns": ["result", "params", "version", "samples"],
            "results": {"lookup": [[value], [["10000"]], case_version, [[value]]]},
        },
    )


def _sealed(
    repository: Path, token: str, commit: str, value: float, *, case_version: str = "1"
) -> Path:
    """Create one retained session through the production begin/finish interface."""
    root = session.session_root(repository, token * 32)
    session.begin(root, campaign_id="release-compare", commits=[commit])
    _result(root / "results", commit, value, case_version=case_version)
    session.finish(root, successful=True)
    return root


def _repository(tmp_path: Path) -> tuple[Path, str]:
    """Build a disposable Git repository with an actual reachable commit for report selection."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "--allow-empty",
            "-qm",
            "fixture",
        ],
        cwd=repo,
        check=True,
    )
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=repo, check=True)
    _write(repo / "asv.conf.json", {"branches": ["main"], "repo": "."})
    return repo, commit


def test_projection_preserves_conflicting_measurements_as_separate_series(tmp_path: Path) -> None:
    """Overlap in commit/environment must not overwrite or average distinct measurements."""
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    first = _sealed(repo, "a", commit, 2.0)
    second = _sealed(repo, "b", commit, 3.0)
    failed = session.session_root(repo, "c" * 32)
    session.begin(failed, campaign_id="release-compare", commits=[commit])
    session.finish(failed, successful=False)
    before = {
        path: path.read_bytes()
        for root in (first, second, repo / ".asv/results")
        for path in root.rglob("*")
        if path.is_file()
    }
    manifest = history_projection.project_history(repo, tmp_path / "projection")
    assert manifest["report_only"] is True
    assert manifest["excluded_sessions"] == [{"session": "c" * 32, "state": "failed"}]
    values = {}
    for record in manifest["results"]:
        row = json.loads((tmp_path / "projection" / record["projection"]).read_text())
        values[row["env_vars"][history_projection.SOURCE_VAR]] = row["results"]["lookup"][0][0]
    assert values == {"diagnostic": 1.0, f"session-{'a' * 32}": 2.0, f"session-{'b' * 32}": 3.0}
    assert before == {path: path.read_bytes() for path in before}
    assert manifest == history_projection.project_history(repo, tmp_path / "rebuild")


def test_projection_rejects_tampered_seal_and_catalog_conflicts(tmp_path: Path) -> None:
    """Do not hide unavailable series or represent incompatible metadata as equivalent."""
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    root = _sealed(repo, "a", commit, 2.0, case_version="different")
    with pytest.raises(ValueError, match="incompatible benchmark catalog"):
        history_projection.project_history(repo, tmp_path / "first")
    (root / "results/benchmarks.json").write_text("{}")
    with pytest.raises(ValueError, match="changed"):
        history_projection.project_history(repo, tmp_path / "second")


def test_build_report_and_publication_use_projection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise actual file/config projection and command routing with a fake publisher."""
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    _sealed(repo, "a", commit, 2.0)
    monkeypatch.setattr(release_workflow, "_PROJECT_ROOT", repo)
    commands = []
    configs = []

    def publisher(command):
        commands.append(command)
        if command[:2] == ["git", "push"]:
            return 0  # Never contact a remote from a test.
        assert command[:3] == [sys.executable, "-m", "asv"]
        config_path = Path(command[command.index("--config") + 1])
        configs.append(config_path)
        config = json.loads(config_path.read_text())
        assert config["branches"] == ["main"]
        assert len(list(Path(config["results_dir"]).glob("*/*-report-*.json"))) == 2
        html = Path(config["html_dir"])
        html.mkdir()
        (html / "index.html").write_text("stub publisher")
        return 0

    monkeypatch.setattr(release_workflow, "_run", publisher)
    assert release_workflow.build_report() == 0
    html = repo / ".asv/html"
    assert (html / "index.html").read_text() == "stub publisher"
    assert len(json.loads((html / "feregion-history-sources.json").read_text())["results"]) == 2
    records = list((repo / ".asv/feregion-reports").glob("report-*.json"))
    assert len(records) == 1
    assert json.loads(records[0].read_text())["source_evidence"]["file_count"] > 3
    assert release_workflow.stage_publication(push=False) == 0
    assert all(command[:2] != ["git", "push"] for command in commands)
    published = subprocess.check_output(["git", "show", "gh-pages:index.html"], cwd=repo, text=True)
    assert published == "stub publisher"
    assert release_workflow.stage_publication(push=True) == 0
    assert commands[-1] == [
        "git",
        "push",
        "origin",
        "refs/heads/gh-pages:refs/heads/gh-pages",
    ]
    assert all(not path.exists() for path in configs)
    assert not (repo / ".asv/feregion-measurement.lock").exists()


def test_report_failure_keeps_existing_html_and_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failure does not replace the previous derived report or steal a writer lock."""
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    monkeypatch.setattr(release_workflow, "_PROJECT_ROOT", repo)
    html = repo / ".asv/html"
    html.mkdir()
    (html / "index.html").write_text("previous")
    monkeypatch.setattr(release_workflow, "_run", lambda _: 1)
    assert release_workflow.build_report() == 1
    assert (html / "index.html").read_text() == "previous"
    lock = repo / ".asv/feregion-measurement.lock"
    lock.write_text("existing writer")
    assert release_workflow.build_report() == 2
    assert lock.read_text() == "existing writer"


def test_report_branches_include_non_main_retained_revision(tmp_path: Path) -> None:
    """An off-main retained commit must not disappear from ASV's branch-filtered graphs."""
    repo, main = _repository(tmp_path)
    subprocess.run(["git", "checkout", "-qb", "other"], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "--allow-empty",
            "-qm",
            "off main",
        ],
        cwd=repo,
        check=True,
    )
    other = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    assert history_projection.report_branches(repo, ["main"], [main, other]) == ["main", other]
    with pytest.raises(ValueError, match="unavailable"):
        history_projection.report_branches(repo, ["main"], ["0" * 40])


def test_native_asv_can_read_projected_results(tmp_path: Path) -> None:
    """When installed, use the real ASV v2 parser rather than only JSON fixtures."""
    asv_results = pytest.importorskip("asv.results")
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    _sealed(repo, "a", commit, 2.0)
    destination = tmp_path / "projection"
    history_projection.project_history(repo, destination)
    parsed = list(asv_results.iter_results(str(destination)))
    assert len(parsed) == 2
    values = {
        result.env_vars[history_projection.SOURCE_VAR]: result.get_result_value(
            "lookup", [["10000"]]
        )
        for result in parsed
    }
    assert values == {"diagnostic": [1.0], f"session-{'a' * 32}": [2.0]}


def test_native_asv_publish_combined_projection(tmp_path: Path) -> None:
    """Use ASV's actual publisher on synthetic retained data when the tool is installed."""
    pytest.importorskip("asv")
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    _sealed(repo, "a", commit, 2.0)
    destination = tmp_path / "projection"
    history_projection.project_history(repo, destination)
    html = tmp_path / "html"
    config = repo / "asv.conf.json"
    _write(
        config,
        {
            "version": 1,
            "project": "projection-test",
            "repo": str(repo),
            "branches": ["main"],
            "results_dir": str(destination),
            "html_dir": str(html),
        },
    )
    completed = subprocess.run(
        [sys.executable, "-m", "asv", "publish", "--no-pull", "--config", str(config)],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    index = json.loads((html / "index.json").read_text())
    assert set(index["params"]["env-FEREGION_REPORT_SOURCE"]) == {
        "diagnostic",
        f"session-{'a' * 32}",
    }
    assert (html / "index.html").is_file()


@pytest.mark.parametrize(
    "point", ["before-backup", "after-backup", "before-install", "after-install"]
)
def test_report_install_interruption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, point: str
) -> None:
    """At either rename boundary, a complete usable report survives staging cleanup."""
    monkeypatch.setattr(release_workflow, "_PROJECT_ROOT", tmp_path)
    target = tmp_path / ".asv/html"
    target.mkdir(parents=True)
    (target / "index.html").write_text("old")
    (target / "asset.js").write_text("old asset")
    rename = Path.rename
    with pytest.raises(KeyboardInterrupt), TemporaryDirectory(dir=target.parent) as temp:
        staged = Path(temp) / "html"
        staged.mkdir()
        (staged / "index.html").write_text("new")
        (staged / "asset.js").write_text("new asset")

        def interrupt(path, destination):
            if path == target and point == "before-backup":
                raise KeyboardInterrupt
            if path == staged and point == "before-install":
                raise KeyboardInterrupt
            result = rename(path, destination)
            if (path == target and point == "after-backup") or (
                path == staged and point == "after-install"
            ):
                raise KeyboardInterrupt
            return result

        with monkeypatch.context() as fault:
            fault.setattr(Path, "rename", interrupt)
            release_workflow._install_report(staged)
    expected = "new" if point == "after-install" else "old"
    assert (target / "index.html").read_text() == expected
    assert (target / "asset.js").read_text() == f"{expected} asset"
    release_workflow._recover_report()
    assert not (target.parent / "html-previous").exists()


def test_failed_rollback_keeps_stable_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second failure cannot destroy the previous report; next rebuild restores it."""
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    monkeypatch.setattr(release_workflow, "_PROJECT_ROOT", repo)
    target = repo / ".asv/html"
    target.mkdir()
    (target / "index.html").write_text("previous")
    backup = target.parent / "html-previous"
    rename = Path.rename
    with pytest.raises(KeyboardInterrupt), TemporaryDirectory(dir=target.parent) as temp:
        staged = Path(temp) / "html"
        staged.mkdir()
        (staged / "index.html").write_text("new")

        def interrupt(path, destination):
            if path == staged:
                raise KeyboardInterrupt
            if destination == target:
                raise OSError("rollback failed")
            return rename(path, destination)

        with monkeypatch.context() as fault:
            fault.setattr(Path, "rename", interrupt)
            release_workflow._install_report(staged)
    assert not target.exists()
    assert (backup / "index.html").read_text() == "previous"
    # A later publisher failure must not prevent recovery of the old report.
    monkeypatch.setattr(release_workflow, "_run", lambda _: 1)
    assert release_workflow.build_report() == 1
    assert (target / "index.html").read_text() == "previous"
    assert not backup.exists()


def test_report_backup_cleanup_interruption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An interruption while deleting the backup leaves the installed report intact."""
    monkeypatch.setattr(release_workflow, "_PROJECT_ROOT", tmp_path)
    target = tmp_path / ".asv/html"
    target.mkdir(parents=True)
    (target / "index.html").write_text("old")
    staged = target.parent / "staged"
    staged.mkdir()
    (staged / "index.html").write_text("new")
    backup = target.parent / "html-previous"
    remove = shutil.rmtree

    def interrupt(path, *args, **kwargs):
        if path == backup:
            (backup / "index.html").unlink()
            raise KeyboardInterrupt
        return remove(path, *args, **kwargs)

    with monkeypatch.context() as fault:
        fault.setattr(shutil, "rmtree", interrupt)
        with pytest.raises(KeyboardInterrupt):
            release_workflow._install_report(staged)
    assert (target / "index.html").read_text() == "new"
    release_workflow._recover_report()
    assert not backup.exists()


def test_grouped_history_keeps_all_sources(tmp_path: Path) -> None:
    """Conflicting catalog or machine metadata creates groups, not lost measurements."""
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    _sealed(repo, "a", commit, 2.0, case_version="2")
    _sealed(repo, "b", commit, 3.0)
    machine_conflict = session.session_root(repo, "c" * 32)
    session.begin(machine_conflict, campaign_id="release-compare", commits=[commit])
    _result(machine_conflict / "results", commit, 4.0, case_version="2")
    _write(
        machine_conflict / "results/host/machine.json",
        {"version": 1, "machine": "host", "cpu": "other"},
    )
    session.finish(machine_conflict, successful=True)
    before = session._inventory(repo / ".asv")
    destination = tmp_path / "projection"
    manifest = history_projection.project_history_groups(repo, destination)
    assert [group["sources"] for group in manifest["groups"]] == [
        ["diagnostic", f"session-{'b' * 32}"],
        [f"session-{'a' * 32}"],
        [f"session-{'c' * 32}"],
    ]
    observed = {}
    for row in manifest["results"]:
        projected = json.loads((destination / row["projection"]).read_text())
        observed[row["source"]] = projected["results"]["lookup"][0][0]
    assert observed == {
        "diagnostic": 1.0,
        f"session-{'a' * 32}": 2.0,
        f"session-{'b' * 32}": 3.0,
        f"session-{'c' * 32}": 4.0,
    }
    assert manifest == history_projection.project_history_groups(repo, tmp_path / "again")
    assert before == session._inventory(repo / ".asv")


def test_grouped_report_failure_and_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second-group failure retains HTML/ref; success stages all groups and source map."""
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    _sealed(repo, "a", commit, 2.0, case_version="different")
    monkeypatch.setattr(release_workflow, "_PROJECT_ROOT", repo)
    before = release_workflow._evidence_snapshot()
    commands = []
    fail_second = False

    def publisher(command):
        commands.append(command)
        assert command[:4] == [sys.executable, "-m", "asv", "publish"]
        config = json.loads(Path(command[command.index("--config") + 1]).read_text())
        html = Path(config["html_dir"])
        if fail_second and html.name == "group-002":
            return 1
        html.mkdir(parents=True)
        (html / "index.html").write_text(html.name)
        return 0

    monkeypatch.setattr(release_workflow, "_run", publisher)
    assert release_workflow.build_report() == 0
    html = repo / ".asv/html"
    index = (html / "index.html").read_bytes()
    assert b"group-001/index.html" in index and b"group-002/index.html" in index
    assert release_workflow.stage_publication(push=False) == 0
    branch = subprocess.check_output(["git", "rev-parse", "gh-pages"], cwd=repo).strip()
    for name in (
        "index.html",
        "group-001/index.html",
        "group-002/index.html",
        "feregion-history-sources.json",
    ):
        assert (
            subprocess.check_output(["git", "show", f"gh-pages:{name}"], cwd=repo)
            == (html / name).read_bytes()
        )
    assert release_workflow.stage_publication(push=False) == 0
    assert branch == subprocess.check_output(["git", "rev-parse", "gh-pages"], cwd=repo).strip()
    fail_second = True
    assert release_workflow.build_report() == 1
    assert release_workflow.stage_publication(push=False) == 1
    assert (html / "index.html").read_bytes() == index
    assert branch == subprocess.check_output(["git", "rev-parse", "gh-pages"], cwd=repo).strip()
    assert (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() == commit
    )
    assert subprocess.check_output(["git", "diff", "--cached"], cwd=repo) == b""
    assert before == release_workflow._evidence_snapshot()


def test_native_asv_publish_grouped_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Render separate incompatible catalogs with the actual pinned ASV publisher."""
    pytest.importorskip("asv")
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    _sealed(repo, "a", commit, 2.0, case_version="2")
    _write(
        repo / "asv.conf.json",
        {"version": 1, "project": "test", "repo": ".", "branches": ["main"]},
    )
    monkeypatch.setattr(release_workflow, "_PROJECT_ROOT", repo)
    assert release_workflow.build_report() == 0
    html = repo / ".asv/html"
    for number, source in ((1, "diagnostic"), (2, f"session-{'a' * 32}")):
        index = json.loads((html / f"group-{number:03d}/index.json").read_text())
        assert index["params"]["env-FEREGION_REPORT_SOURCE"] == [source]


def test_retained_evidence_restore_rebuild(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Export, verify and restore raw/sealed evidence; rebuild without measurement."""
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    _sealed(repo, "a", commit, 2.0, case_version="different")
    monkeypatch.setattr(release_workflow, "_PROJECT_ROOT", repo)
    monkeypatch.setattr(evidence_bundle, "PROJECT_ROOT", repo)
    before = release_workflow._evidence_snapshot()
    bundle, manifest = evidence_bundle.create_bundle(tmp_path / "evidence.zip")
    assert manifest["families"]["asv-sessions"]["present"]
    assert not manifest["derived_html_included"]
    shutil.rmtree(repo / ".asv")
    with zipfile.ZipFile(bundle) as archive:
        for row in manifest["inventory"]:
            data = archive.read(row["path"])
            assert hashlib.sha256(data).hexdigest() == row["sha256"]
            if row["path"].startswith("asv/"):
                target = repo / ("." + row["path"])
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
    assert release_workflow._evidence_snapshot() == before

    def publisher(command):
        assert command[:4] == [sys.executable, "-m", "asv", "publish"]
        config = json.loads(Path(command[command.index("--config") + 1]).read_text())
        html = Path(config["html_dir"])
        html.mkdir(parents=True)
        (html / "index.html").write_text("restored")
        return 0

    monkeypatch.setattr(release_workflow, "_run", publisher)
    assert release_workflow.build_report() == 0
    report = json.loads((repo / ".asv/html/feregion-history-sources.json").read_text())
    assert len(report["groups"]) == 2
    assert len(report["results"]) == 2
    assert release_workflow._evidence_snapshot() == before


def test_grouped_history_rejects_invalid_source(tmp_path: Path) -> None:
    """Grouping does not relax seal or result/catalog validation."""
    repo, commit = _repository(tmp_path)
    _result(repo / ".asv/results", commit, 1.0)
    root = _sealed(repo, "a", commit, 2.0, case_version="different")
    (root / "results/benchmarks.json").write_text("{}")
    with pytest.raises(ValueError, match="changed"):
        history_projection.project_history_groups(repo, tmp_path / "tampered")
    # Repair requires original bytes; use a separate fixture for an inconsistent
    # shared source whose catalog no longer identifies its own result version.
    shutil.rmtree(root)
    catalog = repo / ".asv/results/benchmarks.json"
    metadata = json.loads(catalog.read_text())
    metadata["lookup"]["version"] = "unknown-original"
    _write(catalog, metadata)
    with pytest.raises(ValueError, match="result/catalog mismatch"):
        history_projection.project_history_groups(repo, tmp_path / "inconsistent")


def test_publication_ref_and_checkout_protection(tmp_path: Path) -> None:
    """Advance existing publication history without modifying the source index or branch."""
    repo, main = _repository(tmp_path)
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("first")
    first = stage_site(repo, site)
    assert stage_site(repo, site) == first
    (site / "index.html").write_text("second")
    second = stage_site(repo, site)
    assert first != second
    assert (
        subprocess.check_output(["git", "rev-parse", "gh-pages^"], cwd=repo, text=True).strip()
        == first
    )
    assert (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() == main
    )
    # Worktree creation is confined to this disposable repository.
    subprocess.run(
        ["git", "worktree", "add", str(tmp_path / "published"), "gh-pages"],
        cwd=repo,
        check=True,
    )
    with pytest.raises(ValueError, match="checked out"):
        stage_site(repo, site)
    assert (
        subprocess.check_output(["git", "rev-parse", "gh-pages"], cwd=repo, text=True).strip()
        == second
    )
