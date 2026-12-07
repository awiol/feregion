"""Thin campaign planner and ASV command adapter for feregion benchmarks."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as distribution_version
from itertools import product
from pathlib import Path
from typing import Any

from . import session as evidence_session
from .asv_suite.contracts import (
    CASES,
    STANDARD_LOAD_SIZES,
    SUPPORTED_ASV_VERSION,
    SUPPORTED_RUNNER_VERSION,
)
from .asv_suite.managed_paths import (
    component,
    measurement_root,
    validate_path,
    validate_tree,
    write_text,
)
from .evidence import collect_asv_evidence, write_evidence
from .regression import RegressionDecision, compare_release_evidence

PROFILE_CONFIG: dict[str, dict[str, Any]] = {
    "release-history": {
        "pythons": ["3.12"],
        "matrix": {"req": {"numpy": ["1.26.4"], "pandas": ["2.1.4"]}},
    },
    "python-supported": {
        "pythons": ["3.12", "3.13", "3.14", "3.15"],
        "matrix": {"req": {"numpy": ["2.5.2"], "pandas": ["3.0.6"]}},
        "include": [{"python": "3.11", "req": {"numpy": "2.4.6", "pandas": "3.0.6"}}],
    },
    "numpy-sensitivity": {
        "pythons": ["3.12"],
        "matrix": {
            "req": {
                "numpy": ["1.26.4", "2.0.2", "2.2.6", "2.5.2"],
                "pandas": ["2.1.4"],
            }
        },
    },
    "pandas-sensitivity": {
        "pythons": ["3.12"],
        "matrix": {
            "req": {
                "numpy": ["1.26.4"],
                "pandas": ["2.1.4", "2.2.3", "2.3.3", "3.0.5"],
            }
        },
    },
    "dependency-matrix": {
        "pythons": ["3.12"],
        "matrix": {"req": {"numpy": ["1.26.4"], "pandas": ["2.1.4"]}},
        "include": [
            {"python": "3.12", "req": {"numpy": "2.0.2", "pandas": "2.1.4"}},
            {"python": "3.12", "req": {"numpy": "2.2.6", "pandas": "2.1.4"}},
            {"python": "3.12", "req": {"numpy": "2.5.2", "pandas": "2.1.4"}},
            {"python": "3.12", "req": {"numpy": "1.26.4", "pandas": "2.2.3"}},
            {"python": "3.12", "req": {"numpy": "1.26.4", "pandas": "2.3.3"}},
            {"python": "3.12", "req": {"numpy": "1.26.4", "pandas": "3.0.5"}},
        ],
    },
    "reference-comparison": {
        "pythons": ["3.12"],
        "matrix": {
            "req": {
                # The campaign wrapper applies the matching pip constraints
                # file to every ASV environment-install subprocess. This is
                # required because ASV 0.6.6 installs declarations one at a
                # time with ``pip --upgrade``. Environment preflight then
                # verifies the final installed state before timing is accepted.
                "numpy": ["1.26.4"],
                "pandas": ["2.1.4"],
                "obspy": ["1.4.2"],
                "setuptools": ["81.0.0"],
            }
        },
    },
}

ASV_BUILD_COMMAND = [
    "python -m pip wheel --no-deps -w {build_cache_dir} {build_dir}",
]
ASV_INSTALL_COMMAND = [
    "in-dir={env_dir} python -m pip install --no-deps --force-reinstall {wheel_file}",
]
RUNNER_CONSTRAINTS = Path("benchmarks/constraints/runner.txt")
REFERENCE_CONSTRAINTS = Path("benchmarks/constraints/reference-comparison.txt")
ASV_ENV_DIR = f".asv/env/runner-{SUPPORTED_RUNNER_VERSION}"
DEFAULT_MACHINE_POLICY = "same-machine-environment-case-version"
SUPPORTED_REPORT_STEPS = frozenset({"asv-site"})
EXPLICIT_BASELINE_MARKER = "__BASELINE__"
RELEASE_COMPARISON_CAMPAIGN_ID = "release-compare"


def _require_string(config: dict[str, Any], key: str, default: str | None = None) -> str:
    """Return one campaign string without coercing another TOML type."""

    value = config.get(key, default)
    if not isinstance(value, str):
        raise ValueError(f"campaign {key!r} must be a string")
    return value


def _require_string_list(
    config: dict[str, Any], key: str, default: Sequence[str] | None = None
) -> tuple[str, ...]:
    """Return one campaign string array with exact item types."""

    value = config.get(key, list(default) if default is not None else None)
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"campaign {key!r} must be an array of strings")
    return tuple(value)


def _require_integer(config: dict[str, Any], key: str, default: int) -> int:
    """Return one campaign integer while rejecting bools and numeric coercion."""

    value = config.get(key, default)
    if type(value) is not int:
        raise ValueError(f"campaign {key!r} must be an integer")
    return value


def _require_integer_list(
    config: dict[str, Any], key: str, default: Sequence[int]
) -> tuple[int, ...]:
    """Return one campaign integer array without truncating floats or bools."""

    value = config.get(key, list(default))
    if not isinstance(value, list) or any(type(item) is not int for item in value):
        raise ValueError(f"campaign {key!r} must be an array of integers")
    return tuple(value)


def _require_bool(config: dict[str, Any], key: str, default: bool) -> bool:
    """Return one campaign Boolean without truthiness coercion."""

    value = config.get(key, default)
    if type(value) is not bool:
        raise ValueError(f"campaign {key!r} must be a Boolean")
    return value


def benchmark_tool_versions() -> dict[str, str | None]:
    """Return benchmark-tool identities installed in the operator environment.

    ASV itself executes from this environment. ``asv-runner`` is also captured here as
    pre-run provenance, but the environment preflight records the runner version that
    actually executes inside each ASV benchmark environment. Missing distributions remain
    explicit ``None`` values.
    """

    def installed(distribution: str) -> str | None:
        try:
            return distribution_version(distribution)
        except PackageNotFoundError:
            return None

    return {"asv_version": installed("asv"), "asv_runner_version": installed("asv-runner")}


def _sha256(path: Path) -> str:
    """Return the SHA-256 digest of one file."""

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def expected_environment_names(profile_name: str) -> tuple[str, ...]:
    """Return the ASV environment names allowed by one maintained profile.

    The project release gate uses this explicit profile identity when reading retained
    ASV results. This prevents a benchmark result from another campaign profile from
    being relabeled as release-comparison evidence merely because commit, case, and
    load size happen to match.
    """

    profile = PROFILE_CONFIG[profile_name]
    environments: set[str] = set()

    def add_environment(python: str, requirements: dict[str, str]) -> None:
        parts = ["uv", f"py{python}"]
        parts.extend(f"{name}{requirements[name]}" for name in sorted(requirements))
        environments.add("-".join(parts))

    matrix = profile.get("matrix", {}).get("req", {})
    names = list(matrix)
    values = [value if isinstance(value, list) else [value] for value in matrix.values()]
    for python in profile["pythons"]:
        combinations = product(*values) if values else [()]
        for combination in combinations:
            add_environment(python, dict(zip(names, combination, strict=True)))

    for include in profile.get("include", []):
        add_environment(str(include["python"]), dict(include.get("req", {})))

    return tuple(sorted(environments))


_REVISION_META_CHARS = re.compile(r"(?:\.\.|@\{|[\s~^:?*\[\\])")
_HEX_COMMIT = re.compile(r"^[0-9A-Fa-f]{7,40}$")


@dataclass(frozen=True, slots=True)
class ResolvedRevision:
    """One operator revision identity resolved to one immutable Git commit."""

    requested: str
    commit: str

    @property
    def asv_run_selector(self) -> str:
        """Return Git syntax that selects exactly this commit for ``asv run``."""

        return f"{self.commit}^!"


def _validate_revision_identity(revision: str) -> None:
    """Reject Git range/expression syntax from campaign revision identities."""

    if not revision:
        raise ValueError("campaign revision identity must not be empty")
    if revision.startswith("-") or _REVISION_META_CHARS.search(revision):
        raise ValueError(
            f"campaign revision must be one ref/commit identity, not Git range syntax: {revision!r}"
        )
    if revision == "HEAD" or _HEX_COMMIT.fullmatch(revision):
        return
    # Git ref names cannot contain these expression characters. Remaining names
    # are allowed here and are authoritatively resolved by ``git rev-parse``.


def resolve_revision(revision: str, *, repository: Path) -> ResolvedRevision:
    """Resolve one campaign revision to an immutable commit or fail preflight."""

    _validate_revision_identity(revision)
    completed = subprocess.run(
        ["git", "rev-parse", "--verify", f"{revision}^{{commit}}"],
        cwd=repository.resolve(),
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or "revision did not resolve to a commit"
        raise ValueError(f"cannot resolve campaign revision {revision!r}: {detail}")
    commit = completed.stdout.strip()
    if not re.fullmatch(r"[0-9A-Fa-f]{40}", commit):
        raise ValueError(f"Git returned an unexpected commit identity for {revision!r}: {commit!r}")
    return ResolvedRevision(revision, commit.lower())


def resolve_revisions(campaign: Campaign, *, repository: Path) -> tuple[ResolvedRevision, ...]:
    """Resolve all selected campaign revisions before invoking ASV."""

    return tuple(
        resolve_revision(revision, repository=repository) for revision in campaign.revisions
    )


def validate_release_revision_pair(
    campaign: Campaign, resolved_revisions: Sequence[ResolvedRevision]
) -> None:
    """Reject a vacuous baseline-versus-candidate routine release comparison."""

    if campaign.campaign_id != RELEASE_COMPARISON_CAMPAIGN_ID:
        return
    if len(resolved_revisions) != 2:
        raise ValueError("release comparison requires exactly two resolved revisions")
    if resolved_revisions[0].commit == resolved_revisions[1].commit:
        raise ValueError("release comparison requires distinct baseline and candidate commits")


@dataclass(frozen=True, slots=True)
class Campaign:
    """Resolved operator intent for one benchmark campaign."""

    campaign_id: str
    purpose: str
    revisions: tuple[str, ...]
    cases: tuple[str, ...]
    load_sizes: tuple[int, ...]
    repetitions: int
    rounds: int
    environment_profile: str
    record_samples: bool
    machine_policy: str = DEFAULT_MACHINE_POLICY
    report_steps: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Validate identity even for direct construction and dataclass replacement."""
        evidence_session.validate_campaign_id(self.campaign_id)

    @classmethod
    def from_toml(cls, path: Path) -> Campaign:
        """Load and validate a campaign TOML file."""

        with path.open("rb") as handle:
            data = tomllib.load(handle)
        config = data.get("campaign", data)
        if not isinstance(config, dict):
            raise ValueError("campaign configuration must be a TOML table")
        campaign = cls(
            campaign_id=_require_string(config, "id"),
            purpose=_require_string(config, "purpose", "benchmark campaign"),
            revisions=_require_string_list(config, "revisions"),
            cases=_require_string_list(config, "cases", tuple(CASES)),
            load_sizes=_require_integer_list(config, "load_sizes", STANDARD_LOAD_SIZES),
            repetitions=_require_integer(config, "repetitions", 5),
            rounds=_require_integer(config, "rounds", 3),
            environment_profile=_require_string(config, "environment_profile", "release-history"),
            record_samples=_require_bool(config, "record_samples", True),
            machine_policy=_require_string(config, "machine_policy", DEFAULT_MACHINE_POLICY),
            report_steps=_require_string_list(config, "report_steps", ()),
        )
        campaign.validate()
        return campaign

    def with_explicit_baseline(self, baseline: str | None) -> Campaign:
        """Bind a required release baseline supplied by the operator.

        Campaign source may contain ``__BASELINE__`` only as a stable placeholder.
        The placeholder never resolves implicitly: the operator must supply one Git
        revision/commit identity, which is then retained in the effective plan before
        timing starts. Campaigns without the placeholder reject an unrelated baseline
        argument so release intent cannot silently leak into another campaign.
        """

        requires_baseline = EXPLICIT_BASELINE_MARKER in self.revisions
        if requires_baseline and baseline is None:
            raise ValueError(
                f"campaign {self.campaign_id!r} requires an explicit --baseline revision"
            )
        if not requires_baseline and baseline is not None:
            raise ValueError(f"campaign {self.campaign_id!r} does not accept --baseline")
        if baseline is None:
            return self
        _validate_revision_identity(baseline)
        revisions = tuple(
            baseline if item == EXPLICIT_BASELINE_MARKER else item for item in self.revisions
        )
        return replace(self, revisions=revisions)

    def validate(self) -> None:
        """Reject campaign values that cannot map to the maintained contract."""

        if not self.revisions:
            raise ValueError("campaign must select at least one revision")
        if not self.cases:
            raise ValueError("campaign must select at least one benchmark case")
        if not self.load_sizes:
            raise ValueError("campaign must select at least one load size")
        unknown = sorted(set(self.cases) - CASES.keys())
        if unknown:
            raise ValueError(f"unknown benchmark cases: {', '.join(unknown)}")
        invalid_sizes = sorted(set(self.load_sizes) - set(STANDARD_LOAD_SIZES))
        if invalid_sizes:
            raise ValueError(f"unsupported load sizes: {invalid_sizes}")
        if self.repetitions < 1 or self.rounds < 1:
            raise ValueError("repetitions and rounds must be positive integers")
        if self.environment_profile not in PROFILE_CONFIG:
            raise ValueError(f"unknown environment profile: {self.environment_profile}")
        if self.machine_policy != DEFAULT_MACHINE_POLICY:
            raise ValueError(f"unsupported machine/comparability policy: {self.machine_policy}")
        unknown_report_steps = sorted(set(self.report_steps) - SUPPORTED_REPORT_STEPS)
        if unknown_report_steps:
            raise ValueError(f"unsupported report steps: {', '.join(unknown_report_steps)}")

    def plan(
        self,
        *,
        repository: Path,
        resolved_revisions: Sequence[ResolvedRevision] | None = None,
        append_samples: bool = False,
        source_config: Path | None = None,
        tool_versions: dict[str, str | None] | None = None,
    ) -> dict[str, Any]:
        """Return the effective, inspectable campaign contract.

        The returned plan contains the immutable revision identities, effective timing
        controls, comparability policy, requested report steps, run-time sample append
        mode, source-config identity when supplied, and operator benchmark-tool versions
        when installed. This is the content later retained as a content-addressed plan.
        """

        resolved = (
            tuple(resolved_revisions)
            if resolved_revisions is not None
            else resolve_revisions(self, repository=repository)
        )
        result = asdict(self)
        result["profile"] = PROFILE_CONFIG[self.environment_profile]
        result["case_versions"] = {case: CASES[case].case_version for case in self.cases}
        result["resolved_revisions"] = [asdict(item) for item in resolved]
        result["append_samples"] = append_samples
        harness_paths = sorted((repository / "benchmarks" / "asv_suite").glob("*.py"))
        for name in ("campaign.py", "asv_plugin.py"):
            path = repository / "benchmarks" / name
            if path.is_file():
                harness_paths.append(path)
        for relative in (RUNNER_CONSTRAINTS, REFERENCE_CONSTRAINTS):
            if (repository / relative).is_file():
                harness_paths.append(repository / relative)
        harness_files = {
            path.relative_to(repository).as_posix(): _sha256(path) for path in harness_paths
        }
        result["harness_files"] = harness_files
        result["harness_sha256"] = hashlib.sha256(
            json.dumps(harness_files, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        result["tool_versions"] = tool_versions or benchmark_tool_versions()
        if source_config is not None:
            source = source_config.resolve()
            try:
                source_name = source.relative_to(repository.resolve()).as_posix()
            except ValueError:
                source_name = str(source)
            result["source_config"] = {"path": source_name, "sha256": _sha256(source)}
        return result


def build_asv_config(
    campaign: Campaign,
    *,
    repository: Path,
    resolved_revisions: Sequence[ResolvedRevision] | None = None,
) -> dict[str, Any]:
    """Build the bounded ASV configuration for one campaign."""

    profile = PROFILE_CONFIG[campaign.environment_profile]
    branches = (
        [item.commit for item in resolved_revisions]
        if resolved_revisions is not None
        else list(campaign.revisions)
    )
    config = {
        "version": 1,
        "project": "feregion",
        "repo": str(repository.resolve()),
        "branches": branches,
        "environment_type": "uv",
        "pythons": profile["pythons"],
        "matrix": profile["matrix"],
        "benchmark_dir": "benchmarks/asv_suite",
        "env_dir": ASV_ENV_DIR,
        "results_dir": ".asv/results",
        "html_dir": ".asv/html",
        "build_command": list(ASV_BUILD_COMMAND),
        "install_command": list(ASV_INSTALL_COMMAND),
        "plugins": [".benchmarks.asv_plugin"],
    }
    if "include" in profile:
        config["include"] = profile["include"]
    return config


def benchmark_regex(campaign: Campaign) -> str:
    """Return an ASV regex selecting the requested semantic cases and load parameters."""

    scalar_cases = [
        re.escape(case) for case in campaign.cases if not CASES[case].load_parameterized
    ]
    load_cases = [re.escape(case) for case in campaign.cases if CASES[case].load_parameterized]
    expressions: list[str] = []
    if scalar_cases:
        expressions.append(rf"(?:{'|'.join(scalar_cases)})$")
    if load_cases:
        size_expr = "|".join(re.escape(str(size)) for size in campaign.load_sizes)
        expressions.append(rf"(?:{'|'.join(load_cases)})\((?:{size_expr})\)$")
    return "|".join(expressions)


def _run_asv(
    campaign: Campaign,
    command: Sequence[str],
    *,
    repository: Path,
    resolved_revisions: Sequence[ResolvedRevision] | None = None,
    run_id: str | None = None,
    evidence_root: Path | None = None,
    report_root: Path | None = None,
) -> int:
    """Run one ASV subcommand with a temporary config rooted at the repository."""

    if not command:
        raise ValueError("ASV command must contain a subcommand")

    repository = repository.resolve()
    config = build_asv_config(
        campaign, repository=repository, resolved_revisions=resolved_revisions
    )
    if evidence_root is not None:
        config["results_dir"] = str(evidence_root / "results")
    if report_root is not None:
        config["html_dir"] = str(report_root)
    # ASV may replace existing result files and remove derived HTML. Check the
    # complete delegated evidence destinations before starting that subprocess.
    asv_root = validate_path(repository / ".asv", root=repository, directory=True)
    for key in ("results_dir", "html_dir"):
        validate_tree(repository / config[key], root=asv_root)
    cache = validate_path(repository / config["env_dir"], root=repository, directory=True)
    if cache.is_dir():
        for entry in cache.iterdir():
            validate_path(entry, root=repository, directory=entry.is_dir())
    selected_root = evidence_root or repository / ".asv"
    if command[0] == "run":
        measurement_root(repository, selected_root)
    else:
        validate_path(selected_root, root=asv_root, directory=True)
    for name in ("feregion-state", "feregion-environments", "feregion-plans", "feregion-runs"):
        validate_tree(selected_root / name, root=repository)
    with tempfile.NamedTemporaryFile(
        "w",
        prefix=".asv-campaign-",
        suffix=".json",
        dir=repository,
        delete=False,
        encoding="utf-8",
    ) as handle:
        json.dump(config, handle, indent=2)
        config_path = Path(handle.name)
    try:
        environment = os.environ.copy()
        environment.pop("FEREGION_BENCHMARK_EVIDENCE_ROOT", None)
        environment.pop("FEREGION_BENCHMARK_RUN_ID", None)
        if run_id is not None:
            environment["FEREGION_BENCHMARK_RUN_ID"] = run_id
        if evidence_root is not None:
            environment["FEREGION_BENCHMARK_EVIDENCE_ROOT"] = str(evidence_root)
        # ASV installs its own runner in the timed environment, separately from
        # the operator's lock. Apply the maintained pip constraint to every
        # managed ASV invocation, including sequential reference installs.
        relative = (
            REFERENCE_CONSTRAINTS
            if campaign.environment_profile == "reference-comparison"
            else RUNNER_CONSTRAINTS
        )
        constraints = (repository / relative).resolve()
        runner_constraints = repository / RUNNER_CONSTRAINTS
        if not constraints.is_file() or not runner_constraints.is_file():
            raise FileNotFoundError(f"managed ASV constraints file is missing: {relative}")
        environment["PIP_CONSTRAINT"] = str(constraints)
        completed = subprocess.run(
            [sys.executable, "-m", "asv", *command, "--config", str(config_path)],
            cwd=repository,
            env=environment,
        )
        return completed.returncode
    finally:
        config_path.unlink(missing_ok=True)


def _safe_evidence_path(repository: Path, path: Path) -> None:
    """Reject symlink components under the managed repository before writing."""
    validate_path(path, root=repository.resolve())


def _write_plan_record(
    campaign: Campaign,
    *,
    repository: Path,
    resolved_revisions: Sequence[ResolvedRevision],
    source_config: Path,
    append_samples: bool,
    tool_versions: dict[str, str | None],
    evidence_root: Path | None = None,
) -> tuple[Path, str]:
    """Retain one immutable effective campaign plan and return its digest."""

    plan = campaign.plan(
        repository=repository,
        resolved_revisions=resolved_revisions,
        append_samples=append_samples,
        source_config=source_config,
        tool_versions=tool_versions,
    )
    canonical = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(canonical).hexdigest()
    path = (
        measurement_root(repository, evidence_root)
        / "feregion-plans"
        / campaign.campaign_id
        / f"{digest}.json"
    )
    _safe_evidence_path(repository, path)
    payload = {"schema_version": 1, "plan_sha256": digest, "plan": plan}
    encoded = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if path.exists():
        if path.read_text(encoding="utf-8") != encoded:
            raise RuntimeError(f"content-addressed campaign plan changed unexpectedly: {path}")
    else:
        write_text(path, encoded, root=repository.resolve())
    return path, digest


def _observed_runner_versions(
    repository: Path,
    commit: str,
    *,
    environments: Sequence[str],
    evidence_root: Path | None = None,
) -> tuple[str, ...]:
    """Return runner versions observed for the campaign's expected environments."""

    root = (
        measurement_root(repository, evidence_root)
        / "feregion-environments"
        / component(commit)
    )
    validate_tree(root, root=repository.resolve())
    expected = set(environments)
    versions: set[str] = set()
    if not root.is_dir():
        return ()
    for path in sorted(root.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if payload.get("environment") not in expected:
            continue
        value = payload.get("asv_runner_version")
        if value is not None:
            versions.add(str(value))
    return tuple(sorted(versions))


def _fresh_result_bindings(
    results_dir: Path, *, commit: str, run_id: str, existing_paths: set[Path]
) -> dict[str, Any]:
    """Bind only new result files to markers created by this invocation.

    Updating or appending to existing ASV files can mix measurement sessions;
    those files are deliberately not certified. The operator must retain old
    evidence separately and run against a fresh result namespace. Concurrent
    external ASV writers to this namespace are unsupported.
    """
    validate_tree(results_dir)
    candidates: dict[str, list[tuple[Path, dict[str, Any]]]] = {}
    for path in sorted(results_dir.glob("*/*.json")):
        if path in existing_paths:
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict) or payload.get("commit_hash") != commit:
            continue
        environment = payload.get("env_name")
        if not isinstance(environment, str) or not environment:
            continue
        candidates.setdefault(environment, []).append((path, payload))
    bindings: dict[str, Any] = {}
    for environment, files in candidates.items():
        if len(files) != 1:
            continue
        path, _ = files[0]
        env_digest = hashlib.sha256(environment.encode()).hexdigest()[:16]
        env_path = (
            results_dir.parent / "feregion-environments" / component(commit) / f"{env_digest}.json"
        )
        validate_path(env_path)
        try:
            observed = json.loads(env_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if (
            not isinstance(observed, dict)
            or observed.get("valid") is not True
            or observed.get("managed") is not True
            or observed.get("run_id") != run_id
            or observed.get("commit") != commit
            or observed.get("environment") != environment
        ):
            continue
        root = results_dir.parent / "feregion-state" / component(commit) / component(environment)
        validate_tree(root)
        markers = {}
        for marker_path in sorted(root.glob("*/*.json")):
            try:
                marker = json.loads(marker_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if (
                isinstance(marker, dict)
                and marker.get("schema_version") == 2
                and marker.get("run_id") == run_id
                and marker.get("commit") == commit
                and marker.get("environment") == environment
            ):
                markers[marker_path.relative_to(root).as_posix()] = _sha256(marker_path)
        if markers:
            bindings[path.relative_to(results_dir).as_posix()] = {
                "sha256": _sha256(path),
                "machine": path.parent.name,
                "environment": environment,
                "markers": markers,
                "environment_sha256": _sha256(env_path),
            }
    return bindings


def _write_run_record(
    campaign: Campaign,
    revision: ResolvedRevision,
    *,
    repository: Path,
    returncode: int,
    append_samples: bool,
    plan_path: Path,
    plan_sha256: str,
    tool_versions: dict[str, str | None],
    run_id: str | None = None,
    result_bindings: dict[str, Any] | None = None,
    evidence_root: Path | None = None,
    command: Sequence[str] | None = None,
) -> Path:
    """Retain one revision-run outcome for failures that precede benchmark JSON."""

    path = (
        measurement_root(repository, evidence_root)
        / "feregion-runs"
        / campaign.campaign_id
        / f"{component(revision.commit)}.json"
    )
    _safe_evidence_path(repository, path)
    observed_runner_versions = _observed_runner_versions(
        repository,
        revision.commit,
        environments=expected_environment_names(campaign.environment_profile),
        evidence_root=evidence_root,
    )
    observed_runner = observed_runner_versions[0] if len(observed_runner_versions) == 1 else None
    payload = {
        "schema_version": 3 if evidence_root is not None else 2,
        "command": list(command) if command is not None else None,
        "run_id": run_id,
        "result_bindings": result_bindings or {},
        "campaign_id": campaign.campaign_id,
        "requested_revision": revision.requested,
        "commit": revision.commit,
        "returncode": returncode,
        "recorded_at_utc": datetime.now(UTC).isoformat(),
        "cases": list(campaign.cases),
        "load_sizes": list(campaign.load_sizes),
        "environment_profile": campaign.environment_profile,
        "repetitions": campaign.repetitions,
        "rounds": campaign.rounds,
        "record_samples": campaign.record_samples,
        "append_samples": append_samples,
        "machine_policy": campaign.machine_policy,
        "report_steps": list(campaign.report_steps),
        "plan_path": plan_path.relative_to(repository.resolve()).as_posix(),
        "plan_sha256": plan_sha256,
        "asv_version": tool_versions.get("asv_version"),
        "asv_runner_version": observed_runner or tool_versions.get("asv_runner_version"),
        "operator_asv_runner_version": tool_versions.get("asv_runner_version"),
        "observed_asv_runner_versions": list(observed_runner_versions),
    }
    write_text(
        path, json.dumps(payload, indent=2, sort_keys=True) + "\n", root=repository.resolve()
    )
    return path


def check_release_campaign(
    campaign: Campaign,
    *,
    resolved_revisions: Sequence[ResolvedRevision],
    repository: Path,
    machine: str | None = None,
    output: Path | None = None,
    session_id: str | None = None,
) -> tuple[RegressionDecision, Path]:
    """Evaluate one two-revision release campaign from retained ASV evidence.

    This function performs no timing work. It normalizes already-retained ASV
    result JSON and applies the project-owned release decision.
    """

    if len(resolved_revisions) != 2:
        raise ValueError("check requires exactly two campaign revisions")
    validate_release_revision_pair(campaign, resolved_revisions)
    if campaign.environment_profile != "release-history":
        raise ValueError("check requires the fixed release-history environment profile")
    if "lookup_geographic_numbers" not in campaign.cases:
        raise ValueError("check requires the lookup_geographic_numbers benchmark case")

    repository = repository.resolve()
    evidence_path = output or (
        repository
        / "dist"
        / "benchmarks"
        / f"{campaign.campaign_id}-{session_id or 'legacy'}-evidence.json"
    )
    if session_id is not None:
        evidence_session.session_root(repository, session_id)
    # An explicit output may be outside the repository, but cannot redirect
    # through links or replace retained measurement evidence.
    validate_path(evidence_path, root=repository if output is None else None)
    if evidence_path.absolute().is_relative_to(repository / ".asv"):
        raise ValueError("normalized evidence output must be outside retained ASV evidence")
    root = repository / ".asv"
    problem = None
    if session_id is None:
        problem = "explicit sealed --session required; shared history is diagnostic only"
    else:
        root = evidence_session.session_root(repository, session_id)
        try:
            evidence_session.verify(
                root,
                campaign_id=campaign.campaign_id,
                commits=[item.commit for item in resolved_revisions],
            )
        except ValueError as exc:
            problem = str(exc)
    try:
        records = (
            collect_asv_evidence(
                root / "results",
                campaign_id=campaign.campaign_id,
                revisions=resolved_revisions,
                cases=campaign.cases,
                load_sizes=campaign.load_sizes,
                machine=machine,
                environments=expected_environment_names(campaign.environment_profile),
            )
            if problem is None or session_id is None
            else []
        )
    except (ValueError, TypeError, KeyError, IndexError, OverflowError) as exc:
        records = []
        problem = f"invalid retained measurement: {exc}"
    if problem is None and session_id is not None:
        # Detect accidental changes between the initial seal check and collection.
        try:
            evidence_session.verify(
                root,
                campaign_id=campaign.campaign_id,
                commits=[item.commit for item in resolved_revisions],
            )
        except ValueError as exc:
            problem = str(exc)
    write_evidence(evidence_path, records)
    if problem is not None:
        return RegressionDecision(False, False, (), problem), evidence_path
    expected_contract = {
        "campaign_id": campaign.campaign_id,
        "profile": campaign.environment_profile,
        "machine_policy": campaign.machine_policy,
        "revisions": [item.commit for item in resolved_revisions],
        "cases": sorted(campaign.cases),
        "load_sizes": sorted(campaign.load_sizes),
    }
    for record in records:
        if record.release_context is None:
            continue
        contract = json.loads(record.release_context.contract)
        if any(contract.get(key) != value for key, value in expected_contract.items()):
            return RegressionDecision(
                False, False, (), "selected session does not match requested campaign contract"
            ), evidence_path
        if contract["machine"]["machine"] != record.machine:
            return RegressionDecision(
                False, False, (), "result machine identity disagrees with storage context"
            ), evidence_path
    baseline = [record for record in records if record.revision == resolved_revisions[0].commit]
    candidate = [record for record in records if record.revision == resolved_revisions[1].commit]
    required_loads = tuple(size for size in campaign.load_sizes if size >= 10_000)
    decision = compare_release_evidence(
        baseline,
        candidate,
        required_loads=required_loads,
    )
    return decision, evidence_path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_campaign_arguments(item: argparse.ArgumentParser) -> None:
        item.add_argument("config", type=Path)
        item.add_argument(
            "--baseline",
            help=(
                "explicit accepted prior candidate for a campaign whose source uses "
                f"{EXPLICIT_BASELINE_MARKER!r}"
            ),
        )

    add_campaign_arguments(subparsers.add_parser("plan"))
    for name in ("compare", "report"):
        command = subparsers.add_parser(name)
        add_campaign_arguments(command)
        command.add_argument("--session", help="sealed session for a separate diagnostic report")
    run = subparsers.add_parser("run")
    add_campaign_arguments(run)
    run.add_argument("--session", help="new qualifying session identifier (generated if omitted)")
    run.add_argument("--repetitions", type=int)
    run.add_argument("--rounds", type=int)
    run.add_argument(
        "--append-samples",
        action="store_true",
        help="append raw samples to compatible retained ASV results",
    )
    check = subparsers.add_parser("check")
    add_campaign_arguments(check)
    check.add_argument("--session", help="exact sealed release session identifier")
    check.add_argument("--machine")
    check.add_argument("--output", type=Path)
    return parser


def _execute_campaign(
    campaign: Campaign,
    args: argparse.Namespace,
    repository: Path,
    resolved_revisions: Sequence[ResolvedRevision],
    root: Path | None,
) -> int:
    """Execute the retained plan serially; return failure without granting eligibility."""
    tool_versions = benchmark_tool_versions()
    expected = {
        "asv_version": SUPPORTED_ASV_VERSION,
        "asv_runner_version": SUPPORTED_RUNNER_VERSION,
    }
    if tool_versions != expected:
        print(
            f"Unsupported benchmark operator: expected {expected}, observed {tool_versions}; "
            "run with the locked benchmark group",
            file=sys.stderr,
        )
        return 2
    plan_path, plan_sha256 = _write_plan_record(
        campaign,
        repository=repository,
        resolved_revisions=resolved_revisions,
        source_config=args.config,
        append_samples=args.append_samples,
        tool_versions=tool_versions,
        evidence_root=root,
    )
    for revision in resolved_revisions:
        command: list[str] = [
            "run",
            revision.asv_run_selector,
            "--bench",
            benchmark_regex(campaign),
        ]
        command.extend(["--attribute", f"repeat={campaign.repetitions}"])
        command.extend(["--attribute", f"rounds={campaign.rounds}"])
        if campaign.record_samples:
            command.append("--record-samples")
        if args.append_samples:
            command.append("--append-samples")
        run_id = uuid.uuid4().hex
        results_dir = (root or repository.resolve() / ".asv") / "results"
        existing_paths = set(results_dir.glob("*/*.json"))
        status = _run_asv(
            campaign,
            command,
            repository=repository,
            resolved_revisions=resolved_revisions,
            run_id=run_id,
            evidence_root=root,
        )
        bindings = (
            _fresh_result_bindings(
                results_dir, commit=revision.commit, run_id=run_id, existing_paths=existing_paths
            )
            if status == 0 and not args.append_samples
            else {}
        )
        _write_run_record(
            campaign,
            revision,
            repository=repository,
            returncode=status,
            append_samples=args.append_samples,
            plan_path=plan_path,
            plan_sha256=plan_sha256,
            tool_versions=tool_versions,
            run_id=run_id,
            result_bindings=bindings,
            evidence_root=root,
            command=command,
        )
        if status != 0:
            return status
        if root is not None and not bindings:
            return 2
    return 0


@contextlib.contextmanager
def _diagnostic_lock(repository: Path) -> Iterator[None]:
    """Serialize diagnostic consumers with managed measurement and report writers."""
    lock = repository / ".asv" / "feregion-measurement.lock"
    _safe_evidence_path(repository, lock)
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        with lock.open("x", encoding="utf-8") as stream:
            stream.write(f"pid={os.getpid()} diagnostic\n")
    except FileExistsError as exc:
        raise SystemExit("managed benchmark measurement lock exists; inspect active owner") from exc
    try:
        yield
    finally:
        lock.unlink()


def _diagnostic_report_or_compare(
    campaign: Campaign,
    args: argparse.Namespace,
    repository: Path,
    resolved_revisions: Sequence[ResolvedRevision],
) -> int:
    """Render an explicitly selected session or compare shared diagnostic measurements."""
    if args.command in {"compare", "report"} and args.session is not None:
        selected = evidence_session.session_root(repository, args.session)
        evidence_session.verify(
            selected,
            campaign_id=campaign.campaign_id,
            commits=[item.commit for item in resolved_revisions],
            diagnostic=True,
        )
        # Publish/compare may create ASV metadata. Only pass a disposable copy to
        # those commands; the immutable authority set is never a reporting workspace.
        report_root = repository / ".asv" / "feregion-session-reports" / args.session
        validate_tree(report_root / "html", root=repository)
        _safe_evidence_path(repository, report_root / "source-session.json")
        report_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="projection-", dir=report_root) as directory:
            projection = Path(directory)
            shutil.copytree(selected / "results", projection / "results")
            command = (
                ["compare", resolved_revisions[0].commit, resolved_revisions[1].commit]
                if args.command == "compare"
                else ["publish", "--no-pull"]
            )
            status = _run_asv(
                campaign,
                command,
                repository=repository,
                resolved_revisions=resolved_revisions,
                evidence_root=projection,
                report_root=report_root / "html",
            )
            if status == 0 and args.command == "report":
                write_text(
                    report_root / "source-session.json",
                    json.dumps(
                        {
                            "session": args.session,
                            "manifest_sha256": _sha256(selected / "session.json"),
                        },
                        indent=2,
                    )
                    + "\n",
                    root=repository,
                )
            return status
    if args.command == "compare":
        if len(resolved_revisions) != 2:
            raise SystemExit("compare requires exactly two campaign revisions")
        return _run_asv(
            campaign,
            ["compare", resolved_revisions[0].commit, resolved_revisions[1].commit],
            repository=repository,
            resolved_revisions=resolved_revisions,
        )
    raise SystemExit("unscoped report: use python -m benchmarks.release_workflow report")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the campaign operator CLI."""

    args = _parser().parse_args(argv)
    if args.command == "report" and args.session is None:
        raise SystemExit("unscoped report: use python -m benchmarks.release_workflow report")
    campaign = Campaign.from_toml(args.config)
    try:
        campaign = campaign.with_explicit_baseline(args.baseline)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if args.command == "run":
        repetitions = args.repetitions if args.repetitions is not None else campaign.repetitions
        rounds = args.rounds if args.rounds is not None else campaign.rounds
        if repetitions < 1 or rounds < 1:
            raise SystemExit("run overrides must be positive integers")
        campaign = replace(campaign, repetitions=repetitions, rounds=rounds)
    repository = Path(__file__).resolve().parents[1]
    try:
        resolved_revisions = resolve_revisions(campaign, repository=repository)
        validate_release_revision_pair(campaign, resolved_revisions)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    if args.command == "plan":
        print(
            json.dumps(
                campaign.plan(repository=repository, resolved_revisions=resolved_revisions),
                indent=2,
                sort_keys=True,
            )
        )
        return 0
    if args.command == "run":
        if args.append_samples and not campaign.record_samples:
            raise SystemExit("--append-samples requires record_samples=true")
        qualifying = campaign.campaign_id == RELEASE_COMPARISON_CAMPAIGN_ID
        if qualifying and (args.append_samples or not campaign.record_samples):
            raise SystemExit(
                "qualifying release runs require fresh recorded samples; append is diagnostic only"
            )
        if args.session is not None and not qualifying:
            raise SystemExit("--session is reserved for qualifying release campaigns")
        root = (
            evidence_session.session_root(repository, args.session or uuid.uuid4().hex)
            if qualifying
            else None
        )
        lock = repository / ".asv" / "feregion-measurement.lock"
        _safe_evidence_path(repository, lock)
        lock.parent.mkdir(parents=True, exist_ok=True)
        try:
            with lock.open("x", encoding="utf-8") as stream:
                stream.write(f"pid={os.getpid()}\n")
        except FileExistsError as exc:
            raise SystemExit(
                "managed benchmark measurement lock exists; inspect active owner before recovery"
            ) from exc
        started = False
        status = 2
        try:
            if root is not None:
                evidence_session.begin(
                    root,
                    campaign_id=campaign.campaign_id,
                    commits=[item.commit for item in resolved_revisions],
                )
                started = True
                print(f"Release evidence session: {root.name}", flush=True)
            status = _execute_campaign(campaign, args, repository, resolved_revisions, root)
            return status
        finally:
            try:
                if started and root is not None:
                    evidence_session.finish(root, successful=status == 0)
            finally:
                lock.unlink()
    if args.command in {"compare", "report"}:
        with _diagnostic_lock(repository):
            return _diagnostic_report_or_compare(campaign, args, repository, resolved_revisions)
    if args.command == "check":
        try:
            decision, evidence_path = check_release_campaign(
                campaign,
                resolved_revisions=resolved_revisions,
                repository=repository,
                machine=args.machine,
                output=args.output,
                session_id=args.session,
            )
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        payload = {
            "baseline": asdict(resolved_revisions[0]),
            "candidate": asdict(resolved_revisions[1]),
            "complete": decision.complete,
            "triggered": decision.triggered,
            "reason": decision.reason,
            "comparisons": [asdict(item) for item in decision.comparisons],
            "evidence": str(evidence_path),
            "session": args.session,
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        if not decision.complete:
            return 2
        return 1 if decision.triggered else 0
    raise SystemExit("unscoped report: use python -m benchmarks.release_workflow report")


if __name__ == "__main__":
    sys.exit(main())
