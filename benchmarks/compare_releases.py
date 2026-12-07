"""Compare accepted feregion benchmark records for release regression review."""

from __future__ import annotations

import argparse
import json
import math
from itertools import pairwise
from pathlib import Path
from typing import Any

from .asv_suite.managed_paths import write_diagnostic_output
from .standalone_validation import index_loads, validate_summary

DEFAULT_THRESHOLD = 0.25
_REQUIRED_ENVIRONMENT_FIELDS = (
    "platform",
    "python",
    "python_implementation",
    "python_compiler",
    "machine",
    "cpu_model",
    "logical_cpu_count",
    "numpy",
)
_REQUIRED_WORKLOAD_FIELDS = ("seed", "coordinate_distribution", "timing")


class ReleaseBenchmarkError(RuntimeError):
    """Raised when two reports cannot support a controlled release comparison."""


def load_report(path: Path) -> dict[str, Any]:
    """Load one standalone benchmark report from JSON."""

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReleaseBenchmarkError(f"cannot read benchmark report {path}: {exc}") from exc


def _matching_context(baseline: dict[str, Any], candidate: dict[str, Any]) -> None:
    """Require environment and workload fields that make release ratios interpretable."""

    for field in _REQUIRED_ENVIRONMENT_FIELDS:
        left = baseline["environment"].get(field)
        right = candidate["environment"].get(field)
        if left is None or right is None or left != right:
            raise ReleaseBenchmarkError(
                f"benchmark environment differs for {field}: baseline={left!r}, candidate={right!r}"
            )
    for field in _REQUIRED_WORKLOAD_FIELDS:
        left = baseline["workload"].get(field)
        right = candidate["workload"].get(field)
        if left is None or right is None or left != right:
            raise ReleaseBenchmarkError(
                f"benchmark workload differs for {field}: baseline={left!r}, candidate={right!r}"
            )


def _batch_rows(report: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Index geographical batch benchmark rows by point count."""

    try:
        rows = index_loads(report["batch"])
        for load, row in rows.items():
            validate_summary(row, operations=load, strict=report.get("schema_version") == 8)
        return rows
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ReleaseBenchmarkError(f"invalid standalone batch evidence: {exc}") from exc


def compare_reports(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    *,
    threshold: float = DEFAULT_THRESHOLD,
) -> dict[str, Any]:
    """Return the release-to-release batch regression decision record.

    The review trigger is crossed only when throughput slows by more than the
    threshold at two adjacent recorded batch sizes of at least 10,000 points.
    Reports must come from the same recorded environment and workload contract.
    """

    if type(threshold) not in (int, float) or not 0 < threshold < 1:
        raise ReleaseBenchmarkError("threshold must be between 0 and 1")
    if baseline.get("schema_version") != candidate.get("schema_version"):
        raise ReleaseBenchmarkError("standalone report schemas differ")
    if baseline.get("schema_version") not in {4, 5, 6, 7, 8}:
        raise ReleaseBenchmarkError("unsupported standalone report schema")
    before_version = baseline.get("environment", {}).get("feregion")
    after_version = candidate.get("environment", {}).get("feregion")
    if (
        not isinstance(before_version, str)
        or not before_version
        or not isinstance(after_version, str)
        or not after_version
        or before_version == after_version
    ):
        raise ReleaseBenchmarkError(
            "release diagnostics require distinct package version identities"
        )
    _matching_context(baseline, candidate)
    if baseline["workload"].get("geographic_api") != candidate["workload"].get("geographic_api"):
        raise ReleaseBenchmarkError("geographic API timing methodology differs")

    baseline_rows = _batch_rows(baseline)
    candidate_rows = _batch_rows(candidate)
    if set(baseline_rows) != set(candidate_rows):
        raise ReleaseBenchmarkError("standalone batch load sets differ; no complete comparison")
    sizes = sorted(baseline_rows)
    sizes = [size for size in sizes if size >= 10_000]
    if len(sizes) < 2:
        raise ReleaseBenchmarkError("comparison requires at least two batch sizes >= 10,000")

    rows: list[dict[str, Any]] = []
    slowed_sizes: list[int] = []
    for size in sizes:
        baseline_rate = baseline_rows[size]["median_operations_per_second"]
        candidate_rate = candidate_rows[size]["median_operations_per_second"]
        if any(
            type(rate) not in (int, float) or not math.isfinite(rate) or rate <= 0
            for rate in (baseline_rate, candidate_rate)
        ):
            raise ReleaseBenchmarkError("throughput values must be finite positive numbers")
        ratio = candidate_rate / baseline_rate
        slowdown = 1.0 - ratio
        crossed = slowdown > threshold
        if crossed:
            slowed_sizes.append(size)
        rows.append(
            {
                "points": size,
                "baseline_operations_per_second": baseline_rate,
                "candidate_operations_per_second": candidate_rate,
                "candidate_to_baseline_ratio": ratio,
                "slowdown_fraction": slowdown,
                "threshold_crossed": crossed,
            }
        )

    adjacent_pairs = [
        [left, right]
        for left, right in pairwise(sizes)
        if left in slowed_sizes and right in slowed_sizes
    ]
    return {
        "schema_version": 1,
        "authority": "diagnostic-only",
        "baseline_version": baseline["environment"]["feregion"],
        "candidate_version": candidate["environment"]["feregion"],
        "threshold_fraction": threshold,
        "trigger_rule": "slowdown exceeds threshold at two adjacent batch sizes >=10000",
        "review_triggered": bool(adjacent_pairs),
        "triggering_adjacent_size_pairs": adjacent_pairs,
        "rows": rows,
        "environment": {
            field: baseline["environment"].get(field) for field in _REQUIRED_ENVIRONMENT_FIELDS
        },
    }


def render_markdown(comparison: dict[str, Any]) -> str:
    """Render one human-reviewable release performance comparison."""

    lines = [
        "# feregion release benchmark comparison",
        "",
        "Diagnostic only; this report cannot qualify an ASV release gate.",
        "",
        f"Baseline: `{comparison['baseline_version']}`",
        f"Candidate: `{comparison['candidate_version']}`",
        f"Review trigger: **{'crossed' if comparison['review_triggered'] else 'not crossed'}**",
        "",
        "| Points | Baseline Mops/s | Candidate Mops/s | Ratio | Slowdown | Trigger at size |",
        "|---:|---:|---:|---:|---:|---|",
    ]
    for row in comparison["rows"]:
        lines.append(
            f"| {row['points']:,} | {row['baseline_operations_per_second'] / 1e6:.3f} | "
            f"{row['candidate_operations_per_second'] / 1e6:.3f} | "
            f"{row['candidate_to_baseline_ratio']:.3f}x | "
            f"{row['slowdown_fraction'] * 100:.1f}% | "
            f"{'yes' if row['threshold_crossed'] else 'no'} |"
        )
    lines.extend(
        [
            "",
            "The decision is valid only for the recorded same-environment benchmark pair. "
            "CPU power/frequency policy must also be controlled externally.",
        ]
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Compare two benchmark JSON reports and emit JSON or Markdown."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--fail-on-trigger", action="store_true")
    args = parser.parse_args(argv)

    try:
        comparison = compare_reports(
            load_report(args.baseline), load_report(args.candidate), threshold=args.threshold
        )
    except (KeyError, OSError, TypeError, ValueError, ReleaseBenchmarkError) as exc:
        parser.exit(2, f"error: {exc}\n")

    if args.format == "json":
        text = json.dumps(comparison, indent=2, sort_keys=True) + "\n"
    else:
        text = render_markdown(comparison)
    if args.output:
        try:
            write_diagnostic_output(
                args.output,
                text,
                repository=Path(__file__).resolve().parents[1],
                inputs=(args.baseline, args.candidate),
            )
        except (OSError, ValueError) as exc:
            parser.exit(2, f"error: {exc}\n")
    print(text, end="")
    if args.fail_on_trigger and comparison["review_triggered"]:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
