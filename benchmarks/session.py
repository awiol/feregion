"""Invocation-owned release evidence and its sealed inventory.

A schema-2 seal requires a separate terminal-success receipt. This detects
managed-writer corruption, not a hostile writer able to rewrite both records.
Legacy seals remain diagnostic; they cannot authorize release comparison.
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from pathlib import Path
from typing import Any

from .asv_suite.managed_paths import validate_path, validate_tree, write_text


def session_root(repository: Path, session_id: str) -> Path:
    """Resolve an opaque session identifier beneath the repository evidence root."""
    if not re.fullmatch(r"[0-9a-f]{32}", session_id):
        raise ValueError("session must be a 32-character lowercase hexadecimal identifier")
    root = repository.resolve() / ".asv" / "feregion-sessions" / session_id
    validate_path(root, root=repository.resolve(), directory=True)
    return root


def _require_session_root(root: Path) -> Path:
    """Require the session directory shape at terminal and initial write boundaries."""
    root = root.absolute()
    if root.parent.name != "feregion-sessions" or root.parent.parent.name != ".asv":
        raise ValueError(f"unsafe evidence path (invalid session root): {root}")
    canonical = session_root(root.parents[2], root.name)
    if root != canonical:
        raise ValueError(f"unsafe evidence path (invalid session root): {root}")
    return canonical


def _inventory(root: Path, *, session_payload: bool = False) -> dict[str, str]:
    """Hash all session payloads, rejecting symbolic links and special files."""
    validate_tree(root)
    files = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"symbolic link in session: {path}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError(f"non-regular session file: {path}")
        relative = path.relative_to(root).as_posix()
        if not session_payload or relative not in {"session.json", "success.json"}:
            files[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def _write(root: Path, payload: dict[str, Any]) -> None:
    write_text(root / "session.json", json.dumps(payload, indent=2, sort_keys=True) + "\n")


def begin(root: Path, *, campaign_id: str, commits: list[str]) -> None:
    """Create a never-reused session before invoking the measurement subprocess."""
    validate_campaign_id(campaign_id)
    _validate_commits(commits)
    root = _require_session_root(root)
    root.parent.mkdir(parents=True, exist_ok=True)
    if root.exists():
        raise FileExistsError(f"session already exists: {root}")
    # Build the first record outside the canonical discovery namespace. Under
    # the managed writer lock, the final directory rename publishes it at once.
    with tempfile.TemporaryDirectory(
        prefix="feregion-session-init-", dir=root.parent.parent
    ) as staging:
        initial = Path(staging) / root.name
        initial.mkdir()
        _write(
            initial,
            {
                "schema_version": 2,
                "session_id": root.name,
                "campaign_id": campaign_id,
                "commits": commits,
                "state": "started",
            },
        )
        _require_session_root(root)
        if root.exists():
            raise FileExistsError(f"session already exists: {root}")
        initial.rename(root)


def finish(root: Path, *, successful: bool) -> None:
    """Record terminal state and commit a separate receipt only on success.

    An interruption between the two renames leaves an unconfirmed terminal state.
    It cannot qualify and must not be re-sealed retrospectively.
    """
    root = _require_session_root(root)
    validate_path(root / "session.json")
    validate_path(root / "success.json")
    if (root / "success.json").exists():
        raise ValueError("session already has a terminal-success receipt")
    payload = json.loads((root / "session.json").read_text(encoding="utf-8"))
    if payload["state"] != "started":
        raise ValueError("session has already terminated")
    payload.update(
        state="sealed" if successful else "failed", files=_inventory(root, session_payload=True)
    )
    _write(root, payload)
    if successful:
        # Written only on successful completion; a missing or partial receipt fails closed.
        receipt = {
            "schema_version": 1,
            "manifest_sha256": hashlib.sha256((root / "session.json").read_bytes()).hexdigest(),
        }
        write_text(root / "success.json", json.dumps(receipt, sort_keys=True) + "\n")


def _validate_commits(commits: list[str]) -> None:
    """Require a nonempty ordered list of distinct full revision identities."""
    if (
        not isinstance(commits, list)
        or not commits
        or any(
            not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit)
            for commit in commits
        )
        or len(set(commits)) != len(commits)
    ):
        raise ValueError("invalid intended session revisions")


def validate_campaign_id(value: str) -> None:
    """Reject ambiguous or nonportable evidence directory names without sanitizing."""
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", value)
        or len(value) > 80
        or re.fullmatch(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])", value.split(".")[0])
    ):
        raise ValueError(
            "invalid campaign identifier: use portable lowercase alphanumeric components"
        )


def verify(root: Path, *, campaign_id: str, commits: list[str], diagnostic: bool = False) -> None:
    """Require exact selected identities and an unchanged sealed session inventory."""
    try:
        root = _require_session_root(root)
        validate_path(root / "session.json")
        payload = json.loads((root / "session.json").read_text(encoding="utf-8"))
        schema = payload["schema_version"]
        if type(schema) is not int:
            raise ValueError("invalid session schema")
        _validate_commits(commits)
        validate_campaign_id(campaign_id)
        if (
            (schema != 2 and not (diagnostic and schema == 1))
            or payload["state"] != "sealed"
            or payload["session_id"] != root.name
            or payload["campaign_id"] != campaign_id
            or payload["commits"] != commits
            or payload["files"] != _inventory(root, session_payload=True)
        ):
            raise ValueError("session is not sealed, has different identities, or was changed")
        receipt_path = root / "success.json"
        if schema == 1 and receipt_path.exists():
            raise ValueError("legacy session has unexpected terminal-success receipt")
        if schema == 2:
            if receipt_path.is_symlink() or not receipt_path.is_file():
                raise ValueError("session is not sealed: missing terminal-success receipt")
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            if receipt != {
                "schema_version": 1,
                "manifest_sha256": hashlib.sha256((root / "session.json").read_bytes()).hexdigest(),
            }:
                raise ValueError("session terminal-success manifest changed")
        for path in (root / "results").glob("*/*.json"):
            if path.name == "machine.json":
                continue
            result = json.loads(path.read_text(encoding="utf-8"))
            if result.get("commit_hash") not in commits:
                raise ValueError(f"result revision not declared by session: {path}")
    except (OSError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"cannot verify retained session: {exc}") from exc
