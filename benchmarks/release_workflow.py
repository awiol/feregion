"""Repeatable benchmark population, report, preview, and publication workflow."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import html as html_markup
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .asv_suite.managed_paths import validate_path, validate_tree, write_text
from .history_projection import project_history_groups, report_branches
from .report_publication import stage_site

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_CAMPAIGN_ROOT = _PROJECT_ROOT / "benchmarks" / "campaigns"

# Refresh scopes are proportional to the release decision being supported.
# The default release scope runs only the bounded candidate gate. Broader evidence
# remains available explicitly rather than being coupled to every candidate label.
_REFRESH_SCOPES: dict[str, tuple[str, ...]] = {
    "release": ("release-compare.toml",),
    "integration": ("smoke.toml", "release-compare.toml"),
    "promotion": (
        "smoke.toml",
        "release-compare.toml",
        "head-full.toml",
        "dependency-matrix.toml",
        "python-supported.toml",
        "reference-comparison.toml",
    ),
}


def _evidence_snapshot() -> dict[str, object]:
    """Return a content identity for retained evidence used to rebuild a report.

    The digest covers relative paths and bytes from the raw ASV results and project
    state/run/environment sidecars. It intentionally excludes generated HTML.
    """

    roots = (
        _PROJECT_ROOT / ".asv" / "results",
        _PROJECT_ROOT / ".asv" / "feregion-state",
        _PROJECT_ROOT / ".asv" / "feregion-runs",
        _PROJECT_ROOT / ".asv" / "feregion-environments",
        _PROJECT_ROOT / ".asv" / "feregion-plans",
        _PROJECT_ROOT / ".asv" / "feregion-sessions",
    )
    digest = hashlib.sha256()
    count = 0
    for root in roots:
        validate_tree(root, root=_PROJECT_ROOT)
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"unsafe evidence path: {path}")
            if path.is_dir():
                continue
            if not path.is_file():
                raise ValueError(f"non-regular evidence path: {path}")
            relative = path.relative_to(_PROJECT_ROOT).as_posix().encode("utf-8")
            digest.update(len(relative).to_bytes(8, "big"))
            digest.update(relative)
            data = path.read_bytes()
            digest.update(len(data).to_bytes(8, "big"))
            digest.update(data)
            count += 1
    return {"file_count": count, "sha256": digest.hexdigest()}


def _record_report_rebuild(
    *,
    returncode: int,
    started_at: datetime,
    projection: dict[str, Any],
    source_evidence: dict[str, object],
    render_attempts: list[dict[str, object]],
) -> Path:
    """Retain one report-rebuild result when benchmark evidence exists.

    The record proves only the local ASV report-build action and resulting local HTML
    state. External publication remains a separate operation.
    """

    recorded_at = datetime.now(UTC)
    html_root = _PROJECT_ROOT / ".asv" / "html"
    validate_tree(html_root, root=_PROJECT_ROOT)
    html_files = (
        [item for item in html_root.rglob("*") if item.is_file()] if html_root.is_dir() else []
    )
    payload = {
        "schema_version": 1,
        "action": "asv-report-rebuild",
        "command": [
            sys.executable,
            "-m",
            "asv",
            "publish",
            "--no-pull",
            "--config",
            "<projection-config>",
        ],
        "projection": projection,
        "render_attempts": render_attempts,
        "started_at_utc": started_at.isoformat(),
        "recorded_at_utc": recorded_at.isoformat(),
        "returncode": returncode,
        "installed_new_report": returncode == 0,
        "source_evidence": source_evidence,
        "html_index_exists": (html_root / "index.html").is_file(),
        "html_file_count": len(html_files),
    }
    stamp = recorded_at.strftime("%Y%m%dT%H%M%S%fZ")
    path = _PROJECT_ROOT / ".asv" / "feregion-reports" / f"report-{stamp}.json"
    write_text(path, json.dumps(payload, indent=2, sort_keys=True) + "\n", root=_PROJECT_ROOT)
    return path


def _run(command: Sequence[str]) -> int:
    """Run one workflow command synchronously from the repository root."""

    completed = subprocess.run(list(command), cwd=_PROJECT_ROOT)
    return completed.returncode


def _campaign_command(
    subcommand: str,
    filename: str,
    *,
    repetitions: int | None = None,
    rounds: int | None = None,
    append_samples: bool = False,
    baseline: str | None = None,
    session_id: str | None = None,
) -> list[str]:
    """Build one campaign CLI command with optional measurement overrides."""

    command = [
        sys.executable,
        "-m",
        "benchmarks.campaign",
        subcommand,
        str(_CAMPAIGN_ROOT / filename),
    ]
    if filename == "release-compare.toml":
        if baseline is None:
            raise ValueError("release-compare requires an explicit baseline")
        command.extend(["--baseline", baseline])
    elif baseline is not None:
        raise ValueError(f"{filename} does not accept a release baseline")
    if session_id is not None and subcommand in {"run", "check", "report"}:
        command.extend(["--session", session_id])
    if subcommand == "run":
        if repetitions is not None:
            command.extend(["--repetitions", str(repetitions)])
        if rounds is not None:
            command.extend(["--rounds", str(rounds)])
        if append_samples:
            command.append("--append-samples")
    return command


def refresh(
    *,
    baseline: str,
    scope: str,
    repetitions: int | None,
    rounds: int | None,
    append_samples: bool,
    include_history: bool,
    include_diagnostics: bool,
) -> int:
    """Populate decision-relevant evidence, evaluate the gate, and rebuild the site.

    ``release`` is the bounded default. ``integration`` adds the smoke path, while
    ``promotion`` adds full-load, supported-Python, dependency, and reference evidence.
    Historical and diagnostic campaigns remain independent explicit additions.
    """

    if append_samples:
        raise ValueError(
            "refresh includes a qualifying release run; "
            "use campaign run --append-samples on a diagnostic campaign instead"
        )
    session_id = uuid.uuid4().hex
    check_status = 2
    try:
        campaigns = list(_REFRESH_SCOPES[scope])
    except KeyError as exc:
        raise ValueError(f"unknown refresh scope: {scope}") from exc
    if include_diagnostics:
        campaigns.append("diagnostics.toml")
    if include_history:
        campaigns.append("release-history.toml")
    for filename in campaigns:
        campaign_baseline = baseline if filename == "release-compare.toml" else None
        status = _run(
            _campaign_command(
                "plan",
                filename,
                baseline=campaign_baseline,
            )
        )
        if status != 0:
            return status
        status = _run(
            _campaign_command(
                "run",
                filename,
                repetitions=repetitions,
                rounds=rounds,
                append_samples=False,
                baseline=campaign_baseline,
                session_id=session_id if campaign_baseline is not None else None,
            )
        )
        if status != 0:
            return status

        if filename == "release-compare.toml":
            check_status = _run(
                _campaign_command("check", filename, baseline=baseline, session_id=session_id)
            )
            session_report_status = _run(
                _campaign_command("report", filename, baseline=baseline, session_id=session_id)
            )
            if session_report_status != 0:
                print(
                    f"Session report rebuild failed ({session_report_status}); "
                    f"release check status: {check_status}",
                    file=sys.stderr,
                )
                return check_status or session_report_status
            if check_status != 0:
                break

    report_status = build_report()
    if report_status != 0:
        print(
            f"Combined history report rebuild failed ({report_status}); "
            f"release check status: {check_status}",
            file=sys.stderr,
        )
        return check_status or report_status
    return check_status


@contextlib.contextmanager
def _report_projection() -> Iterator[tuple[list[Path], Path, dict[str, Any]]]:
    """Serialize report construction with managed measurement and use disposable inputs."""
    asv_root = _PROJECT_ROOT / ".asv"
    validate_path(asv_root, root=_PROJECT_ROOT, directory=True)
    # Reject an unsafe record namespace before rendering or replacing the site.
    validate_path(asv_root / "feregion-reports", root=_PROJECT_ROOT, directory=True)
    asv_root.mkdir(parents=True, exist_ok=True)
    lock = asv_root / "feregion-measurement.lock"
    validate_path(lock, root=_PROJECT_ROOT)
    try:
        with lock.open("x", encoding="utf-8") as stream:
            stream.write(f"pid={os.getpid()} report\n")
    except FileExistsError as exc:
        raise ValueError("managed benchmark measurement lock exists; inspect active owner") from exc
    try:
        _recover_report()
        with tempfile.TemporaryDirectory(prefix="history-projection-", dir=asv_root) as temporary:
            root = Path(temporary)
            projection = project_history_groups(_PROJECT_ROOT, root / "projection")
            template = json.loads((_PROJECT_ROOT / "asv.conf.json").read_text(encoding="utf-8"))
            validate_path(
                _PROJECT_ROOT / template.get("env_dir", ".asv/env"),
                root=_PROJECT_ROOT,
                directory=True,
            )
            with contextlib.ExitStack() as stack:
                configs = []
                for group in projection["groups"]:
                    config = dict(template)
                    config["branches"] = report_branches(
                        _PROJECT_ROOT, template["branches"], group["commits"]
                    )
                    config["results_dir"] = str(root / "projection" / group["results_dir"])
                    config["html_dir"] = str(root / "html" / group["html_dir"])
                    config["repo"] = str(_PROJECT_ROOT.resolve())
                    with tempfile.NamedTemporaryFile(
                        mode="w",
                        dir=_PROJECT_ROOT,
                        prefix=".asv-history-",
                        suffix=".json",
                        delete=False,
                        encoding="utf-8",
                    ) as stream:
                        config_path = Path(stream.name)
                        stack.callback(config_path.unlink, missing_ok=True)
                        json.dump(config, stream)
                    configs.append(config_path)
                yield configs, root / "html", projection
    finally:
        lock.unlink()


def _report_paths() -> tuple[Path, Path]:
    """Use a stable sibling backup outside all disposable report projections."""
    root = _PROJECT_ROOT / ".asv"
    target, backup = root / "html", root / "html-previous"
    for path in (target, backup):
        validate_tree(path, root=_PROJECT_ROOT)
    return target, backup


def _recover_report() -> None:
    """Recover an interrupted rename while holding the managed measurement lock.

    When both directories exist, installation already completed; the new index
    must exist before deleting the previous report. No power-loss durability or
    recovery from arbitrary external modification is promised.
    """
    target, backup = _report_paths()
    if not backup.exists():
        return
    if not target.exists():
        if not (backup / "index.html").is_file():
            raise ValueError(f"previous report has no index; inspect {backup}")
        backup.rename(target)
        return
    if not (target / "index.html").is_file():
        raise ValueError(f"report recovery ambiguous; preserve and inspect {target} and {backup}")
    shutil.rmtree(backup)


def _install_report(staged: Path) -> None:
    """Replace derived HTML without putting the last usable report in temporary storage.

    The caller holds the managed lock. A failed rollback leaves the stable backup
    intact for the next managed rebuild; an interruption after installation leaves
    the new report intact. Both paths are recoverable independently of staging cleanup.
    """
    validate_path(_PROJECT_ROOT / ".asv", root=_PROJECT_ROOT, directory=True)
    validate_tree(staged, root=_PROJECT_ROOT / ".asv")
    if not (staged / "index.html").is_file():
        raise ValueError("staged report has no HTML index")
    _recover_report()
    target, backup = _report_paths()
    try:
        if target.exists():
            target.rename(backup)
        staged.rename(target)
    except BaseException as exc:
        if not target.exists() and backup.exists():
            try:
                backup.rename(target)
            except BaseException as rollback_error:
                exc.add_note(f"report rollback failed; previous report retained at {backup}")
                exc.add_note(f"rollback error: {rollback_error}")
                print(f"Report recovery required: previous report at {backup}", file=sys.stderr)
        raise
    _recover_report()


def _write_group_index(html: Path, projection: dict[str, Any]) -> None:
    """Index independently rendered groups without rewriting their ASV-generated assets."""
    groups = projection["groups"]
    if len(groups) > 1:
        links = []
        for group in groups:
            label = html_markup.escape(", ".join(group["sources"]))
            group_id = group["id"]
            group_map = {
                "schema_version": projection["schema_version"],
                "report_only": True,
                "group": group,
                "results": [row for row in projection["results"] if row["group"] == group_id],
                "source_inventories": {
                    source: projection["source_inventories"][source] for source in group["sources"]
                },
                "excluded_sessions": projection["excluded_sessions"],
            }
            write_text(
                html / group_id / "feregion-history-sources.json",
                json.dumps(group_map, indent=2, sort_keys=True) + "\n",
                root=html,
            )
            links.append(
                f'<li><a href="{group_id}/index.html">{group_id}</a>: '
                f"{label} ({group['result_count']} result files)</li>"
            )
        landing = (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            "<title>feregion benchmark history</title></head><body>"
            "<h1>feregion benchmark history</h1>"
            "<p>Separate compatible catalog/machine groups. Measurements are not pooled.</p>"
            f"<ul>{''.join(links)}</ul>"
            '<p><a href="feregion-history-sources.json">Source inventory and exclusions</a></p>'
            "</body></html>"
        )
        write_text(html / "index.html", landing, root=html)
    write_text(
        html / "feregion-history-sources.json",
        json.dumps(projection, indent=2, sort_keys=True) + "\n",
        root=html,
    )


def _render_report(
    configs: list[Path],
    html: Path,
    projection: dict[str, Any],
    render_attempts: list[dict[str, object]],
) -> int:
    """Render every group and only then write the complete report's source index."""
    for config, group in zip(configs, projection["groups"], strict=True):
        status = _run(
            [sys.executable, "-m", "asv", "publish", "--no-pull", "--config", str(config)]
        )
        render_attempts.append({"group": group["id"], "returncode": status})
        if status != 0:
            print(f"ASV report group {group['id']} failed ({status})", file=sys.stderr)
            return status
        if not (html / group["html_dir"] / "index.html").is_file():
            raise ValueError(f"ASV reported success without an index for {group['id']}")
    validate_tree(html, root=_PROJECT_ROOT)
    _write_group_index(html, projection)
    return 0


def build_report() -> int:
    """Build a source-labelled history site without modifying retained evidence."""
    started_at = datetime.now(UTC)
    installing = False
    installed = False
    try:
        with _report_projection() as (configs, html, projection):
            source_evidence = _evidence_snapshot()
            render_attempts: list[dict[str, object]] = []
            status = _render_report(configs, html, projection, render_attempts)
            if source_evidence != _evidence_snapshot():
                raise ValueError("retained evidence changed during report construction")
            if status == 0:
                installing = True
                try:
                    _install_report(html)
                finally:
                    # A completed rename removes the staged directory even if cleanup fails.
                    installed = not html.exists()
            _record_report_rebuild(
                returncode=status,
                started_at=started_at,
                projection=projection,
                source_evidence=source_evidence,
                render_attempts=render_attempts,
            )
            return status
    except KeyboardInterrupt:
        if installed:
            print(
                "New report installed; interrupted before operation completed. "
                "Inspect backup and record.",
                file=sys.stderr,
            )
        elif installing:
            print(
                "Report installation interrupted; inspect installed site and backup.",
                file=sys.stderr,
            )
        raise
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        if installed:
            print(
                "New combined history report installed; "
                f"cleanup or rebuild record incomplete: {exc}. "
                "Inspect .asv/html and .asv/html-previous; retry managed report.",
                file=sys.stderr,
            )
        elif installing:
            print(
                f"Report installation incomplete; inspect installed site and backup: {exc}",
                file=sys.stderr,
            )
        else:
            print(f"Combined history report unavailable: {exc}", file=sys.stderr)
        return 2


def preview() -> int:
    """Serve the generated ASV site through ASV's local preview server."""

    return _run([sys.executable, "-m", "asv", "preview", "--config", "asv.conf.json"])


def stage_publication(*, push: bool) -> int:
    """Stage the complete rendered site locally, with an explicit optional push."""
    try:
        with _report_projection() as (configs, html, projection):
            source_evidence = _evidence_snapshot()
            status = _render_report(configs, html, projection, [])
            if source_evidence != _evidence_snapshot():
                raise ValueError("retained evidence changed during publication rendering")
            if status != 0:
                return status
            commit = stage_site(_PROJECT_ROOT, html)
            print(f"Staged publication commit: {commit}")
            if push:
                status = _run(["git", "push", "origin", "refs/heads/gh-pages:refs/heads/gh-pages"])
                if status == 0:
                    print("Git push accepted; public site deployment not verified")
                return status
            return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print(f"Combined history publication unavailable: {exc}", file=sys.stderr)
        return 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    refresh_parser = subparsers.add_parser("refresh")
    refresh_parser.add_argument(
        "--baseline",
        required=True,
        help="accepted prior candidate revision/commit for the routine release gate",
    )
    refresh_parser.add_argument(
        "--scope",
        choices=tuple(_REFRESH_SCOPES),
        default="release",
        help="evidence scope: bounded release gate, integration smoke, or promotion portfolio",
    )
    refresh_parser.add_argument("--repetitions", type=int)
    refresh_parser.add_argument("--rounds", type=int)
    refresh_parser.add_argument(
        "--append-samples",
        action="store_true",
        help="unsupported for refresh; use diagnostic campaign run --append-samples",
    )
    refresh_parser.add_argument(
        "--history",
        action="store_true",
        help="also rerun the maintained backward-compatible release-history campaign",
    )
    refresh_parser.add_argument(
        "--diagnostics",
        action="store_true",
        help="also run targeted diagnostic cases; not part of ordinary release evidence",
    )
    subparsers.add_parser("report")
    subparsers.add_parser("preview")
    publish_parser = subparsers.add_parser("publish")
    publish_parser.add_argument(
        "--push",
        action="store_true",
        help="allow pushing the updated gh-pages branch to origin",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the selected release benchmark workflow action."""

    args = _parser().parse_args(argv)
    if args.command == "refresh":
        if args.repetitions is not None and args.repetitions < 1:
            raise SystemExit("--repetitions must be at least 1")
        if args.rounds is not None and args.rounds < 1:
            raise SystemExit("--rounds must be at least 1")
        if args.append_samples:
            raise SystemExit(
                "refresh cannot append qualifying samples; use diagnostic campaign run"
            )
        return refresh(
            baseline=args.baseline,
            scope=args.scope,
            repetitions=args.repetitions,
            rounds=args.rounds,
            append_samples=args.append_samples,
            include_history=args.history,
            include_diagnostics=args.diagnostics,
        )
    if args.command == "report":
        return build_report()
    if args.command == "preview":
        return preview()
    return stage_publication(push=args.push)


if __name__ == "__main__":
    sys.exit(main())
