"""Build a disposable, source-labelled ASV reporting view without merging samples."""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from pathlib import Path
from typing import Any

from . import session
from .asv_suite.managed_paths import validate_path, write_text

SOURCE_VAR = "FEREGION_REPORT_SOURCE"
ENV_VAR = "FEREGION_REPORT_ENVIRONMENT"


def _read(path: Path) -> dict[str, Any]:
    """Read a regular JSON object from a validated evidence directory."""
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or unsafe reporting input: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _write(path: Path, value: dict[str, Any]) -> None:
    """Write one deterministic derived reporting object."""
    write_text(path, json.dumps(value, sort_keys=True, indent=2) + "\n")


def _sources(repository: Path) -> tuple[list[tuple[str, Path]], list[dict[str, str]]]:
    """Select shared diagnostic history and intact sealed sessions; list exclusions."""
    asv = repository / ".asv"
    sessions = asv / "feregion-sessions"
    if asv.is_symlink() or sessions.is_symlink():
        raise ValueError("unsafe retained history root")
    sources = []
    excluded = []
    shared = asv / "results"
    if shared.exists() or shared.is_symlink():
        if shared.is_symlink() or not shared.is_dir():
            raise ValueError("unsafe shared results directory")
        sources.append(("diagnostic", shared))
    if sessions.exists():
        for root in sorted(sessions.iterdir()):
            session.session_root(repository, root.name)
            manifest = _read(root / "session.json")
            state = manifest.get("state")
            if state in {"started", "failed"}:
                if (root / "success.json").exists() or (root / "success.json").is_symlink():
                    raise ValueError(
                        f"session state conflicts with terminal-success receipt: {root}"
                    )
                excluded.append({"session": root.name, "state": state})
                continue
            receipt = root / "success.json"
            if (
                state == "sealed"
                and manifest.get("schema_version") == 2
                and not receipt.exists()
                and not receipt.is_symlink()
            ):
                excluded.append({"session": root.name, "state": "unconfirmed-terminal"})
                continue
            session.verify(
                root,
                campaign_id=manifest["campaign_id"],
                commits=manifest["commits"],
                diagnostic=True,
            )
            prefix = "legacy-session" if manifest["schema_version"] == 1 else "session"
            sources.append((f"{prefix}-{root.name}", root / "results"))
    return sources, excluded


def _catalog_key(benchmark: dict[str, Any]) -> tuple[Any, ...]:
    """Identify the ASV metadata fields needed to interpret a result row."""
    return (
        *(
            benchmark.get(key)
            for key in ("name", "type", "unit", "version", "params", "param_names")
        ),
        benchmark.get("pretty_name") or benchmark.get("name"),
        benchmark.get("pretty_source") or benchmark.get("code") or "",
    )


def _validate_row(columns: list[str], row: list[Any], metadata: dict[str, Any], path: Path) -> None:
    """Validate ASV v2 interpretation fields; optional trailing columns may be omitted."""
    known = {
        "result",
        "params",
        "version",
        "started_at",
        "duration",
        "stats_ci_99_a",
        "stats_ci_99_b",
        "stats_q_25",
        "stats_q_75",
        "stats_number",
        "stats_repeat",
        "samples",
        "profile",
    }
    if len(row) > len(columns) or set(columns) - known:
        raise ValueError(f"invalid ASV row columns: {path}")
    values = dict(zip(columns, row, strict=False))
    if not {"result", "params", "version"}.issubset(values):
        raise ValueError(f"missing required ASV row field: {path}")
    params = values["params"]
    if (
        values["version"] not in (None, metadata.get("version"))
        or params != metadata.get("params")
        or not isinstance(params, list)
        or any(
            not isinstance(axis, list) or not axis or any(not isinstance(x, str) for x in axis)
            for axis in params
        )
    ):
        raise ValueError(f"result/catalog mismatch: {path}")
    count = math.prod(len(axis) for axis in params)

    def numeric(value: Any) -> bool:
        return value is None or type(value) in (int, float)

    def sample_group(value: Any) -> bool:
        return numeric(value) or (
            isinstance(value, list) and all(sample_group(item) for item in value)
        )

    for key, value in values.items():
        if key != "result" and key != "samples" and not key.startswith("stats_"):
            continue
        if value is None:
            continue
        if not isinstance(value, list) or len(value) != count:
            raise ValueError(f"ASV {key} cardinality mismatch: {path}")
        if key == "samples":
            if any(
                item is not None and (not isinstance(item, list) or not sample_group(item))
                for item in value
            ):
                raise ValueError(f"invalid ASV samples: {path}")
        elif not all(numeric(item) for item in value):
            raise ValueError(f"invalid ASV {key} value: {path}")


def _new_projection(repository: Path, destination: Path) -> None:
    """Create a fresh derived tree, never inside a retained evidence family."""
    candidate = validate_path(destination, directory=True)
    asv = repository.resolve() / ".asv"
    if candidate == asv or any(
        candidate.is_relative_to(asv / family)
        for family in (
            "results",
            "feregion-sessions",
            "feregion-plans",
            "feregion-runs",
            "feregion-state",
            "feregion-environments",
            "feregion-reports",
            "feregion-session-reports",
            "env",
            "html",
            "html-previous",
        )
    ):
        raise ValueError("projection destination overlaps retained evidence or owned HTML")
    candidate.mkdir(parents=True, exist_ok=False)


def project_history(
    repository: Path,
    destination: Path,
    *,
    source_labels: set[str] | None = None,
) -> dict[str, Any]:
    """Project retained v2 results into distinct report series, never qualification inputs.

    A conflicting benchmark catalog or machine identity fails explicitly instead of
    dropping measurements or attaching incorrect metadata. Failed/started sessions
    are preserved at their source but excluded from the displayed history.
    """
    _new_projection(repository, destination)
    all_sources, excluded = _sources(repository)
    sources = [
        (label, root)
        for label, root in all_sources
        if source_labels is None or label in source_labels
    ]
    if source_labels is not None and {label for label, _ in sources} != source_labels:
        raise ValueError("selected reporting sources are unavailable")
    catalog: dict[str, Any] = {}
    machines: dict[str, dict[str, Any]] = {}
    rows: list[dict[str, str]] = []
    commits: set[str] = set()
    inventories = {}
    for label, root in sources:
        if root.is_symlink() or not root.is_dir():
            raise ValueError(f"missing results for {label}")
        before = session._inventory(root)
        inventories[label] = before
        paths = sorted(root.glob("*/*.json"))
        results = [path for path in paths if path.name != "machine.json"]
        if not results:
            if label != "diagnostic":
                raise ValueError(f"sealed session has no result files: {label}")
            continue
        metadata = _read(root / "benchmarks.json")
        version = metadata.pop("version", None)
        if type(version) is not int or version != 2:
            raise ValueError(f"incompatible benchmark catalog schema: {label}")
        for name, item in metadata.items():
            if not isinstance(item, dict) or item.get("name") != name:
                raise ValueError(f"invalid benchmark metadata: {name}")
            if name in catalog and _catalog_key(catalog[name]) != _catalog_key(item):
                raise ValueError(
                    f"incompatible benchmark catalog for {name}; preserve separate reports"
                )
            catalog.setdefault(name, item)
        seen: set[tuple[str, str, str]] = set()
        for path in results:
            machine = _read(path.parent / "machine.json")
            name = machine.get("machine")
            data = _read(path)
            params = data.get("params")
            if (
                not isinstance(name, str)
                or not name
                or not isinstance(params, dict)
                or params.get("machine") != name
            ):
                raise ValueError(f"invalid machine identity: {path}")
            if name in machines and machines[name] != machine:
                raise ValueError(
                    f"conflicting machine metadata for {name}; preserve separate reports"
                )
            machines[name] = machine
            commit = data.get("commit_hash")
            env = data.get("env_name")
            if (
                data.get("version") != 2
                or not isinstance(commit, str)
                or not re.fullmatch(r"[a-f0-9]{40}", commit)
                or not isinstance(env, str)
                or not env
            ):
                raise ValueError(f"unsupported ASV result identity: {path}")
            identity = (name, commit, env)
            if identity in seen:
                raise ValueError(f"duplicate result identity within {label}: {identity}")
            seen.add(identity)
            entries = data.get("results")
            columns = data.get("result_columns")
            if (
                not isinstance(entries, dict)
                or not isinstance(columns, list)
                or not all(isinstance(column, str) for column in columns)
                or len(columns) != len(set(columns))
                or not {"version", "params", "result"}.issubset(columns)
            ):
                raise ValueError(f"unsupported ASV result layout: {path}")
            for case, row in entries.items():
                if case not in metadata or not isinstance(row, list):
                    raise ValueError(f"missing metadata for result {case}: {path}")
                case_metadata = metadata[case]
                try:
                    _validate_row(columns, row, case_metadata, path)
                except ValueError as exc:
                    raise ValueError(f"{label}, {case}: {exc}") from exc
            env_vars = data.setdefault("env_vars", {})
            if not isinstance(env_vars, dict) or SOURCE_VAR in env_vars or ENV_VAR in env_vars:
                raise ValueError(f"invalid or reserved report dimensions: {path}")
            env_vars.update({SOURCE_VAR: label, ENV_VAR: env})
            machine_dir = destination / hashlib.sha256(name.encode()).hexdigest()
            _write(machine_dir / "machine.json", machine)
            relative = path.relative_to(root).as_posix()
            key = hashlib.sha256(f"{label}:{relative}".encode()).hexdigest()
            projected = machine_dir / f"{commit[:8]}-report-{key}.json"
            _write(projected, data)
            rows.append(
                {
                    "source": label,
                    "path": relative,
                    "sha256": before[relative],
                    "projection": projected.relative_to(destination).as_posix(),
                    "projection_sha256": hashlib.sha256(projected.read_bytes()).hexdigest(),
                }
            )
            commits.add(commit)
        if before != session._inventory(root):
            raise ValueError(f"retained results changed during projection: {label}")
    if not rows:
        raise ValueError("no retained ASV results to report")
    # Refuse nested or unexpected JSON files rather than silently omitting results.
    for label, inventory in inventories.items():
        expected = {row["path"] for row in rows if row["source"] == label}
        for relative in inventory:
            path = Path(relative)
            if (
                path.suffix == ".json"
                and relative != "benchmarks.json"
                and path.name != "machine.json"
                and relative not in expected
            ):
                raise ValueError(f"unprojected result in {label}: {relative}")
    _write(destination / "benchmarks.json", {**catalog, "version": 2})
    # Recheck seals after reading; the writer lock excludes managed writers.
    if (all_sources, excluded) != _sources(repository):
        raise ValueError("retained session selection changed during projection")
    for label, root in sources:
        if inventories[label] != session._inventory(root):
            raise ValueError(f"retained results changed: {label}")
    return {
        "schema_version": 1,
        "report_only": True,
        "results": rows,
        "commits": sorted(commits),
        "excluded_sessions": excluded,
        "source_inventories": inventories,
    }


def _source_metadata(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Read compatibility keys only; the strict projector validates every result later."""
    results = [path for path in root.glob("*/*.json") if path.name != "machine.json"]
    if not results:
        return {}, {}
    catalog = _read(root / "benchmarks.json")
    version = catalog.pop("version", None)
    if (
        type(version) is not int
        or version != 2
        or any(
            not isinstance(item, dict) or item.get("name") != name for name, item in catalog.items()
        )
    ):
        raise ValueError(f"invalid benchmark catalog: {root}")
    machines: dict[str, Any] = {}
    for path in results:
        machine = _read(path.parent / "machine.json")
        name = machine.get("machine")
        if not isinstance(name, str) or not name:
            raise ValueError(f"invalid machine identity: {path}")
        if name in machines and machines[name] != machine:
            raise ValueError(f"conflicting machine metadata within one source: {root}")
        machines[name] = machine
    return {name: _catalog_key(item) for name, item in catalog.items()}, machines


def _compatible(left: dict[str, Any], right: dict[str, Any]) -> bool:
    """Compatibility permits disjoint keys, but never conflicting shared keys."""
    return all(left[key] == right[key] for key in left.keys() & right.keys())


def project_history_groups(repository: Path, destination: Path) -> dict[str, Any]:
    """Partition complete sources into deterministic, mutually compatible ASV reports.

    Use first-fit over sorted source identities; no optimization of group count is
    promised. Never split a source to conceal an internally inconsistent catalog.
    Every group passes the original strict projector. Recheck the original source
    selection and inventories across the whole operation before returning.
    """
    sources, excluded = _sources(repository)
    inventories = {label: session._inventory(root) for label, root in sources}
    partitions: list[tuple[set[str], dict[str, Any], dict[str, Any]]] = []
    for label, root in sources:
        catalog, machines = _source_metadata(root)
        for labels, known_catalog, known_machines in partitions:
            if _compatible(catalog, known_catalog) and _compatible(machines, known_machines):
                labels.add(label)
                known_catalog.update(catalog)
                known_machines.update(machines)
                break
        else:
            partitions.append(({label}, catalog, machines))
    if not partitions:
        raise ValueError("no retained ASV results to report")
    _new_projection(repository, destination)
    groups = []
    rows = []
    commits: set[str] = set()
    for index, (labels, _, _) in enumerate(partitions, 1):
        group_id = f"group-{index:03d}"
        relative = "results" if len(partitions) == 1 else f"{group_id}/results"
        manifest = project_history(repository, destination / relative, source_labels=labels)
        groups.append(
            {
                "id": group_id,
                "sources": sorted(labels),
                "results_dir": relative,
                "html_dir": "." if len(partitions) == 1 else group_id,
                "commits": manifest["commits"],
                "result_count": len(manifest["results"]),
            }
        )
        rows.extend(
            {**row, "group": group_id, "projection": f"{relative}/{row['projection']}"}
            for row in manifest["results"]
        )
        commits.update(manifest["commits"])
    if (sources, excluded) != _sources(repository) or any(
        inventories[label] != session._inventory(root) for label, root in sources
    ):
        raise ValueError("retained history changed during grouped projection")
    return {
        "schema_version": 2,
        "report_only": True,
        "groups": groups,
        "results": rows,
        "commits": sorted(commits),
        "excluded_sessions": excluded,
        "source_inventories": inventories,
    }


def report_branches(repository: Path, branches: list[str], commits: list[str]) -> list[str]:
    """Ensure every retained commit has a configured ASV history branch.

    Keep configured branches, and add exact revision selectors for commits not on
    their first-parent histories. Missing Git objects fail before invoking ASV.
    """

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=repository, text=True).strip()

    selected = list(branches)
    reachable = set(git("rev-list", "--all").splitlines())
    covered: set[str] = set()
    for branch in selected:
        covered.update(git("rev-list", "--first-parent", branch).splitlines())
    for commit in commits:
        if (
            commit not in reachable
            or git("rev-parse", "--verify", f"{commit}^{{commit}}") != commit
        ):
            raise ValueError(f"retained revision unavailable: {commit}")
        if commit not in covered:
            selected.append(commit)
            covered.update(git("rev-list", "--first-parent", commit).splitlines())
    return selected
