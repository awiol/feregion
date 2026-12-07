"""Project-owned release regression decision over normalized benchmark evidence."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import pairwise
from statistics import median

from .asv_suite.contracts import CASES, STANDARD_LOAD_SIZES
from .evidence import EvidenceRecord


@dataclass(frozen=True, slots=True)
class LoadComparison:
    """One comparable load-size throughput-slowdown observation."""

    load_size: int
    slowdown_fraction: float
    baseline_operations_per_second: float
    candidate_operations_per_second: float


@dataclass(frozen=True, slots=True)
class RegressionDecision:
    """Outcome of the project release-performance comparison rule."""

    complete: bool
    triggered: bool
    comparisons: tuple[LoadComparison, ...]
    reason: str | None = None


def _key(record: EvidenceRecord) -> tuple[object, ...]:
    return (
        record.case_id,
        record.case_version,
        record.load_size,
        record.machine,
        record.environment,
    )


def _positive_number(value: object) -> bool:
    """Accept only finite positive real measurements, never bool or strings."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value) and value > 0
    except OverflowError:
        return False


def _invalid_record(record: EvidenceRecord) -> str | None:
    """Validate identities and arithmetic before using any normalized evidence."""
    if any(
        not isinstance(value, str) or not value.strip()
        for value in (record.revision, record.machine, record.environment)
    ):
        return "missing revision, machine, or environment identity"
    if record.result_state != "measured":
        return None
    case = CASES[record.case_id]
    if type(record.case_version) is not int or record.case_version != case.case_version:
        return "unmapped or incompatible semantic case version"
    if not case.accepts_asv_version(record.stored_benchmark_version):
        return "unmapped stored benchmark version"
    if type(record.load_size) is not int or record.load_size <= 0:
        return "invalid load size"
    if type(record.operations) is not int or record.operations != record.load_size:
        return "invalid operation count"
    if record.operation_count_unit != case.operation_count:
        return "invalid operation-count unit"
    if not _positive_number(record.statistic_seconds) or not _positive_number(
        record.operations_per_second
    ):
        return "nonpositive, nonfinite or nonnumeric measurement"
    if not record.samples or any(not _positive_number(sample) for sample in record.samples):
        return "invalid raw timing sample"
    context = record.release_context
    if context is None:
        return "missing release eligibility context"
    if context.sample_count != len(record.samples) or context.iteration_count != 1:
        return "invalid sample or iteration count"
    if not all(
        isinstance(v, str) and v
        for v in (context.run_id, context.plan_sha256, context.result_sha256, context.contract)
    ):
        return "missing release provenance identity"
    assert record.operations_per_second is not None and record.statistic_seconds is not None
    if not math.isclose(record.statistic_seconds, median(record.samples), rel_tol=1e-12, abs_tol=0):
        return "elapsed statistic does not agree with raw timing samples"
    if not math.isclose(
        record.operations_per_second, record.operations / record.statistic_seconds, rel_tol=1e-12
    ):
        return "throughput does not agree with elapsed statistic and operation count"
    return None


def compare_release_evidence(
    baseline: Iterable[EvidenceRecord],
    candidate: Iterable[EvidenceRecord],
    *,
    case_id: str = "lookup_geographic_numbers",
    threshold: float = 0.25,
    minimum_load: int = 10_000,
    required_loads: Iterable[int] | None = None,
) -> RegressionDecision:
    """Apply the accepted adjacent-load throughput-slowdown rule.

    Only records with measured timing, mapped semantic case versions, and passed
    correctness setup are eligible. Throughput is derived from the declared
    operation count and elapsed statistic. A 25% throughput slowdown therefore
    corresponds to a duration increase greater than one third, not 25%.
    """

    baseline_records = [record for record in baseline if record.case_id == case_id]
    candidate_records = [record for record in candidate if record.case_id == case_id]
    if not _positive_number(threshold) or threshold >= 1:
        return RegressionDecision(False, False, (), "threshold must be between zero and one")
    if case_id not in CASES or CASES[case_id].operation_count not in {"points", "rows"}:
        return RegressionDecision(False, False, (), "release comparison requires a load-based case")
    for label, records in (("baseline", baseline_records), ("candidate", candidate_records)):
        seen = set()
        for record in records:
            problem = _invalid_record(record)
            if problem is not None:
                return RegressionDecision(False, False, (), f"{label}: {problem}")
            # Reject every duplicate, including identical payloads. Repeated samples
            # belong within one normalized result, not competing result records.
            identity = (record.case_id, record.load_size, record.machine, record.environment)
            if identity in seen:
                return RegressionDecision(
                    False, False, (), f"{label}: duplicate evidence for {identity}"
                )
            seen.add(identity)
    # All selected qualifying records must have the same material contract;
    # independently bound invocations may have distinct plan and result hashes.
    contracts = {
        record.release_context.contract
        for record in baseline_records + candidate_records
        if record.release_context is not None
    }
    if len(contracts) != 1:
        return RegressionDecision(False, False, (), "incompatible material timing contracts")
    baseline_revisions = {record.revision for record in baseline_records}
    candidate_revisions = {record.revision for record in candidate_records}
    if len(baseline_revisions) != 1 or len(candidate_revisions) != 1:
        return RegressionDecision(
            False,
            False,
            (),
            "release comparison requires one baseline revision and one candidate revision",
        )
    if baseline_revisions == candidate_revisions:
        return RegressionDecision(
            False,
            False,
            (),
            "baseline and candidate evidence identify the same revision",
        )
    baseline_contexts = {(record.machine, record.environment) for record in baseline_records}
    candidate_contexts = {(record.machine, record.environment) for record in candidate_records}
    common_contexts = baseline_contexts & candidate_contexts
    if len(common_contexts) != 1:
        reason = (
            "no comparable machine/environment context"
            if not common_contexts
            else "multiple comparable machine/environment contexts; select one machine"
        )
        return RegressionDecision(False, False, (), reason)
    context = next(iter(common_contexts))

    baseline_map = {
        _key(record): record
        for record in baseline_records
        if (record.machine, record.environment) == context
    }
    candidate_map = {
        _key(record): record
        for record in candidate_records
        if (record.machine, record.environment) == context
    }
    comparisons: list[LoadComparison] = []
    measured_loads: set[int] = set()
    for key, before in baseline_map.items():
        after = candidate_map.get(key)
        if after is None:
            continue
        if before.result_state != "measured" or after.result_state != "measured":
            continue
        if before.correctness_state != "passed" or after.correctness_state != "passed":
            continue
        if before.case_version is None or after.case_version is None:
            continue
        if before.load_size is None or before.load_size < minimum_load:
            continue
        before_rate = before.operations_per_second
        after_rate = after.operations_per_second
        if before_rate is None or after_rate is None or before_rate <= 0:
            continue
        slowdown = 1.0 - after_rate / before_rate
        comparisons.append(
            LoadComparison(
                before.load_size,
                slowdown,
                before_rate,
                after_rate,
            )
        )
        measured_loads.add(before.load_size)

    comparisons.sort(key=lambda item: item.load_size)
    if required_loads is not None:
        required = {load for load in required_loads if load >= minimum_load}
        missing = sorted(required - measured_loads)
        if missing:
            return RegressionDecision(
                False,
                False,
                tuple(comparisons),
                f"missing comparable correctness-passed measured loads: {missing}",
            )

    if len(comparisons) < 2:
        return RegressionDecision(False, False, tuple(comparisons), "insufficient comparable loads")

    order = {load: index for index, load in enumerate(STANDARD_LOAD_SIZES)}
    triggered = any(
        left.slowdown_fraction > threshold
        and right.slowdown_fraction > threshold
        and order.get(right.load_size) == order.get(left.load_size, -2) + 1
        for left, right in pairwise(comparisons)
    )
    return RegressionDecision(True, triggered, tuple(comparisons))
