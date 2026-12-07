"""Exercise preservation and startup failures identified by the independent b9 review."""

from __future__ import annotations

import errno
import json
import os
import zipfile
from pathlib import Path

import pytest

from benchmarks import compare_python_versions, compare_releases, evidence_bundle, session
from benchmarks.history_projection import project_history_groups
from benchmarks.reporting import install_report_extension
from tests.test_07_b4_history import _sealed
from tests.test_benchmark_comparison import _report as python_report
from tests.test_benchmark_regression import _report as release_report


@pytest.fixture
def retained(tmp_path, monkeypatch):
    """Create one sealed fixture with a complete inventory and previous export."""
    repo = tmp_path / "repo"
    repo.mkdir()
    root = _sealed(repo, "a", "a" * 40, 1.0)
    previous = tmp_path / "previous.zip"
    previous.write_bytes(b"previous archive")
    monkeypatch.setattr(evidence_bundle, "PROJECT_ROOT", repo)
    return repo, root, previous


def test_walk_error_preserves_previous_export(retained, monkeypatch):
    """An enumeration error must abort even if other files remain readable."""
    _, root, output = retained
    real_walk = os.walk

    def walk(path, *args, **kwargs):
        if path == root.parent:
            onerror = kwargs.get("onerror")
            if onerror:
                onerror(PermissionError(errno.EACCES, "denied", str(root / "results")))
            return iter(())
        return real_walk(path, *args, **kwargs)

    monkeypatch.setattr(os, "walk", walk)
    with pytest.raises(evidence_bundle.EvidenceBundleError, match="cannot enumerate"):
        evidence_bundle.create_bundle(output)
    assert output.read_bytes() == b"previous archive"


@pytest.mark.parametrize("state", ["sealed", "failed"])
def test_incomplete_terminal_inventory_rejected(retained, state):
    """Missing declared data must not disappear into a self-consistent ZIP inventory."""
    _, root, output = retained
    if state == "failed":
        # Create a separate real failed session instead of editing a success receipt.
        root = session.session_root(root.parents[2], "b" * 32)
        session.begin(root, campaign_id="release-compare", commits=["a" * 40])
        payload = root / "marker.json"
        payload.write_text("{}")
        session.finish(root, successful=False)
    else:
        payload = root / "results/host/machine.json"
    payload.unlink()
    with pytest.raises(evidence_bundle.EvidenceBundleError, match="inventory mismatch"):
        evidence_bundle.create_bundle(output)
    assert output.read_bytes() == b"previous archive"


def test_complete_export_preserves_unconfirmed_session(retained):
    """Absence of a receipt is not payload loss; export must not grant qualification."""
    _, root, output = retained
    (root / "success.json").unlink()
    _, manifest = evidence_bundle.create_bundle(output)
    assert not manifest["families"]["predecessor-tox"]["present"]
    with zipfile.ZipFile(output) as archive:
        prefix = f"asv/feregion-sessions/{root.name}/"
        original = json.loads(archive.read(prefix + "session.json"))
        assert all(prefix + name in archive.namelist() for name in original["files"])
        assert prefix + "success.json" not in archive.namelist()
    with pytest.raises(ValueError, match="receipt"):
        session.verify(root, campaign_id="release-compare", commits=["a" * 40])


@pytest.mark.parametrize("route", ["release", "python"])
@pytest.mark.parametrize("operand", [0, 1])
def test_comparison_output_cannot_replace_selected_inputs(tmp_path, route, operand):
    """Both selected input operands survive rejected derived-output collisions."""
    paths = [tmp_path / "python-a.json", tmp_path / "python-b.json"]
    if route == "release":
        values = [release_report("0.7.0b8", (100.0,) * 3), release_report("0.7.0b9", (100.0,) * 3)]
        main = compare_releases.main
        args = ["--baseline", str(paths[0]), "--candidate", str(paths[1])]
    else:
        values = [python_report("3.11.9", 1.0), python_report("3.14.1", 2.0)]
        main = compare_python_versions.main
        args = ["--input-dir", str(tmp_path)]
    for path, value in zip(paths, values, strict=True):
        path.write_text(json.dumps(value))
    original = [path.read_bytes() for path in paths]
    with pytest.raises(SystemExit) as error:
        main([*args, "--output", str(paths[operand])])
    assert error.value.code == 2
    assert [path.read_bytes() for path in paths] == original
    assert main([*args, "--output", str(tmp_path / "derived.md")]) == 0
    assert [path.read_bytes() for path in paths] == original


def test_comparison_input_alias(tmp_path):
    """A linked read input must not authorize writing its ordinary target."""
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(release_report("0.7.0b8", (100.0,) * 3)))
    b.write_text(json.dumps(release_report("0.7.0b9", (100.0,) * 3)))
    alias = tmp_path / "alias.json"
    try:
        alias.symlink_to(a)
    except OSError:
        pytest.skip("symbolic links unavailable")
    before = a.read_bytes()
    with pytest.raises(SystemExit) as error:
        compare_releases.main(["--baseline", str(alias), "--candidate", str(b), "--output", str(a)])
    assert error.value.code == 2
    assert a.read_bytes() == before


@pytest.mark.parametrize("fault", [OSError(errno.ENOSPC, "full"), KeyboardInterrupt()])
def test_initial_manifest_failure_does_not_obstruct_history(retained, monkeypatch, fault):
    """Failure before initial publication leaves unrelated sealed history reportable."""
    repo, existing, _ = retained
    root = session.session_root(repo, "b" * 32)
    before = session._inventory(existing)

    def fail(*args, **kwargs):
        raise fault

    with monkeypatch.context() as patch:
        patch.setattr(session, "_write", fail)
        with pytest.raises(type(fault)):
            session.begin(root, campaign_id="release-compare", commits=["a" * 40])
    assert not root.exists()
    result = project_history_groups(repo, repo / "projection")
    assert result["commits"] == ["a" * 40]
    assert session._inventory(existing) == before
    with pytest.raises(ValueError):
        session.verify(root, campaign_id="release-compare", commits=["a" * 40])


@pytest.mark.parametrize("after", [False, True])
def test_initial_directory_rename_interruption(retained, monkeypatch, after):
    """An interrupted initial rename leaves either no session or a complete started record."""
    repo, _, _ = retained
    root = session.session_root(repo, "b" * 32)
    rename = Path.rename

    def interrupt(path, target):
        if target == root:
            if after:
                rename(path, target)
            raise KeyboardInterrupt
        return rename(path, target)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", interrupt)
        with pytest.raises(KeyboardInterrupt):
            session.begin(root, campaign_id="release-compare", commits=["a" * 40])
    assert root.exists() is after
    if after:
        assert json.loads((root / "session.json").read_text())["state"] == "started"
        with pytest.raises(FileExistsError):
            session.begin(root, campaign_id="release-compare", commits=["a" * 40])
    assert project_history_groups(repo, repo / "projection")["commits"] == ["a" * 40]


def test_damaged_visible_session_still_rejected(retained):
    """An unknown canonical directory is not an authorized abandoned staging directory."""
    repo, _, output = retained
    orphan = session.session_root(repo, "b" * 32)
    orphan.mkdir()
    with pytest.raises(ValueError, match="missing or unsafe"):
        project_history_groups(repo, repo / "projection")
    with pytest.raises(evidence_bundle.EvidenceBundleError, match="missing session manifest"):
        evidence_bundle.create_bundle(output)
    assert output.read_bytes() == b"previous archive"


def test_direct_extension_rejects_linked_root(tmp_path):
    """Validate the original HTML directory spelling before opening any site asset."""
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(real, target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links unavailable")
    with pytest.raises(ValueError, match="symbolic link"):
        install_report_extension(link)
    assert not list(real.iterdir())
