# feregion testing and verification

## Purpose

The test system provides evidence for public behavior, generated data,
structured-input preservation, failure semantics, packaging, and
performance-sensitive lookup paths. Coverage is an omission signal; it is not
proof of correctness or suitability.

## Local commands

Prepare the development environment and run the normal lock-preserving checks:

```bash
uv sync --locked --group dev
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest -q
uv run --locked pytest -q --cov=feregion --cov-branch --cov-report=term-missing
```

After the locked synchronization above, build distributions with:

```bash
uv build
```

`uv build` has no lock flag. The preceding `uv sync --locked` establishes lock
freshness for the build evidence.

Verify a wheel in a dependency-isolated environment when registry access is
available:

```bash
uv run --locked python -m tools.verify_wheel dist/feregion-*.whl --python 3.11
```

The wheel verifier inspects package contents, metadata, extras, console entry
points, and license/provenance notices before installation. It then creates a
new uv virtual environment without system site packages and installs wheel
dependencies into that environment.

## Release documentation maintenance

Every issued candidate updates `CHANGELOG.md` and the cumulative
`docs/whats-new.md` guide in the same source change. A candidate on an existing
minor line adds one exact-version subsection under that minor chapter. The first
candidate on a new minor line also adds the new chapter, including its purpose,
practical impact, compatibility/migration context, and representative usage
examples when an interface changes.

`docs/user-guide.md` is the stable task-oriented user guide. Review it whenever a
public interface, important nuance/limitation, or decision-relevant performance
observation changes. README remains the quick start and must link to both the user
guide and cumulative release history. Quantitative user-facing performance claims
must retain the measured revision, workload/environment basis, and interpretation
limits rather than becoming unqualified speed claims.

Run the repository metadata tests before packaging. They verify that every exact
version in `CHANGELOG.md` appears once in `docs/whats-new.md`, every changelog
minor line has exactly one chapter, the current package version is represented,
README links the stable guides, and the task-oriented guide retains the semantic
anchors required by `REQ-REPO-013`. These checks establish structural maintenance
coverage; semantic/task review is still required to ensure that explanatory claims
match the maintained contract, caller task, and retained evidence.

## Test layers

1. Core tests use synthetic tables and names to isolate coordinate behavior. Exhaustive grid-index tests use separate quadrant, latitude-index, and longitude-index probe tables so the expected index does not depend on real FE region equality.
2. Package-resource tests verify geographical and seismic asset structure,
   hierarchy coverage, packaged names, provenance metadata, and known FE results.
3. Source-reproduction tests compare geographical assets with hash-verified
   pinned ObsPy source tables and deterministically recreate seismic assets from
   the normalized ISC hierarchy representation.
4. Optional ObsPy oracle tests compare package behavior with the reference
   implementation when ObsPy is installed.
5. pandas and CSV tests verify selector identity, source-dtype validation
   parity, structured-input preservation, UTF-8/CSV parser failures, additive
   output, and publication behavior.
6. GeoJSON tests verify geographical/seismic area-cell coverage, compact and
   explicit property selections, collection metadata, and the boundary limitation.
7. Repository metadata tests detect version, dependency, contract-file, task-oriented
   user-guide, cumulative release-history, CI matrix, and traceability drift.
8. Benchmark harnesses measure geographical and seismic scalar/batch paths,
   hierarchy conversion, name conversion, and pandas interfaces. Routine
   benchmarks exclude CLI and GeoJSON.

## Exhaustive coordinate-grid indexing

The FE lookup is discontinuous only at integer-degree longitude and latitude
boundaries. The test suite therefore verifies the finite discontinuity structure
directly instead of attempting to sample the continuous coordinate domain.

For every one of the 64,800 one-degree area cells, tests construct a 3x3 set of
strictly interior coordinates: the cell center plus the nearest representable
values immediately inside each edge and corner. A second corpus constructs the
valid previous, exact, and next representable value around every integer
longitude and latitude boundary and takes their Cartesian product, which covers
every grid intersection and its neighboring sides.

Expected ownership is generated from the enumerated integer cell or boundary
identity before floating-point coordinates are constructed. Three valid synthetic
lookup tables expose quadrant, absolute-latitude index, and absolute-longitude
index independently. This avoids using the production conversion algorithm as
the oracle and prevents adjacent cells with the same real FE region number from
hiding an index-selection defect.

The deterministic corpus runs for `float16`, `float32`, and `float64`. It also
runs for `longdouble` when the platform provides more precision than `float64`.
The retained named regression corpus remains separate because it demonstrates
predecessor sensitivity for the `0.2.0a1` narrowing defect.

## Upstream source-data checks

Fetch both upstream source forms before complete source-reproduction and asset
regeneration checks:

```bash
uv run --locked python -m tools.fetch_obspy_fe_data
uv run --locked python -m tools.fetch_isc_fe_regions
```

The ObsPy fetcher resolves the required files at immutable commit
`a629e8c021052904b6b8d62699d03f2a3721ae63` for tag `1.4.2` and verifies each
file SHA-256. The ISC fetcher parses the declared FE standards page, validates
50 seismic regions and 754 active geographical memberships, then verifies the
normalized semantic SHA-256 before atomic local publication.

Ordinary tests exercise the ISC parser and normalized publisher with controlled
HTML and do not require live network access. Tests requiring the ObsPy source
cache skip with an acquisition instruction when it is absent. Release evidence
must distinguish an unavailable live source check from deterministic source-tool
verification.

## Structured-input checks

CSV tests cover:

- input/output path aliases;
- duplicate headers;
- surplus and missing row fields;
- invalid UTF-8 and malformed CSV syntax;
- distinct coordinate selectors;
- output-column collisions;
- preservation of existing files after early and late failures;
- existing destination permission bits;
- new-file process-umask behavior; and
- partial stdout behavior after a late failure.

pandas tests cover duplicate coordinate labels, identical coordinate selectors,
Boolean coordinate dtypes, wide finite out-of-range values, output collisions,
missing values, and copy versus in-place behavior.

For a corrected defect, preserve sensitivity evidence: execute the targeted
regression against the unchanged faulty baseline when practical, or record a
credible alternative sensitivity demonstration. A passing test that also passed
before the fix does not establish regression protection for that defect.

## Local compatibility matrix

Use tox with the uv-backed runner for compatibility checks that need isolated
Python and dependency environments:

```bash
uv sync --locked --group dev
uv run --locked --group matrix tox run
```

The default matrix runs `py311` through `py315` plus `minimum`. tox-uv
uses uv for environment creation and package installation and can obtain a
managed interpreter when the requested Python is not installed locally. The
`minimum` environment uses Python 3.11 with `uv_resolution = "lowest-direct"` and
installs the project plus its `test` extra in one uv transaction. This makes both
NumPy and pandas direct requirements of the same lower-bound resolution and avoids
old-pandas/new-NumPy ABI combinations caused by split installation. Project and
test lower bounds are therefore taken from `pyproject.toml` instead of a separate
list of exact pins. It prints the resolved Python, NumPy, pandas, Shapely, and
pytest versions before running the suite. The minimum environment is recreated
for every run so a previous tox installer cache cannot contaminate lower-bound
resolution after configuration changes. Run only that check with:

```bash
uv run --locked --group matrix tox run -e minimum
```

If testing an older repository revision that does not yet enforce recreation, use
`tox run --recreate -e minimum` once after changing its runner or install policy.

This matrix is intended as a pre-push compatibility check. It does not replace
locked normal-environment verification or hosted CI evidence.

## Locked CI environment

CI accepts `uv>=0.10,<1`; `setup-uv` resolves a compatible release from that
range. Normal matrix, oracle, and quality jobs use the committed
`uv.lock` with `uv sync --locked` and `uv run --locked`. The minimum-dependency
job intentionally invokes the tox-uv `minimum` environment, which creates a
separate Python 3.11 environment at the declared direct lower bounds.
Workflow jobs have explicit timeouts, and workflow concurrency cancels obsolete
runs for the same pull request or branch.

## CI authority

`.github/workflows/ci.yml` is the intended automated authority for:

- Python 3.11 through 3.15 test execution;
- branch coverage;
- source-reproduction checks;
- a direct installed-ObsPy oracle job;
- a Python 3.11 lower-bound dependency job that reuses `tox.toml`;
- Ruff;
- mypy public-package/downstream-consumer typing;
- a scheduled/manual live ISC semantic comparison;
- distribution builds; and
- dependency-isolated wheel verification.

A local result must not be reported as a CI result. A configured check that
could not run must remain an explicit verification limitation.

## Performance evidence

Reviewed post-b3 evidence satisfies `REQ-PERF-017`. ASV plus the project-owned
campaign/evidence/regression layers are the primary performance-evidence path. The
standalone benchmark runner, `pytest-benchmark`, Tox supported-Python benchmark matrix,
and custom reducers remain compatibility/reference tooling and retained historical
provenance rather than a second release authority.

Performance tests separate semantic correctness from timed work. Geographic cases check
the maintained source-table oracle before timing. Seismic cases verify the geographical
lookup plus crosswalk contract. Deterministic workloads and case-version identities keep
stored results interpretable across revisions.

Authoritative campaign evidence retains the effective content-addressed plan, resolved
commit identities, timing controls, raw-sample policy, comparability policy, benchmark
tool identities, environment-integrity state, revision-run outcome, raw ASV samples, and
normalized throughput evidence. Requested dependency/import failures block accepted
timing rather than becoming optional-capability skips.

The release-performance gate requires one explicitly accepted prior candidate and the
candidate revision in the same machine/environment/case-version context. The baseline is
supplied at execution time and retained in the effective plan; it is not inferred from
Git tag order and does not require a per-candidate source edit. The project trigger is a
>25 percent throughput slowdown at two adjacent maintained loads of at least 10,000
points. Incomplete or ambiguous evidence is a distinct outcome, not a passing comparison.

Real benchmark integration is validated separately from ordinary unit tests. The
ASV-equipped CI job executes the focused benchmark contract tests and `asv check`. Real
smoke/release/promotion campaigns then validate Git resolution, historical package
build/install, environment construction, correctness setup, timing, persistence, and
report reconstruction on a benchmark host.

The default release refresh is intentionally bounded. Full 2M-50M scaling,
supported-runtime/dependency matrices, direct-reference comparison, backward-compatible
history, and private-path diagnostics are selected only when the claim, change type, or
promotion decision requires them. This follows the same proportional-verification rule
used by the rest of the package: extra evidence is valuable when it can change a material
decision, not merely because another candidate label exists.

The maintained executable benchmark commands, prerequisites, scopes, evidence handling,
report rebuild, and publication workflow are single-sourced in
`docs/benchmark-operations.md`.

## Clean repository handoff

Create a source handoff from the current tracked working tree with:

```bash
uv run --locked python -m tools.export_repository
```

The default output is
`dist/feregion-v<version>-<YYYY-MM-DD>-handoff.zip`, using the package version
from `pyproject.toml` and the current UTC date. Tracked working-tree edits are
included even when they are not committed. `uv.lock`, ignored paths, and all
untracked paths are excluded. The command warns about non-ignored untracked
paths because a new source file must be staged or committed before the default
exporter can distinguish it from local configuration or run output. Pass
`--output PATH` to override the destination. Use strict mode before an important
handoff:

```bash
uv run --locked python -m tools.export_repository --fail-on-untracked
```

## Source-delivery tree verification

The source-tree digest verifier supports both direct-script and module invocation. Python
may create `__pycache__` while loading the module, so interpreter-generated cache
directories are explicitly outside the digest domain and must not be present in the
delivered source archive itself. Delivery evidence records the exact expected digest and
file count. A fresh extraction can therefore be checked with either form:

```bash
python tools/source_tree_digest.py . --expect-sha256 <digest> --expect-files <count>
python -m tools.source_tree_digest . --expect-sha256 <digest> --expect-files <count>
```

A successful check prints both the digest and the number of files in the digest domain.
The source archive SHA-256 and archive inventory remain separate checks over the complete
archive bytes, including any path that would be outside the tree-digest domain.

## Commit-time checks

Install the development environment and hooks once:

```bash
uv sync --locked --group dev
uv run --locked pre-commit install
```

Run the complete commit-time pipeline manually with:

```bash
uv run --locked pre-commit run --all-files
```

The hooks use the synchronized project environment. Ruff formatting can modify
Python files; review and re-stage those changes before committing. Behavioral
tests run through `tox run -e local`, so pre-commit and the compatibility matrix
share one tox test definition instead of duplicating a direct pytest command.

### ASV campaign integration preflight

Real campaign integration preflight belongs to the canonical benchmark runbook,
`docs/benchmark-operations.md`. Tests here verify the underlying contract: revision
selectors resolve to immutable commits, range-like selectors fail before ASV work,
generated configuration preserves project-only wheel build/install behavior, and the
ASV-equipped CI job exercises the parser/configuration boundary.

## Benchmark operator workflow

The maintained executable benchmark runbook is `docs/benchmark-operations.md`. This
file describes what benchmark verification establishes, not a second copy of operator
commands.

The benchmark test strategy has four relevant layers:

1. unit/contract tests validate semantic cases, campaign parsing, evidence normalization,
   environment-state interpretation, release-gate boundaries, and failure classification;
2. the ASV-equipped CI job runs the focused benchmark contract tests and `asv check`, so
   the direct ASV parser boundary is exercised without depending on historical tags;
3. real smoke/release/promotion campaigns validate Git resolution, environment creation,
   project build/install, oracle setup, timing, persistence, and report reconstruction;
4. retained evidence binds exact revisions, effective plan, environment/tool identity,
   correctness state, raw samples, and release decisions for later review.

Routine release evidence uses an operator-supplied accepted baseline rather than a
source-controlled candidate label. The default release refresh is bounded; full-load,
supported-runtime/dependency, reference, historical, and diagnostic evidence are run
only when the claim or promotion decision requires them.

The full `head-full` campaign can reach 50,000,000 points and must be treated as a
resource-sensitive performance investigation. Resource exhaustion is not a timing
result. External publication remains separate from measurement and requires explicit
authorization as described in the canonical runbook.

## Example and corrective-beta evidence boundaries

The executable Python fences in README, the user guide and What's New are each
executed with an independent namespace, without injected fixture state. This
checks the declared example task, not every documentation claim or human learning
outcome. Shell examples require separate safe inspection; publication commands
must not be executed as documentation tests. Corrective invalid-input tests use
exact package exception classes where specified. GeoJSON tests independently
construct cell unions at both levels and compare geometric difference, including
custom disconnected cells and holes. pandas object-name dtype is retained as a
contract, with supported-version execution required. Synthetic ASV fixtures and
subprocess stubs exercise integration boundaries but do not qualify actual timing.
