"""Create a machine-readable handoff of retained benchmark evidence."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from .asv_suite.managed_paths import is_redirect, validate_path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True, slots=True)
class EvidenceFile:
    """One source file selected for the benchmark evidence handoff."""

    source: Path
    archive_path: str
    family: str


def _sha256(path: Path) -> str:
    """Return the SHA-256 digest for one evidence file."""

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class EvidenceBundleError(RuntimeError):
    """Raised when retained evidence crosses the declared preservation boundary."""


def _validate_directory_chain(directory: Path, containment_root: Path) -> bool:
    """Validate one directory and every parent below the declared containment root.

    ``Path.is_dir()`` and ordinary path opening follow symbolic links in parent
    components. Evidence collection must instead fail when any component below
    ``containment_root`` is a symlink or a non-directory. ``False`` means the
    requested directory is simply absent; malformed existing paths raise.
    """

    try:
        relative = directory.relative_to(containment_root)
    except ValueError as exc:
        raise EvidenceBundleError(
            f"retained evidence path is outside the project boundary: {directory}"
        ) from exc

    current = containment_root
    try:
        root_stat = current.lstat()
    except FileNotFoundError:
        return False
    if is_redirect(root_stat):
        raise EvidenceBundleError(f"containment root must not be a symbolic link: {current}")
    if not stat.S_ISDIR(root_stat.st_mode):
        raise EvidenceBundleError(f"containment root is not a directory: {current}")

    for component in relative.parts:
        if component in {"", ".", ".."}:
            raise EvidenceBundleError(f"unsafe retained evidence path component: {directory}")
        current = current / component
        try:
            current_stat = current.lstat()
        except FileNotFoundError:
            return False
        if is_redirect(current_stat):
            raise EvidenceBundleError(
                f"symbolic-link directory is not valid retained evidence: {current}"
            )
        if not stat.S_ISDIR(current_stat.st_mode):
            raise EvidenceBundleError(f"evidence path is not a directory: {current}")
    return True


@contextlib.contextmanager
def _regular_stream(
    path: Path, *, containment_root: Path | None = None
) -> Iterator[tuple[BinaryIO, os.stat_result]]:
    """Open one evidence file without intentionally following a leaf symlink."""

    boundary = containment_root or path.parent
    if not _validate_directory_chain(path.parent, boundary):
        raise EvidenceBundleError(f"retained evidence path disappeared: {path}")
    leaf = path.lstat()
    if is_redirect(leaf) or not stat.S_ISREG(leaf.st_mode) or leaf.st_nlink != 1:
        raise EvidenceBundleError(f"unsafe retained evidence file: {path}")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise EvidenceBundleError(f"cannot open retained evidence file safely: {path}") from exc
    try:
        file_stat = os.fstat(descriptor)
        if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_nlink != 1:
            raise EvidenceBundleError(f"retained evidence path is not a regular file: {path}")
        with os.fdopen(descriptor, "rb") as stream:
            descriptor = -1
            yield stream, file_stat
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _regular_file(
    path: Path,
    archive_path: str,
    family: str,
    *,
    containment_root: Path | None = None,
) -> EvidenceFile:
    """Classify one retained path without dereferencing symbolic links."""

    boundary = containment_root or path.parent
    if not _validate_directory_chain(path.parent, boundary):
        raise EvidenceBundleError(f"retained evidence path disappeared: {path}")
    try:
        file_stat = path.lstat()
    except FileNotFoundError as exc:
        raise EvidenceBundleError(f"retained evidence path disappeared: {path}") from exc
    if is_redirect(file_stat):
        raise EvidenceBundleError(f"symbolic links are not valid retained evidence: {path}")
    if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_nlink != 1:
        raise EvidenceBundleError(f"retained evidence path is not a regular file: {path}")
    return EvidenceFile(path, archive_path, family)


def _files_under(
    root: Path,
    archive_root: str,
    family: str,
    *,
    containment_root: Path | None = None,
    include: Callable[[Path], bool] | None = None,
) -> list[EvidenceFile]:
    """Return non-symlink regular files below one retained-evidence root."""

    boundary = containment_root or root.parent
    if not _validate_directory_chain(root, boundary):
        return []
    files: list[EvidenceFile] = []

    def fail_walk(error: OSError) -> None:
        raise EvidenceBundleError(f"cannot enumerate retained evidence: {error}") from error

    for current, directory_names, file_names in os.walk(
        root, topdown=True, onerror=fail_walk, followlinks=False
    ):
        current_path = Path(current)
        for directory_name in tuple(directory_names):
            directory = current_path / directory_name
            directory_stat = directory.lstat()
            if is_redirect(directory_stat):
                raise EvidenceBundleError(
                    f"symbolic-link directory is not valid retained evidence: {directory}"
                )
            if not stat.S_ISDIR(directory_stat.st_mode):
                raise EvidenceBundleError(f"evidence path is not a directory: {directory}")
        for file_name in file_names:
            path = current_path / file_name
            relative = path.relative_to(root).as_posix()
            evidence_file = _regular_file(
                path,
                f"{archive_root}/{relative}",
                family,
                containment_root=boundary,
            )
            if include is None or include(Path(relative)):
                files.append(evidence_file)
    return sorted(files, key=lambda item: item.archive_path)


def _optional_file(
    path: Path,
    archive_path: str,
    family: str,
    *,
    containment_root: Path | None = None,
) -> list[EvidenceFile]:
    """Return one regular evidence item when the source path exists."""

    boundary = containment_root or path.parent
    if not _validate_directory_chain(path.parent, boundary):
        return []
    try:
        path.lstat()
    except FileNotFoundError:
        return []
    return [_regular_file(path, archive_path, family, containment_root=boundary)]


def _environment_metadata_files(root: Path, *, containment_root: Path) -> list[EvidenceFile]:
    """Select only ASV metadata, without walking unrelated virtualenv contents.

    Historical caches store metadata one directory below ``env``. Managed runner
    caches add a namespace level. Validate every selected directory and metadata
    file with the same no-follow rules as other retained evidence. Virtualenv
    executables and installed packages are not retained evidence.
    """

    if not _validate_directory_chain(root, containment_root):
        return []

    def directories(parent: Path) -> Iterator[Path]:
        for child in sorted(parent.iterdir()):
            info = child.lstat()
            mode = info.st_mode
            if is_redirect(info):
                raise EvidenceBundleError(
                    f"symbolic-link directory is not valid retained evidence: {child}"
                )
            if stat.S_ISDIR(mode):
                yield child
            elif not stat.S_ISREG(mode):
                raise EvidenceBundleError(f"invalid environment metadata path: {child}")

    files: list[EvidenceFile] = []
    for child in directories(root):
        environments = directories(child) if child.name.startswith("runner-") else (child,)
        for environment in environments:
            metadata = environment / "asv-env-info.json"
            relative = metadata.relative_to(root).as_posix()
            files.extend(
                _optional_file(
                    metadata,
                    f"asv/environment-metadata/{relative}",
                    "asv-environment-metadata",
                    containment_root=containment_root,
                )
            )
    return sorted(files, key=lambda item: item.archive_path)


def _regular_file_identity(path: Path, *, containment_root: Path | None = None) -> tuple[int, str]:
    """Return byte count and SHA-256 from one safely opened regular file."""

    digest = hashlib.sha256()
    count = 0
    with _regular_stream(path, containment_root=containment_root) as (stream, _):
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            count += len(chunk)
            digest.update(chunk)
    return count, digest.hexdigest()


def _git_output(args: Sequence[str]) -> str | None:
    """Return one Git query result, or ``None`` outside a usable checkout."""

    completed = subprocess.run(
        ["git", *args],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.stdout.strip() if completed.returncode == 0 else None


def collect_evidence_files() -> list[EvidenceFile]:
    """Collect raw, normalized, predecessor, and configuration evidence files."""

    files: list[EvidenceFile] = []
    files.extend(
        _files_under(
            PROJECT_ROOT / ".asv" / "feregion-sessions",
            "asv/feregion-sessions",
            "asv-sessions",
            containment_root=PROJECT_ROOT,
        )
    )
    files.extend(
        _files_under(
            PROJECT_ROOT / ".asv" / "feregion-session-reports",
            "asv/feregion-session-reports",
            "asv-session-report-provenance",
            containment_root=PROJECT_ROOT,
            include=lambda path: path.name == "source-session.json",
        )
    )
    files.extend(
        _files_under(
            PROJECT_ROOT / ".asv" / "results",
            "asv/results",
            "asv-results",
            containment_root=PROJECT_ROOT,
        )
    )
    files.extend(
        _files_under(
            PROJECT_ROOT / ".asv" / "feregion-state",
            "asv/feregion-state",
            "asv-state",
            containment_root=PROJECT_ROOT,
        )
    )
    files.extend(
        _files_under(
            PROJECT_ROOT / ".asv" / "feregion-runs",
            "asv/feregion-runs",
            "asv-runs",
            containment_root=PROJECT_ROOT,
        )
    )
    files.extend(
        _files_under(
            PROJECT_ROOT / ".asv" / "feregion-plans",
            "asv/feregion-plans",
            "asv-plans",
            containment_root=PROJECT_ROOT,
        )
    )
    files.extend(
        _files_under(
            PROJECT_ROOT / ".asv" / "feregion-environments",
            "asv/feregion-environments",
            "asv-environments",
            containment_root=PROJECT_ROOT,
        )
    )
    files.extend(
        _files_under(
            PROJECT_ROOT / ".asv" / "feregion-reports",
            "asv/feregion-reports",
            "asv-reports",
            containment_root=PROJECT_ROOT,
        )
    )

    files.extend(
        _environment_metadata_files(PROJECT_ROOT / ".asv" / "env", containment_root=PROJECT_ROOT)
    )

    normalized_root = PROJECT_ROOT / "dist" / "benchmarks"
    files.extend(
        _files_under(
            normalized_root,
            "normalized",
            "normalized-evidence",
            containment_root=PROJECT_ROOT,
            include=lambda relative: len(relative.parts) == 1 and relative.suffix == ".json",
        )
    )
    files.extend(
        _files_under(
            PROJECT_ROOT / ".tox" / "benchmark-results",
            "predecessor/tox-benchmark-results",
            "predecessor-tox",
            containment_root=PROJECT_ROOT,
        )
    )
    for path in sorted(PROJECT_ROOT.iterdir()):
        if not path.match("benchmark*.json"):
            continue
        files.append(
            _regular_file(
                path,
                f"predecessor/{path.name}",
                "predecessor-json",
                containment_root=PROJECT_ROOT,
            )
        )

    files.extend(
        _optional_file(
            PROJECT_ROOT / "asv.conf.json",
            "config/asv.conf.json",
            "config",
            containment_root=PROJECT_ROOT,
        )
    )
    files.extend(
        _files_under(
            PROJECT_ROOT / "benchmarks" / "campaigns",
            "config/campaigns",
            "config",
            containment_root=PROJECT_ROOT,
        )
    )
    files.extend(
        _files_under(
            PROJECT_ROOT / "benchmarks" / "constraints",
            "config/constraints",
            "config",
            containment_root=PROJECT_ROOT,
        )
    )
    files.extend(
        _optional_file(
            PROJECT_ROOT / "pyproject.toml",
            "config/pyproject.toml",
            "config",
            containment_root=PROJECT_ROOT,
        )
    )
    files.extend(
        _optional_file(
            PROJECT_ROOT / "uv.lock",
            "config/uv.lock",
            "config",
            containment_root=PROJECT_ROOT,
        )
    )

    by_archive_path: dict[str, EvidenceFile] = {}
    for item in files:
        by_archive_path[item.archive_path] = item
    return [by_archive_path[key] for key in sorted(by_archive_path)]


def _project_version() -> str | None:
    """Return the package version from project metadata when available."""

    path = PROJECT_ROOT / "pyproject.toml"
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    with _regular_stream(path, containment_root=PROJECT_ROOT) as (stream, _):
        return str(tomllib.load(stream)["project"]["version"])


def build_manifest(
    files: Iterable[EvidenceFile],
    *,
    inventory: Sequence[dict[str, object]] | None = None,
) -> dict[str, object]:
    """Build the machine-readable manifest for one handoff archive."""

    selected = list(files)
    if inventory is None:
        inventory = []
        for item in selected:
            size, digest = _regular_file_identity(item.source, containment_root=PROJECT_ROOT)
            inventory.append(
                {
                    "path": item.archive_path,
                    "family": item.family,
                    "size": size,
                    "sha256": digest,
                }
            )
    else:
        inventory = list(inventory)
        if [item.archive_path for item in selected] != [str(item["path"]) for item in inventory]:
            raise EvidenceBundleError("manifest inventory does not match selected evidence files")

    families: dict[str, int] = {}
    for item in selected:
        families[item.family] = families.get(item.family, 0) + 1

    expected = (
        "asv-results",
        "asv-sessions",
        "asv-state",
        "asv-runs",
        "asv-plans",
        "asv-environments",
        "asv-reports",
        "normalized-evidence",
        "predecessor-json",
        "predecessor-tox",
    )
    return {
        "schema_version": 1,
        "artifact": "feregion-benchmark-evidence-handoff",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "project_version": _project_version(),
        "git": {
            "head": _git_output(["rev-parse", "HEAD"]),
            "status_porcelain": _git_output(["status", "--porcelain"]),
            "tags": _git_output(["show-ref", "--tags"]),
        },
        "families": {
            name: {"present": families.get(name, 0) > 0, "file_count": families.get(name, 0)}
            for name in expected
        },
        "derived_html_included": False,
        "inventory": inventory,
    }


def _archive_evidence_file(archive: zipfile.ZipFile, item: EvidenceFile) -> dict[str, object]:
    """Archive one file while hashing the exact byte stream written to the ZIP."""

    digest = hashlib.sha256()
    size = 0
    with (
        _regular_stream(item.source, containment_root=PROJECT_ROOT) as (source, _),
        archive.open(item.archive_path, "w", force_zip64=True) as target,
    ):
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            target.write(chunk)
            digest.update(chunk)
            size += len(chunk)
    return {
        "path": item.archive_path,
        "family": item.family,
        "size": size,
        "sha256": digest.hexdigest(),
    }


def _verify_session_members(
    archive: zipfile.ZipFile, inventory: Sequence[dict[str, object]]
) -> None:
    """Reconcile archived terminal payload hashes with each session's own inventory.

    Export preserves failed and unconfirmed sessions too; it never grants
    eligibility. A damaged terminal inventory requires explicit operator action,
    not a silently incomplete successful preservation archive.
    """
    sessions = PROJECT_ROOT / ".asv" / "feregion-sessions"
    if not _validate_directory_chain(sessions, PROJECT_ROOT):
        return
    hashes = {str(item["path"]): item["sha256"] for item in inventory}
    for root in sorted(sessions.iterdir()):
        prefix = f"asv/feregion-sessions/{root.name}/"
        manifest_name = prefix + "session.json"
        if manifest_name not in hashes:
            raise EvidenceBundleError(f"missing session manifest in export: {root}")
        try:
            payload = json.loads(archive.read(manifest_name))
            state = payload["state"]
            if state in {"sealed", "failed"}:
                actual = {
                    name.removeprefix(prefix): digest
                    for name, digest in hashes.items()
                    if name.startswith(prefix)
                    and name not in {manifest_name, prefix + "success.json"}
                }
                if payload["files"] != actual:
                    raise EvidenceBundleError(f"session payload inventory mismatch: {root}")
            elif state != "started":
                raise EvidenceBundleError(f"unknown session state in export: {root}")
        except (KeyError, TypeError, ValueError) as exc:
            raise EvidenceBundleError(f"invalid session manifest in export: {root}") from exc


def default_output_path() -> Path:
    """Return a timestamped default handoff path below ``dist/benchmarks``."""

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    version = _project_version() or "unknown"
    filename = f"feregion-{version}-benchmark-evidence-{stamp}.zip"
    return PROJECT_ROOT / "dist" / "benchmarks" / filename


def create_bundle(output: Path) -> tuple[Path, dict[str, object]]:
    """Create one ZIP handoff and return its path and manifest."""

    output = validate_path(output)
    # An export is a new derived artifact, not permission to overwrite a source.
    files = collect_evidence_files()
    if output.is_relative_to(PROJECT_ROOT / ".asv") or any(
        item.source.absolute() == output for item in files
    ):
        raise EvidenceBundleError("export destination overlaps retained benchmark evidence")
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output.name}.", suffix=".tmp", dir=output.parent
    )
    os.close(descriptor)
    temporary: Path | None = Path(temporary_name)
    try:
        with zipfile.ZipFile(
            temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
        ) as archive:
            inventory: list[dict[str, object]] = []
            for item in files:
                inventory.append(_archive_evidence_file(archive, item))
            manifest = build_manifest(files, inventory=inventory)
            archive.writestr(
                "benchmark-evidence-manifest.json",
                json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            )
        # Read back the archived manifest bytes, not a later filesystem read.
        with zipfile.ZipFile(temporary) as archive:
            _verify_session_members(archive, inventory)
        validate_path(output)
        os.replace(temporary, output)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return output, manifest


def _parser() -> argparse.ArgumentParser:
    """Build the human-operator command-line parser."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        help="ZIP path; defaults to a timestamped file under dist/benchmarks",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Create the evidence handoff and print a compact machine-readable result."""

    parser = _parser()
    args = parser.parse_args(argv)
    try:
        output, manifest = create_bundle(args.output or default_output_path())
    except (EvidenceBundleError, OSError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")
    payload = {
        "output": str(output),
        "sha256": _sha256(output),
        "families": manifest["families"],
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
