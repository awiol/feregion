"""Normalize ASV result records for project-owned performance decisions."""

from __future__ import annotations

import ast
import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from statistics import median
from typing import Any, Literal, Protocol

from .asv_suite.contracts import (
    CASES,
    SUPPORTED_ASV_VERSION,
    SUPPORTED_RUNNER_VERSION,
    WORKLOAD_SEED,
    WORKLOAD_VERSION,
    BenchmarkCase,
)
from .asv_suite.managed_paths import component, validate_path, validate_tree, write_text

ResultState = Literal[
    "measured",
    "not_applicable",
    "build_unavailable",
    "correctness_failed",
    "execution_failed",
    "incompatible",
    "missing",
]
CorrectnessState = Literal["passed", "failed", "not_applicable", "unknown"]


class ResolvedRevisionLike(Protocol):
    """Minimum resolved-revision interface needed by evidence collection."""

    requested: str
    commit: str


@dataclass(frozen=True, slots=True)
class ReleaseContext:
    """Verified binding plus the material comparison contract for a single timing set.

    The contract is canonical JSON, not the full plan identity. Run and result
    identities are retained for audit and are deliberately not equality keys.
    """

    run_id: str
    plan_sha256: str
    result_sha256: str
    contract: str
    sample_count: int
    iteration_count: int
    session_id: str | None = None
    session_manifest_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class EvidenceRecord:
    """Stable project evidence independent of incidental ASV JSON layout."""

    case_id: str
    case_version: int | None
    revision: str
    load_size: int | None
    result_state: ResultState
    correctness_state: CorrectnessState
    samples: tuple[float, ...]
    statistic_seconds: float | None
    operation_count_unit: str
    operations: int | None
    operations_per_second: float | None
    stored_benchmark_version: str | None
    machine: str | None
    environment: str | None
    campaign_id: str
    asv_version: str | None = None
    asv_runner_version: str | None = None
    reason: str | None = None
    source_result: str | None = None
    release_context: ReleaseContext | None = None

    def to_json(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""

        data = asdict(self)
        data["samples"] = list(self.samples)
        return data


_RESULT_METHOD_BY_CASE: dict[str, str] = {
    "lookup_geographic_number": "time_lookup_geographic_number",
    "lookup_geographic_region": "time_lookup_geographic_region",
    "geographic_number_to_name": "time_geographic_number_to_name",
    "lookup_geographic_numbers": "time_lookup_geographic_numbers",
    "lookup_seismic_number": "time_lookup_seismic_number",
    "lookup_seismic_region": "time_lookup_seismic_region",
    "lookup_seismic_numbers": "time_lookup_seismic_numbers",
    "geographic_numbers_to_seismic_numbers": "time_geographic_numbers_to_seismic_numbers",
    "geographic_numbers_to_names": "time_geographic_numbers_to_names",
    "seismic_numbers_to_names": "time_seismic_numbers_to_names",
    "pandas_lookup_numbers": "time_pandas_lookup_numbers",
    "pandas_lookup_numbers_and_names": "time_pandas_lookup_numbers_and_names",
    "pandas_lookup_inplace_numbers": "time_pandas_lookup_inplace_numbers",
    "pandas_lookup_inplace_numbers_and_names": "time_pandas_lookup_inplace_numbers_and_names",
    "pandas_lookup_inplace_seismic_numbers": "time_pandas_lookup_inplace_seismic_numbers",
    "internal_split_geographic_numbers": "time_internal_split_geographic_numbers",
    "internal_split_seismic_numbers": "time_internal_split_seismic_numbers",
    "stack_plus_geographic_numbers": "time_stack_plus_geographic_numbers",
    "obspy_geographic_number": "time_obspy_geographic_number",
    "source_reference_geographic_number": "time_source_reference_geographic_number",
    "source_reference_geographic_numbers": "time_source_reference_geographic_numbers",
}


def write_evidence(path: Path, records: Iterable[EvidenceRecord]) -> None:
    """Write normalized evidence as a stable JSON document."""

    payload = {"schema_version": 3, "records": [record.to_json() for record in records]}
    write_text(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")


def _flatten_numeric_samples(value: Any) -> tuple[float, ...]:
    """Flatten sample groups within one selected parameter without crossing parameters."""

    flattened: list[float] = []

    def visit(item: Any) -> None:
        if item is None:
            return
        if isinstance(item, list):
            for child in item:
                visit(child)
            return
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ValueError(
                f"unsupported ASV sample leaf for one parameter: {type(item).__name__}"
            )
        if not math.isfinite(item) or item <= 0:
            raise ValueError("ASV timing samples must be finite and positive")
        flattened.append(float(item))

    visit(value)
    return tuple(flattened)


def _operations(case: BenchmarkCase, load_size: int | None) -> int | None:
    if case.operation_count in {"points", "rows"}:
        return load_size
    if case.operation_count == "calls":
        return 1
    return None


def normalize_asv_result(
    *,
    case_id: str,
    case_version: int | None,
    revision: str,
    campaign_id: str,
    result: dict[str, Any],
    parameter_index: int = 0,
    load_size: int | None = None,
    machine: str | None = None,
    environment: str | None = None,
    stored_benchmark_version: str | None = None,
    correctness_state: CorrectnessState = "unknown",
    state_override: ResultState | None = None,
    state_reason: str | None = None,
    asv_version: str | None = None,
    asv_runner_version: str | None = None,
    source_result: str | None = None,
    release_context: ReleaseContext | None = None,
) -> EvidenceRecord:
    """Normalize one supported ASV benchmark-result object.

    Parameter-specific sample groups may contain one or more nested ASV repeat/round
    lists. They are flattened only after selecting the requested parameter index, so
    samples from different load values can never be mixed.
    """

    case = CASES[case_id]
    operations = _operations(case, load_size)

    if "result" not in result:
        state = state_override or "missing"
        return EvidenceRecord(
            case_id,
            case_version,
            revision,
            load_size,
            state,
            correctness_state,
            (),
            None,
            case.operation_count,
            operations,
            None,
            stored_benchmark_version,
            machine,
            environment,
            campaign_id,
            asv_version,
            asv_runner_version,
            state_reason or "ASV result is missing",
            source_result,
        )

    raw_result = result.get("result")
    raw_samples = result.get("samples")
    if isinstance(raw_result, list):
        if parameter_index >= len(raw_result):
            raise ValueError("parameter_index is outside ASV result list")
        summary = raw_result[parameter_index]
    else:
        summary = raw_result

    if state_override is not None and state_override != "measured":
        return EvidenceRecord(
            case_id,
            case_version,
            revision,
            load_size,
            state_override,
            correctness_state,
            (),
            None,
            case.operation_count,
            operations,
            None,
            stored_benchmark_version,
            machine,
            environment,
            campaign_id,
            asv_version,
            asv_runner_version,
            state_reason,
            source_result,
        )

    if summary is None:
        return EvidenceRecord(
            case_id,
            case_version,
            revision,
            load_size,
            "execution_failed",
            correctness_state,
            (),
            None,
            case.operation_count,
            operations,
            None,
            stored_benchmark_version,
            machine,
            environment,
            campaign_id,
            asv_version,
            asv_runner_version,
            state_reason or "ASV benchmark result is null",
            source_result,
        )
    if isinstance(summary, float) and math.isnan(summary):
        return EvidenceRecord(
            case_id,
            case_version,
            revision,
            load_size,
            "not_applicable",
            "not_applicable",
            (),
            None,
            case.operation_count,
            operations,
            None,
            stored_benchmark_version,
            machine,
            environment,
            campaign_id,
            asv_version,
            asv_runner_version,
            state_reason or "ASV benchmark was explicitly skipped/not applicable",
            source_result,
        )

    samples: tuple[float, ...] = ()
    if raw_samples is not None:
        selected = raw_samples
        if isinstance(raw_result, list) and isinstance(raw_samples, list):
            if parameter_index >= len(raw_samples):
                raise ValueError("parameter_index is outside ASV samples list")
            selected = raw_samples[parameter_index]
        samples = _flatten_numeric_samples(selected)

    if (
        isinstance(summary, bool)
        or not isinstance(summary, (int, float))
        or not math.isfinite(summary)
        or summary <= 0
    ):
        raise ValueError("ASV timing statistic must be a finite positive number")
    statistic = float(summary)
    throughput = None
    if operations is not None:
        if type(operations) is not int or operations <= 0:
            raise ValueError("ASV operation count must be a positive integer")
        throughput = operations / statistic
        if not math.isfinite(throughput) or throughput <= 0:
            raise ValueError("ASV throughput must be finite and positive")
    return EvidenceRecord(
        case_id=case_id,
        case_version=case_version,
        revision=revision,
        load_size=load_size,
        result_state="measured",
        correctness_state=correctness_state,
        samples=samples,
        statistic_seconds=statistic,
        operation_count_unit=case.operation_count,
        operations=operations,
        operations_per_second=throughput,
        stored_benchmark_version=stored_benchmark_version,
        machine=machine,
        environment=environment,
        campaign_id=campaign_id,
        asv_version=asv_version,
        asv_runner_version=asv_runner_version,
        reason=state_reason,
        source_result=source_result,
        release_context=release_context,
    )


def _result_object(payload: dict[str, Any], benchmark_name: str) -> dict[str, Any] | None:
    """Decode one ASV v2 result row using its declared column order."""

    values = payload.get("results", {}).get(benchmark_name)
    if values is None:
        return None
    columns = payload.get("result_columns")
    if not isinstance(columns, list) or not isinstance(values, list):
        raise ValueError("unsupported ASV result-file layout")
    if (
        any(not isinstance(column, str) for column in columns)
        or len(set(columns)) != len(columns)
        or len(values) > len(columns)
    ):
        raise ValueError("ambiguous ASV result-file columns")
    return dict(zip(columns, values, strict=False))


def _case_for_benchmark_name(name: str) -> str | None:
    """Map an ASV fully qualified timing method back to a project case ID."""

    for case_id, method_name in _RESULT_METHOD_BY_CASE.items():
        if name == method_name or name.endswith(f".{method_name}"):
            return case_id
    return None


def _parameter_values(result: dict[str, Any]) -> tuple[int, ...]:
    """Decode the maintained one-dimensional ``size`` ASV parameter."""

    params = result.get("params")
    if not params:
        return ()
    if not isinstance(params, list) or len(params) != 1 or not isinstance(params[0], list):
        raise ValueError("unsupported ASV parameter layout for feregion benchmark")
    values: list[int] = []
    for raw in params[0]:
        value = ast.literal_eval(str(raw))
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"unexpected ASV load parameter value: {raw!r}")
        values.append(value)
    return tuple(values)


def _stored_version(result: dict[str, Any]) -> str | None:
    value = result.get("version")
    return value if isinstance(value, str) and value else None


def _state_marker(
    results_dir: Path,
    *,
    commit: str,
    environment: str | None,
    case_id: str,
    load_size: int | None,
) -> dict[str, Any] | None:
    if environment is None:
        return None
    load = "scalar" if load_size is None else str(load_size)
    path = (
        results_dir.parent
        / "feregion-state"
        / component(commit)
        / component(environment)
        / component(case_id)
        / f"{load}.json"
    )
    validate_path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    expected = {
        "commit": commit,
        "environment": environment,
        "case_id": case_id,
        "load_size": load_size,
    }
    if any(key in payload and payload[key] != value for key, value in expected.items()):
        return None
    return payload


def _marker_interpretation(
    marker: dict[str, Any] | None,
) -> tuple[ResultState | None, CorrectnessState, str | None]:
    if marker is None:
        return None, "unknown", None
    state = marker.get("state")
    reason = marker.get("reason") if isinstance(marker.get("reason"), str) else None
    if state == "correctness_passed":
        return None, "passed", reason
    if state == "correctness_failed":
        return "correctness_failed", "failed", reason
    if state == "build_unavailable":
        return "build_unavailable", "unknown", reason
    if state == "not_applicable":
        return "not_applicable", "not_applicable", reason
    if state == "execution_failed":
        return "execution_failed", "unknown", reason
    return None, "unknown", reason


def _version_mapping(
    case: BenchmarkCase,
    stored_version: str | None,
) -> tuple[int | None, ResultState | None, str | None]:
    if case.accepts_asv_version(stored_version):
        return case.case_version, None, None
    return (
        None,
        "incompatible",
        "stored ASV benchmark version is not mapped to the current project case version",
    )


def _run_record(
    results_dir: Path,
    *,
    campaign_id: str,
    commit: str,
) -> dict[str, Any] | None:
    """Return one retained campaign-run record when available."""

    path = (
        results_dir.parent / "feregion-runs" / component(campaign_id) / f"{component(commit)}.json"
    )
    validate_path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _run_failure_record(
    results_dir: Path,
    *,
    campaign_id: str,
    commit: str,
) -> dict[str, Any] | None:
    """Return a retained nonzero run record when benchmark JSON was not written."""

    payload = _run_record(results_dir, campaign_id=campaign_id, commit=commit)
    if payload is not None and payload.get("returncode") not in (None, 0):
        return payload
    return None


def _tool_identity(run_record: dict[str, Any] | None) -> tuple[str | None, str | None]:
    """Extract exact ASV tool identities from one retained run record."""

    if run_record is None:
        return None, None
    asv = run_record.get("asv_version")
    runner = run_record.get("asv_runner_version")
    return (str(asv) if asv is not None else None, str(runner) if runner is not None else None)


def _environment_runner_version(
    results_dir: Path,
    *,
    commit: str,
    environment: str | None,
) -> str | None:
    """Return the asv-runner version observed inside one retained ASV environment."""

    if environment is None:
        return None
    digest = sha256(environment.encode("utf-8")).hexdigest()[:16]
    path = results_dir.parent / "feregion-environments" / component(commit) / f"{digest}.json"
    validate_path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return None
    value = payload.get("asv_runner_version") if isinstance(payload, dict) else None
    return str(value) if value is not None else None


def _bound_pass(
    marker: dict[str, Any] | None,
    run_record: dict[str, Any] | None,
    *,
    result_path: Path,
    result_digest: str,
    results_dir: Path,
    campaign_id: str,
    commit: str,
    environment: str | None,
    case_id: str,
    load_size: int | None,
) -> bool:
    """Require a fresh-run binding to the exact retained result and marker bytes.

    Legacy markers remain useful diagnostics but cannot certify a timing set.
    """
    if marker is None or run_record is None or environment is None:
        return False
    run_id = run_record.get("run_id")
    if (
        not isinstance(run_id, str)
        or not run_id
        or run_record.get("commit") != commit
        or run_record.get("returncode") != 0
        or run_record.get("append_samples") is not False
        or marker.get("schema_version") != 2
        or marker.get("run_id") != run_id
        or marker.get("commit") != commit
        or marker.get("environment") != environment
        or marker.get("case_version") != CASES[case_id].case_version
        or marker.get("case_id") != case_id
        or marker.get("load_size") != load_size
    ):
        return False
    plan_digest = run_record.get("plan_sha256")
    if not isinstance(plan_digest, str) or len(plan_digest) != 64:
        return False
    if any(char not in "0123456789abcdef" for char in plan_digest):
        return False
    plan_path = results_dir.parent / "feregion-plans" / campaign_id / f"{plan_digest}.json"
    try:
        plan_record = json.loads(plan_path.read_text(encoding="utf-8"))
        plan = plan_record["plan"]
        canonical = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
        if (
            sha256(canonical).hexdigest() != plan_digest
            or plan_record.get("plan_sha256") != plan_digest
            or plan["case_versions"].get(case_id) != CASES[case_id].case_version
            or (load_size is not None and load_size not in plan["load_sizes"])
            or commit not in {item["commit"] for item in plan["resolved_revisions"]}
        ):
            return False
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    key = result_path.relative_to(results_dir).as_posix()
    bindings = run_record.get("result_bindings")
    if not isinstance(bindings, dict):
        return False
    binding = bindings.get(key)
    if not isinstance(binding, dict):
        return False
    load = "scalar" if load_size is None else str(load_size)
    marker_key = f"{case_id}/{load}.json"
    markers = binding.get("markers")
    if not isinstance(markers, dict):
        return False
    marker_path = results_dir.parent / "feregion-state" / commit / environment / marker_key
    env_digest = sha256(environment.encode()).hexdigest()[:16]
    env_path = results_dir.parent / "feregion-environments" / commit / f"{env_digest}.json"
    try:
        observed_bytes = env_path.read_bytes()
        observed = json.loads(observed_bytes)
        marker_bytes = marker_path.read_bytes()
        return (
            isinstance(observed, dict)
            and observed.get("valid") is True
            and observed.get("managed") is True
            and observed.get("run_id") == run_id
            and observed.get("commit") == commit
            and observed.get("environment") == environment
            and binding.get("environment_sha256") == sha256(observed_bytes).hexdigest()
            and json.loads(marker_bytes) == marker
            and binding.get("machine") == result_path.parent.name
            and binding.get("environment") == environment
            and binding.get("sha256") == result_digest
            and markers.get(marker_key) == sha256(marker_bytes).hexdigest()
        )
    except (OSError, ValueError):
        return False


def _release_context(
    *,
    results_dir: Path,
    campaign_id: str,
    run_record: dict[str, Any] | None,
    commit: str,
    environment: str | None,
    result_digest: str,
    payload: dict[str, Any],
    decoded: dict[str, Any],
    index: int,
) -> ReleaseContext | None:
    """Project bound evidence into a comparable, version-specific timing contract.

    Called only after byte binding succeeds. ASV 0.6.6 saves parameter-aligned
    samples and stats_number/stats_repeat; runner 0.3.1 computes their median.
    Unknown layouts/tool versions remain diagnostic until separately qualified.
    """
    if run_record is None or environment is None or payload.get("version") != 2:
        return None
    try:
        digest = run_record["plan_sha256"]
        plan = json.loads(
            (results_dir.parent / "feregion-plans" / campaign_id / f"{digest}.json").read_text()
        )["plan"]
        env_digest = sha256(environment.encode()).hexdigest()[:16]
        observed = json.loads(
            (
                results_dir.parent / "feregion-environments" / commit / f"{env_digest}.json"
            ).read_text()
        )
        manifest_bytes = (results_dir.parent / "session.json").read_bytes()
        manifest = json.loads(manifest_bytes)
        if (
            manifest["state"] != "sealed"
            or manifest["campaign_id"] != campaign_id
            or manifest["session_id"] != results_dir.parent.name
            or manifest["commits"] != [item["commit"] for item in plan["resolved_revisions"]]
            or run_record.get("schema_version") != 3
            or plan["append_samples"] is not False
            or plan["record_samples"] is not True
            or plan["environment_profile"] != "release-history"
            or run_record.get("asv_version") != SUPPORTED_ASV_VERSION
            or plan["tool_versions"]["asv_version"] != SUPPORTED_ASV_VERSION
            or plan["tool_versions"]["asv_runner_version"] != SUPPORTED_RUNNER_VERSION
            or run_record.get("operator_asv_runner_version") != SUPPORTED_RUNNER_VERSION
            or observed["asv_runner_version"] != SUPPORTED_RUNNER_VERSION
            or observed["pip_check_returncode"] != 0
            or observed["requested"] != observed["observed"]
            or not observed["observed"]
            or not isinstance(observed["python_version"], str)
            or not observed["python_version"].startswith("3.12.")
            or not observed["platform"]
            or not observed["machine"]
            or not isinstance(observed["installed_dependencies"], dict)
            or not observed["installed_dependencies"]
            or type(plan["repetitions"]) is not int
            or plan["repetitions"] < 1
            or type(plan["rounds"]) is not int
            or plan["rounds"] < 1
        ):
            return None
        # The fixed release-history profile has one known exact dependency pair.
        if (
            observed["observed"].get("numpy") != "1.26.4"
            or observed["observed"].get("pandas") != "2.1.4"
        ):
            return None
        harness = plan["harness_sha256"]
        files = plan["harness_files"]
        if (
            not isinstance(files, dict)
            or not files
            or sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            != harness
        ):
            return None
        # Retain the invoked CLI controls in addition to the requested plan.
        command = run_record["command"]
        if (
            not isinstance(command, list)
            or command[:2] != ["run", f"{commit}^!"]
            or "--record-samples" not in command
            or "--append-samples" in command
            or run_record["repetitions"] != plan["repetitions"]
            or run_record["rounds"] != plan["rounds"]
            or run_record["record_samples"] is not True
            or run_record["environment_profile"] != plan["environment_profile"]
        ):
            return None
        attributes = [command[i + 1] for i, value in enumerate(command) if value == "--attribute"]
        if attributes != [f"repeat={plan['repetitions']}", f"rounds={plan['rounds']}"]:
            return None
        # ASV stores actual per-parameter iteration and sample counts. Do not
        # infer these from requested timing settings or coerce malformed values.
        number = decoded["stats_number"][index]
        count = decoded["stats_repeat"][index]
        raw = decoded["samples"][index]
        if (
            type(number) is not int
            or number != 1
            or type(count) is not int
            or not isinstance(raw, list)
            or not raw
            or count != len(raw)
            or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in raw)
        ):
            return None
        if count != plan["repetitions"] * plan["rounds"]:
            return None
        summary = decoded["result"][index]
        if type(summary) not in (int, float) or not math.isclose(
            summary, median(raw), rel_tol=1e-12, abs_tol=0
        ):
            return None
        machine = payload["params"]
        if not isinstance(machine, dict) or not machine.get("machine") or not machine.get("cpu"):
            return None
        if payload["requirements"] != observed["requested"] or payload["python"] != "3.12":
            return None
        # Explicit timing controls are fixed by the managed harness (number=1,
        # warmup=0.1 for the batch case) and the repeat/round CLI overrides.
        contract = {
            "campaign_id": campaign_id,
            "profile": plan["environment_profile"],
            "machine_policy": plan["machine_policy"],
            "revisions": [item["commit"] for item in plan["resolved_revisions"]],
            "cases": sorted(plan["cases"]),
            "load_sizes": sorted(plan["load_sizes"]),
            "harness_sha256": harness,
            "seed": WORKLOAD_SEED,
            "workload": WORKLOAD_VERSION,
            "repetitions": plan["repetitions"],
            "rounds": plan["rounds"],
            "record_samples": True,
            "append_samples": False,
            "asv": SUPPORTED_ASV_VERSION,
            "runner": SUPPORTED_RUNNER_VERSION,
            "number": number,
            "python": observed["python_version"],
            "dependencies": observed["observed"],
            "machine": machine,
            "platform": observed["platform"],
            "architecture": observed["machine"],
            "installed_dependencies": observed["installed_dependencies"],
            "env_vars": payload.get("env_vars", {}),
        }
        return ReleaseContext(
            run_record["run_id"],
            digest,
            result_digest,
            json.dumps(contract, sort_keys=True, separators=(",", ":"), allow_nan=False),
            count,
            number,
            manifest["session_id"],
            sha256(manifest_bytes).hexdigest(),
        )
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
        return None


def collect_asv_evidence(
    results_dir: Path,
    *,
    campaign_id: str,
    revisions: Sequence[ResolvedRevisionLike],
    cases: Sequence[str],
    load_sizes: Sequence[int],
    machine: str | None = None,
    environments: Sequence[str] | None = None,
) -> list[EvidenceRecord]:
    """Collect normalized evidence for selected commits from retained ASV results.

    Retained ASV benchmark-version identity is mapped explicitly to project case
    versions. Setup-state sidecars distinguish not-applicable, oracle/environment
    unavailability, correctness failure, execution failure, and valid timing.
    """

    validate_tree(results_dir)
    for family in ("feregion-plans", "feregion-runs", "feregion-state", "feregion-environments"):
        validate_tree(results_dir.parent / family)
    component(campaign_id)
    selected_commits = {component(revision.commit) for revision in revisions}
    selected_cases = set(cases)
    selected_loads = set(load_sizes)
    selected_environments = set(environments) if environments is not None else None
    records: list[EvidenceRecord] = []
    if not results_dir.is_dir():
        return records

    commits_with_results: set[str] = set()
    for path in sorted(results_dir.glob("*/*.json")):
        if machine is not None and path.parent.name != machine:
            continue
        try:
            result_bytes = path.read_bytes()
            payload = json.loads(result_bytes)
            result_digest = sha256(result_bytes).hexdigest()
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        commit = payload.get("commit_hash")
        if commit not in selected_commits or not isinstance(payload.get("results"), dict):
            continue
        environment_value = payload.get("env_name")
        environment = component(str(environment_value)) if environment_value is not None else None
        if selected_environments is not None and environment not in selected_environments:
            continue
        commits_with_results.add(commit)
        result_machine = path.parent.name
        run_record = _run_record(results_dir, campaign_id=campaign_id, commit=commit)
        asv_version, run_runner_version = _tool_identity(run_record)
        environment_runner_version = _environment_runner_version(
            results_dir, commit=commit, environment=environment
        )
        asv_runner_version = environment_runner_version or run_runner_version
        for benchmark_name in payload["results"]:
            case_id = _case_for_benchmark_name(benchmark_name)
            if case_id is None or case_id not in selected_cases:
                continue
            decoded = _result_object(payload, benchmark_name)
            if decoded is None:
                continue
            case = CASES[case_id]
            stored_version = _stored_version(decoded)
            mapped_version, version_state, version_reason = _version_mapping(case, stored_version)
            if case.load_parameterized:
                parameter_values = _parameter_values(decoded)
                for index, load_size in enumerate(parameter_values):
                    if load_size not in selected_loads:
                        continue
                    marker = _state_marker(
                        results_dir,
                        commit=commit,
                        environment=environment,
                        case_id=case_id,
                        load_size=load_size,
                    )
                    marker_state, correctness, marker_reason = _marker_interpretation(marker)
                    if correctness == "passed" and not _bound_pass(
                        marker,
                        run_record,
                        result_path=path,
                        result_digest=result_digest,
                        results_dir=results_dir,
                        campaign_id=campaign_id,
                        commit=commit,
                        environment=environment,
                        case_id=case_id,
                        load_size=load_size,
                    ):
                        correctness = "unknown"
                        marker_reason = "correctness marker is not bound to the retained timing set"
                    state_override = version_state or marker_state
                    reason = version_reason or marker_reason
                    records.append(
                        normalize_asv_result(
                            case_id=case_id,
                            case_version=mapped_version,
                            revision=commit,
                            campaign_id=campaign_id,
                            result=decoded,
                            parameter_index=index,
                            load_size=load_size,
                            machine=result_machine,
                            environment=environment,
                            stored_benchmark_version=stored_version,
                            correctness_state=correctness,
                            state_override=state_override,
                            state_reason=reason,
                            source_result=str(path),
                            asv_version=asv_version,
                            asv_runner_version=asv_runner_version,
                            release_context=(
                                _release_context(
                                    results_dir=results_dir,
                                    campaign_id=campaign_id,
                                    run_record=run_record,
                                    commit=commit,
                                    environment=environment,
                                    result_digest=result_digest,
                                    payload=payload,
                                    decoded=decoded,
                                    index=index,
                                )
                                if correctness == "passed"
                                and case_id == "lookup_geographic_numbers"
                                else None
                            ),
                        )
                    )
            else:
                marker = _state_marker(
                    results_dir,
                    commit=commit,
                    environment=environment,
                    case_id=case_id,
                    load_size=None,
                )
                marker_state, correctness, marker_reason = _marker_interpretation(marker)
                if correctness == "passed" and not _bound_pass(
                    marker,
                    run_record,
                    result_path=path,
                    result_digest=result_digest,
                    results_dir=results_dir,
                    campaign_id=campaign_id,
                    commit=commit,
                    environment=environment,
                    case_id=case_id,
                    load_size=None,
                ):
                    correctness = "unknown"
                    marker_reason = "correctness marker is not bound to the retained timing set"
                state_override = version_state or marker_state
                reason = version_reason or marker_reason
                records.append(
                    normalize_asv_result(
                        case_id=case_id,
                        case_version=mapped_version,
                        revision=commit,
                        campaign_id=campaign_id,
                        result=decoded,
                        machine=result_machine,
                        environment=environment,
                        stored_benchmark_version=stored_version,
                        correctness_state=correctness,
                        state_override=state_override,
                        state_reason=reason,
                        source_result=str(path),
                        asv_version=asv_version,
                        asv_runner_version=asv_runner_version,
                    )
                )

    for revision in revisions:
        if revision.commit in commits_with_results:
            continue
        failed_run = _run_failure_record(
            results_dir,
            campaign_id=campaign_id,
            commit=revision.commit,
        )
        if failed_run is None:
            continue
        asv_version, asv_runner_version = _tool_identity(failed_run)
        reason = (
            "ASV revision run failed before retaining benchmark-level results; "
            "the retained run record does not identify a narrower build/setup phase"
        )
        for case_id in cases:
            case = CASES[case_id]
            loads: tuple[int | None, ...] = (
                tuple(load_sizes) if case.load_parameterized else (None,)
            )
            for load_size in loads:
                operations = _operations(case, load_size)
                records.append(
                    EvidenceRecord(
                        case_id=case_id,
                        case_version=case.case_version,
                        revision=revision.commit,
                        load_size=load_size,
                        result_state="execution_failed",
                        correctness_state="unknown",
                        samples=(),
                        statistic_seconds=None,
                        operation_count_unit=case.operation_count,
                        operations=operations,
                        operations_per_second=None,
                        stored_benchmark_version=None,
                        machine=machine,
                        environment=None,
                        campaign_id=campaign_id,
                        reason=reason,
                        asv_version=asv_version,
                        asv_runner_version=asv_runner_version,
                    )
                )
    return records
