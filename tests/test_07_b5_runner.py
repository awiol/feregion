"""Regression tests for the independently installed ASV runner contract."""

from __future__ import annotations

import json
import subprocess
import tomllib
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmarks import campaign, evidence_bundle
from benchmarks.asv_suite import environment
from benchmarks.asv_suite.contracts import SUPPORTED_ASV_VERSION, SUPPORTED_RUNNER_VERSION

ROOT = Path(__file__).resolve().parents[1]


def test_operator_and_timed_runner_pins_agree() -> None:
    """Operator dependencies, installer constraints and environment cache agree."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())
    for requirements in (
        data["dependency-groups"]["benchmark"],
        data["project"]["optional-dependencies"]["benchmark"],
        data["project"]["optional-dependencies"]["dev"],
    ):
        assert f"asv=={SUPPORTED_ASV_VERSION}" in requirements
        assert f"asv-runner=={SUPPORTED_RUNNER_VERSION}" in requirements
    assert (
        f"asv-runner=={SUPPORTED_RUNNER_VERSION}"
        in (ROOT / campaign.RUNNER_CONSTRAINTS).read_text().splitlines()
    )
    assert "-c runner.txt" in (ROOT / campaign.REFERENCE_CONSTRAINTS).read_text().splitlines()
    config = json.loads((ROOT / "asv.conf.json").read_text())
    assert config["env_dir"] == campaign.ASV_ENV_DIR
    assert campaign.ASV_ENV_DIR.endswith(f"/runner-{SUPPORTED_RUNNER_VERSION}")


@pytest.mark.parametrize("observed", ["0.3.2", None])
def test_preflight_rejects_wrong_or_missing_runner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, observed: str | None
) -> None:
    """Matching numerical dependencies cannot hide an incompatible timed runner."""
    from tests.test_benchmark_environment import _configure_managed_environment

    _configure_managed_environment(tmp_path, monkeypatch, requirements={"numpy": "1.26.4"})

    def version(name: str) -> str:
        if name == "asv-runner":
            if observed is None:
                raise environment.importlib.metadata.PackageNotFoundError(name)
            return observed
        return "1.26.4"

    monkeypatch.setattr(environment.importlib.metadata, "version", version)
    monkeypatch.setattr(environment.importlib, "import_module", lambda name: object())
    monkeypatch.setattr(
        environment.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="ok", stderr=""),
    )
    try:
        with pytest.raises(environment.EnvironmentIntegrityError, match="asv-runner requested"):
            environment.verify_benchmark_environment()
        record = next((tmp_path / ".asv/feregion-environments").rglob("*.json"))
        payload = json.loads(record.read_text())
        assert payload["valid"] is False
        assert payload["asv_runner_version"] == observed
    finally:
        environment.clear_environment_verification_cache()


def test_missing_constraint_fails_before_starting_asv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Do not fall back to unpinned installation when source inputs are missing."""
    plan = campaign.Campaign(
        "slice",
        "test",
        ("HEAD",),
        ("lookup_geographic_numbers",),
        (100,),
        2,
        1,
        "release-history",
        True,
    )

    def forbidden(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        pytest.fail("ASV started without its maintained constraint")

    monkeypatch.setattr(campaign.subprocess, "run", forbidden)
    with pytest.raises(FileNotFoundError, match="managed ASV constraints"):
        campaign._run_asv(plan, ["run", "HEAD"], repository=tmp_path)
    assert not list(tmp_path.glob(".asv-campaign-*.json"))


def test_environment_cache_metadata_remains_exportable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both historical and runner-scoped cache metadata belong to evidence handoff."""
    monkeypatch.setattr(evidence_bundle, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(evidence_bundle, "_git_output", lambda args: None)
    (tmp_path / "pyproject.toml").write_text('[project]\nname="feregion"\nversion="0.7.0b5"\n')
    for prefix in (".asv/env/old", f"{campaign.ASV_ENV_DIR}/new"):
        target = tmp_path / prefix / "asv-env-info.json"
        target.parent.mkdir(parents=True)
        target.write_text("{}")
    output, _ = evidence_bundle.create_bundle(tmp_path / "handoff.zip")
    with zipfile.ZipFile(output) as archive:
        names = set(archive.namelist())
    assert "asv/environment-metadata/old/asv-env-info.json" in names
    assert (
        f"asv/environment-metadata/runner-{SUPPORTED_RUNNER_VERSION}/new/asv-env-info.json" in names
    )


def test_environment_metadata_selection_does_not_walk_virtualenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Interpreter links are outside the evidence set; metadata links remain forbidden."""
    monkeypatch.setattr(evidence_bundle, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(evidence_bundle, "_git_output", lambda args: None)
    (tmp_path / "pyproject.toml").write_text('[project]\nname="feregion"\nversion="0.7.0b5"\n')
    cache = tmp_path / campaign.ASV_ENV_DIR / "hash"
    (cache / "bin").mkdir(parents=True)
    outside = tmp_path / "external-interpreter"
    outside.write_text("excluded")
    try:
        (cache / "bin/python").symlink_to(outside)
    except OSError as exc:
        pytest.skip(f"symbolic link unavailable: {exc}")
    metadata = cache / "asv-env-info.json"
    metadata.write_text("{}")
    output, _ = evidence_bundle.create_bundle(tmp_path / "handoff.zip")
    with zipfile.ZipFile(output) as archive:
        assert (
            f"asv/environment-metadata/runner-{SUPPORTED_RUNNER_VERSION}/hash/asv-env-info.json"
            in archive.namelist()
        )
        assert not any(name.endswith("bin/python") for name in archive.namelist())
    metadata.unlink()
    metadata.symlink_to(outside)
    rejected = tmp_path / "rejected.zip"
    with pytest.raises(evidence_bundle.EvidenceBundleError, match="symbolic links"):
        evidence_bundle.create_bundle(rejected)
    assert not rejected.exists()


@pytest.mark.parametrize(
    "versions",
    [
        {"asv_version": "0.6.6", "asv_runner_version": "0.3.2"},
        {"asv_version": "0.6.5", "asv_runner_version": "0.3.1"},
        {"asv_version": None, "asv_runner_version": None},
    ],
)
def test_operator_mismatch_prevents_plan_and_timing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    versions: dict[str, str | None],
) -> None:
    """An unsupported operator cannot create an authoritative timing plan."""
    selected = campaign.Campaign(
        "slice",
        "test",
        ("HEAD",),
        ("lookup_geographic_numbers",),
        (100,),
        2,
        1,
        "release-history",
        True,
    )
    monkeypatch.setattr(campaign, "benchmark_tool_versions", lambda: versions)

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("unsupported operator reached plan creation or timing")

    monkeypatch.setattr(campaign, "_write_plan_record", forbidden)
    monkeypatch.setattr(campaign, "_run_asv", forbidden)
    config = tmp_path / "slice.toml"
    config.write_text("# fixture campaign\n")
    revision = campaign.ResolvedRevision("HEAD", "a" * 40)
    args = SimpleNamespace(config=config, append_samples=False)
    assert campaign._execute_campaign(selected, args, tmp_path, (revision,), None) == 2
    assert "Unsupported benchmark operator" in capsys.readouterr().err


def test_supported_operator_records_bound_plan_and_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The accepted operator reaches execution and retains both tool identities.

    This is a diagnostic orchestration fixture, not a native timing result.
    """
    selected = campaign.Campaign(
        "slice",
        "test",
        ("HEAD",),
        ("lookup_geographic_numbers",),
        (100,),
        2,
        1,
        "release-history",
        True,
    )
    versions = {
        "asv_version": SUPPORTED_ASV_VERSION,
        "asv_runner_version": SUPPORTED_RUNNER_VERSION,
    }
    config = tmp_path / "slice.toml"
    config.write_text("# fixture campaign\n")
    revision = campaign.ResolvedRevision("HEAD", "a" * 40)
    observed = []

    def fake_run(*args: object, **kwargs: object) -> int:
        observed.append((args, kwargs))
        return 0

    monkeypatch.setattr(campaign, "benchmark_tool_versions", lambda: versions)
    monkeypatch.setattr(campaign, "_run_asv", fake_run)
    args = SimpleNamespace(config=config, append_samples=False)
    assert campaign._execute_campaign(selected, args, tmp_path, (revision,), None) == 0
    assert len(observed) == 1
    run = tmp_path / ".asv/feregion-runs/slice" / f"{revision.commit}.json"
    payload = json.loads(run.read_text())
    plan = json.loads((tmp_path / payload["plan_path"]).read_text())["plan"]
    assert plan["tool_versions"] == versions
    assert payload["asv_version"] == SUPPORTED_ASV_VERSION
    assert payload["operator_asv_runner_version"] == SUPPORTED_RUNNER_VERSION
