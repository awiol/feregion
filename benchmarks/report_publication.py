"""Stage an already-rendered history site without changing the source checkout.

This boundary replaces the native ASV gh-pages command, which would render a
single catalog again and lose the grouped index. It never contacts a remote.
"""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import tempfile
from pathlib import Path

from .asv_suite.managed_paths import atomic_write, validate_tree

_REF = "refs/heads/gh-pages"


def stage_site(repository: Path, site: Path) -> str:
    """Commit the exact complete site to the local publication branch.

    Use a private Git index, retain the previous branch tip as parent, and update
    the reference only if it still has the observed value. Refuse a checked-out
    publication branch or transformed/missing files. The caller serializes managed
    writers; concurrent external Git/worktree changes are not supported. A failed
    stage may leave unreferenced Git objects, but not a partial branch update.
    """

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=repository, text=True).strip()

    if f"branch {_REF}" in git("worktree", "list", "--porcelain").splitlines():
        raise ValueError("publication branch is checked out; use a separate source worktree")
    symbolic = subprocess.run(
        ["git", "symbolic-ref", "--quiet", _REF],
        cwd=repository,
        capture_output=True,
        check=False,
    )
    if symbolic.returncode == 0:
        raise ValueError("publication ref must not be symbolic")
    if symbolic.returncode != 1:
        symbolic.check_returncode()
    lookup = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", _REF],
        cwd=repository,
        capture_output=True,
        text=True,
        check=False,
    )
    if lookup.returncode not in (0, 1):
        lookup.check_returncode()
    previous = lookup.stdout.strip() if lookup.returncode == 0 else None
    if previous is not None and git("cat-file", "-t", previous) != "commit":
        raise ValueError("publication ref must identify a commit")
    validate_tree(site)
    if not (site / "index.html").is_file():
        raise ValueError("publication site has no safe HTML index")
    marker = site / ".nojekyll"
    if marker.is_symlink() or (marker.exists() and not marker.is_file()):
        raise ValueError("unsafe publication marker")
    atomic_write(marker, b"\n", root=site)
    algorithm = git("rev-parse", "--show-object-format")
    expected = {}
    for path in sorted(site.rglob("*")):
        if path.is_symlink() or path.name == ".git":
            raise ValueError(f"unsafe publication path: {path}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError(f"non-regular publication file: {path}")
        data = path.read_bytes()
        header = f"blob {len(data)}\0".encode("ascii")
        digest = hashlib.new(algorithm, header + data, usedforsecurity=False).hexdigest()
        mode = b"100755" if path.stat().st_mode & stat.S_IXUSR else b"100644"
        expected[os.fsencode(path.relative_to(site).as_posix())] = (mode, digest.encode("ascii"))
    git_dir = git("rev-parse", "--absolute-git-dir")
    with tempfile.TemporaryDirectory(prefix="publication-index-", dir=site.parent) as temporary:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(temporary) / "index")}
        command = [
            "git",
            f"--git-dir={git_dir}",
            f"--work-tree={site.resolve()}",
            "-c",
            "core.autocrlf=false",
            "-c",
            "core.filemode=true",
        ]
        subprocess.run([*command, "read-tree", "--empty"], cwd=site, env=env, check=True)
        subprocess.run([*command, "add", "-f", "-A", "--", "."], cwd=site, env=env, check=True)
        tree = subprocess.check_output(
            [*command, "write-tree"], cwd=site, env=env, text=True
        ).strip()
    entries = subprocess.check_output(["git", "ls-tree", "-rz", tree], cwd=repository)
    actual = {}
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        metadata, filename = entry.split(b"\t", 1)
        mode, kind, digest = metadata.split()
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise ValueError(f"unexpected publication tree entry: {filename!r}")
        actual[filename] = (mode, digest)
    if actual != expected:
        raise ValueError("publication tree differs from rendered site; inspect Git filters")
    if previous is not None and git("rev-parse", f"{previous}^{{tree}}") == tree:
        git("update-ref", "--no-deref", _REF, previous, previous)
        return previous
    parents = ["-p", previous] if previous is not None else []
    commit = git("commit-tree", tree, *parents, "-m", "Update feregion benchmark history")
    git("update-ref", "--no-deref", _REF, commit, previous or "0" * len(tree))
    return commit
