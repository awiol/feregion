"""Retained sidecar state for ASV setup/correctness outcomes."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from .contracts import CASES
from .managed_paths import component, validate_path, worker_evidence_root, write_text

BenchmarkState = Literal[
    "correctness_passed",
    "correctness_failed",
    "build_unavailable",
    "execution_failed",
    "not_applicable",
]


def state_path(case_id: str, load_size: int | None) -> Path | None:
    """Return the ASV-run sidecar path, or ``None`` outside an ASV-managed run."""

    conf_dir = os.environ.get("ASV_CONF_DIR")
    commit = os.environ.get("ASV_COMMIT")
    environment = os.environ.get("ASV_ENV_NAME")
    if not conf_dir or not commit or not environment:
        return None
    load = "scalar" if load_size is None else str(load_size)
    return (
        worker_evidence_root(conf_dir)
        / "feregion-state"
        / component(commit)
        / component(environment)
        / component(case_id)
        / f"{component(load)}.json"
    )


def record_state(
    case_id: str,
    load_size: int | None,
    state: BenchmarkState,
    *,
    reason: str | None = None,
) -> None:
    """Write one atomic benchmark-state marker when ASV run context is available."""

    path = state_path(case_id, load_size)
    if path is None:
        return
    validate_path(path)
    payload = {
        "schema_version": 2,
        "run_id": os.environ.get("FEREGION_BENCHMARK_RUN_ID"),
        "case_id": case_id,
        "case_version": CASES[case_id].case_version,
        "load_size": load_size,
        "state": state,
        "reason": reason,
        "commit": os.environ.get("ASV_COMMIT"),
        "environment": os.environ.get("ASV_ENV_NAME"),
    }
    # A failed setup in this invocation cannot be erased by a later successful round.
    if state == "correctness_passed" and payload["run_id"] is not None:
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            previous = None
        if (
            isinstance(previous, dict)
            and previous.get("run_id") == payload["run_id"]
            and previous.get("state") != "correctness_passed"
        ):
            return
    write_text(path, json.dumps(payload, sort_keys=True) + "\n")
