# feregion decision record

| Field | Value |
|---|---|
| Status | Current decision record |

This document records consequential current decisions. Requirements remain in
the requirements documents. Verification results remain in release evidence.
A later iteration must record a superseding decision instead of rewriting a
changed rationale as historical fact.

## `DEC-001` — Use a dense generated lookup table

- **Context:** FE lookup reduces coordinates to quadrant and integer absolute
  longitude/latitude bins.
- **Decision:** Use a generated `uint16[4, 91, 181]` dense table for runtime
  numeric lookup.
- **Alternatives considered:** direct source breakpoint scan; polygon/GIS
  lookup; Rust extension.
- **Rationale/evidence:** The dense table represents the fixed discrete mapping
  directly and batch benchmarks substantially outperform the Python
  source-table scanner.
- **Compatibility consequence:** Numeric results must remain reference-equivalent.
- **Review trigger:** Revisit only if FE source semantics change or measured
  workloads show a material unmet performance/resource requirement.

## `DEC-002` — Keep names outside the numeric hot path

- **Context:** Many callers need only numeric region IDs.
- **Decision:** Batch lookup returns only `uint16` IDs; name conversion is a
  separate operation. Packaged names follow ObsPy 1.4.2 `names.asc`.
- **Alternatives considered:** return structured ID/name values from every
  lookup; use ObsPy's separate `Flinn-Engdahl.csv` naming table.
- **Compatibility consequence:** The package does not claim one universally
  canonical FE designation where upstream name sources differ.
- **Review trigger:** A new authoritative naming requirement or source revision.

## `DEC-003` — Keep retrieved FE source tables outside version control

- **Context:** Runtime users need generated compact assets, while maintainers
  need reproducible source-table acquisition for regeneration and comparison.
- **Decision:** Track generated runtime `.npy` assets and metadata. Fetch the
  six upstream `*.asc` files into ignored cache storage from ObsPy 1.4.2 commit
  `a629e8c021052904b6b8d62699d03f2a3721ae63`, then verify SHA-256 before use.
- **Alternatives considered:** commit downloaded tables; require ObsPy at
  runtime; generate assets during package installation.
- **Compatibility consequence:** Runtime lookup stays offline. Source-reference
  tests require the fetch step.
- **Review trigger:** Upstream source revision, package-data policy, or license
  disposition changes.

## `DEC-004` — Use `uv` as the repository workflow frontend

- **Context:** Earlier iterations duplicated short package operations in a
  Makefile.
- **Decision:** Use explicit `uv` commands for environment management,
  dependency groups, checks, benchmarks, and builds. Do not maintain a Makefile
  that only aliases those commands.
- **Compatibility consequence:** Previously published optional extras remain for
  package consumers, while dependency groups are authoritative for repository
  work.
- **Review trigger:** A future workflow needs a reproducible multi-step build
  abstraction that `uv`/project configuration cannot express clearly.

## `DEC-005` — Own explicit-engine data defensively

- **Context:** A frozen engine that retained views into caller-owned arrays was
  externally mutable.
- **Decision:** Explicit `FlinnEngdahlLookup` construction copies table and name
  arrays once and marks its copies read-only.
- **Alternative considered:** borrowed-data semantics documented as caller
  responsibility.
- **Compatibility consequence:** Construction performs a small fixed copy;
  subsequent behavior is stable against caller mutation.
- **Review trigger:** A justified large alternate-data use case makes copying a
  material cost.

## `DEC-006` — Treat GeoJSON as area-equivalent derived output

- **Context:** Ordinary closed polygons cannot reproduce every directional FE
  ownership rule on exact integer boundary lines.
- **Decision:** GeoJSON represents unions of one-degree cell areas. Numeric
  lookup remains authoritative for exact boundary points.
- **Compatibility consequence:** GeoJSON is suitable for visualization and
  area-cell analysis, not as an independent high-resolution FE boundary source.
- **Review trigger:** The project adopts an authoritative vector boundary source
  with explicit point-boundary semantics.

## `DEC-007` — Use atomic filesystem publication for CSV output

- **Context:** Direct destination writing could destroy input/existing output or
  expose partial files after a later failure.
- **Decision:** File output is written to a sibling temporary file and replaced
  only after successful processing. Existing destination permission bits are
  preserved. stdout remains a non-atomic stream.
- **Compatibility consequence:** Invalid input returns failure without
  publishing a partial file; already-written stdout bytes cannot be rolled back.
- **Review trigger:** Crash durability, fsync, ownership, ACL, or cross-filesystem
  publication becomes a product requirement.

## `DEC-008` — Keep alpha maturity until promotion gates pass

- **Context:** Core behavior is mature relative to earlier iterations, but
  release evidence is incomplete across static checks, dependency locking,
  hosted compatibility jobs, and source-data license disposition.
- **Decision:** Keep alpha maturity until the documented beta-promotion gates pass on one candidate state.
- **Alternatives considered:** beta promotion; a new development line; final release.
- **Compatibility consequence:** The public API remains backward-compatible;
  this iteration fixes boundary failures and strengthens assurance.
- **Review trigger:** Apply the beta conditions in the current quality-assurance
  document to one exact candidate source state.

## `DEC-009` — Keep maintained documents at stable Git paths

- **Context:** Version/date-stamped filenames duplicated revision identity that Git
  already provides and forced broad documentation churn for every release.
- **Decision:** Keep maintained requirements, design, quality-assurance, decision,
  and traceability documents at stable filenames. Keep release identity in Git,
  `CHANGELOG.md`, package metadata, and delivery-side artifacts.
- **Alternatives considered:** rename all maintained documents on every release;
  keep both stable aliases and versioned copies.
- **Compatibility consequence:** Repository links remain stable across releases.
- **Review trigger:** The repository stops using revision-controlled history or a
  downstream publication system requires immutable document filenames.

## `DEC-010` — Use pre-commit as the commit-time quality entry point

- **Context:** Maintainers need the same formatter, linter, and tests before a
  commit without maintaining another dependency environment.
- **Decision:** Declare `pre-commit` in the `uv` development toolchain and use
  local hooks that run Ruff format and Ruff check through `uv --no-sync`, then
  delegate behavioral tests to tox's `local` environment.
- **Alternatives considered:** hook-managed Ruff environments; a custom shell
  script; no commit-time checks.
- **Compatibility consequence:** Developers must run `uv sync --group dev` before
  installing hooks. Package runtime dependencies do not change.
- **Review trigger:** Commit-time tox-backed tests become materially too expensive
  or repository tooling moves away from `uv`/pre-commit.

## `DEC-011` — Support CPython 3.11 through 3.14 and harden hosted CI

- **Context:** Python 3.14 is used successfully by maintainers, but the declared
  hosted compatibility matrix stopped at 3.13. CI also allowed uv and the lock
  state to change implicitly during normal jobs.
- **Decision:** Keep Python 3.11 as the minimum supported version and verify
  CPython 3.11, 3.12, 3.13, and 3.14. Originally pin uv to `0.12.6`, require locked sync for
  normal jobs, bound job runtimes, and cancel obsolete workflow runs.
- **Alternatives considered:** raise the minimum Python version; treat 3.14 as
  unverified; install latest uv on each run; allow normal CI to refresh the lock.
- **Compatibility consequence:** Python 3.11 remains supported. Python 3.14 becomes
  an explicit compatibility target. The lower-bound dependency job remains on
  Python 3.11.
- **Supersession:** The exact uv pin is superseded by `DEC-012`; the Python matrix,
  locked-environment, timeout, and concurrency decisions remain active.
- **Review trigger:** a supported Python version reaches end of project support,
  or hosted CI shows a dependency/packaging incompatibility.

## `DEC-012` — Constrain uv by compatibility range, not exact release

- **Context:** Exact `uv` pinning caused otherwise compatible local tooling, tests,
  and builds to fail solely because the installed uv executable had a different
  patch/minor release. The repository relies on stable command contracts such as
  `sync --locked`, `run --locked`, `uv build`, and `python install`, not on
  behavior unique to one uv release. The earlier draft incorrectly described
  `uv build --locked`; `DEC-019` records the correction.
- **Decision:** Require `uv>=0.10,<1`. Let `setup-uv` resolve the highest compatible
  release from the repository constraint. Keep the GitHub Action itself pinned by
  commit SHA for supply-chain stability. Tests verify the compatibility-range and
  locked-workflow contracts, not one literal uv executable version.
- **Alternatives considered:** no uv version constraint; exact executable pin;
  per-workflow uv pins independent of repository metadata.
- **Compatibility consequence:** Existing uv 0.10+ developer environments can run
  repository commands without artificial failure, while uv 1.x requires an explicit
  future review before becoming part of the tooling contract.
- **Review trigger:** required commands become unavailable or materially change
  semantics within the accepted range, or uv 1.x is evaluated for adoption.
## `DEC-013` — Use Ruff as the sole project static-analysis authority

- **Context:** The project previously carried a second static type checker in the
  development dependency set and hosted quality job. Maintainers prefer Ruff as
  the authoritative static-analysis, linting, and formatting tool for this
  repository.
- **Decision:** Remove the second static type checker from project dependencies,
  configuration, documented verification commands, and hosted CI. Keep Ruff
  formatting and Ruff linting as the `QG-STATIC` evidence. Keep pytest as the
  behavioral verification authority.
- **Alternatives considered:** retain both static tools; run the second checker
  only locally; keep it as an optional non-gating dependency.
- **Compatibility consequence:** Runtime package behavior and Python support do
  not change. Development environments no longer install or run the removed
  checker.
- **Review trigger:** A future requirement needs static guarantees that the
  configured Ruff rule set cannot provide and evidence supports adding another
  analysis tool.

## `DEC-014` — Use tox-uv for local Python and dependency compatibility matrices

- **Context:** Hosted lower-bound CI exposed behavior that was not reproduced by
  the maintainer's current Python 3.14/current-dependency environment. The
  repository needs a fast local way to exercise multiple interpreters and the
  declared dependency floor without hand-maintaining a second dependency list.
- **Decision:** Add a native `tox.toml` matrix for CPython 3.11 through 3.14 and a
  Python 3.11 `minimum` environment. Use tox for orchestration and tox-uv for
  environment creation and installation. Normal compatibility environments use
  the repository lock. The minimum environment resolves with `lowest-direct`, and
  hosted lower-bound CI invokes the same named environment.
- **Alternatives considered:** retain only hosted CI; maintain a custom shell
  loop around `uv venv`/`uv pip`; use plain tox with virtualenv/pip; use Nox with
  custom uv subprocess commands.
- **Compatibility consequence:** Local compatibility checks may download missing
  managed Python interpreters and dependency versions. Runtime package
  dependencies do not change. The normal lock remains separate from the
  intentionally unlocked lower-bound resolution. `DEC-018` refines the minimum
  installation shape after hosted CI exposed a split-resolution ABI mismatch.
- **Review trigger:** uv gains an equally declarative native multi-environment
  matrix, tox-uv no longer tracks supported uv/tox behavior, or matrix runtime
  becomes disproportionate to the defects it catches.

## `DEC-015` — Exclude `uv.lock` from iterative source handoffs

- **Context:** The repository uses `uv.lock` for local and hosted locked
  environments, but delivery-side reconstruction cannot reliably preserve the
  maintainer's locally generated lock and should not block source/patch delivery
  on it.
- **Decision:** Keep `uv.lock` as maintainer-generated repository state. Exclude
  it from AI-produced source archives and incremental patches, and ignore lock
  hunks when a supplied patch is used only to reconstruct the source baseline.
  The maintainer regenerates the lock locally after applying source changes.
- **Alternatives considered:** require exact lock bytes in every source handoff;
  fabricate/update partial lock content; omit locked repository workflows.
- **Compatibility consequence:** Source handoffs remain reproducible for tracked
  project source while the maintainer remains responsible for lock regeneration.
  Hosted jobs that use `--locked` require the locally regenerated lock to be
  committed before push.
- **Review trigger:** Delivery tooling gains reliable repository-native lock
  synchronization or the project stops using a committed lock.

## `DEC-016` — Export maintainer handoffs from Git-tracked working-tree files

- **Context:** Maintainer repositories accumulate virtual environments, caches,
  benchmark runs, IDE/user configuration, and locally generated `uv.lock`, while
  local format/check steps can legitimately modify tracked source before the next
  handoff. Broad filesystem archiving either leaks local state or requires a
  fragile exclusion list.
- **Decision:** Provide `tools.export_repository`. Discover source paths from
  `git ls-files`, read current working-tree bytes, preserve executable state,
  explicitly exclude `uv.lock`, and omit all untracked files by default. Warn on
  non-ignored untracked files and provide a strict mode that rejects them. Build
  deterministic ZIP bytes for an unchanged tree.
- **Alternatives considered:** `git archive HEAD` only; archive the filesystem and
  maintain a large deny list; require every local edit to be committed before
  handoff.
- **Compatibility consequence:** Tracked local edits are preserved without
  collecting local-only state. A genuinely new source file must be staged or
  committed before default export.
- **Review trigger:** The project adopts another source-control system or requires
  deliberate handoff of untracked generated source.

## `DEC-017` — Benchmark supported Python versions with one locked environment model

- **Context:** Compatibility tests answer whether the project works across Python
  versions but do not show interpreter-sensitive performance. Independent
  benchmark environments can also drift in dependency resolution and make the
  comparison hard to interpret.
- **Decision:** Add lock-backed tox-uv benchmark environments for Python 3.11,
  3.12, 3.13, and 3.14. Run the same deterministic standalone harness in each
  environment and aggregate eight representative throughput metrics into one
  Markdown report normalized to Python 3.11. Record exact interpreter, NumPy,
  pandas, and package versions in the report.
- **Alternatives considered:** benchmark only the maintainer interpreter; publish
  the full raw metric set without reduction; resolve each interpreter environment
  independently without a lock.
- **Compatibility consequence:** Benchmark execution is heavier than the routine
  test matrix and requires a locally generated `uv.lock`, but the resulting
  comparison is substantially easier to interpret.
- **Review trigger:** The supported Python matrix changes, dependency markers make
  locked comparisons materially asymmetric, or evidence shows a different metric
  subset better represents user-visible performance.
## `DEC-018` — Share tox test definitions and co-resolve minimum dependencies

- **Context:** The first tox lower-bound environment selected pandas 2.1 while a
  separate installation step retained a NumPy 2.x release. That pair can fail at
  pandas import because older pandas wheels were built against the NumPy 1.x ABI.
  Pre-commit also duplicated the behavioral test command by invoking pytest
  directly instead of using the tox test definition.
- **Decision:** Name normal compatibility environments `py311` through `py314` and
  run them with tox-uv's lock runner. Add a lock-backed `local` tox environment
  for commit-time behavioral tests. Configure the Python 3.11 `minimum`
  environment as an unlocked `uv-venv-runner` with `package = "uv-editable"`,
  `extras = ["test"]`, and `uv_resolution = "lowest-direct"`. This causes the
  project requirement on NumPy and the test-extra requirement on pandas to be
  resolved in one uv installation transaction. Set `recreate = true` for this
  special lower-bound environment so tox never reuses installer metadata or
  packages from a previous minimum-environment strategy. Pre-commit invokes
  `tox run -e local` instead of invoking pytest directly.
- **Alternatives considered:** pin NumPy below 2 globally; raise the pandas floor
  solely to avoid the old ABI boundary; duplicate exact minimum versions in CI;
  keep direct pytest in pre-commit; run the complete four-Python matrix on every
  commit.
- **Compatibility consequence:** The declared runtime dependency bounds do not
  change. Minimum-dependency testing now exercises a coherent lower-bound vector
  instead of an accidental old-pandas/new-NumPy combination. Commit-time testing
  incurs tox environment orchestration but reuses a cached lock-backed local
  environment after initial creation.
- **Review trigger:** tox-uv changes package/extras resolution semantics, the
  lower-bound vector still produces an ABI-incompatible environment, or local
  tox-backed commit checks become disproportionate to their defect-detection
  value.

## `DEC-019` — Keep lock enforcement out of the `uv build` command line

- **Context:** Hosted CI exposed that `uv build --locked` is not a supported uv
  command form. The repository had conflated lock-preserving project environment
  operations (`uv sync --locked` and `uv run --locked`) with distribution building.
- **Decision:** Build distributions with plain `uv build`. Keep lock freshness and
  reproducible project-environment enforcement in the preceding `uv sync --locked`
  and subsequent `uv run --locked` verification steps. Repository contract tests
  must reject reintroduction of `uv build --locked`.
- **Alternatives considered:** pass `--locked` through to a build backend; weaken
  locked synchronization; remove lock checks from the quality job.
- **Compatibility consequence:** The quality job works across the accepted uv
  compatibility range while preserving locked dependency setup for tests and wheel
  verification. Build-system requirements remain governed by the build frontend and
  `build-system` metadata rather than by an unsupported project-lock flag.
- **Review trigger:** uv adds documented build-lock semantics that materially improve
  reproducibility, or the project adopts explicit build constraints/hashes.

## `DEC-020` — Model seismic regions as a parent crosswalk

- **Context:** The 1995 FE revision defines 50 seismic regions as coarser groups
  of 754 active geographical regions. A second coordinate table would duplicate
  ownership information and could diverge from the geographical result.
- **Decision:** Keep the existing dense geographical table authoritative for
  coordinate ownership. Store a one-based `uint8[758]` geographical-to-seismic
  crosswalk and one-based seismic name array. Derive coordinate-to-seismic
  results through the crosswalk.
- **Compatibility consequence:** Existing geographical results are unchanged.
  New explicit seismic APIs are additive.
- **Review trigger:** A future FE revision changes the hierarchy or measured
  evidence shows that the crosswalk path cannot satisfy an accepted performance
  requirement.

## `DEC-021` — Preserve geographical-only explicit engines

- **Context:** `FlinnEngdahlLookup(table, names)` is an existing public
  construction contract. Silently attaching packaged seismic data to an
  arbitrary custom table could produce invalid classifications.
- **Decision:** Preserve the two-array constructor. Optional seismic arrays add
  seismic capability. A geographical-only engine raises
  `SeismicDataUnavailableError` for seismic operations.
- **Compatibility consequence:** Existing explicit construction remains valid;
  seismic capability is explicit and cannot be inferred from unrelated data.
- **Review trigger:** The project adopts a versioned custom-dataset contract that
  can prove hierarchy compatibility independently.

## `DEC-022` — Separate GeoJSON geometry level from presentation properties

- **Context:** Machine consumers may need the smallest practical GeoJSON, while
  human-facing output benefits from names, cross-level identifiers, or a label.
  `level` alone cannot control those payload choices.
- **Decision:** `level` selects geographical or seismic geometry. A controlled
  `properties` list selects semantic feature fields, `label` supplies one small
  convenience annotation, and collection metadata can be omitted. Dataset-wide
  boundary metadata is stored once at collection level by default.
- **Compatibility consequence:** Default geographical features still expose
  `number` and `name`. Boundary metadata moves from each feature to the
  collection-level `feregion` member.
- **Review trigger:** A concrete renderer or exchange contract requires a field
  that cannot be represented by the controlled semantic-property vocabulary.

## `DEC-023` — Retrieve source data for regeneration; ship processed assets for offline use

- **Context:** Authoritative source material is available through online
  repositories or web services, but runtime network access would weaken
  reproducibility, latency, availability, and offline use.
- **Decision:** Keep explicit source-retrieval tools for pinned ObsPy and declared
  ISC inputs. Validate retrieved inputs, transform them into runtime-optimized
  assets, version those assets with the package, and require no network for
  normal lookup, hierarchy, names, adapters, or GeoJSON generation.
- **Compatibility consequence:** Installation contains all runtime FE data.
  Network access is a maintainer regeneration concern, not a user lookup
  dependency.
- **Review trigger:** Package-size constraints, source redistribution terms, or a
  new authoritative FE revision require another distribution model.

## `DEC-024` — Defer split longitude/latitude batch optimization pending evidence

- **Context:** Some callers already hold longitude and latitude in separate
  arrays. The current `(n, 2)` batch interface can require stacking or copying
  before lookup.
- **Decision:** Record `PERF-INV-001` as a bounded future investigation. Measure
  allocation, peak memory, throughput, validation complexity, and API cost for
  already-split inputs before adding a new public surface or replacing the
  current batch contract.
- **Compatibility consequence:** No current API change follows from this
  investigation record.
- **Review trigger:** Representative workloads show stacking/copy cost is
  material, or a downstream integration supplies separate arrays at scale.

## `DEC-025` — Preserve coordinate dtype through FE cell ownership

- **Context:** Review of `0.2.0a1` reproduced scalar/batch disagreement for
  supported `longdouble` coordinates immediately beside integer-degree
  boundaries. Validation occurred in source precision, but batch lookup then
  narrowed the coordinate matrix to `float64` before selecting the FE cell.
- **Decision:** Keep validated batch coordinates in their source numeric dtype
  until absolute integer longitude/latitude indices and quadrant ownership are
  established. Handle exact longitude `-180` through quadrant selection rather
  than by rewriting the longitude array. Do not narrow valid extended-precision
  coordinates before FE cell ownership is determined.
- **Alternatives considered:** retain `float64` internal normalization; reject
  wider floating dtypes; round scalar lookup to match batch behavior.
- **Compatibility consequence:** Ordinary `float64`/integer behavior remains
  unchanged. Supported wider floating inputs now preserve scalar/batch
  equivalence at FE discontinuities. The change also removes one full-size
  normalized-longitude temporary from the batch kernel.
- **Review trigger:** NumPy casting/index behavior changes materially, a future
  coordinate model introduces another discontinuity rule, or cross-version tests
  find scalar/batch divergence for a supported dtype.

## `DEC-026` — Keep the ISC semantic source identity independent from hierarchy code

- **Context:** In `0.2.0a1`, the expected ISC semantic hash and ordinary source
  fixture were generated from the same hard-coded Python hierarchy that they
  were intended to protect. A coherent hierarchy edit could therefore update
  expected content without an independent source identity.
- **Decision:** Keep the expected ISC semantic SHA-256 as a literal reviewed
  value that is not recomputed from the Python hierarchy declarations. Ordinary
  tests verify that the declared hierarchy still matches that literal identity,
  and live ISC retrieval remains a scheduled/manual external comparison. An
  update to names or memberships therefore requires an explicit source-review
  change to the literal identity as well as any regenerated assets.
- **Alternatives considered:** retain a self-derived expected hash; track a full
  normalized ISC snapshot despite unresolved redistribution status; pin raw ISC
  HTML byte-for-byte; make live network retrieval part of ordinary tests.
- **Compatibility consequence:** Runtime assets and public APIs do not change.
  A hierarchy source update now requires an explicit reviewed semantic-pin update
  before verification and asset regeneration can pass.
- **Review trigger:** ISC publishes a new FE structural revision, the normalized
  source schema changes, or source-retention/licensing policy requires a
  different provenance mechanism.

## `DEC-027` — Define release performance regression against a named prior record

- **Context:** The existing `>25%` slowdown review trigger had no historical
  package baseline. Source-scanner and cross-Python comparisons answer different
  questions and cannot establish release-to-release regression by themselves.
- **Decision:** Compare a candidate with a named accepted prior-package benchmark
  record produced by the same harness in the same recorded host, interpreter,
  dependency, and workload context. Trigger review when median batch throughput
  slows by more than 25 percent at two adjacent sizes of at least 10,000 points.
  If a comparable baseline is unavailable, report the release performance gate
  as incomplete. Retain both raw records and the comparison output as delivery
  evidence.
- **Alternatives considered:** remove the regression trigger; use source-scanner
  speedup as the regression baseline; use the cross-Python aggregate score.
- **Compatibility consequence:** No runtime behavior changes. Benchmark reports
  gain host-context fields and release comparison tooling.
- **Review trigger:** Representative workloads or measurement evidence show that
  the selected batch sizes/statistic/threshold no longer support the release
  decision.

## `DEC-028` — Treat WGS84 as a package input convention, not an FE source claim

- **Context:** Project wording described FE inputs as WGS84 coordinates, while
  the supporting FE evidence establishes a longitude/latitude degree grid but
  does not establish a historical WGS84 datum requirement. The package performs
  no CRS transformation.
- **Decision:** Interpret input longitude/latitude values as WGS84 geographic
  degrees by package convention. State explicitly that this convention is
  separate from the historical FE definition and that `feregion` does not
  transform coordinates between CRSs.
- **Alternatives considered:** remove all datum-specific wording; implement CRS
  transformation; imply WGS84 is normative FE provenance.
- **Compatibility consequence:** Numeric behavior does not change. Public
  documentation and GeoJSON metadata distinguish the package convention from
  the FE scientific source definition.
- **Review trigger:** The package adds CRS transformation or evidence establishes
  a more appropriate normative coordinate-reference contract.

## `DEC-029` — Add a public typing gate alongside Ruff

- **Context:** `feregion` ships `py.typed`, which asks downstream type checkers to
  rely on inline annotations. Review identified that Ruff-only static checks do
  not verify that advertised typing surface. This satisfies the review trigger
  recorded by `DEC-013`.
- **Decision:** Keep Ruff as the lint/format authority and add mypy as a separate
  static check over public package modules plus a small downstream consumer
  fixture. Run mypy in pre-commit and hosted quality verification. Target the
  newest supported Python, currently 3.14, for mypy so current NumPy typing
  syntax is supported; Ruff remains targeted at Python 3.11 and the runtime/tox
  matrix enforces Python 3.11-3.14 compatibility. This decision supersedes the
  "sole static-analysis authority" part of `DEC-013`; its Ruff
  formatting/linting choice remains.
- **Alternatives considered:** remove `py.typed`; keep typing unchecked; add a
  type checker only as non-gating local tooling.
- **Compatibility consequence:** Runtime dependencies do not change. The
  development/quality dependency set gains mypy and locked CI must be refreshed
  by the maintainer before hosted verification.
- **Review trigger:** The package stops shipping `py.typed`, mypy no longer
  supports the project environment adequately, or another checker provides
  materially better evidence at acceptable maintenance cost.

## `DEC-030` — Verify the finite FE grid discontinuity structure exhaustively

- **Context:** The extended-precision defect showed that representative boundary
  samples can miss a dtype-specific table-index error. The FE lookup is piecewise
  constant inside one-degree cells and changes only at known integer-degree
  boundaries, so the complete discontinuity structure is small enough to test.
- **Decision:** Generate exhaustive coordinate-index corpora from integer world-cell
  and grid-boundary identities. Test every area cell at center and
  nearest-representable interior edge/corner values, and test previous/exact/next
  representable values around every integer grid intersection. Use independent
  synthetic probe tables for quadrant, latitude index, and longitude index rather
  than derive expected FE region numbers through the production conversion path.
  Run the corpus for float16, float32, float64, and wider longdouble where
  available.
- **Alternatives considered:** add more hand-picked decimal epsilon cases; use the
  real FE table as the only oracle; reproduce `int(abs(value))` in test code;
  exhaustively enumerate all floating-point bit patterns.
- **Compatibility consequence:** Runtime behavior and public APIs do not change.
  Test cost increases by a bounded vectorized corpus of roughly one million
  coordinates per dtype across the two complementary generators.
- **Review trigger:** The coordinate model, one-degree indexing rule, supported
  numeric dtype contract, or dense-table representation changes materially.

## `DEC-031` — Define geographical identifier validity from active table membership

- **Context:** Review of `0.2.0a3` found that the packaged names array retains
  historical names at retired identifiers 172, 299, and 550. Name lookup used
  non-empty name slots as its validity test, while hierarchy conversion treated
  those same identifiers as inactive. Custom engines could exhibit the same
  inconsistency for any named identifier not used by their lookup table.
- **Decision:** A geographical identifier is active for an engine only when the
  engine's geographical lookup table uses that identifier. Derive a read-only
  active-ID mask at engine construction. Scalar/vector geographical name lookup
  and geographical-to-seismic conversion must validate against that mask.
  Historical or otherwise unused name/crosswalk entries may be retained as data,
  but they do not create active public identifiers.
- **Alternatives considered:** allow historical-name lookup for retired IDs;
  remove historical name slots from the packaged names array; require every
  unused custom crosswalk entry to be zero.
- **Compatibility consequence:** Calls that previously resolved retained names
  for retired or unused geographical identifiers now raise `RegionNumberError`.
  Coordinate lookup behavior and active-ID results do not change.
- **Review trigger:** The package adds an explicit historical-region lookup API
  or adopts a source model where inactive identifiers are intentionally queryable.

## `DEC-032` — Align scalar coordinate typing with supported NumPy scalar behavior

- **Context:** Runtime scalar lookup intentionally accepts Python integer/float
  values and NumPy integer/floating scalars, but the distributed `py.typed`
  signatures used built-in `float` only. Downstream static checking could reject
  a value that runtime tests intentionally support.
- **Decision:** Publish `ScalarCoordinate` as the scalar coordinate input type and
  include Python `int`/`float` plus NumPy integer/floating scalar families.
  Runtime validation continues to reject Boolean values even though Python's
  static numeric subtype relationships cannot express that exclusion precisely.
  The downstream typing fixture must exercise representative NumPy scalar calls.
- **Alternatives considered:** narrow runtime support to built-in floats; remove
  `py.typed`; leave the mismatch documented only.
- **Compatibility consequence:** Static typing becomes less restrictive and
  matches supported runtime behavior more closely. Runtime behavior does not
  broaden.
- **Review trigger:** NumPy's public scalar typing model changes or the package
  changes its accepted scalar numeric families.

## `DEC-033` — Separate beta maturity from release-validation status

- **Context:** The project-specific alpha policy required all promotion gates to
  pass before using a beta identifier. The project decision owner explicitly
  selected a beta prerelease for the review-closure iteration while external scientific,
  hosted-CI, lock, performance, and source-license evidence can remain incomplete.
  The delivery guideline treats prerelease maturity and verification as separate
  dimensions.
- **Decision:** Beta identifies product maturity: intended `0.2`
  functionality is substantially complete and stabilization/broader validation
  can remain. Release-validation status remains independent. A beta source
  handoff may be issued with partial verification only when missing required
  evidence is explicit; it must not be described as promotion-gate complete or
  ready for unqualified external publication until the quality gates pass.
  This decision supersedes `DEC-008`.
- **Alternatives considered:** remain on the alpha line until all external gates
  can be observed; weaken or remove the external gates; treat beta as equivalent
  to complete validation.
- **Compatibility consequence:** Version maturity changes to beta without
  weakening any functional, compatibility, provenance, or release-validation
  acceptance condition.
- **Review trigger:** The project adopts a different prerelease policy or the
  release-validation gates become inappropriate for the intended distribution.


## `DEC-034` — Adopt split-vector lookup internally and keep the public matrix contract

- **Context:** `PERF-INV-001` measured material stacking and contiguity cost for
  callers that already own separate longitude and latitude arrays. The accepted
  beta baseline preserves source-dtype boundary correctness, and pandas is a
  concrete package consumer of separate vectors.
- **Decision:** Add package-internal equal-length one-dimensional longitude/latitude
  lookup paths and route pandas through them. Do not broadcast. Preserve the
  public `(n, 2)` NumPy batch API unchanged. Do not expose the split path publicly
  in this iteration.
- **Rationale/evidence:** Same-process controlled measurements show roughly
  1.5–1.8x improvement for already-split geographical workloads at 10k–1M points,
  with lower temporary memory. Internal adoption captures the demonstrated value
  without another public compatibility surface.
- **Compatibility consequence:** Public API behavior is unchanged. Private method
  names are not supported extension points.
- **Review trigger:** A real external consumer requires split vectors at scale, or
  measurements show material value unavailable through existing adapters.

## `DEC-035` — Trust only engine-produced geographical results in seismic composition

- **Context:** Coordinate-to-seismic batch lookup passed geographical numbers just
  produced by the engine back through the public geographical-number validator.
  That path validates arbitrary caller data and materializes large name-table
  selections that are redundant for engine-produced results.
- **Decision:** Coordinate lookup may index the already validated hierarchy
  crosswalk directly with geographical numbers produced by the same engine. Keep
  `geographic_numbers_to_seismic_numbers()` fully validating for arbitrary caller
  input.
- **Rationale/evidence:** Engine construction guarantees a nonzero seismic mapping
  for every geographical identifier used by its table. Exhaustive global-cell
  tests verify equivalence with the public conversion route. Controlled timings
  show about 2.0–3.0x improvement in public seismic batch lookup across 10k–1M
  points, and a 2M-point memory probe reduces additional RSS from about 264 MiB to
  about 20 MiB on the measured host.
- **Compatibility consequence:** Public results and error behavior for caller data
  remain unchanged; coordinate-to-seismic lookup avoids redundant validation.
- **Review trigger:** Engine construction invariants, table ownership, active-ID
  semantics, or hierarchy mutability changes.

## `DEC-036` — Classify the optimization as a new `0.3` minor line

- **Context:** The change is not a defect correction and does not add a public API,
  but controlled measurements show a material backward-compatible performance and
  memory change in supported batch and pandas behavior.
- **Decision:** Start minor line `0.3` and issue its first prerelease candidate as alpha.
  The MINOR increment communicates substantial backward-compatible behavior; alpha
  maturity reflects that the new optimized implementation still requires broader
  supported-environment stabilization.
- **Alternatives considered:** `0.2.0b2` as an internal-only stabilization change;
  a patch-style version because no public symbol changed; direct beta entry for
  the new `0.3` line.
- **Compatibility consequence:** No intended public API or scientific-result
  incompatibility. Version consumers can identify the performance-focused minor
  line separately from the `0.2` beta baseline.
- **Review trigger:** Benchmark comparison does not reproduce a material gain on
  supported environments, or a later review identifies an unintended public
  compatibility change.


## `DEC-037` — Keep explicit-engine GeoJSON and make provenance claims conditional

- **Context:** `regions_geojson(..., lookup=...)` already accepts valid explicit
  engines, but `0.3.0a1` always emitted packaged FE-1995 scheme/revision metadata.
  Seismic child properties also enumerated every matching crosswalk slot instead
  of the engine's active geographical membership.
- **Decision:** Keep explicit-engine GeoJSON support. Geometry, names, hierarchy
  membership, and cross-level properties must follow the selected engine. Use an
  engine-owned active-membership helper for seismic child enumeration. Emit
  FE-1995 scheme/revision metadata only when the selected engine is the
  packaged default instance. Otherwise, emit null scheme/revision values while
  retaining engine-independent coordinate and boundary semantics.
- **Alternatives considered:** reject every explicit engine that is not the
  packaged singleton; add provenance fields to the public engine constructor;
  continue hard-coding packaged metadata.
- **Compatibility consequence:** Default packaged GeoJSON metadata and geometry
  remain unchanged. Explicit custom engines no longer receive unsupported
  FE-1995 provenance claims, and inactive crosswalk slots no longer leak into
  seismic child properties.
- **Review trigger:** The engine gains an explicit provenance contract, or GeoJSON
  metadata needs to distinguish additional named source datasets.


## `DEC-038` — Represent seismic geographical children as region objects

- **Context:** Seismic GeoJSON previously exposed child membership through two
  parallel properties, `geographic_numbers` and `geographic_names`. The
  positional relationship was easy to misuse, and the names looked like ordinary
  geographical feature properties even though the feature level was seismic.
  The CLI also required one `--property` option per requested field.
- **Decision:** Replace the parallel seismic child properties with one
  `geographic_regions` property containing ordered `{number, name}` objects.
  Reject scalar geographical properties and the legacy parallel child-list
  property names at seismic level. Add `--properties NAME [NAME ...]` and the
  level-aware `--properties all` shorthand while retaining repeatable
  `--property NAME` for CLI compatibility.
- **Alternatives rejected:** Keep parallel number/name arrays; permit arbitrary
  cross-level property permutations; remove the compatibility `--property` form.
- **Compatibility consequence:** The alpha GeoJSON property vocabulary changes
  for callers that explicitly requested `geographic_numbers` or
  `geographic_names`. Default GeoJSON properties and geometry are unchanged.
- **Review trigger:** A concrete downstream GeoJSON schema requires a different
  representation of parent/child region relationships.

## `DEC-039` — Preserve scalar `ArrayLike` inputs and normalize plural conversion results to arrays

- **Context:** Review of `0.3.0a3` found that plural region-number conversion
  functions publish `ArrayLike` inputs and `NDArray` outputs. A scalar integer is
  a valid `ArrayLike`, but NumPy advanced indexing returned `np.str_` or
  `np.uint8` scalar objects for that input, contradicting the published return
  contract.
- **Decision:** Keep scalar `ArrayLike` input support. Plural geographical-name,
  geographical-to-seismic, and seismic-name conversion functions must always
  return NumPy arrays. Scalar input has shape `()` and returns a zero-dimensional
  array. Scalar-specific APIs remain available when a Python scalar result is
  desired.
- **Alternatives considered:** reject scalar inputs from the plural functions;
  broaden the return type to include NumPy scalars; leave the mismatch only in
  documentation.
- **Compatibility consequence:** Array inputs are unchanged. A caller that passed
  a scalar to a plural function now receives a zero-dimensional `ndarray` instead
  of a NumPy scalar, which makes runtime behavior match the existing typed
  contract.
- **Review trigger:** The public input type is narrowed deliberately, or NumPy's
  scalar/indexing type behavior changes materially.

## `DEC-040` — Promote the `0.3` target to beta maturity

- **Context:** The `0.3` line began at alpha because the internal batch and
  seismic-composition optimization materially changed supported performance and
  memory behavior. Subsequent alpha iterations corrected GeoJSON custom-engine
  semantics, simplified cross-level GeoJSON properties and CLI selection, and
  aligned plural conversion results, diagnostics, README examples, and public
  docstrings with their contracts. A beta-promotion self-review using the current
  CPS and software-quality guidance found no remaining accepted-scope feature or
  major behavioral defect that requires alpha-stage design work. Controlled
  same-process measurements on CPython 3.13 also reproduced the optimization's
  intended effect against the accepted `0.2` beta baseline while an unchanged
  geographical matrix path acted as a control.
- **Decision:** Treat the intended `0.3` target functionality as substantially
  complete and advance the development line to beta maturity. Beta work is
  limited to stabilization, verification, and corrections or omissions within
  the accepted target scope unless a new scope decision selects another target.
  Keep release validation, hosted CI, release-specific performance comparison,
  delivery replay, and source-data redistribution disposition as separate
  evidence or authority dimensions under `DEC-033` and the quality gates.
- **Rationale/evidence:** The full local runtime suite and branch coverage pass;
  exhaustive coordinate and hierarchy regressions remain in place; the prior
  exact-source evidence established source reproduction, ObsPy-oracle agreement,
  supported-Python compatibility, lower-bound dependencies, Ruff, mypy, build,
  isolated-wheel operation, and live ISC identity for the preceding alpha state;
  later changes are bounded corrections. The promotion review separately
  rechecked current-source behavior and reproduced the performance mechanism.
- **Compatibility consequence:** No supported runtime contract changes solely
  because maturity advances. Package metadata now communicates beta rather than
  alpha status.
- **Review trigger:** A new discretionary feature is proposed for `0.3`, a major
  accepted-scope defect is discovered, or evidence shows that intended target
  functionality is no longer substantially complete.

## `DEC-041` — Dedicate the `0.4.0` target to benchmark-system work

- **Context:** The current `0.3` line is already in beta. `DEC-040` limits beta work
  to stabilization, verification, and accepted-scope corrections unless a new
  target is selected. The planned ASV migration, historical comparison system,
  campaign interface, dependency-sensitivity profiles, normalized evidence, and
  public benchmark history are discretionary new repository capabilities rather
  than `0.3` stabilization.
- **Decision:** Select `0.4.0` as the next target release core and dedicate its
  intended feature scope to benchmark-system work. The target includes the hybrid
  ASV architecture, project-owned benchmark contracts/adapters, campaign control,
  normalized performance evidence, dependency profiles, and public benchmark
  reporting. Do not add unrelated runtime features to the `0.4` target without a
  new scope decision. Performance defects discovered by the new system are
  evidence for separate correction/optimization decisions; discovery alone does
  not add an optimization to the benchmark target.
- **Alternatives considered:** reopen `0.3` beta for the benchmark feature; defer
  benchmarking until an unspecified later target; combine benchmarking with
  unrelated runtime/API work in `0.4`.
- **Compatibility consequence:** The current `0.3` beta line remains available for
  stabilization. Benchmark repository commands/dependencies may change in `0.4`,
  but no runtime API change follows from target selection.
- **Review trigger:** A material dependency requires non-benchmark runtime scope,
  the benchmark target becomes too small to justify a minor release, or the
  project decision owner explicitly redefines the `0.4` target.

## `DEC-042` — Use ASV for benchmark infrastructure and keep benchmark meaning project-owned

- **Context:** The repository already contains a standalone timer, a
  `pytest-benchmark` suite, Tox benchmark environments, custom cross-Python
  aggregation, and a custom release comparator. Expanding those components to
  manage campaigns, dependency matrices, historical revision execution, result
  history, and a public site would duplicate infrastructure that ASV provides and
  would be disproportionate for this package.
- **Decision:** Use a thin hybrid architecture for the `0.4` target. ASV owns
  generic revision/environment/build/timing/sample/history/site mechanics.
  `feregion` owns benchmark semantics, deterministic workloads, correctness
  oracles, historical-interface adapters, campaign intent, normalized evidence,
  and the project-specific release-regression decision. Do not build a second
  authoritative generic timing engine, environment manager, result database, or
  benchmark website.
- **Alternatives considered:** fully custom campaign infrastructure; pure ASV with
  no project-owned evidence/adapter layer; permanent dual ASV/custom execution.
- **Evidence basis:** ASV 0.6.6 official documentation describes project-lifetime
  benchmarking, isolated environments including `uv`, dependency matrices,
  parameterized timing, raw-sample retention, persistent results, comparison
  support, and static/GitHub Pages publication. This establishes documented tool
  capability, not successful `feregion` integration.
- **Compatibility consequence:** Runtime package behavior is unchanged. Repository
  benchmark dependencies, commands, result layout, and publication workflow will
  change when `0.4` implements the design.
- **Review trigger:** The vertical slice exposes a material ASV capability gap,
  ASV maintenance becomes disproportionate, or a simpler supported tool provides
  the same required evidence with less project-owned infrastructure.

## `DEC-043` — Make campaigns thin operator intent and normalize evidence outside ASV internals

- **Context:** Operators need small and large campaigns, selectable repetitions
  and load sizes, explicit historical revisions, sparse dependency profiles, and
  reproducible execution intent. Direct long ASV command lines are hard to review,
  while a custom executor would duplicate ASV. Project release logic also needs a
  stable evidence contract that is not tied to incidental ASV JSON layout.
- **Decision:** Use a small TOML campaign format and thin repository CLI for
  planning, running, comparing, and report building. Resolve campaigns into exact
  revisions, cases, parameters, timing controls, and environment profiles before
  execution. Delegate generic execution to ASV. Convert retained ASV results into
  a normalized project evidence record for release/comparison logic, preserving
  traceability to raw samples. Isolate any version-specific ASV result parsing
  behind that adapter and test it with fixtures.
- **Alternatives considered:** direct ASV CLI only; custom campaign executor with
  ASV used only for plots; project release logic reading ASV files directly
  throughout the codebase.
- **Compatibility consequence:** Campaign configuration becomes a maintained
  repository contract. ASV storage format changes are contained at one adapter
  boundary rather than propagating into release-gate logic. External site
  publication remains a separate authorized and verified workflow.
- **Review trigger:** Campaign files provide no material operator/reproducibility
  value, ASV exposes a supported stable API that makes the adapter unnecessary,
  or the campaign schema needs an incompatible change.

## `DEC-044` — Use sparse dependency profiles and serial timed measurement

- **Context:** Full Python × NumPy × pandas Cartesian benchmarking would add cost
  and confounding without answering a defined project decision. Existing
  benchmarks are short enough that parallel timed execution is unnecessary and
  host contention would reduce interpretability.
- **Decision:** Keep separate `release-history`, `python-supported`,
  `numpy-sensitivity`, and `pandas-sensitivity` profiles. Use CPython 3.12 +
  NumPy 1.26.4 as the fixed release-history baseline, adding pandas 2.1.4 for
  pandas cases while those versions remain build-compatible with the selected
  historical revisions. Preserve the previously selected sensitivity versions:
  CPython 3.11–3.14; CPython 3.12 with NumPy 1.26.4, 2.0.2, 2.2.6, and 2.5.2; and
  CPython 3.12 with NumPy 1.26.4 plus pandas 2.1.4, 2.2.3, 2.3.3, and 3.0.5.
  Timed measurement is serial by default.
- **Alternatives considered:** full dependency Cartesian product; latest-only
  dependency benchmarking; parallel timed execution by default.
- **Compatibility consequence:** Evidence represents selected dependency
  milestones rather than every supported version. The selected versions are
  methodology points and need not be the newest patch releases.
- **Review trigger:** Supported dependency ranges move beyond the selected
  milestones, evidence identifies a missing performance discontinuity, campaign
  duration becomes materially burdensome, or controlled evidence supports a safe
  parallel measurement design.

## `DEC-045` — Migrate by a verified vertical slice and retire duplicate benchmark paths

- **Context:** Replacing every benchmark mechanism at once would make semantic
  drift difficult to distinguish from measurement-tool differences. Keeping the
  predecessor and ASV systems indefinitely would preserve the maintenance problem
  that motivates this target.
- **Decision:** First migrate `lookup_numbers` across the six standard load sizes.
  Exercise the current `0.3` beta baseline and at least one older revision that materially tests the
  compatibility-adapter boundary, one dependency-sensitivity profile, raw-sample
  retention, normalized project evidence, the existing release-regression rule,
  and ASV static-site generation. Compare semantic outputs, applicability,
  relevant metadata identity, and release-gate outcome with the predecessor
  system under a controlled environment. Expand only after this slice passes.
  Remove the standalone timer, `pytest-benchmark` timing suite, Tox benchmark
  matrix, and custom cross-Python reducer when their required evidence is covered.
  Retain pytest for benchmark-contract/adaptor/campaign/evidence/gate tests.
- **Alternatives considered:** flag-day replacement; permanent dual execution;
  migrate public reporting first while retaining the custom timing engine.
- **Compatibility consequence:** Temporary duplicate benchmark paths are accepted
  only as migration evidence. Existing benchmark commands are developer tooling,
  not a promised runtime compatibility surface.
- **Review trigger:** The vertical slice cannot preserve required semantics or
  comparability, unresolved measurement differences remain, or removing a
  predecessor path would eliminate required evidence that the ASV path does not
  provide.


## `DEC-046` — Version benchmark semantics explicitly

- **Context:** ASV assigns benchmark-version identity and normally derives it from
  benchmark source. The `0.4` design also adds compatibility adapters, which can
  change benchmark source without changing the operation being measured. If
  source identity alone controls comparability, harmless adapter/refactor changes
  can fragment history; if an arbitrary manual token never changes, incompatible
  measurements can be merged.
- **Decision:** Give every project benchmark case a stable `case_id` and semantic
  `case_version`. Change the case version when the timed operation, workload
  semantics, or result interpretation changes incompatibly. Map ASV benchmark
  version identity or compatible version aliases explicitly to this contract and
  verify that mapping in the vertical slice. Do not let ASV's default source hash
  alone decide project-level comparability.
- **Alternatives considered:** accept ASV source hashes as the complete semantic
  contract; use a permanent manual ASV version token unrelated to benchmark
  meaning; ignore benchmark versioning and compare results only by display name.
- **Compatibility consequence:** Historical results can remain comparable across
  verified non-semantic benchmark refactors while semantic changes create an
  explicit comparison boundary. The project takes responsibility for reviewing
  case-version changes.
- **Review trigger:** ASV supplies a stronger stable semantic-version mechanism,
  the mapping causes stale/incompatible evidence to survive, or benchmark case
  evolution shows that one version dimension is insufficient.

## `DEC-047` — Make clean handoff filenames self-identifying

- **Context:** The repository exporter previously defaulted to `../feregion-handoff.zip`.
  That location mixed the handoff with files outside the repository and the filename
  did not identify the package version or delivery date, so a copied archive could not
  be routed reliably without opening it. `dist/` is already the repository's ignored
  build/delivery-output boundary.
- **Decision:** Write the default clean handoff to
  `dist/feregion-v<version>-<YYYY-MM-DD>-handoff.zip`, using `project.name` and
  `project.version` from `pyproject.toml` plus the current UTC date. Preserve the stable `feregion/` internal
  root and continue to support an explicit `--output` override.
- **Alternatives considered:** keep the parent-directory unversioned filename; include
  only the version; derive the version by importing the package; force callers to pass
  every output path explicitly.
- **Compatibility consequence:** Maintainer scripts that rely on the previous default
  path must use the new `dist/` path or pass `--output`. The archive content contract
  and explicit-output behavior remain unchanged.
- **Review trigger:** Repository packaging policy changes, the project stops using
  `pyproject.toml` as package-version authority, or another handoff identity scheme
  becomes authoritative.

## `DEC-048` — Treat ASV invocation and discovery as explicit external-tool boundaries

- **Context:** The first real `local-smoke` campaign failed before benchmark
  discovery because the campaign wrapper invoked ASV as `asv -c CONFIG run ...`,
  while ASV 0.6.6 exposes `--config` on each subcommand. Review then identified
  two adjacent risks: ASV changes its working directory to the supplied config
  directory, so a config created in `/tmp` would redirect repository-relative
  paths; and ASV discovers Python files throughout `benchmark_dir`, so using the
  whole `benchmarks/` tree would import the retained pytest benchmark module and
  unrelated tooling.
- **Decision:** Invoke ASV with subcommand-local `--config`; create generated
  campaign configuration in the repository root for the duration of the
  synchronous command; and isolate ASV-discovered code in
  `benchmarks/asv_suite/`. Treat exact load filtering as part of the same adapter
  boundary and match parameter values exactly rather than by decimal prefix.
- **Evidence basis:** ASV 0.6.6 command documentation places `--config` on the
  `run`, `compare`, `publish`, and related subcommands. ASV `main` changes the
  process working directory to the configuration-file directory, and ASV's
  benchmark documentation states that Python files in the benchmark package are
  discovered regardless of filename. The user-reported smoke failure directly
  reproduces the invalid original invocation.
- **Compatibility consequence:** Runtime package behavior is unchanged. Internal
  benchmark module paths move under `benchmarks/asv_suite/`; these are
  repository-development interfaces, not public runtime API. Generated ASV
  results remain under the existing `.asv/` paths.
- **Review trigger:** ASV changes its CLI/config-directory semantics, benchmark
  discovery rules, or exposes a stable in-process API that materially simplifies
  the wrapper without coupling project evidence to ASV internals.

## `DEC-049` — Resolve benchmark revisions exactly and isolate project-wheel builds

- **Context:** Real ASV 0.6.6 smoke runs exposed two coupled integration failures.
  Passing a tag directly to `asv run` caused ASV/Git to walk all first-parent
  ancestors, eventually reaching pre-package commits. After an exact-commit
  diagnostic, ASV's default project build placed both `feregion` and a newly
  resolved NumPy wheel in `{build_cache_dir}`; ASV then rejected `{wheel_file}`
  because the cache contained multiple wheels. The maintainer diagnostic confirmed
  that the environment matrix requested NumPy 1.26.4 while the default project
  build independently fetched NumPy 2.5.3.
- **Decision:** Treat campaign revisions as single identities. Resolve each through
  Git to one immutable commit before invoking ASV, retain requested and resolved
  identities, use `<sha>^!` only as internal `asv run` selector syntax, and reject
  operator-supplied range expressions. Configure both persistent and generated ASV
  configs to build the project wheel with `pip wheel --no-deps` and install it with
  `pip install --no-deps --force-reinstall`, leaving NumPy/pandas ownership to the
  ASV environment matrix.
- **Evidence basis:** The maintainer diagnostic on ASV 0.6.6 observed 25 commits from
  `git rev-list --first-parent v0.4.0a5`, exactly one from `<sha>^!`, and a build
  cache containing `feregion-0.4.0a5` plus NumPy 2.5.3. Installed ASV source showed
  the default `pip wheel -w {build_cache_dir} {build_dir}` command and the explicit
  multiple-wheel rejection. Regression tests reproduce the Git selection mechanism
  in a real temporary repository.
- **Compatibility consequence:** Runtime package APIs are unchanged. Campaign files
  that used range syntax such as `HEAD^!` must use a plain identity such as `HEAD`;
  exact-selection syntax is now an internal adapter detail. Benchmark environments
  retain their declared dependency matrix instead of allowing project installation
  to resolve replacements.
- **Review trigger:** ASV changes revision-selection semantics, `{wheel_file}` or
  build-cache behavior, environment-matrix ownership, or provides a safer native
  exact-revision/project-only-build contract that removes these adapters.


## `DEC-050` — Use a 1-2-5 benchmark load grid through 50 million points

- **Context:** The initial ASV target exposed only sparse powers-of-ten-like load
  sizes, which prevented operators from examining scaling between decades and
  rejected larger requested workloads.
- **Decision:** Define the maintained batch load grid as `1×10^x`, `2×10^x`, and
  `5×10^x` for `x = 0..7`, ending at 50,000,000 points. Campaigns select subsets
  according to cost; only `head-full` intentionally requests the complete grid.
  Regression adjacency is defined by this maintained order rather than by whichever
  result files happen to exist.
- **Consequence:** Full campaigns can require substantial memory; 50 million
  coordinate pairs alone occupy about 800 MB as a two-column `float64` array before
  result and pandas overhead. Resource failure is not accepted as timing evidence.
- **Review trigger:** Workload representation changes materially, benchmark hosts
  cannot exercise the upper grid usefully, or decision evidence shows a different
  spacing gives better diagnostic value.

## `DEC-051` — Treat predefined campaigns and the operator runbook as maintained interfaces

- **Context:** A flexible campaign schema alone left routine operators to recreate
  smoke, history, dependency, full-suite, report, and publication procedures by hand.
  That increases drift between iterations and makes benchmark evidence harder to
  reproduce.
- **Decision:** Maintain canonical campaign files for smoke, full `HEAD`, release
  comparison, release history, Python sensitivity, NumPy sensitivity, pandas
  sensitivity, and a sparse dependency matrix. Maintain a human operations guide
  that explains both commands and rationale, including evidence retention and
  GitHub Pages publication. `release-compare.toml` explicitly names the prior
  accepted benchmark baseline and is updated as part of each new candidate.
- **Consequence:** Campaign-file changes are benchmark-methodology/source changes and
  receive normal review. Operators have a stable rerun path instead of reconstructing
  command sequences from chat history.
- **Review trigger:** Campaign responsibilities change, the publication host changes,
  or repeated operation shows the maintained campaign set is too broad or incomplete.

## `DEC-052` — Apply the release regression rule directly to retained ASV evidence

- **Context:** `0.4.0a1` implemented normalized evidence and the project regression
  rule, but the operator CLI only exposed ASV's generic `compare`; maintainers still
  had to bridge retained ASV results to the project release decision manually.
- **Decision:** Add `benchmarks.campaign check`. It parses the supported ASV v2 result
  format behind `benchmarks.evidence`, writes normalized project evidence under
  `dist/benchmarks/`, requires one comparable machine/environment context, and
  returns separate statuses for pass, regression trigger, and incomplete evidence.
  ASV `compare` remains an exploratory view, not the project acceptance rule.
- **Consequence:** Routine iterations can measure once, re-evaluate the project gate,
  and rebuild reports from retained results without rerunning historical measurements.
- **Review trigger:** ASV result-file format changes, the release performance rule
  changes, or multi-machine aggregation becomes an explicit project requirement.

## `DEC-053` — Extend ASV reporting instead of replacing it

**Status:** Superseded for benchmark-authority wording by `DEC-056`; the reporting extension remains implemented.

- **Context:** A fully populated ASV 0.6.6 report proved materially more useful
  than the earlier sparse report: parameterized `size` can be selected as the
  graph x-axis, historical/dependency environments are retained, and the native
  regressions page is valuable. The remaining usability gap is orientation and
  interpretation rather than missing benchmark infrastructure.
- **Decision at issuance (superseded by `DEC-056` for authority):** Keep ASV as the generic benchmark execution,
  history, graph, and regression substrate. Add human-readable benchmark
  `pretty_name`/`pretty_source` metadata and one local `OutputPublisher` summary
  page. Because ASV 0.6.6 records custom publisher metadata but its stock HTML
  does not dynamically create arbitrary custom-page navigation/DOM/script
  elements, apply a bounded additive post-publish insertion to the freshly
  copied ASV site. Do not modify the installed ASV package or fork its graphing
  frontend in this lineage.
- **Consequence:** The project owns only a small summary/curation layer. Native
  ASV Grid/List/Graph/Regressions views remain available and remain the detailed
  technical explorer.
- **Review trigger:** ASV provides a stable custom-page frontend hook, the
  extension becomes incompatible with the reviewed ASV 0.6.x template, or richer
  reporting would require a substantial ASV JavaScript fork.

## `DEC-054` — Provide one repeatable release benchmark refresh workflow

**Status:** Workflow retained; benchmark-authority wording is superseded by `DEC-056`.

- **Context:** The maintained campaign files are reproducible individually, but
  every new candidate still required a maintainer to remember which campaigns
  collectively populate the useful report, how to add more samples, and when to
  rebuild or publish the site.
- **Decision:** Add `benchmarks.release_workflow`. `refresh` plans and runs the
  smoke, release comparison, full `HEAD`, sparse dependency, and supported-Python
  campaigns, optionally includes release history, applies the project release
  check, and rebuilds the full ASV report. Measurement repetition/round overrides
  and `--append-samples` are forwarded to campaign runs. Report preview and
  GitHub Pages staging/push remain explicit separate commands; push requires an
  explicit `--push`.
- **Consequence:** A maintainer can repopulate evidence and regenerate the report
  with one command while retained ASV data provides the ASV migration measurement record.
  The workflow intentionally avoids separately rerunning NumPy/pandas sensitivity
  campaign files because their maintained environment points and both pandas
  benchmark paths are already covered by the sparse `dependency-matrix` campaign.
  Some canonical campaigns still overlap at selected release-history cells; append
  mode may therefore retain more samples for those cells, and the workflow does
  not claim uniform sample counts.
- **Review trigger:** Canonical campaign responsibilities change, ASV gains a
  better built-in incremental release workflow, or repeated operation shows that
  the selected refresh set is too expensive for normal release preparation.

## `DEC-055` — Record observed benchmark results as bounded evidence, not product guarantees

- **Context:** The populated ASV history now contains useful Python, NumPy,
  pandas, and cross-release observations that help users and reviewers interpret
  the `0.4` benchmark system. Those measurements come from one recorded machine
  and finite repeated samples.
- **Decision:** Maintain `docs/benchmark-results.md` as an evidence snapshot that
  states its host/environment basis and limitations. Keep aggregate ratios
  diagnostic and keep the project release gate separate. Maintain
  `docs/obspy-or-feregion.md` for user selection guidance and explicitly state
  that the current ASV evidence does not provide a like-for-like numeric ObsPy
  speed comparison. Maintain `docs/benchmark-roadmap.md` for unapproved future
  benchmark work.
- **Consequence:** Users can consume the evidence without relying on chat history,
  while documentation does not overstate portability, causality, or comparative
  ObsPy performance.
- **Review trigger:** Material new evidence is acquired, benchmark methodology or
  comparison basis changes, or a direct ObsPy ASV comparator becomes available.

## `DEC-056` — Keep the predecessor benchmark harness authoritative until ASV migration parity closes

- **Context:** The isolated `0.4.0a9` review found material correctness,
  comparability, gate, and failure-state defects in the ASV evidence path. A
  parity audit also found predecessor benchmark roles that had not been migrated,
  including direct ObsPy/source comparators, pandas in-place timings, private
  split/stack diagnostics, and explicit operations-per-second reporting.
- **Decision:** During the remaining `0.4` alpha migration, the standalone
  benchmark runner, `pytest-benchmark` suite, supported-Python Tox matrix, and
  predecessor release comparator remain the authoritative performance-evidence
  path. ASV is a supplementary migration candidate. Do not remove or demote the
  predecessor paths until `REQ-PERF-017` is closed by reviewed real-run parity
  evidence covering cases, metrics, correctness, comparability, failure states,
  and release decisions.
- **Consequence:** The repository temporarily carries both benchmark paths on
  purpose. ASV can accumulate migration evidence and reporting history without
  silently reducing the accepted benchmark surface.
- **Supersedes:** The authority wording in `DEC-053` and `DEC-054`; their ASV
  reporting and workflow mechanisms remain implemented, but they do not establish
  ASV as the primary benchmark authority during migration.
- **Review trigger:** Reviewed parity evidence closes `REQ-PERF-017`, or the
  project explicitly abandons the ASV migration.

## `DEC-057` — Bind ASV timing evidence to semantic oracle, stored version, explicit state, and throughput

- **Context:** `FREG-001` through `FREG-004` show that timing alone is insufficient:
  a valid-shaped wrong result could pass setup, stored ASV semantic version was
  discarded, failure states collapsed, and the release threshold was evaluated
  in elapsed-time rather than throughput space.
- **Decision:** An ASV timing record can support the project release gate only when
  untimed semantic checking passed for that case/load, the retained ASV benchmark
  version maps explicitly to the project case version, the result state is
  measured, and the environment/machine comparison basis is compatible. Use the
  hash-verified pinned ObsPy FE source scanner as the independent geographical
  oracle; derive seismic identity from that geographical oracle plus the packaged
  hierarchy crosswalk. Retain setup/run state sidecars where ASV v2 result JSON
  does not encode the required distinction. Normalize declared operations and
  operations-per-second, and evaluate the accepted >25% slowdown threshold in
  throughput space.
- **Consequence:** Pre-a10 ASV measurements without the new correctness-state
  evidence remain useful exploratory timing/history data but do not become
  authoritative release-gate evidence by reinterpretation.
- **Review trigger:** The semantic oracle changes, ASV gains an equivalent native
  correctness/state contract, result schema changes, or the project changes its
  accepted release-performance rule.

## `DEC-058` — Restore benchmark case and metric parity before completing the ASV migration

- **Context:** The initial ASV migration focused on public lookup cases and lost
  several predecessor diagnostic/comparator roles. That made the new harness
  easier to operate but less informative than the benchmark system it was meant
  to replace.
- **Decision:** Maintain `docs/benchmark-migration-parity.md` as the migration
  ledger. Restore direct ObsPy and pinned-source comparators, seismic name timing,
  pandas in-place paths, internal split-vector and caller-stacking diagnostics,
  and operations-per-second evidence in the ASV candidate. Keep supported-Python
  and release-decision parity explicit. Implementation presence is not replacement
  evidence; predecessor paths remain until their real-run equivalents are reviewed.
- **Consequence:** `reference-comparison` and `diagnostics` are maintained ASV
  campaigns and the release refresh includes them, while predecessor tooling
  remains runnable and authoritative.
- **Review trigger:** Parity review closes the migration, a predecessor metric is
  deliberately retired through an explicit decision, or a new benchmark role is
  accepted.

## `DEC-059` — Promote the `0.4` target to beta without promoting ASV authority

- **Context:** The isolated a9 review identified five material benchmark/evidence
  findings. The a10 source addressed all five with semantic oracle sensitivity,
  retained benchmark-version mapping, throughput-space gating, explicit evidence
  states, and synchronized maintained documentation. Subsequent maintainer-host ASV
  evidence demonstrates current and historical numeric execution, and a controlled
  historical rerun does not reproduce a geographic `0.1`→`0.2` regression while
  showing a material `0.2`→`0.3` seismic improvement. The supplied handoff still lacks
  complete real reference/diagnostic/in-place measurements and end-to-end induction of
  every declared failure state.
- **Decision:** Treat the intended `0.4` benchmark-system functionality as
  substantially complete and advance the target to beta maturity. Beta work is
  stabilization, verification, and migration-parity closure. Keep `REQ-PERF-017` open,
  keep the predecessor benchmark harness authoritative, and keep ASV supplementary
  until reviewed parity evidence explicitly changes that authority decision. Do not
  include the separate geographic-ID→seismic optimization investigation in this
  promotion change.
- **Alternatives considered:** remain alpha until every benchmark migration gate is
  closed; promote ASV authority together with beta; include newly identified runtime
  optimization work in the beta promotion.
- **Consequence:** Package maturity advances without implying release validation or
  benchmark-authority migration. Runtime lookup behavior and the a10 benchmark
  algorithms remain unchanged in the promotion delta. Open benchmark evidence remains
  visible rather than being converted into a favorable gate by maturity alone.
- **Review trigger:** A beta blocker is found, accepted beta scope changes, or reviewed
  `REQ-PERF-017` evidence supports a new benchmark-authority decision.

## `DEC-060` — Verify benchmark environments and provide one evidence handoff

- **Context:** The b1 `reference-comparison` campaign returned success while the direct
  ObsPy timing was stored as `not_applicable`. A retained environment diagnostic showed
  that ObsPy 1.4.2 was installed but failed to import because Setuptools 84 no longer
  supplied `pkg_resources`. The same environment recorded NumPy 1.26.4 as requested but
  actually contained NumPy 2.5.3, and `pip check` reported that pandas 2.1.4 was
  incompatible with that installed NumPy. ASV 0.6.6 installs matrix requirements one at
  a time with upgrade semantics, so requested environment identity alone is insufficient
  evidence for the interpreter state that produced a timing. The benchmark evidence is
  also distributed across ASV results, project sidecars, predecessor outputs, and
  configuration paths.
- **Decision:** Before timing, verify the current ASV environment against its
  `asv-env-info.json` requested requirements, import requested benchmark dependencies,
  and run `pip check`. Retain the observed result under
  `.asv/feregion-environments/`; classify integrity failure as environment/build
  unavailability and fail the affected benchmark rather than converting a required
  dependency failure into `not_applicable`. For the ObsPy 1.4.2 reference profile,
  apply `benchmarks/constraints/reference-comparison.txt` as a process-level pip
  constraint set for the exact NumPy/pandas/ObsPy profile and Setuptools 81.0.0, which
  predates removal of `pkg_resources`. Provide `python -m benchmarks.evidence_bundle`
  to package the complete available machine-readable benchmark preservation set without
  derived HTML.
- **Alternatives considered:** trust ASV environment names; treat broken ObsPy as an
  optional skip; pin Setuptools globally; archive the entire `.asv` directory including
  environments and HTML.
- **Consequence:** Future accepted timings have evidence that requested and observed
  benchmark dependencies agree. The ObsPy compatibility pin remains benchmark-only and
  does not constrain runtime `feregion` users. Evidence handoffs become reproducible and
  inspectable without requiring operators to know internal result paths. Existing b1
  reference timings from the inconsistent environment remain diagnostic only and must be
  replaced by a corrected reference run.
- **Review trigger:** ASV changes its environment installation contract, ObsPy no longer
  requires the compatibility pin, environment metadata schema changes, or another
  evidence family becomes necessary for replay or review.


## `DEC-061` — Bind normalized evidence to campaign profiles and retain report-rebuild proof

- **Context:** Post-b2 normalized `release-compare` evidence exposed a provenance defect: b2 had not been measured in the fixed release-history environment, so the collector accepted same-case b2 rows from the ObsPy `reference-comparison` environment and relabeled them with the release campaign identity. Separately, successful static-site rebuilds were not retained as machine-readable evidence.
- **Decision:** Filter normalized evidence by the ASV environment identities resolved from the campaign's declared profile before assigning campaign identity or applying project release logic. A missing required-profile result remains incomplete. Retain every local `asv publish` rebuild outcome under `.asv/feregion-reports/` with a digest over the retained result/state/run/environment source set and include those records in benchmark handoffs. Do not deliberately corrupt real environments solely to manufacture every rare failure state: `REQ-PERF-009` requires the states to remain distinguishable, which is verified by controlled integration fixtures plus genuine observed applicability/environment failures.
- **Consequence:** Release decisions cannot silently cross environment-profile boundaries, report regeneration becomes auditable without preserving derived HTML, and migration closure no longer depends on contaminating authoritative result stores with synthetic failures.
- **Review trigger:** Campaign profiles gain nontrivial environment-variable naming semantics, ASV changes environment naming, evidence collection gains native campaign provenance, or report publication semantics change.

## `DEC-062` — Complete the `0.4` benchmark migration and promote ASV authority

- **Context:** The reviewed post-b3 evidence handoff, SHA-256
  `087990a7aff4e7c2efaaba4a7bbd0445f4a1edcd2fb4fae8c3776341209848a3`, binds the
  final migration evidence to b3 commit `bc38d96441de9ffb4c7744e34f4aaf78640b7238`. The normalized
  release comparison contains seven measured loads for both `0.4.0a9` and b3 under
  one exact machine/environment context, the throughput gate is complete and does not
  trigger, corrected direct ObsPy/source evidence is retained, fresh predecessor
  standalone/pytest-benchmark/Tox evidence is retained, and the latest report-rebuild
  record shows successful static-site reconstruction from a content-addressed 1,020-file
  preservation set.
- **Decision:** Accept the `REQ-PERF-017` migration vertical slice and close the `0.4`
  benchmark migration. ASV plus the project-owned campaign, semantic-oracle, normalized-
  evidence, and regression-decision layers become the primary benchmark-evidence path.
  Keep the predecessor standalone timer, `pytest-benchmark` suite, Tox benchmark matrix,
  and custom reducers runnable as compatibility/reference tooling and historical
  provenance. They are not a second co-equal benchmark authority. Do not require
  destructive induction of every rare failure state when controlled integration fixtures
  demonstrate state discrimination and retained operational evidence covers genuine
  applicability/environment failures.
- **Rationale:** The accepted evidence closes the defects that previously blocked ASV
  authority: semantic sensitivity, case/metric parity, operations-per-second retention,
  required comparator execution, environment-integrity verification, same-profile release
  comparison, explicit result states, and reproducible report rebuilding. Permanent dual
  authority would conflict with `REQ-PERF-007` and `REQ-PERF-017`.
- **Consequence:** `QG-PERF` and routine release-performance decisions use the ASV-derived
  path. Historical predecessor evidence remains preserved and the predecessor tools may
  still be useful for investigation or compatibility checks. Immediate deletion of those
  tools is not required. High-load resource attribution, report UX, and archive-retention
  policy remain non-blocking roadmap work. Benchmark migration acceptance does not imply
  that unrelated package release-validation gates or external publication approval passed.
- **Supersedes:** The temporary benchmark-authority decision in `DEC-056` and the
  migration-open authority/status portions of `DEC-059`. `DEC-057`, `DEC-058`, and
  `DEC-060` remain applicable technical controls.
- **Review trigger:** A material benchmark semantic/schema change, loss of ASV support,
  evidence that the accepted migration comparison was invalid, or a later requirement to
  replace the primary benchmark infrastructure.

## `DEC-063` — Retain effective benchmark plans and use the previous accepted candidate baseline

- **Context:** The isolated b4 review found that the maintained routine release campaign still
  named `v0.4.0a9` even though the governing requirement and operator guidance define a
  previous-accepted-candidate comparison. It also found that authoritative evidence did not
  retain the full effective campaign contract or exact ASV tool identities.
- **Decision:** Maintain `benchmarks/release-baseline.toml` as the explicit source for the
  accepted prior release-performance candidate and require `release-compare.toml` to match it.
  For the b5 iteration the accepted prior candidate is `v0.4.0b4`. Every campaign run must
  retain one content-addressed effective plan under `.asv/feregion-plans/`, including resolved
  commits, effective repetitions/rounds, sample and append policy, machine/comparability policy,
  requested report steps, source-config hash, and operator-environment ASV/asv-runner identities known before execution. Revision-run records must link to that plan; environment evidence must retain the `asv-runner` actually installed for timed execution; normalized evidence must combine those retained identities without inventing missing historical values.
- **Rationale:** A release gate can only be interpreted if its baseline and effective execution
  contract are reconstructible from retained evidence. Mutable campaign source and ASV
  environment names alone are insufficient provenance.
- **Consequence:** Routine release comparisons cannot silently retain an obsolete baseline, and
  benchmark handoffs can reconstruct the exact run contract without relying on the later source
  tree. Historical records that predate this schema can retain null tool identities.
- **Review trigger:** The baseline-selection policy changes, campaign/report semantics change, or
  ASV exposes a stronger native immutable-run-contract mechanism that can replace the project
  sidecar.

## `DEC-064` — Make release baselines explicit run inputs and scale refresh evidence by decision

- **Context:** b5 repaired a stale release baseline by introducing a synchronized
  `release-baseline.toml`, but this still required a source edit for every accepted
  candidate. The extended review also showed that the normal refresh executed expensive
  full-load, support-matrix, reference, and diagnostic campaigns even when an ordinary
  candidate decision only needed the bounded release gate.
- **Decision:** Keep `release-compare.toml` stable with a `__BASELINE__` placeholder.
  Require the operator to supply the accepted prior candidate or exact commit explicitly
  for release planning, measurement, comparison, and checking. Resolve and retain that
  identity in the content-addressed effective plan. Remove the mutable baseline source
  file. Make the release workflow proportional: the default `release` scope runs the
  bounded gate; `integration` adds smoke; `promotion` adds full-load, supported-Python,
  sparse dependency, and direct-reference evidence. History and diagnostics remain
  explicit additions. `docs/benchmark-operations.md` is the single executable benchmark
  runbook authority.
- **Rationale:** Release intent is volatile decision state, not stable campaign source.
  Explicit run input plus immutable retained provenance removes recurring source churn
  while preserving auditability. Proportional scopes satisfy the complete evidence
  capability without paying its cost for every candidate.
- **Consequence:** Candidate acceptance no longer requires editing benchmark source;
  missing release-baseline intent fails closed. Broad evidence remains available but is
  not implicit. Other documentation may explain benchmark semantics but must link to the
  runbook instead of maintaining duplicate executable workflow instructions.
- **Supersedes:** `DEC-063` only for its source-controlled baseline mechanism. `DEC-063`
  remains controlling for retained effective-plan and tool-identity provenance.
- **Review trigger:** Baseline selection becomes safely derivable from an authorized
  external release registry, campaign scope semantics change, or promotion evidence
  requirements materially change.

## `DEC-065` — Separate AI development provenance from authorship, licensing, and scientific-source rights

- **Context:** Project material has been substantially generated or revised with
  generative-AI systems. Historical package metadata listed OpenAI as an author and
  historical commit subjects used “AI-authored”, conflating development provenance
  with legal or scholarly authorship. Software licensing and upstream FE-data rights
  are separate questions.
- **Decision:** Maintain top-level `AI_PROVENANCE.md` as the development-provenance
  record. Record AI systems there as tooling/provenance, not package authors. Package
  author metadata identifies responsible human project authors/contributors. Avoid
  “AI-authored” terminology for new release/commit labels. Keep LGPL-3.0-only unchanged
  unless separately decided. Preserve upstream FE-data rights as a separate unresolved
  matter. Do not add citation metadata until an actual citation object/basis exists.
- **Alternatives considered:** retain OpenAI as package author; encode AI disclosure in
  the license; add custom AI licensing terms; omit AI provenance; rewrite existing Git
  history; add `CITATION.cff` preemptively.
- **Consequence:** This decision changes development provenance and package authorship
  metadata only. It does not change software permissions, API/runtime/scientific output,
  upstream-data rights, or historical Git records.
- **Review trigger:** outgoing-license policy is reconsidered; material outside
  contributors appear; the AI development process changes substantially; formal
  publication/citation identity emerges; warranties, indemnities, or institutional IP
  ownership become relevant; or material legal developments change the analysis.

## `DEC-066` — Start 0.5 with mechanism measurement before runtime optimization

- **Context:** The accepted `0.4` benchmark system shows that coordinate lookup is no longer the only or clearest performance opportunity. Recent evidence shows public geographical-ID-to-seismic conversion and name-heavy paths can cost substantially more than coordinate lookup, while pandas name-output cost is sensitive to representation and dependency behavior. Aggregate timings do not identify whether validation, Unicode materialization, pandas assignment, or another mechanism dominates.
- **Decision:** Start `0.5.0` with a measurement-only alpha checkpoint. Preserve runtime and public API behavior. Add a bounded optimization investigation that decomposes geographical-ID validation/crosswalk gathering, geographical and seismic name validation/materialization, pandas stages, and matrix/stack/split coordinate paths. Retain the `0.4` ASV system as benchmark authority; use the mechanism probe only as diagnostic evidence. Do not authorize the first implementation alpha until the measurement-checkpoint evidence identifies a material mechanism and a bounded semantic-preserving change.
- **Alternatives considered:** immediately optimize `_integer_region_array`; add a public split-array API first; replace Unicode name arrays; postpone all runtime work until another release.
- **Rationale:** The measurement can distinguish several plausible mechanisms at low cost and can prevent an optimization from targeting unavoidable output materialization or pandas behavior. Existing evidence already makes another broad coordinate-kernel rewrite low priority.
- **Compatibility consequence:** The measurement-only alpha checkpoint has no intended runtime/public compatibility change. A later public interface or deprecation requires a separate decision and migration plan.
- **Review trigger:** measurement-checkpoint evidence is retained and reviewed; a proposed optimization changes public signatures, result representation, error semantics, or compatibility; or new measurements contradict the current hotspot diagnosis.


## `DEC-067` — Replace redundant geographical name-slot validation with the trusted active mask

- **Context:** The measurement checkpoint shows that public geographical-ID-to-seismic conversion spends almost all of its time in vector ID validation. At one million IDs, complete validation is about 55 ms, the Unicode `names[array] == ""` check about 51 ms, the active Boolean-mask check about 3.4 ms, and direct hierarchy gathering about 3.4 ms. Engine construction already rejects any table-used geographical ID whose name is empty and derives `_active_geographic` from exactly the IDs used by the table.
- **Decision:** When `_integer_region_array()` receives the trusted active-geographical mask, use bounds plus that mask as the validity relation and do not gather the Unicode name table again. Keep the historical name-slot check for callers that do not have a trusted validity mask. Do not change public signatures, result representation, coordinate lookup, seismic-name validation, or pandas output representation in this change.
- **Rationale/evidence:** A fixed-CPU alternating predecessor/candidate comparison at one million IDs keeps the unchanged matrix lookup control approximately flat while geographical-ID-to-seismic conversion improves by about 7.6x and geographical name conversion by about 2.15x. Untouched seismic-name conversion remains approximately flat. This discriminates the targeted mechanism from general host speed variation.
- **Compatibility consequence:** Public success/failure categories remain unchanged. Inactive geographical IDs remain invalid even when a historical/custom name slot is populated. The optimization depends on the constructor invariant that every active geographical ID has a non-empty name.
- **Review trigger:** Constructor active-ID/name invariants change; a custom-engine regression contradicts equivalent validity; candidate measurements fail to reproduce the mechanism; or a broader validity representation is proposed for seismic IDs.

## `DEC-068` — Cache seismic-name validity independently of crosswalk membership

- **Context:** On exact `0.5.0a2`, the 1M-ID seismic-name path still spends a material fraction of its time re-reading the fixed-width Unicode seismic-name table only to test whether selected slots are empty. A fixed-CPU diagnostic measured complete validation at about 31–38 ms, the Unicode empty-slot check at about 31–39 ms, a Boolean validity-mask check at about 1.4 ms, and unavoidable name gathering at about 23–26 ms. Custom engines may also define a named seismic identifier that no geographical region currently references.
- **Decision:** At engine construction, derive a read-only seismic validity mask from non-empty seismic-name slots. Vector seismic-name validation must use bounds plus that mask. Do not derive validity from geographical-to-seismic crosswalk membership. Preserve the historical unknown-ID diagnostic for empty or out-of-range seismic slots. Scalar lookup and public signatures remain unchanged.
- **Rationale/evidence:** A mutation that derived the mask only from crosswalk membership fails the custom-engine regression for a named unreferenced seismic ID. In five fixed-CPU alternating predecessor/candidate pairs at 1M IDs, unchanged geographical controls remain approximately flat while seismic-name conversion improves from a median of about 56.6 ms to about 26.2 ms, approximately 2.16x.
- **Compatibility consequence:** Public result shapes, dtypes, values, exception classes, and custom-engine queryability remain unchanged. The default engine adds only a small internal Boolean mask. No pandas representation or public batch interface changes in this decision.
- **Review trigger:** Seismic-name validity semantics change; seismic names become mutable; a public historical/unnamed-ID capability is added; or later evidence shows that the cached relation no longer matches scalar name-table validity.

## `DEC-069` — Gather pandas names directly in the existing object representation

- **Context:** After the core validation optimizations, 1M-row pandas name output remained dominated by conversion/assignment rather than coordinate lookup. On `0.5.0a3`, geographical names measured about 118 ms and seismic names about 143 ms for copy-return lookup, while numbers-only controls were about 13 ms. pandas stores the resulting name columns as `object`, but the adapter first asked the core API to materialize a large fixed-width Unicode result and then pandas converted it again. A diagnostic object-table gather produced identical values and observed column dtype with much lower cost.
- **Decision:** For pandas operations only, when region numbers were produced by the same engine in the current lookup, gather names directly from that selected engine's small name table converted to object form. Do not call the public vector name-conversion path for those trusted engine-produced IDs. Keep the public core Unicode return contract unchanged. Keep the existing pandas name-column representation and copy/in-place behavior.
- **Rationale/evidence:** Engine construction proves that every geographical ID produced by its table has a name and every seismic ID reachable through its active hierarchy has a name. The adapter already trusts same-engine split-vector lookup under earlier optimization decisions. Five fixed-CPU alternating predecessor/candidate pairs at 1M rows show about 4.92x improvement for geographical copy name output and 6.20x for seismic copy name output, with numbers-only controls approximately flat; copy/in-place values and observed object dtypes are unchanged.
- **Compatibility consequence:** Public pandas signatures, values, output columns, copy/in-place semantics, selected-engine behavior, and core NumPy name-return representation are unchanged. This decision does not authorize a categorical/string-extension result representation.
- **Review trigger:** pandas changes the assignment/result representation for object arrays; engine-produced ID/name invariants change; the adapter gains lazy/extension-array output; or supported-version evidence shows a compatibility difference.

## `DEC-070` — Close 0.5 on the matrix API and defer an additive split-vector interface to 0.6

- **Context:** After `0.5.0a4`, the remaining public coordinate-shape question was measured in fresh fixed-CPU processes at 100k, 1M, and 5M points. Pre-stacked geographical matrix lookup was about 1.35–1.52x slower than the internal split-vector path; caller stacking plus matrix lookup was about 1.47–1.68x slower. Seismic ratios were similar. At 5M points, geographical matrix/split medians were about 86.6/60.7 ms and caller-stack/split about 96.1/60.7 ms.
- **Mechanism:** Stage probes show that C-order matrix columns are strided. At 5M points, validation on strided columns measured about 27.6 ms versus 16.0 ms on contiguous vectors, and validated lookup about 66.3 ms versus 60.4 ms. Copying/transposing the full coordinate matrix into contiguous vectors recovered only part of the gap while requiring an additional coordinate-sized temporary (about 80 MB for 5M float64 coordinate pairs).
- **Decision:** Keep the supported public `(n, 2)` batch interface unchanged through `0.5`; do not deprecate it. Do not add a public split-vector interface during beta stabilization. Treat the existing-contract optimization scope as substantially complete after `DEC-067` through `DEC-069`. Open an additive split-vector API as a `0.6` design candidate, where naming, typing, shape/error semantics, broadcasting policy, compatibility, and direct matrix/split performance can be reviewed as one public-contract change.
- **Rationale:** The remaining gap is material for callers that already own separate vectors, but the most direct matrix-only repair trades substantial temporary memory for partial speed recovery. The internal split path already serves package adapters such as pandas. A successor additive API can expose the demonstrated capability without silently changing the current matrix contract.
- **Compatibility consequence:** `0.5` adds no new public coordinate interface and removes none. Existing generic and explicit matrix batch APIs remain supported. No deprecation is authorized by this decision.
- **Review trigger:** A concrete external consumer requires split vectors, new evidence eliminates the gap without a material resource trade-off, or `0.6` public-interface design begins.

## `DEC-071` — Keep user-oriented “What’s New” guides separate from the changelog and normative contracts

- **Context:** The repository already preserves detailed candidate history in `CHANGELOG.md`
  and normative behavior in maintained requirements/design/QA documents. The `0.5` line now
  contains several evidence-backed internal optimizations whose user value, rationale,
  compatibility consequences, and usage implications are difficult to understand from terse
  change bullets alone. Expanding the changelog into long-form explanatory prose would weaken
  its role as a concise historical record, while putting promotional or tutorial material into
  normative contracts would mix information roles.
- **Decision:** Add `docs/whats-new-0.5.md` as the user-facing narrative guide for the `0.5`
  release line and link it from `README.md`. A “What’s New” guide may explain motivation,
  practical impact, measured evidence with limitations, compatibility/migration implications,
  release-by-release progression, and supported usage examples. It must derive behavioral
  claims from the maintained contract and retained evidence. It does not create requirements,
  override `CHANGELOG.md`, or redefine verification status. Future minor release lines may use
  the same `docs/whats-new-X.Y.md` pattern when a narrative guide materially helps users.
- **Alternatives considered:** Expand `CHANGELOG.md` into long-form release essays; put release
  marketing/rationale in `README.md`; add version-specific prose to maintained normative
  documents; or provide no narrative release documentation. The first three mix information
  roles or create avoidable duplication, while the last leaves the measured value and upgrade
  implications of a performance-focused release difficult to discover.
- **Evidence/assumptions:** `0.5.0a1` through `0.5.0b1` already retain candidate-specific change
  records, decisions, mechanism measurements, compatibility conclusions, and public examples.
  The new guide can therefore synthesize existing project evidence without inventing new
  product behavior or benchmark guarantees.
- **Compatibility consequence:** Documentation only. Runtime behavior, public APIs, FE data,
  dependencies, benchmark semantics, and deprecation status are unchanged. `CHANGELOG.md`
  remains the concise candidate history, and maintained requirement/design/QA documents remain
  authoritative for normative behavior.
- **Review trigger:** The guide drifts from maintained contracts/evidence; users need generated
  documentation navigation rather than repository Markdown; release-note maintenance becomes
  duplicative; or a future release requires a different documentation information architecture.

## `DEC-072` — Maintain one cumulative “What’s New” history across all minor lines

- **Context:** `DEC-071` introduced `docs/whats-new-0.5.md` as an optional narrative
  guide for one minor line. The project owner has now made that role permanent and
  cumulative: users must be able to read one maintained release-history document that
  covers all previous minor lines and is updated with every future release. A set of
  optional per-minor files would permit historical gaps and would make maintenance
  dependent on convention rather than the release contract.
- **Decision:** Supersede the optional per-minor publication pattern from `DEC-071` with
  one stable `docs/whats-new.md` document. Backfill one chapter for each historical
  minor line in `CHANGELOG.md`; within each chapter retain an exact-version subsection
  for every recorded candidate/release. Add `REQ-REPO-012`, README discovery,
  verification traceability, and repository synchronization tests. Every future
  candidate must update the same document, and every future minor line must add one new
  chapter. Keep `CHANGELOG.md` as the concise historical source record and keep
  requirements/decisions/QA authoritative for normative behavior.
- **Rationale/evidence:** The cumulative structure gives users one durable discovery
  surface for upgrade rationale, examples, compatibility context, and the evolution of
  the package. Mechanical synchronization against `CHANGELOG.md` makes omission
  detectable without treating the explanatory prose as an independent behavioral
  authority. Historical chapters can synthesize the already-maintained changelog and
  decision evidence without inventing retroactive product claims.
- **Compatibility consequence:** Documentation/repository-maintenance contract only.
  Runtime behavior, public APIs, FE data, dependency behavior, benchmark semantics, and
  deprecation status are unchanged. The old `docs/whats-new-0.5.md` path is removed from
  the maintained source in favor of the stable cumulative path.
- **Review trigger:** The project adopts a generated documentation site or another
  first-class release-history surface that can enforce equivalent historical coverage;
  `CHANGELOG.md` changes its version-record role; or maintaining detailed historical
  prose becomes materially misleading or disproportionate.

## `DEC-073` — Rebase the 0.5 line onto committed 0.4.0b10 and preserve branch identifiers

- **Context:** `0.5.0a1` through `0.5.0b3` developed from the earlier `0.4.0b6` semantic baseline while the `0.4` line independently advanced through `0.4.0b10`. The later 0.4 candidates add provenance, repository/evidence containment, delivery-manifest hardening, review-closure regressions, documentation corrections, and formatting fixes that the active 0.5 line must inherit. Parallel development also allocated `DEC-065` and `REQ-REPO-011` independently on both branches.
- **Decision:** Make exact committed `0.4.0b10` the predecessor for the rebased 0.5 line and reapply the substantive 0.5 delta without discarding later 0.4 changes. Preserve the authoritative 0.4 identifiers: `DEC-065` remains the AI-development-provenance decision and `REQ-REPO-011` remains the repository/evidence containment requirement. Renumber the maintained 0.5 decision sequence to `DEC-066..072` and the cumulative What’s New requirement to `REQ-REPO-012`. Preserve previously issued 0.5 archives unchanged as historical evidence; their old identifiers describe those exact historical bytes.
- **Compatibility consequence:** The rebase itself introduces no intended public API, FE lookup-result, CLI, data, dependency, or deprecation change. The 0.5 runtime optimizations and `DEC-070` decision to keep the matrix API supported remain substantive 0.5 behavior.
- **Verification requirement:** Compare the rebased candidate against both exact `0.4.0b10` and exact `0.5.0b3`; run repository/contract and runtime regressions; verify identifier uniqueness and cumulative release-history coverage; and retain an exact `0.4.0b10`→rebased-0.5 patch/replay record.
- **Review trigger:** A later accepted 0.4 predecessor supersedes `0.4.0b10`; rebase verification exposes a semantic conflict; or a future lineage change requires another identifier reconciliation.

## `DEC-074` — Expose equal-length one-dimensional split-vector lookup as an additive 0.6 API

- **Context:** `DEC-070` retained the `(n, 2)` matrix batch API through 0.5 but measured a material gap when callers already own separate longitude and latitude vectors. The existing private split kernel already enforces one-dimensional equal-shape real numeric inputs, no broadcasting, source-dtype-preserving validation, empty-vector behavior, and the same FE cell-ownership kernel as matrix lookup. pandas already depends on that path.
- **Decision:** Add `lookup_geographic_numbers_from_vectors(longitude, latitude)` and `lookup_seismic_numbers_from_vectors(longitude, latitude)` as public `FlinnEngdahlLookup` methods and top-level `feregion` functions. Inputs must be equal-shape one-dimensional real numeric array-like values; broadcasting is not supported. Preserve the existing matrix APIs without deprecation. Preserve geographical `uint16[n]` and seismic `uint8[n]` results, empty-vector behavior, non-contiguous one-dimensional inputs, coordinate exception classes, source-dtype-preserving validation, and explicit-engine hierarchy semantics. Keep the established private helpers as implementation seams for historical benchmark/regression evidence rather than making their names part of the public contract. Once equivalence is established, pandas should call the public engine methods so package adapters no longer depend on a private duplicate surface.
- **Rationale/evidence:** This is the smallest interface that exposes the already-measured capability without changing FE semantics, output representations, matrix behavior, or memory policy. It avoids a required `(n, 2)` materialization for callers with separate vectors and avoids introducing broadcasting semantics without a demonstrated use case. Predecessor-sensitive tests must fail on exact 0.5 because the public methods/functions do not exist there. Direct public matrix/split measurements must confirm that wrapper overhead does not erase the observed advantage before beta promotion.
- **Compatibility consequence:** The change is additive. Existing scalar, matrix, compatibility-alias, pandas, CLI, GeoJSON, result-dtype, and exception contracts remain supported. No deprecation or representation change is authorized.
- **Review trigger:** A concrete broadcasting use case emerges; equal-length vector semantics prove insufficient; public wrapper overhead removes the measured benefit; pandas/public semantics diverge; or a future release proposes deprecating the matrix route.

## `DEC-075` — Rebase the 0.6 line onto committed 0.5.0b5 and preserve committed identifiers

- **Context:** `0.6.0a1` through `0.6.0a3` were developed from the earlier `0.5.0b3` handoff while the 0.5 line advanced through committed `0.5.0b5`. The later 0.5 candidates inherit committed `0.4.0b10`, add provenance and delivery/evidence hardening, apply review closures and formatting/type corrections, and allocate identifiers that collide with the pre-rebase 0.6 contract (`DEC-072`, `REQ-TEST-023`, and `REQ-PERF-032`).
- **Decision:** Make exact committed `0.5.0b5` the predecessor for the active 0.6 line and reapply the substantive 0.6 delta without discarding b5 changes. Preserve committed b5 identifiers unchanged. Allocate the split API decision as `DEC-074`, the split regression requirement as `REQ-TEST-024`, and the split performance requirement as `REQ-PERF-033`. Preserve previously issued 0.6.0a1-a3 archives and their identifiers as historical evidence rather than rewriting them.
- **Compatibility consequence:** The rebase itself introduces no intended FE lookup-result, CLI, GeoJSON, data, dependency, deprecation, or public representation change. The additive split-vector API remains the only new 0.6 runtime surface relative to b5, and existing matrix APIs remain supported.
- **Verification requirement:** Demonstrate predecessor sensitivity on exact b5, run the complete candidate suite and static/package checks available in the environment, compare the rebased source against b5 and pre-rebase a3 for unexpected runtime changes, retain direct split performance evidence, and retain an exact b5-to-a4 patch/replay record.
- **Review trigger:** A later accepted 0.5 predecessor supersedes b5; rebase verification exposes semantic drift; identifier conflicts recur; or beta-promotion evidence requires a contract change.


## `DEC-076` — Normalize the active 0.6 line onto committed 0.5.0b6

- **Context:** The cumulative 0.6.0a4 patch is based on exact committed `0.5.0b5`, while `0.5.0b6` adds the documented local benchmark comparison without changing runtime behavior. The current integration must inherit b6's release documentation and preserve the substantive a1–a4 split-vector implementation and assurance work.
- **Decision:** Normalize the active 0.6 line onto exact committed `0.5.0b6`, preserve b6's benchmark results and identifier history, and carry forward the cumulative a1–a4 0.6 changes as the next alpha candidate. Keep matrix APIs supported without deprecation. No tag or handoff is part of this integration.
- **Compatibility consequence:** The normalization adds no intended FE lookup-result, CLI, GeoJSON, data, dependency, or public result-representation change beyond the already adopted additive split-vector API in `DEC-074`.
- **Verification requirement:** Run Ruff, strict mypy, the repository test suite, and maintained benchmark comparisons from the normalized candidate against exact `v0.5.0b6` and `v0.3.0b1`; retain direct ASV evidence outside the staged source changes.
- **Review trigger:** A later accepted 0.5 predecessor supersedes b6; normalization changes the accepted split-vector contract; or benchmark evidence requires a design reassessment.

## `DEC-077` — Stabilize 0.6 beta with task-oriented user documentation and bounded performance guidance

- **Context:** The 0.6 split-vector API has converged technically, exact `0.6.0a5` hosted CI passed the configured compatibility/static/package/source-oracle jobs, and the maintained `0.5.0b6` to `0.6.0a5` release comparison did not trigger the performance regression rule. A CPS/SQG pre-beta self-review found that the runtime contract was stronger than its user-facing information architecture: the README still taught geographical compatibility aliases first, detailed usage nuances were distributed across several artifacts, and the maintained benchmark summary had not yet incorporated the accepted 0.6 comparison evidence.
- **Decision:** Enter the 0.6 beta line without changing FE lookup semantics. Add `docs/user-guide.md` as the stable task-oriented user guide governed by `REQ-REPO-013`; teach explicit geographical/seismic APIs before compatibility aliases; document matrix-versus-split selection by natural input representation; keep coordinate, boundary, dtype, conversion, pandas/CSV/GeoJSON, custom-engine, error, and provenance nuances discoverable from the user guide; and keep quantitative performance claims tied to exact measured revisions/environments and interpretation limits. Preserve `docs/whats-new.md` as release history and `docs/benchmark-results.md` as the detailed observation record instead of making either artifact serve as the general usage guide.
- **Compatibility consequence:** No public runtime API is removed or deprecated. Generic geographical aliases remain supported compatibility interfaces. Matrix and split-vector APIs remain co-canonical for their natural input representations. The first beta candidate changes version/maturity metadata, user documentation, docstrings, documentation synchronization tests, and retained contract/traceability text; no FE table, hierarchy, output representation, dependency, CLI, pandas, or GeoJSON runtime behavior change is intended.
- **Verification requirement:** Run the complete runtime suite and documentation synchronization tests on the exact beta candidate; demonstrate that README links the stable user guide and teaches the explicit interfaces; verify that the guide covers the required task/nuance/performance sections; retain the pre-beta documentation self-review and exact-candidate split benchmark in delivery evidence; and keep exact-candidate hosted CI requirements visible until the beta commit itself runs in CI.
- **Review trigger:** A public interface or important limitation changes; performance evidence materially changes the user recommendation; compatibility aliases are proposed for deprecation; generated documentation replaces the current Markdown information architecture; or user-task review shows that callers cannot reliably select or diagnose the supported interfaces.

## `DEC-078` — Use a distinct successor beta identity for the packaging-evidence correction

- **Context:** Isolated review of the first 0.6 beta delivery accepted its authoritative source state but found that the retained sdist differed from that source state by one non-semantic trailing blank line. A later delivery-only repair rebuilt distributions correctly, but changing delivery bytes does not change or replace the identity of the already issued source or delivery artifacts.
- **Decision:** Preserve every issued source, distribution, and delivery identity as immutable provenance. Carry the accepted beta source behavior into a distinct successor beta identity, update only the version/release documentation and packaging-verification mechanism needed for that successor, and build all successor distributions after the successor source state is frozen. Add `REQ-PKG-022` and a source-to-sdist parity verifier so retained exact-target sdist evidence must match every source-controlled member byte-for-byte.
- **Compatibility consequence:** Installed runtime semantics are unchanged apart from the public package version identity. No FE data, hierarchy, public API, dependency, CLI, pandas, GeoJSON, matrix/split, or compatibility-alias behavior is changed by this decision.
- **Verification requirement:** Demonstrate predecessor-to-successor patch replay against the exact accepted beta source; run the complete candidate suite; build wheel and sdist from the frozen successor source; verify every source-controlled sdist member against source authority; re-inspect wheel contents and installation smoke; and bind the resulting distribution hashes to a new delivery manifest/checksum set.
- **Review trigger:** A future release process proposes replacing an issued artifact in place, source/distribution parity fails again, packaging metadata requires an intentional source-member transformation, or a new distribution format needs its own exact-source binding rule.


## `DEC-079` — Introduce geographical compatibility-name deprecation in 0.7

- **Context:** Explicit geographical and seismic APIs now distinguish two different FE
  result levels. The old generic names unambiguously mean geographical regions, but
  obscure that distinction for new consumers. `Region` is the same runtime class as
  `GeographicRegion`, and downstream code may depend on that identity.
- **Decision:** During 0.7, retain the five root generic geographical callables,
  matching five explicit-engine methods, and `Region` in both public import locations.
  Calls emit one actionable caller-site `DeprecationWarning` and delegate directly to
  canonical geographical operations. A module `__getattr__` exposes `Region` with an
  import-time warning, preserving the original class identity and static alias under
  `TYPE_CHECKING`. Do not add a subclass or proxy. Preserve canonical scalar, matrix,
  split-vector, geographic/seismic, conversion, pandas, CLI, GeoJSON, explicit-engine,
  and exception contracts without modification.
- **Alternatives:** Retain generic names without warnings (continued ambiguity);
  remove aliases immediately (unapproved break); subclass/proxy `Region` (would break
  type identity); introduce a generalized level selector (unnecessary dispatch);
  warn from the `GeographicRegion` constructor (would penalize canonical calls).
- **Compatibility:** Deprecated calls still return identical values/errors but now
  emit suppressible warnings. Warnings-as-errors intentionally make legacy use
  observable. The class identity, constructor, dataclass and pickling remain stable.
  No removal version or deprecation duration is promised. Matrix and split-vector
  inputs remain co-canonical according to the representation already held.
- **Evidence needed:** Focused warning/import/typing tests, predecessor warning
  sensitivity, full scientific and adapter regressions, docs synchronization,
  supported-runtime/static/packaging gates and exact predecessor patch replay.
- **Review trigger:** Real consumer incompatibility, warning/import-frame differences
  across supported Python versions, or a future explicitly authorized removal plan.


## `DEC-080` — Keep 0.7 review closure separate from promotion acceptance

- **Context:** Isolated review of `0.7.0a1` delivery `d002` found a likely Ruff import-order/formatting failure (`ISR-F002`) without an executable pinned Ruff diagnostic. It also recorded absent promotion evidence (`ISR-F001`) and an unverified interpreter-frame dependency in `Region` imports. No runtime regression was reproduced.
- **Decision:** Issue the next alpha source candidate for narrowly bounded formatting/import corrections without changing deprecation semantics or public behavior. Preserve the exact reviewed `0.7.0a1` candidate. Do not redesign the import-frame mechanism without cross-runtime failure evidence; use the existing supported-Python CI test matrix to evaluate the warning/import regressions. Treat `ISR-F001` as a promotion gate, not as an implementation defect.
- **Alternatives:** Retroactively modify the issued `0.7.0a1` source (rejected: destroys immutable identity); redesign `Region` warning dispatch speculatively (rejected: creates compatibility risk without observed failure); declare promotion-ready on local pytest/build results (rejected: does not satisfy accepted release gates).
- **Compatibility consequence:** Import layout, line wrapping, version identity, changelog and decisions only. Warning message strings, classes, dispatch targets, `Region` identity, FE assets, algorithms, public runtime contracts and dependency declarations remain unchanged.
- **Verification requirement:** Demonstrate new-candidate behavior/regression preservation, changed-path inspection, exact `0.7.0a1` patch replay, and rebuilt source/sdist parity. Obtain pinned Ruff/mypy and supported-runtime/lock/oracle/performance evidence from the frozen candidate before any promotion claim; report unavailable checks explicitly.
- **Review trigger:** A supported interpreter produces differing import/warning behavior; pinned Ruff produces further diagnostics; exact source/dependency promotion checks become available; or a new compatibility decision is proposed.


## `DEC-081` — Extend verified Python compatibility through CPython 3.15

- **Context:** The package contract and tox/hosted matrices covered CPython 3.11–3.14. A locally available CPython 3.15 release candidate permits early compatibility checks, and the next 0.7 alpha is the active release vehicle.
- **Decision:** Keep Python 3.11 as the minimum and add CPython 3.15 to package classifiers, the lock-backed tox test/benchmark matrix, hosted test matrix, and maintained compatibility contracts. Pin the supported-Python ASV profile to NumPy 2.5.2 and pandas 3.0.6 so all declared interpreters can resolve the same reviewed pair. Compare Python 3.14 and 3.15 using identical lock-selected dependencies and benchmark workload. Treat local 3.15.0rc2 success as release-candidate evidence, not evidence for the final interpreter or hosted CI.
- **Alternatives considered:** wait for final CPython 3.15; declare support without executing it; raise the Python minimum. Keep the minimum unchanged and record the interpreter stage and evidence limits.
- **Compatibility consequence:** Package runtime requirements remain `>=3.11`; no runtime API or behavior changes. Python 3.15 becomes an explicit tested target, subject to the release-candidate and local-evidence boundary.
- **Verification requirement:** Refresh and check `uv.lock` with Python 3.15; run the complete lock-backed tox suite; target mypy at Python 3.15; build distributions; compare benchmark results on 3.14 and 3.15 with the same dependency set and host; and run hosted CI on the exact successor source before treating final 3.15 support as externally verified.
- **Supersession:** This decision updates the active interpreter matrix and supported-Python benchmark profile recorded by `DEC-011`, `DEC-014`, and `DEC-062`, and mypy's target-version selection recorded by `DEC-029`. Those entries retain the versions and rationale current when they were adopted.
- **Review trigger:** Final CPython 3.15 differs from the tested RC in a way affecting package behavior, required locked dependencies cannot support it, or hosted CI exposes a compatibility failure.


## `DEC-082` — Make deprecation migration documentation current before beta assessment

- **Context:** The 0.7 a3 implementation already deprecates the historical geographical aliases, but cumulative 0.1/0.5 guide chapters still displayed generic API calls as normal usage; the current a3 guide also stated hosted CI had not yet executed. Exact a3 GitHub CI subsequently passed on 2026-10-21.
- **Decision:** Use canonical explicit geographical/seismic examples in maintained current-use guidance, including historical feature explanations (with introduction chronology preserved). Identify which callables and alias import locations warn and which supported interfaces do not; state that no removal date is scheduled. Record later a3 hosted CI as a version-scoped observation, not retroactive validation of a4. Issue a separate a4 documentation-only source candidate rather than changing a3 source bytes.
- **Alternatives:** Leave historical examples operational but warning-producing without annotation (rejected: misleading for users); rewrite historical behavior as though 0.1/0.5 deprecated names at issue (rejected: false chronology); add further runtime deprecations (rejected: outside approved scope); label a4 as having passed a3 CI (rejected: wrong verification target).
- **Compatibility:** Package version and docs/tests only. No change to runtime code, FE data, warning conditions, package dependency ranges, CLI, pandas, GeoJSON, or matrix/split-vector operations.
- **Verification:** Review all maintained Markdown occurrences of the deprecated surface, enforce that current guide examples use canonical APIs, run regression tests, verify source-only delta and replay, and obtain exact a4 hosted CI before any claim that a4 itself passed CI.
- **Review trigger:** A deprecation or removal plan changes, a canonical example fails, supported type names change, a new current-facing document is introduced, or a4 CI/reviewer detects disagreement.

## `DEC-083` — Enter 0.7 beta after deprecation migration documentation completion

- **Context:** The 0.7 Tranche-A contract was implemented by a1, static-quality review corrections were captured by a2, Python 3.15 support was added in a3, and the a4 source completed the documentation-migration consistency pass. Exact a3 GitHub CI run 39536379732 passed the configured tests across Python 3.11–3.15, minimum dependencies, static/packaging, ASV contract and installed ObsPy oracle; the optional live ISC job was skipped. a4 is an issued immutable source candidate and its own complete hosted gate was not observed.
- **Decision:** Mark the intended 0.7 functionality substantially complete and issue a distinct first beta-maturity source candidate in the 0.7 line from the already-issued a4 source, with only version/maturity metadata, maintained documentation/status and decision bookkeeping. Continue stabilization under the accepted 0.7 scope. Do not add optional custom-engine or `get_default_lookup()` deprecations; do not remove the historical geographical names or alter `Region` class identity.
- **Alternatives:** Leave mature Tranche-A work in alpha solely because a4 changes documentation (rejected as a maturity mismatch); retroactively relabel a4 as b1 (rejected because its issued identity and bytes are immutable); treat a3 CI as full b1 release validation (rejected: mismatched source identities); implement additional API removals before beta (not authorized by the 0.7 contract).
- **Compatibility:** No FE assets, numeric lookup algorithm, exception behavior, warnings, public signatures, pandas, CLI, GeoJSON, dependency bounds, or matrix/split semantics change. The package version and development-status classifier advance to beta. The historical a1–a4 records remain unchanged.
- **Verification and approval boundary:** Verify exact-source patch replay, version/classifier/runtime synchronization, contract/usage docs, regression tests and distribution parity on b1. Required exact b1 CI/lock/static/source-oracle, applicable ASV release-performance evidence, final Python 3.15 qualification as required, and source-data licensing disposition remain separate; successful candidate creation is not external publication or approval.
- **Review trigger:** b1 verification reveals a behavioral or typing discrepancy, an applicable release gate fails, new accepted feature scope emerges, or a scientific/provenance review changes publication conditions.


## `DEC-084` — Correct verified beta defects and contain ambiguous release evidence

- **Context:** The 2026-12-03 deep review found a reproduced NumPy signed-integer scalar classification error, inspection-array invariant weakness, adapter selection/winding errors, and ambiguous benchmark evidence.
- **Decision:** Apply the bounded corrective beta plan. Reject active masks, allow empty/all-false masks and explicit empty output labels, require flat unique coordinate selectors, and return detached engine inspection snapshots. Engine serialization internals are not supported as a public contract. Preserve the Tranche-A aliases and source data. Reject duplicate records and invalid measurements, bind new results to fresh invocation markers, and retain unbound historical results only as diagnostic. Separate Python 3.11 dependency stratum based on the verified predecessor lock.
- **Compatibility:** Valid numerical lookup behavior is preserved except the corrected signed boundary. Active masks and ambiguous selectors now fail explicitly. Public engine constructor arguments and inspection names remain; snapshot identity/field layout is not guaranteed. Standalone canonical timings carry a new methodology identity.
- **Verification:** Execute predecessor-sensitive regressions and ordinary tests; require exact locked compatibility, scientific oracle, static/packaging and real ASV provenance/performance checks before stronger release acceptance. External publication and rights disposition are not authorized.
- **Supersession:** Updates the supported-Python benchmark dependency profile of `DEC-081` and clarifies engine inspection semantics. Historic records remain unchanged.

## `DEC-085` — Separate release eligibility from diagnostic evidence and isolate sessions

- **Context:** The isolated corrective-beta review reproduced false acceptance of summary-only and mismatched repetition evidence. A shared result namespace also conflicts with normal refresh ordering and freshness checks.
- **Decision:** A qualifying release check selects one sealed invocation-owned campaign session containing both revisions' independently bound runs. Require raw samples and comparable effective measurement controls, observed environment and harness identities, in addition to passed correctness and result/marker bindings. Retain ASV 0.6.6 / runner 0.3.1 v2 median/count semantics as the initial bounded adapter contract; unknown layouts and unsupported versions remain diagnostic pending explicit verification. Preserve the existing regression threshold. Do not append qualifying results or reuse a session identity. Reports use disposable projections; shared diagnostics and sealed-session reports remain separate in the initial implementation. Complete combined retained-history reporting remains required work, not a removed obligation.
- **Compatibility:** No numerical engine, FE data, additional deprecation, public signature, or exception policy change. Retain DEC-069 object-dtype name-column contract pending supported-version evidence. Historical diagnostics retain their weaker evidence authority; current-schema arithmetic must be valid.
- **Verification:** Require negative retained-result fixtures, predecessor-sensitive probes, independent geometry equivalence and task-isolated examples. Real ASV execution, repeated refresh, recovery, promotion and report projection checks must pass before the benchmark mechanism is qualified. Synthetic records and executable stubs are not real measurement evidence. Exact locked matrix, static checks, scientific oracles, release comparison and redistribution disposition remain gates.
- **Alternatives:** Requiring identical full-plan hashes rejects harmless invocation metadata; accepting individually bound but incomparable summaries is unsafe. Shared overwrite-and-rebind risks loss of qualifying evidence. Prefer isolated sessions; reconsider a verified archive-and-fresh-run route only if real integration disproves viability.
- **Supersession:** Refines the benchmark evidence lifecycle introduced by DEC-084. Historical evidence retains its original scope.

## `DEC-086` — Combined history as a derived, source-labelled projection

- **Context:** DEC-085 separates qualifying session storage from shared diagnostic history. ASV graphs use result parameters and environment variables to identify series; its publisher filters by revision branches.
- **Decision:** Build a disposable ASV v2 report projection from shared diagnostic results and every intact sealed session. Distinguish original source and environment in reporting-only dimensions; retain original samples and statistics without merging or replacing overlapping measurements. Include a source map with hashes and explicit failed/started-session exclusions. Select local revision branches covering retained commits. Reject incompatible case catalogs, conflicting machine metadata, unavailable revisions, duplicate source-local identities or invalid seals instead of silently omitting measurements. Preserve previous HTML on a failed build. The ordinary refresh and publication staging use this same projection; report-only data never enters the release comparator.
- **Compatibility:** Separate diagnostic and session reports remain available. Combined display for mutually incompatible historical catalogs is not established; this is a fail-closed limitation, not removal of REQ-PERF-024. No new runtime contract or deprecation.
- **Verification:** Require source-preservation and overlapping-result fixtures, deterministic source map, failure/recovery and branch-selection checks. The actual ASV parser/publisher and timing lifecycle must be exercised with the pinned toolchain; stubs do not establish this.
- **Supersession:** Refines only the report-projection part of DEC-085.

## `DEC-087` — Managed ASV runner reproducibility and checkpoint integration

- **Context:** The supplied b4 correction checkpoint reproduced pandas 3.x name-column dtype drift and static-quality issues. Its real ASV diagnostic initially failed eligibility because the timed environment installed asv-runner 0.3.2 independently of the operator lock. A manual pip constraint to 0.3.1 restored completeness for two original b3/b4 sessions. Opposite execution orders produced different threshold outcomes; no cause or product performance regression was established.
- **Decision:** Adopt the checkpoint's bounded code, typing, test and formatting corrections. Preserve DEC-069's object dtype contract. Pin the supported ASV and runner versions in the operator dependency declarations; propagate the maintained runner constraint into managed ASV installs, compose the reference profile's constraints, separate pre-pin caches and verify the observed timed runner before timing. Select only cache metadata for evidence export, preserving the no-follow boundary without walking unrelated installed executables. Preserve historical results and their measured identities. Do not change the numerical engine, public API, deprecation scope, benchmark workload or threshold.
- **Alternatives:** Widening the evidence adapter to unverified runner versions would relax a qualification boundary; pinning only the operator lock does not govern the timed environment. Changing the ASV matrix environment name would disrupt historical result selection. Version-scoped cache plus pip constraints retains existing names and preserves old caches.
- **Verification:** Test operator declarations and subprocess constraint propagation, missing-constraint failure, observed-runner mismatch, metadata preservation, and re-evaluation of retained genuine predecessor sessions. Native successor installs and full lifecycle/compatibility/performance gates require the dependency-enabled host. Predecessor tests and diagnostic timings are not exact successor qualification.
- **Supersession:** Refines DEC-085/086's benchmark integration and preserves DEC-069. No new public representation, license or publication decision.


## `DEC-088` — Bind operator execution and aggregate-statistics provenance

- **Context:** The benchmark wrapper observes package versions in its Python environment but previously invoked the PATH-resolved ASV executable. ASV 0.6.6 imports its statistics function from the operator's asv-runner. The timed runner check alone does not establish this aggregate-statistics implementation.
- **Decision:** Launch managed ASV operations with the wrapper's interpreter and reject unsupported operator ASV/runner versions before timing-plan creation. For release eligibility, require the supported operator runner in both the bound plan and revision-run record, in addition to the actual timed runner. Historical records missing this evidence remain diagnostic. Do not change the threshold or adopt a new statistics implementation.
- **Verification:** A competing PATH stub must not intercept a managed invocation; unsupported operator identities must prevent timing. Retained-result counterexamples must fail with mismatched or missing operator runner identities, while the supplied genuinely measured sessions with matching identities retain their decisions. Native successor installation and real lifecycle checks remain required.
- **Supersession:** Refines DEC-085 and DEC-087; preserves all runtime and scientific contracts.


## `DEC-089` — Recoverable and grouped retained-history reports

- **Context:** The dependency-enabled qualification review reproduced loss of the prior report when interruption occurred after its rename into a disposable projection directory. Its native compatible ASV reports passed, but incompatible catalogs prevented complete history, and the preservation checklist omitted sealed sessions. The native ASV `gh-pages` command renders again from one catalog.
- **Decision:** Preserve the previous report in a stable sibling of the installed site until a complete replacement exists. Recover under the managed lock, preserving the backup on rollback failure. Partition whole retained sources deterministically into mutually compatible catalog/machine groups; retain the strict ASV v2 source validator, reject invalid sources, and never pool measurements across groups. A single compatible group retains the native ASV landing page; multiple groups use an index and separately rendered native sites. Render every group before installing or staging. Stage the exact complete generated site through an isolated Git index and compare its tree bytes before an expected-old-ref update. Refuse a checked-out or symbolic publication branch. Only explicit `--push` contacts origin; no force push or automatic remote synchronization. Retain the sealed-session directory and actual Git revision identities for restoration.
- **Scope:** Report recovery covers ordinary process interruption and rename/rollback failure under the managed writer policy, not power-loss durability or arbitrary external mutation. Unsupported ASV schemas and internally inconsistent histories require the original compatible catalog/metadata; do not infer lost metadata. No measurement eligibility, threshold, runtime API or data change.
- **Verification:** Discriminating before/after rename and rollback/cleanup faults, grouped projection and failure fixtures, exact local publication tree/ref checks, export/restore/rebuild and native pinned ASV grouped rendering. The latter and full candidate qualification require the dependency-enabled host. Existing native predecessor measurements retain their original scope.
- **Supersession:** Refines DEC-086 reporting and publication; preserves DEC-085/087/088 qualification boundaries.

## `DEC-090` — Terminal-success evidence and bounded report validation

- **Context:** The b7 consolidated review C01–C11 reproduced a failed-session manifest-only promotion, inconsistent result revisions, malformed compact result rows, misleading catalog descriptions, unsafe campaign IDs, wrong-format NumPy assets and Git mode loss. It also identified competing report destinations and ambiguous partial effects. The native b7 return establishes predecessor environment behavior, not b8 qualification.
- **Decision:** Schema-2 sessions require an independent `success.json` receipt containing the SHA-256 of the terminal `session.json`, written only after successful managed execution and terminal inventory capture. The receipt and manifest are preserved together. The verifier checks identity, exact payload inventory and declared/result revision membership. A missing receipt is unconfirmed terminal state; exclude it explicitly from reports and reject it for qualification. A mismatched receipt is invalid. Schema-1 sessions remain labelled legacy diagnostics; never synthesize receipts for them. This is local managed-writer integrity, not authenticated protection from a hostile writer who can rewrite both records. No power-loss durability is claimed.
- **Decision:** Reporting validates required ASV v2 result/params/version fields and aligned result, sample and statistic vectors; optional trailing fields may be omitted. Null and NaN diagnostic results remain supported. Use the pinned ASV 0.6.6 representation and retained real output; release eligibility remains stricter. Group conflicting effective pretty names or source descriptions separately. Campaign IDs use lowercase ASCII alphanumeric components separated by single hyphens or dots (maximum 80 characters), excluding reserved device names; reject invalid IDs and relevant symlink components rather than sanitizing. The dotted maintained historical campaign remains valid.
- **Decision:** Only the managed release workflow owns combined HTML. Unscoped `campaign report` fails with guidance; explicit session reports and compares hold the managed writer lock and remain diagnostic. An interrupted or failed record/cleanup after installation must identify the installed effect and incomplete operation. Retry the managed rebuild after checking recovery state. Publication is a separate explicitly invoked rendering/staging operation; verify Git executable modes as well as contents, and distinguish local stage, accepted push and independently observed public deployment. CSV empty output selectors retain the existing default-selection semantics; pandas is unchanged. Wrong-format resource objects are rejected and closed before caching.
- **Verification:** C01–C10 predecessor-sensitive and positive controls, genuine retained native output projection, exact-source tests, native ASV vertical slice and configured static/compatibility/oracle checks. The latter remain release gates. See the consolidation and b8 delivery record. No new release threshold, data changes or deprecations.
- **Supersession:** Refines DEC-084, DEC-085, DEC-086 and DEC-089 only for these boundaries.

## `DEC-091` — Managed benchmark filesystem ownership and containment

- **Context:** The independent corrected-b8 closure review reports a rebuild-record
  parent symlink that redirects a successful managed report outside its evidence
  namespace, and a predictable revision-run temporary symlink that overwrites
  another file. Both are violations of REQ-PERF-010. Treat the two paths as one
  managed filesystem boundary defect, not two isolated exception-handling changes.
- **Decision:** Project-owned record writes must check lexical containment and
  existing parent/leaf types without resolving candidate paths through links.
  Reject existing symbolic links, Windows reparse points, non-directory parents,
  special files, and multiply linked regular evidence files. Validate dynamic
  components before joining them. The operator repository and tool configuration
  are trusted inputs. Measurement writers use shared `.asv` or one canonical
  session root; report projections and diagnostic destinations do not own that
  authority. Explicit diagnostic outputs may use ordinary files outside `.asv`.
- **Decision:** Use a newly and exclusively created temporary sibling for record
  replacement; do not open or remove pre-existing predictable temporary paths.
  Failure before replacement preserves the previous file. Failure or interruption
  after replacement can leave the new file; report diagnostics must describe the
  observed effect. Preserve existing ordinary permission bits (not set-ID bits) and ordinary umask semantics.
  The existing stable report backup and terminal receipt semantics remain in force.
- **Decision:** Preflight managed ASV result/report trees before invoking a native
  writer; validate worker-owned sidecar paths independently. Retained source trees
  and derived output destinations must not overlap. Exports and restored evidence
  must preserve the underlying files. The environment cache root and entry paths
  are checked; the trusted virtualenv interior may contain normal interpreter
  symlinks. Native ASV, Git, installed dependencies, local machine configuration,
  and raw operator-invoked commands are not sandboxed. No hostile concurrent
  filesystem replacement, privileged mount redirection, malicious dependency,
  authenticated tamper resistance, or power-loss durability claim is made.
- **Verification:** Bounded mutation inventory and relation ledger; both N01
  reproductions on exact corrected b8; predecessor-sensitive and positive tests,
  including worker roots, output overlap, delegated command preflight, export,
  publication and failure recovery. Native pinned ASV and platform-specific
  behavior remain separate qualification obligations. No promotion requirement,
  FE mapping, performance threshold or deprecation policy changes.


## `DEC-092` — Evidence preservation and initial session publication

- **Context:** Independent b9 review F-B9-01/-02/-03/-05 found silent incomplete
  export, initial-manifest failure obstructing unrelated history, late direct
  report-path validation, and comparison input replacement. F-B9-04 identifies
  exact configured formatting failures.
- **Decision:** Export requires a quiescent evidence store; it does not acquire
  the writer lock. A genuinely absent optional family is allowed; enumeration
  or read failures of existing evidence are not. Before replacing an archive,
  reconcile each archived terminal manifest's declared payload inventory with
  the actual archived payload hashes. Preserve complete failed and unconfirmed
  sessions without conferring eligibility. Reject an incomplete or ambiguous
  terminal inventory; retain the previous export and preserve the original
  evidence separately for diagnosis. Do not repair a manifest or receipt.
- **Decision:** Comparison commands must bind the selected input set to the
  output guard, including equivalent spellings and filesystem aliases. Preserve
  ordinary disjoint output paths. Validate the original direct HTML extension
  destination before resolving it.
- **Decision:** Under the existing managed writer lock, construct the initial
  session record in an exclusive staging directory outside session discovery,
  then publish the directory by rename. A failure before publication leaves no
  canonical session; after publication the complete started record remains
  ineligible. Do not reuse a published ID or silently ignore a damaged canonical
  session. An abandoned `feregion-session-init-*` staging directory is not a
  published session and requires operator inspection before cleanup. This is
  ordinary interruption recovery, not hostile concurrent or power-loss durability.
- **Decision:** Keep the prior report/receipt policy and promotion requirements.
  ASV preview is not established as loopback-only; use a trusted environment or
  network access controls. No new server implementation is authorized.
- **Verification:** `tests/test_07_b10_preservation.py`, original reviewer
  discriminators, native retained export/restore controls, exact candidate
  static/native qualification and continuation of the b9 DCR ledger. No change
  to numerical lookup or release threshold.

## `DEC-093` — Separate release-candidate entry from stable acceptance

- **Context:** After the preservation corrections in DEC-092, the owner judged
  continued beta iteration disproportionate to the known consumer-library risk.
  Native predecessor verification was substantial; exact corrective-candidate
  closure and qualification remain incomplete.
- **Decision:** Authorize an internal RC source candidate with feature development
  frozen, using the corrected beta implementation unchanged apart from version
  and associated release metadata, contract and synchronization tests. Adopt the
  RC entry and stable-acceptance rule in the quality-assurance document. No known
  outstanding major consumer or release-evidence-invalidating defect is acceptable
  for entry. Peripheral findings and DCR completion may be deferred during RC;
  preserve them, do not declare closure. Supersedes pre-promotion timing in
  DEC-090–092 for RC entry only; extends DEC-033. Retain all applicable stable
  release gates and the rights and publication authority boundaries.
- **Alternatives:** Another beta pending exhaustive review (rejected as disproportionate
  to known consumer risk); treat entry as release validation (rejected as unsupported).
- **Consequences:** Exact-candidate qualification occurs during RC. The version
  identifies the stage; the Beta Trove classifier remains until stable acceptance.
  No numerical, scientific-data, deprecation, dependency or benchmark-policy change.
- **Verification and review trigger:** Review the version/contract delta, run metadata
  and applicable regressions, preserve prior evidence and complete open qualification.
  If a material blocker emerges, block readiness and correct before another RC.
  Stable acceptance and external publication require separate owner authorization.
