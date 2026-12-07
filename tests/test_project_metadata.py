"""Repository metadata synchronization contracts."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import feregion

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOCS = PROJECT_ROOT / "docs"


def _pyproject() -> dict:
    """Load project metadata from the repository authority file."""

    with (PROJECT_ROOT / "pyproject.toml").open("rb") as stream:
        return tomllib.load(stream)


def _requirements_for_group(data: dict, name: str) -> list[str]:
    """Flatten one dependency group, including explicit group references."""

    result: list[str] = []
    for item in data["dependency-groups"][name]:
        if isinstance(item, str):
            result.append(item)
        else:
            result.extend(_requirements_for_group(data, item["include-group"]))
    return result


def test_runtime_version_matches_project_metadata() -> None:
    """The importable package version must match the build metadata version."""

    assert feregion.__version__ == _pyproject()["project"]["version"]


def test_prerelease_maturity_metadata_is_consistent() -> None:
    """Prerelease version, package classifier, and maintained maturity status must agree."""

    data = _pyproject()
    version = data["project"]["version"]
    match = re.fullmatch(r"\d+\.\d+\.\d+(a|b|rc)(\d+)", version)
    assert match is not None, "update maturity synchronization for a new release stage"

    stage = {"a": "alpha", "b": "beta", "rc": "release-candidate"}[match.group(1)]
    classifier = {
        "alpha": "Development Status :: 3 - Alpha",
        "beta": "Development Status :: 4 - Beta",
        "release-candidate": "Development Status :: 4 - Beta",
    }[stage]
    classifiers = data["project"]["classifiers"]
    development_classifiers = [
        item for item in classifiers if item.startswith("Development Status ::")
    ]
    assert development_classifiers == [classifier]

    quality = (DOCS / "feregion-quality-assurance.md").read_text(encoding="utf-8")
    traceability = (DOCS / "feregion-verification-traceability.md").read_text(encoding="utf-8")
    assert f"| Status | Current {stage} quality contract |" in quality
    assert f"| Status | Current {stage} traceability |" in traceability


def test_compatibility_test_extra_matches_test_dependency_group() -> None:
    """The retained ``test`` extra must not drift from the authoritative uv test group."""

    data = _pyproject()
    assert data["project"]["optional-dependencies"]["test"] == _requirements_for_group(data, "test")


def test_compatibility_benchmark_extra_matches_benchmark_dependency_group() -> None:
    """The retained benchmark extra must match the authoritative uv benchmark group."""

    data = _pyproject()
    assert data["project"]["optional-dependencies"]["benchmark"] == _requirements_for_group(
        data, "benchmark"
    )


def test_compatibility_dev_extra_covers_all_development_groups() -> None:
    """The broad legacy ``dev`` extra must cover test, lint, matrix, and benchmark tools."""

    data = _pyproject()
    expected = {
        *_requirements_for_group(data, "test"),
        *_requirements_for_group(data, "lint"),
        *_requirements_for_group(data, "matrix"),
        *_requirements_for_group(data, "benchmark"),
    }
    assert set(data["project"]["optional-dependencies"]["dev"]) == expected


def test_current_contract_documents_use_stable_names_and_are_traceable() -> None:
    """Maintained contracts use stable Git-tracked paths and map every requirement."""

    expected = {
        "feregion-requirements.md",
        "feregion-engineering-requirements.md",
        "feregion-repository-delivery-requirements.md",
        "feregion-design.md",
        "feregion-quality-assurance.md",
        "feregion-decisions.md",
        "feregion-verification-traceability.md",
    }
    contract_files = {path.name for path in DOCS.glob("feregion-*.md")}
    assert expected <= contract_files
    assert not list(DOCS.glob("feregion-*-v*.md"))

    trace_text = (DOCS / "feregion-verification-traceability.md").read_text(encoding="utf-8")
    requirement_id_list: list[str] = []
    for name in (
        "feregion-requirements.md",
        "feregion-engineering-requirements.md",
        "feregion-repository-delivery-requirements.md",
    ):
        requirement_id_list.extend(
            re.findall(r"\bREQ-[A-Z]+-\d{3}\b", (DOCS / name).read_text(encoding="utf-8"))
        )
    requirement_ids = set(requirement_id_list)
    assert requirement_ids
    assert len(requirement_id_list) == len(requirement_ids)
    assert all(trace_text.count(f"`{requirement_id}`") == 1 for requirement_id in requirement_ids)


def test_cumulative_whats_new_covers_release_history() -> None:
    """The stable user guide must cover every changelog minor line and exact release."""

    relative = "docs/whats-new.md"
    guide = PROJECT_ROOT / relative
    assert guide.is_file()
    assert relative in (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")

    text = guide.read_text(encoding="utf-8")
    changelog = (PROJECT_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    versions = re.findall(r"^## (\d+\.\d+\.\S+) — ", changelog, flags=re.MULTILINE)
    assert versions

    expected_minors = {".".join(version.split(".")[:2]) for version in versions}
    chapters = re.findall(r"^## (\d+\.\d+) — ", text, flags=re.MULTILINE)
    expected_order = sorted(
        expected_minors, key=lambda value: tuple(map(int, value.split("."))), reverse=True
    )
    assert chapters == expected_order
    assert len(chapters) == len(set(chapters))

    for version in versions:
        assert text.count(f"### {version} — ") == 1

    current_version = _pyproject()["project"]["version"]
    current_minor = ".".join(current_version.split(".")[:2])
    assert f"### {current_version} — " in text
    assert f"The current minor line is `{current_minor}`." in text
    assert "REQ-REPO-012" in (DOCS / "feregion-repository-delivery-requirements.md").read_text(
        encoding="utf-8"
    )


def test_task_oriented_user_guide_exposes_current_usage_contract() -> None:
    """The stable user guide must keep current interface, nuance, and evidence guidance visible.

    This regression protects the information architecture adopted for the 0.6 beta: the
    README is the quick start, while ``docs/user-guide.md`` is the stable task-oriented
    source for choosing an interface and understanding important behavioral/performance
    boundaries. It deliberately checks semantic anchors rather than exact prose so the
    guide can evolve without turning wording into an accidental contract.
    """

    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    relative = "docs/user-guide.md"
    assert relative in readme

    guide = (PROJECT_ROOT / relative).read_text(encoding="utf-8")
    for heading in (
        "## Choose the interface that matches your data",
        "## Coordinate semantics",
        "## Batch lookup from an existing matrix",
        "## Batch lookup from separate vectors",
        "## Errors and diagnosis",
        "## Performance guidance",
        "## Source provenance and scientific limits",
    ):
        assert heading in guide

    for public_name in (
        "lookup_geographic_number()",
        "lookup_seismic_number()",
        "lookup_geographic_numbers()",
        "lookup_seismic_numbers()",
        "lookup_geographic_numbers_from_vectors()",
        "lookup_seismic_numbers_from_vectors()",
        "lookup_dataframe()",
    ):
        assert public_name in guide

    for evidence_boundary in (
        "0.5.0b6",
        "0.6.0a5",
        "CPython 3.12.9",
        "NumPy 1.26.4",
        "not universal",
    ):
        assert evidence_boundary in guide

    python_api = readme.split("## Python API", 1)[1].split("## pandas", 1)[0]
    first_code = python_api.split("```python", 1)[1].split("```", 1)[0]
    assert "lookup_geographic_number(" in first_code
    assert "lookup_seismic_number(" in first_code
    assert "lookup_number(" not in first_code
    assert "lookup_numbers(" not in first_code


def test_readme_lists_every_maintained_contract_document() -> None:
    """The repository entry point links every maintained contract by its stable path."""

    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    for name in (
        "feregion-requirements.md",
        "feregion-engineering-requirements.md",
        "feregion-repository-delivery-requirements.md",
        "feregion-design.md",
        "feregion-quality-assurance.md",
        "feregion-decisions.md",
        "feregion-verification-traceability.md",
    ):
        assert f"docs/{name}" in readme


def test_maintained_contracts_do_not_embed_current_release_identity() -> None:
    """Git history owns document revision identity; maintained contracts stay release-agnostic."""

    version = _pyproject()["project"]["version"]
    for path in DOCS.glob("feregion-*.md"):
        assert version not in path.read_text(encoding="utf-8")


def test_maintained_target_headers_match_package_release_core() -> None:
    """Current contract headers must agree on the package major/minor target core."""

    version = _pyproject()["project"]["version"]
    match = re.fullmatch(r"(\d+)\.(\d+)\.\d+(?:a|b|rc)\d+", version)
    assert match is not None, "update target-core synchronization for a new release stage"
    target_core = f"{match.group(1)}.{match.group(2)}.0"

    declarations = {
        "feregion-engineering-requirements.md": "Current target",
        "feregion-design.md": "Implemented target",
        "feregion-quality-assurance.md": "Current target",
        "feregion-verification-traceability.md": "Current target",
    }
    for name, field in declarations.items():
        text = (DOCS / name).read_text(encoding="utf-8")
        table_match = re.search(
            rf"^\| {re.escape(field)} \| (?P<value>.+) \|$",
            text,
            flags=re.MULTILINE,
        )
        assert table_match is not None, f"missing {field!r} in {name}"
        assert f"`{target_core}`" in table_match.group("value"), (
            f"{name} advertises {table_match.group('value')!r}; expected target core {target_core}"
        )


def test_pre_commit_is_in_uv_development_toolchain() -> None:
    """The commit-time runner is installed through the authoritative uv development group."""

    data = _pyproject()
    assert "pre-commit>=4,<5" in _requirements_for_group(data, "dev")


def test_mypy_lint_group_includes_optional_dependency_stubs() -> None:
    """Static typing must install stubs for optional pandas and Shapely adapters."""

    lint = _requirements_for_group(_pyproject(), "lint")
    assert "pandas-stubs>=2.1,<4" in lint
    assert "types-shapely>=2.0,<3" in lint


def test_pre_commit_runs_ruff_mypy_and_tox_tests_through_uv() -> None:
    """Commit-time hooks reuse static tools and the shared tox test definition."""

    config = (PROJECT_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert "entry: uv run --locked --no-sync ruff format" in config
    assert "entry: uv run --locked --no-sync ruff check" in config
    assert "entry: uv run --locked --no-sync mypy" in config
    assert "entry: uv run --locked --no-sync tox run -e local" in config
    assert "entry: uv run --locked --no-sync pytest" not in config
    assert "pass_filenames: false" in config


def test_ci_matrix_covers_declared_python_versions() -> None:
    """The hosted test matrix includes every explicitly verified Python version."""

    workflow = (PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for version in ("3.11", "3.12", "3.13", "3.14", "3.15"):
        assert f'"{version}"' in workflow


def test_ci_declares_direct_oracle_and_lower_bound_jobs() -> None:
    """CI keeps reference-oracle and dependency-range evidence explicit."""

    workflow = (PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "reference-oracle:" in workflow
    assert "tests/test_obspy_oracle.py" in workflow
    assert "minimum-dependencies:" in workflow
    assert "tox run -e minimum" in workflow
    assert "--group matrix" in workflow


def test_tox_uv_matrix_covers_supported_python_and_coherent_lower_bounds() -> None:
    """tox uses locked normal environments and one-transaction minimum resolution."""

    with (PROJECT_ROOT / "tox.toml").open("rb") as stream:
        config = tomllib.load(stream)

    assert config["env_list"] == ["py311", "py312", "py313", "py314", "py315", "minimum"]
    assert config["env_run_base"]["runner"] == "uv-venv-lock-runner"
    assert config["env_run_base"]["dependency_groups"] == ["test"]

    local = config["env"]["local"]
    assert local["runner"] == "uv-venv-lock-runner"
    assert local["dependency_groups"] == ["test"]
    assert "base_python" not in local

    minimum = config["env"]["minimum"]
    assert minimum["runner"] == "uv-venv-runner"
    assert minimum["recreate"] is True
    assert minimum["base_python"] == ["3.11"]
    assert minimum["package"] == "uv-editable"
    assert minimum["extras"] == ["test"]
    assert minimum["dependency_groups"] == []
    assert minimum["uv_resolution"] == "lowest-direct"
    assert "importlib.metadata" in " ".join(minimum["commands"][0])


def test_tox_uv_is_in_development_matrix_toolchain() -> None:
    """The development environment installs tox with the uv-backed runner plugin."""

    data = _pyproject()
    matrix_group = data["dependency-groups"]["matrix"]
    assert matrix_group == ["tox>=4.51,<5", "tox-uv-bare>=1.33,<2"]
    assert set(matrix_group) <= set(_requirements_for_group(data, "dev"))


def test_tox_benchmark_matrix_covers_supported_python_versions() -> None:
    """Lock-backed benchmark environments and the reducer cover every support target."""

    with (PROJECT_ROOT / "tox.toml").open("rb") as stream:
        config = tomllib.load(stream)

    environments = (
        ("3.11", "benchmark-py311"),
        ("3.12", "benchmark-py312"),
        ("3.13", "benchmark-py313"),
        ("3.14", "benchmark-py314"),
        ("3.15", "benchmark-py315"),
    )
    for version, env_name in environments:
        environment = config["env"][env_name]
        assert environment["runner"] == "uv-venv-lock-runner"
        assert "base_python" not in environment
        expected_group = "benchmark-python-compat" if version in {"3.14", "3.15"} else "benchmark"
        assert environment["dependency_groups"] == [expected_group]
        assert f"python-{version}.json" in " ".join(environment["commands"][0])

    report = config["env"]["benchmark-report"]
    assert "base_python" not in report
    command = " ".join(report["commands"][0])
    assert "benchmarks.compare_python_versions" in command
    for version in ("3.14", "3.15"):
        assert version in command


def test_repository_handoff_export_is_documented_and_excludes_lock() -> None:
    """The maintainer handoff command and explicit lock exclusion remain visible."""

    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    exporter = (PROJECT_ROOT / "tools" / "export_repository.py").read_text(encoding="utf-8")
    requirements = (DOCS / "feregion-repository-delivery-requirements.md").read_text(
        encoding="utf-8"
    )

    assert "python -m tools.export_repository" in readme
    assert 'PurePosixPath("uv.lock")' in exporter
    assert "REQ-REPO-010" in requirements


def test_python_315_is_explicitly_supported_without_raising_minimum() -> None:
    """Metadata must advertise 3.15 while preserving Python 3.11 as the floor."""

    data = _pyproject()
    assert data["project"]["requires-python"] == ">=3.11"
    classifiers = data["project"]["classifiers"]
    assert "Programming Language :: Python :: 3.15" in classifiers


def test_uv_version_uses_compatible_range_without_exact_ci_pin() -> None:
    """Repository tooling must allow compatible uv releases instead of one exact build."""

    data = _pyproject()
    required_version = data["tool"]["uv"]["required-version"]
    assert required_version == ">=0.10,<1"
    assert "==" not in required_version

    workflow = (PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "UV_VERSION:" not in workflow
    assert "version: ${{ env.UV_VERSION }}" not in workflow


def test_ci_uses_locked_normal_environments_and_bounds_runs() -> None:
    """Normal CI jobs must preserve the lock and bound obsolete or hung work."""

    workflow = (PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "uv sync --locked --group test" in workflow
    assert "uv sync --locked --group test --group benchmark" in workflow
    assert "uv sync --locked --group test --group lint" in workflow
    assert "uv run --locked pytest" in workflow
    assert "uv run --locked ruff format --check ." in workflow
    assert "uv run --locked ruff check ." in workflow
    assert "concurrency:" in workflow
    assert "cancel-in-progress: true" in workflow
    assert workflow.count("timeout-minutes:") == 6
    assert "branches: [main]" in workflow
    assert workflow.count("persist-credentials: false") == 6
    assert "run: uv build" in workflow
    assert "uv build --locked" not in workflow


def test_static_tooling_includes_ruff_and_public_type_checking() -> None:
    """Ruff remains lint/format authority while mypy checks the shipped typed API."""

    data = _pyproject()
    lint_group = data["dependency-groups"]["lint"]
    assert lint_group == [
        "ruff>=0.15,<0.17",
        "mypy>=1.15,<2",
        "pandas-stubs>=2.1,<4",
        "types-shapely>=2.0,<3",
        "pre-commit>=4,<5",
    ]

    workflow = (PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "uv run --locked mypy" in workflow
    assert data["tool"]["mypy"]["files"] == ["src/feregion", "tests/typing/public_api.py"]
    assert data["tool"]["mypy"]["python_version"] == "3.15"
    assert 'UV_PYTHON: "3.14"' in workflow


def test_ci_declares_scheduled_live_isc_semantic_check() -> None:
    """Live ISC comparison is separate from ordinary network-independent tests."""

    workflow = (PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "schedule:" in workflow
    assert "workflow_dispatch:" in workflow
    assert "isc-source-check:" in workflow
    assert "python -m tools.fetch_isc_fe_regions" in workflow
    assert "github.event_name == 'schedule'" in workflow


def test_canonical_documented_uv_verification_commands_preserve_lock() -> None:
    """Human-facing normal verification examples must not refresh ``uv.lock``."""

    documents = {
        "README.md": (PROJECT_ROOT / "README.md")
        .read_text()
        .split("## Development and verification", maxsplit=1)[1],
        "docs/testing.md": (PROJECT_ROOT / "docs/testing.md").read_text(),
    }
    for relative, text in documents.items():
        for line_number, line in enumerate(text.splitlines(), start=1):
            command = line.strip()
            if command.startswith(("uv sync", "uv run")):
                assert "--locked" in command, f"{relative}:{line_number}: {command}"


def test_readme_region_example_matches_public_runtime_representation() -> None:
    """The primary scalar-region example must show the value type users actually see."""

    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    expected = f"# {feregion.lookup_geographic_region(12.0, 48.0)!r}"
    assert expected in readme


def test_benchmark_authority_state_is_semantically_synchronized() -> None:
    """Maintained benchmark documents must expose one current authority state."""

    canonical = (
        "The ASV-derived path is the primary benchmark authority; the 0.4 migration is closed."
    )
    paths = [
        PROJECT_ROOT / "README.md",
        DOCS / "feregion-engineering-requirements.md",
        DOCS / "feregion-design.md",
        DOCS / "feregion-quality-assurance.md",
        DOCS / "feregion-verification-traceability.md",
        DOCS / "benchmark-migration-parity.md",
        DOCS / "benchmark-roadmap.md",
    ]
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert canonical in text, path
        assert "migration authority not yet promoted" not in text, path
        stale_predecessor = (
            "predecessor performance authority retained while "
            "ASV migration evidence remains incomplete"
        )
        assert stale_predecessor not in text, path
        assert "migration-parity evidence remains incomplete" not in text, path


def test_decision_ids_are_unique_and_all_references_resolve() -> None:
    """Stable decision identifiers must name exactly one decision ledger entry."""

    decisions_path = DOCS / "feregion-decisions.md"
    decisions = decisions_path.read_text(encoding="utf-8")
    headings = re.findall(r"^## `?(DEC-\d{3})`?", decisions, flags=re.MULTILINE)
    assert headings
    assert len(headings) == len(set(headings))
    known = set(headings)

    paths = [PROJECT_ROOT / "README.md", *sorted(DOCS.glob("*.md"))]
    referenced: set[str] = set()
    for path in paths:
        referenced.update(re.findall(r"\bDEC-\d{3}\b", path.read_text(encoding="utf-8")))
    assert referenced <= known


def test_ai_provenance_metadata_and_sdist_contract() -> None:
    """AI provenance stays separate from authorship/license metadata and ships in source."""

    data = _pyproject()["project"]
    assert data["authors"] == [{"name": "awiol"}]
    assert data["license"] == "LGPL-3.0-only"
    assert data["license-files"] == [
        "LICENSE",
        "LICENSES/GPL-3.0.txt",
        "THIRD_PARTY_NOTICES.md",
    ]
    assert (PROJECT_ROOT / "AI_PROVENANCE.md").is_file()
    assert "include AI_PROVENANCE.md" in (PROJECT_ROOT / "MANIFEST.in").read_text(encoding="utf-8")
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    assert "AI_PROVENANCE.md" in readme
    decisions = (DOCS / "feregion-decisions.md").read_text(encoding="utf-8")
    assert decisions.count("## `DEC-065` — Separate AI development provenance") == 1


def test_current_user_docs_do_not_teach_deprecated_geographic_callables() -> None:
    """Keep executable examples on the explicit 0.7 API while preserving history.

    The README and guides are independently copied into downstream examples. A
    previously supported generic geographical name now emits a warning, so a
    historical feature explanation must not present an executable deprecated
    function call as the recommended contemporary usage. The narrative may
    still name those aliases when explaining historical versions and migration.
    """

    documents = ("README.md", "docs/user-guide.md", "docs/whats-new.md")
    old_calls = (
        "lookup_number",
        "lookup_region",
        "lookup_numbers",
        "number_to_name",
        "numbers_to_names",
    )
    for relative in documents:
        text = (PROJECT_ROOT / relative).read_text(encoding="utf-8")
        for index, block in enumerate(re.findall(r"```python\n(.*?)```", text, re.DOTALL)):
            for old in old_calls:
                assert not re.search(rf"\bferegion\.{old}\s*\(", block), (
                    f"{relative} Python block {index + 1} teaches deprecated {old}"
                )
        assert "lookup_geographic_number" in text

    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    guide = (PROJECT_ROOT / "docs/user-guide.md").read_text(encoding="utf-8")
    history = (PROJECT_ROOT / "docs/whats-new.md").read_text(encoding="utf-8")
    for text in (readme, guide, history):
        assert "DeprecationWarning" in text
        assert "GeographicRegion" in text
        assert "lookup_geographic_numbers_from_vectors" in text
    assert "no scheduled removal" in readme.lower()
    assert "no removal release or deadline" in guide.lower()
    assert "get_default_lookup()" in guide
    assert "GeoJSON `lookup=`" in guide
    assert "historical" in history.split("## 0.1 — ", 1)[1]


def test_release_candidate_policy_preserves_release_validation() -> None:
    """RC metadata must retain separate entry, release and publication obligations."""

    quality = (DOCS / "feregion-quality-assurance.md").read_text(encoding="utf-8")
    requirements = (DOCS / "feregion-engineering-requirements.md").read_text(encoding="utf-8")
    assert "Release-candidate entry and stable-release acceptance (DEC-093)" in quality
    assert "applicable gates above remain mandatory for stable-release acceptance" in quality
    assert "RC entry must not waive applicable exact-source" in requirements
    assert "before affected external\npublication" in quality
