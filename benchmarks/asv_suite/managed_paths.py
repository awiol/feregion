"""Managed benchmark path checks and atomic record writes.

The operator selects a trusted repository or explicit output root. Below it,
reject existing links and incompatible file types before use. Managed writers
are serialized by the campaign lock; hostile concurrent replacement and
power-loss durability are outside this contract. This module lives inside the
ASV benchmark directory so isolated ASV workers can import it too.
"""

from __future__ import annotations

import os
import stat
import uuid
from pathlib import Path


def is_redirect(info: os.stat_result) -> bool:
    """Reject symbolic links and Windows reparse points without following them."""
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def validate_path(path: Path, *, root: Path | None = None, directory: bool = False) -> Path:
    """Check lexical containment, existing parents and the expected leaf type.

    Missing components are permitted. Never resolve a candidate path before
    checking it: resolution would erase evidence of a redirected component.
    An explicit root is trusted by the caller, but must itself be a directory
    (or absent) and not a link. Without one, inspect from the filesystem anchor.
    """
    path = path.absolute()
    boundary = root.absolute() if root is not None else Path(path.anchor)
    try:
        relative = path.relative_to(boundary)
    except ValueError as exc:
        raise ValueError(f"unsafe evidence path outside boundary: {path}") from exc
    if ".." in boundary.parts or ".." in relative.parts:
        raise ValueError(f"unsafe evidence path component: {path}")
    current = boundary
    for part in (None, *relative.parts):
        if part is not None:
            current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            break
        if is_redirect(info):
            raise ValueError(f"unsafe evidence path (symbolic link or reparse point): {current}")
        is_directory = current != path or directory
        if is_directory and not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"unsafe evidence path (expected directory): {current}")
        if not is_directory and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise ValueError(f"unsafe evidence path (expected single-link regular file): {current}")
    return path


def validate_tree(path: Path, *, root: Path | None = None) -> None:
    """Reject links and special files in a tree delegated to a native writer.

    Do not apply this to a virtual environment: interpreter symlinks are normal
    there. The cache location is checked separately and its contents are trusted.
    """
    path = validate_path(path, root=root, directory=True)
    if not path.exists():
        return

    def raise_walk_error(error: OSError) -> None:
        raise error

    for current, dirs, files in os.walk(path, onerror=raise_walk_error, followlinks=False):
        for name in dirs:
            validate_path(Path(current) / name, root=path, directory=True)
        for name in files:
            validate_path(Path(current) / name, root=path)


_RESERVED_COMPONENTS = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"{prefix}{digit}" for prefix in ("COM", "LPT") for digit in "0123456789¹²³"}
)


def component(value: str) -> str:
    """Check a dynamic single filename component before joining it to a root."""
    if (
        not value
        or value in {".", ".."}
        or any(char in value for char in '/\\:\x00<>"|?*')
        or any(ord(char) < 32 for char in value)
        or value.endswith((" ", "."))
        or value.split(".")[0].upper() in _RESERVED_COMPONENTS
    ):
        raise ValueError(f"unsafe evidence path component: {value!r}")
    return value


def atomic_write(path: Path, data: bytes, *, root: Path | None = None) -> None:
    """Replace one validated regular file using an exclusively created sibling.

    No predictable temporary filename is opened or removed. A failure before
    replacement preserves the previous contents. Only our own temporary is
    cleaned up; interruption after replacement may leave the new record.
    New files use ordinary umask-controlled permissions. No power-loss durability
    is claimed.
    """
    path = validate_path(path, root=root)
    path.parent.mkdir(parents=True, exist_ok=True)
    validate_path(path, root=root)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    descriptor = os.open(temporary, flags, 0o666)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = -1
            stream.write(data)
        # Preserve existing ordinary permission bits (not set-ID bits).
        if path.exists():
            temporary.chmod(stat.S_IMODE(path.stat().st_mode) & 0o777)
        validate_path(path, root=root)
        temporary.replace(path)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        temporary.unlink(missing_ok=True)


def write_text(path: Path, text: str, *, root: Path | None = None) -> None:
    """Write UTF-8 evidence through the shared contained replacement boundary."""
    atomic_write(path, text.encode("utf-8"), root=root)


def measurement_root(repository: Path, selected: Path | None = None) -> Path:
    """Accept only shared history or one canonical invocation-owned session."""
    repository = repository.resolve()
    asv = validate_path(repository / ".asv", root=repository, directory=True)
    path = validate_path(selected or asv, root=asv, directory=True)
    parts = path.relative_to(asv).parts
    if parts and (
        len(parts) != 2
        or parts[0] != "feregion-sessions"
        or len(parts[1]) != 32
        or any(char not in "0123456789abcdef" for char in parts[1])
    ):
        raise ValueError(f"unsafe evidence path (invalid measurement root): {path}")
    return path


def worker_evidence_root(conf_dir: str) -> Path:
    """Check the managed worker override under the ASV configuration repository."""
    override = os.environ.get("FEREGION_BENCHMARK_EVIDENCE_ROOT")
    return measurement_root(Path(conf_dir), Path(override) if override else None)


def write_diagnostic_output(
    path: Path, text: str, *, repository: Path, inputs: tuple[Path, ...] = ()
) -> None:
    """Write an explicitly selected diagnostic outside managed ASV authority.

    External ordinary output files and predecessor tox result files remain
    supported. A diagnostic output cannot replace a raw or sealed ASV artifact
    or a selected comparison input (including aliases).
    """
    destination = validate_path(path)
    if destination.is_relative_to(repository.resolve() / ".asv"):
        raise ValueError("diagnostic output must be outside retained ASV evidence")
    for source in inputs:
        # Resolve only the read source; the destination has already been checked
        # in its original spelling. samefile also detects filesystem aliases.
        if destination.resolve() == source.resolve() or (
            destination.exists() and destination.samefile(source)
        ):
            raise ValueError(f"diagnostic output overlaps selected input: {source}")
    write_text(destination, text)
