# feregion engineering requirements

| Field | Value |
|---|---|
| Status | Current release-candidate engineering contract |
| Current target | `0.7.0` Tranche-A deprecation introduction under `DEC-079`; accepted 0.6 matrix/split contracts retained |

The ASV-derived path is the primary benchmark authority; the 0.4 migration is closed.

This document uses the normative profile defined by `feregion-requirements.md`.

## Governing guidance and inherited benchmark authority

The user-approved release-core decision dedicates `0.4.0` to benchmark-system
work. `DEC-062` establishes ASV plus the project-owned campaign/evidence/regression
layers as the primary performance-evidence path. Release-specific migration/parity
results belong in retained release/delivery evidence. The predecessor harness remains
runnable compatibility/reference tooling and historical provenance. The following method
sources govern the
benchmark-target design and its review. They guide
engineering work; they do not create runtime package requirements unless a requirement
below adopts them.

| Source | Exact version / date | Role in this target |
|---|---|---|
| User-approved project decision | 2026-09-20 | Select `0.5.0` as the measurement-first optimization investigation. Do not select an optimization or public API change until mechanism-level evidence supports it. |
| *Working with complex problems and systems* | `0.5.0-alpha.1`, 2026-09-07 | Scope control, architecture selection, evidence roles, bounded investigation, and stop conditions. |
| *Software Quality Guidelines — Integrated Operating Guide* | `0.4.0-alpha.4`, 2026-09-12 | Performance decision contracts, test oracles, compatibility, documentation consistency, review, and release evidence. |
| *Versioned Source-Bundle Delivery Guidelines* | `0.4.0-alpha.1`, 2026-09-11 | Target/candidate separation, post-beta scope control, cohesion, patch-baseline identity, one-off handoff, and verification claims. |
| *Controlled Technical Language and Terminology Control for Software and Science* | `0.3.0-alpha.1`, 2026-08-21 | Normative vocabulary, information-role separation, requirement wording, and semantic preservation. |

ASV `0.6.6` official documentation is specialist tool evidence for the selected
benchmark infrastructure. It is not a project-governance source and does not
override the requirements or decisions in this repository.

## Runtime data and dependency behavior

**REQ-DATA-001** — ObsPy must not be a runtime dependency.

**REQ-DATA-002** — The distributed package must contain generated lookup data
that is sufficient for all normal FE lookup operations.

**REQ-DATA-003** — The repository must contain a deterministic tool that can
regenerate runtime assets from hash-verified pinned FE source tables. Downloaded upstream
source tables must not be version-controlled project source.

**REQ-DATA-004** — Source and generated asset provenance must include SHA-256
values, the ObsPy release tag, the immutable ObsPy commit, the source-table
path, and the packaged-region-name source.

**REQ-DATA-005** — Normal package use must read and validate the generated
asset pair no more than once per Python process, including concurrent first
use.

**REQ-DATA-006** — Normal package use must construct no more than one default
lookup engine per Python process, including concurrent first use. Concurrent
first callers must receive the same default-engine instance.

**REQ-DATA-007** — Generated data arrays used by the default engine must be
read-only.

**REQ-DATA-008** — Repository tooling must fetch the required ObsPy FE source
tables from a pinned upstream revision into an ignored local cache. It must
verify each file against the expected SHA-256 digest before source-reference
tests or asset generation use the file.

**REQ-DATA-009** — Generated runtime assets must remain version-controlled
because installed packages require them and normal runtime lookup must not
require network access or the upstream source tables.

**REQ-DATA-010** — The packaged region-name mapping must be generated from
ObsPy 1.4.2 `names.asc`. Documentation must call these values packaged region
names and must not claim that they are the unique authoritative names across all FE
sources.

**REQ-DATA-011** — Provenance metadata and third-party notices must distinguish
the ObsPy software license from the historical FE source-table license. If the
source-table license is not established, the project must record that status as
unresolved instead of inferring a license from the ObsPy repository license.

**REQ-DATA-012** — Provenance metadata must represent independently identified
source roles for geographical boundaries/names, the normative FE structural
revision, seismic membership, and seismic names. A source license must not be
inferred from the package software license or another source's license.

**REQ-DATA-013** — Runtime use must be fully offline. Repository tooling may
retrieve authoritative source data from online packages, APIs, or web
resources, but it must normalize and validate those sources into processed
runtime assets that are distributed with the package. Normal lookup, name
resolution, hierarchy conversion, pandas/CLI adaptation, and GeoJSON generation
must not require source retrieval or network access.

**REQ-DATA-014** — Repository tooling must provide an explicit ISC FE hierarchy
acquisition path. It must normalize the 50 seismic names and 754 active
geographical memberships, validate complete coverage, and protect the
normalized semantic content with SHA-256 independently of incidental HTML
layout.

**REQ-DATA-015** — The packaged seismic hierarchy must use a one-based
`uint8` geographical-to-seismic crosswalk with 758 entries and a one-based
Unicode seismic-name array with 51 entries. Index 0 and retired geographical
identifiers must use the hierarchy sentinel value zero.

**REQ-DATA-016** — The expected ISC hierarchy semantic SHA-256 must be a
literal reviewed value, not a value recomputed automatically from the Python
hierarchy declarations it protects. A name or membership change must fail
ordinary verification until an explicit source-review decision updates the
literal semantic identity.


**REQ-DATA-017** — Malformed, empty, or truncated packaged NumPy lookup assets
must fail through the package-owned `DataFileError` boundary. The loader must not
expose NumPy serialization exceptions as public package behavior and must not cache
a failed asset load.

**REQ-DATA-018** — Online source-acquisition tools must enforce an explicit response-byte
limit in addition to network timeouts. Declared oversized content may fail early, but
the actual received byte count must remain bounded when length metadata is absent or
incorrect.

**REQ-NP-005** — The vectorized dense-table implementation must use compact
integer indices suitable for the fixed FE grid and must store region numbers as
`uint16`. This is an engineering constraint, not a requirement on caller input
storage.

## Tests and benchmarks

**REQ-TEST-001** — pytest tests must cover normal, boundary, invalid, and
failure behavior for each material public interface.

**REQ-TEST-002** — Each test must express one coherent behavioral claim. Cases
with different contracts or failure interpretations must use separate tests.

**REQ-TEST-003** — Parameterized cases must have stable diagnostic IDs when the
case identity is material.

**REQ-TEST-004** — Tests for package exceptions must assert the exact exception
class.

**REQ-TEST-005** — Tests must cover all four quadrants, coordinate limits,
negative zero, `-180` normalization, fractional truncation, empty arrays,
invalid shape, invalid dtype, NaN, infinity, and out-of-range values.

**REQ-TEST-006** — Integration tests must verify generated assets against the
hash-verified pinned upstream source tables after a maintainer fetches them. A
development-only test must compare results with ObsPy when ObsPy is installed.

**REQ-TEST-007** — Tests must cover synchronized concurrent first use of both
the packaged asset cache and default-engine cache.

**REQ-TEST-008** — Tests must cover CSV path alias rejection, preservation of
an existing destination after malformed input, preservation after a later
chunk fails, permission-mode behavior, and the documented non-atomic stdout
behavior.

**REQ-TEST-009** — Tests must cover pandas and CSV output-column collisions,
including identical number/name columns, coordinate-column collisions, and
pre-existing unrelated columns.

**REQ-TEST-010** — On platforms where `longdouble` has a wider finite range
than `float64`, tests must verify that a wide finite out-of-range value raises
`CoordinateRangeError` without narrowing it first.

**REQ-TEST-011** — Source-reproduction tests must give a clear acquisition
instruction when the local upstream-data cache is absent. Release verification
must run those tests with the hash-verified pinned source data present.

**REQ-TEST-012** — Regression tests must cover duplicate CSV headers, CSV row
width mismatch, distinct coordinate selectors, duplicate pandas coordinate
labels, pandas Boolean coordinates, explicit-engine ownership, packaged name
authority, and GeoJSON boundary metadata.

**REQ-TEST-013** — Repository tests must detect drift between the runtime
version and `pyproject.toml`, between retained compatibility extras and
authoritative dependency groups, and between the current contract filenames and
the implementation version.

**REQ-TEST-014** — A regression test for a corrected defect must demonstrate
sensitivity to the targeted incorrect behavior before the correction, or the
release evidence must record another credible sensitivity demonstration when
direct pre-fix execution is unavailable or unsafe.


**REQ-TEST-023** — Review-closure regression coverage for the `0.4` line must exercise
same-commit release-comparison rejection, exact campaign TOML typing, exact benchmark
selection, symlink/archive-boundary rejection, restrictive CSV temporary permissions,
truncated packaged assets, delivery-manifest completeness, and bounded source-response
reading.

**REQ-TEST-015** — Tests must verify that the tracked runtime asset bytes match
the SHA-256 values recorded for those generated assets in packaged provenance
metadata. Structural shape and dtype checks alone are not sufficient evidence
for asset identity.

**REQ-TEST-016** — Local compatibility verification must provide isolated test
environments for every explicitly supported CPython version and a Python 3.11
lower-bound environment. The lower-bound environment must derive the lowest
declared direct dependency versions from project metadata rather than maintain a
second hand-written list of version pins.

**REQ-TEST-017** — Tests must exhaustively verify, over every global
one-degree cell center, that seismic coordinate lookup equals geographical
lookup followed by the crosswalk. Tests must also verify all 754 active
geographical memberships and all 50 seismic identifiers.

**REQ-TEST-018** — ISC source-acquisition tests must exercise parsing, semantic
hashing, validation, and atomic normalized-data publication without depending
on a live network service during the ordinary test suite. Live source retrieval
may be a separate integration check.

**REQ-TEST-019** — On platforms where `longdouble` has more precision than
`float64`, regression tests must compare scalar and batch geographical and
seismic lookup immediately on both sides of FE integer-degree boundaries,
including antimeridian interiors, zero/quadrant transitions, and poles. The
regression evidence must demonstrate sensitivity to the predecessor narrowing
defect.

**REQ-TEST-020** — Thin routing tests must cover every top-level convenience
function exported by the package, the `python -m feregion` entry point, both
pandas hierarchy levels, both GeoJSON generation/write routes, and explicit
geographical-only engine failures for seismic operations. Deep engine behavior
need not be duplicated at the wrapper layer.

**REQ-TEST-021** — GeoJSON verification must check that every one-degree global
cell center is covered by the generated feature whose identifier is returned by
numeric lookup at both geographical and seismic levels. This does not establish
exact polygon-edge equivalence, which remains outside the GeoJSON contract.

**REQ-TEST-022** — Coordinate-indexing tests must exhaustively verify every
one-degree area cell with representable interior points at its center and
immediately inside each edge/corner. They must also verify previous, exact, and
next representable values around every integer longitude/latitude grid
intersection. Expected quadrant and absolute indices must derive from enumerated
cell or boundary identity rather than from the production floating-point-to-index
algorithm. Independent probe tables must expose quadrant, latitude index, and
longitude index so equal neighboring FE region numbers cannot mask an indexing
defect. The corpus must cover `float16`, `float32`, and `float64`, plus
`longdouble` when it provides greater precision than `float64`.

**REQ-TEST-024** — Split-vector public-interface regressions must demonstrate
predecessor sensitivity for the missing `0.6` surface and then verify matrix/split
semantic equivalence. Coverage must include both FE levels, empty and non-
contiguous one-dimensional inputs, unequal lengths, higher-dimensional inputs,
unsupported dtypes, non-finite and out-of-range coordinates, explicit custom
engines, geographical-only seismic failure, module-level routing, public typing,
and exhaustive coordinate-index boundary ownership.

**REQ-PERF-001** — The repository must contain automated benchmark cases for the
implemented in-process lookup interfaces: scalar geographical and seismic number
lookup, scalar region lookup, scalar number-to-name conversion, geographical and
seismic batch number lookup, geographical-to-seismic batch conversion, batch
number-to-name conversion, and the optional pandas adapter with and without
names. CLI and GeoJSON operations are excluded from the routine lookup benchmark
suite because their dominant costs belong to other subsystems.

**REQ-PERF-002** — A performance claim must record the benchmark-case identity,
workload definition, load size, package revision, environment, machine identity,
benchmark-tool versions, resolved campaign configuration, repeated measurements,
correctness checks, and the aggregate/statistic used by the claim. Authoritative
release, dependency-sensitivity, and public-history claims must retain raw timing
samples. For batch comparison with the source-table scanner, the candidate and
scanner must use the same deterministic coordinate workload. Observed
measurements must remain separate from project-specific regression decisions.

**REQ-PERF-003** — Benchmark tooling must remain repository-side development
tooling rather than public runtime API. The project must provide a compatible
`benchmark` optional dependency and an authoritative `uv` benchmark dependency
group. The source distribution and source bundle must include benchmark cases,
campaign definitions, compatibility adapters, ASV configuration, and project
benchmark-analysis tooling. Generated ASV result history, raw run output, and
published HTML must remain outside the normal source tree.

**REQ-PERF-004** — Scalar lookup performance must be compared with the ObsPy
reference implementation when ObsPy is available and with the source-table
scanner otherwise. Scalar performance is a review signal, not a throughput SLA.
A material scalar regression must not justify changes that complicate the batch
hot path without corresponding evidence.

**REQ-PERF-005** — The benchmark system must provide named environment profiles
rather than an uncontrolled dependency Cartesian product. The initial profiles
must include:

- `release-history`: CPython 3.12 with NumPy 1.26.4; pandas-dependent cases add
  pandas 2.1.4. This fixed profile is the default cross-release comparison
  environment while those versions remain build-compatible with the selected
  historical revisions;
- `python-supported`: CPython 3.11 through 3.15 with explicit dependency strata: Python 3.11
  uses NumPy 2.4.6 and Python 3.12–3.15 use NumPy 2.5.2; pandas 3.0.6 for both.
  Cross-stratum comparisons do not isolate interpreter effects; resolution and
  observed environment validity must be verified before accepting timing;
- `numpy-sensitivity`: CPython 3.12 with NumPy 1.26.4, 2.0.2, 2.2.6, and 2.5.2;
- `pandas-sensitivity`: CPython 3.12 with NumPy 1.26.4 and pandas 2.1.4, 2.2.3,
  2.3.3, and 3.0.5;
- `dependency-matrix`: a sparse union of the maintained NumPy and pandas
  sensitivity points on CPython 3.12. It must not silently expand into the full
  NumPy×pandas Cartesian product.

A profile revision must be reviewed as a benchmark-methodology change. Exact
resolved dependency versions must be retained with each result. Cross-environment
ratios are diagnostic unless the comparison contract explicitly makes them an
acceptance criterion.

**REQ-PERF-006** — A release-to-release performance regression gate must compare
a named accepted baseline result with the candidate result from the same recorded
machine, interpreter, dependency, benchmark-case, workload, load-size, and timing
contract. The gate must use median batch throughput and must trigger review when
slowdown exceeds 25 percent at two adjacent recorded batch sizes of at least
10,000 points. If comparable baseline evidence is unavailable, the release-
specific performance gate is incomplete rather than passed. Baseline/candidate
measurement evidence and the comparison result must be retained as delivery
evidence.

**REQ-PERF-007** — ASV is the target generic infrastructure for the completed
`0.4` benchmark migration: revision selection, isolated benchmark environments,
project build/install, timing, raw-sample collection, result history, historical
comparison/exploration, and static reporting. Until the migration-parity requirement below closes semantic
and case-parity evidence, the predecessor standalone timer, `pytest-benchmark`, Tox
benchmark matrix, and release comparator remain the authoritative performance path;
ASV results are supplementary migration evidence. This transitional dual execution
must not be represented as permanent dual benchmark authority.

**REQ-PERF-008** — Benchmark meaning must remain project-owned and independent of
ASV storage internals. Each benchmark case must have a stable `case_id` and
project-owned semantic `case_version`, a deterministic workload definition, an
independent correctness oracle or invariant, a declared operation count when
throughput is reported, and a compatibility-adapter boundary when historical
package interfaces differ. The ASV benchmark-version identity or compatible
version aliases must be mapped explicitly to the project case version; ASV's
default source-code hash alone must not decide project comparability. A case
version must change when the timed operation, workload semantics, or result
interpretation changes incompatibly. ASV benchmark functions must remain thin
bindings to this project-owned contract.

**REQ-PERF-009** — Historical comparison must use explicit package revisions or
release identities selected by the campaign. Compatibility adapters must map a
stable benchmark case onto the supported public interface of each selected
historical package revision without requiring that revision to contain the modern
benchmark harness. If a revision cannot implement a benchmark case without
changing its semantics, the result must be recorded as not applicable with an
explicit reason. Capability absence must remain distinguishable from environment
or build unavailability, correctness failure, benchmark execution failure, and a
valid measured result. The campaign must not silently substitute another
operation or classify infrastructure failure as capability absence.

**REQ-PERF-010** — The repository must provide human-editable benchmark campaign
configuration and a thin operator CLI. A resolved campaign must identify its
purpose, selected package revisions, benchmark cases, load sizes, repetition and
round controls, environment profile, raw-sample policy, machine/comparability
policy, and requested report-generation steps. The resolved campaign plan must
be inspectable before execution and retained with authoritative result evidence.
External publication is a separate authorized workflow and is not implied by a
campaign report request. Campaign IDs must satisfy DEC-090's portable component
contract at configuration and direct construction. Managed evidence writes must
reject symlink redirection under their repository evidence namespace. Apply the
DEC-091 containment, file-type, temporary-write and destination-ownership rules
at every project-owned managed write and before delegated native evidence writes.
Apply DEC-092 to export enumeration and terminal inventory reconciliation, selected
comparison input/output disjointness, initial session publication and original
report destination validation.

**REQ-PERF-011** — The campaign CLI must translate operator intent into ASV
configuration and commands. It must not independently implement benchmark timing,
environment creation, package builds, result persistence, or HTML generation.
The initial command responsibilities must cover planning, running, comparing, and
building reports for a campaign. Final command spellings may change during
implementation when the responsibilities and compatibility contract remain
explicit. External publication must remain a separate action whose resulting
state is verified independently.

**REQ-PERF-012** — Correctness must be checked before a timing result is accepted.
An untimed benchmark setup step must construct the deterministic workload and
verify the selected package adapter against the declared oracle or invariant. The
timed callable must exclude oracle work. A correctness failure must prevent the
affected timing result from being treated as valid performance evidence.

**REQ-PERF-013** — Authoritative release, dependency-sensitivity, and public-
history campaigns must retain raw ASV measurement samples in addition to summary
statistics. The project evidence adapter must preserve enough result and
benchmark metadata to identify which samples support each reported aggregate. A
summary-only exploratory run must not be substituted for an authoritative run.
For a release check, missing, empty, nonfinite, inconsistent or unsupported raw
measurements must prevent eligibility. The aggregate and sample-count relationship
must be validated against the explicitly supported ASV/runner result semantics.

**REQ-PERF-014** — Benchmark measurement on one machine must be serial by
default. The campaign layer must not add parallel timed benchmark execution
unless controlled evidence shows that concurrency is needed and does not
invalidate the comparison contract. Parallel preparation that does not overlap
timed benchmark execution may be introduced separately when it has a clear
maintenance benefit.

**REQ-PERF-015** — The project must be able to build a static public benchmark
history from retained ASV results and must define a publication route suitable
for GitHub Pages or an equivalent static host. Generated HTML and raw result
history must remain outside the normal source branch. A successful benchmark run
must not be reported as successful publication; the publication workflow must
verify the resulting published branch or artifact state separately.

**REQ-PERF-016** — Project-specific release and comparison logic must consume a
normalized `feregion` benchmark-evidence record rather than depend directly on
incidental ASV JSON layout. The normalized record must preserve benchmark
`case_id` and `case_version`, package revision, parameters/load size, explicit
result state, applicability/correctness state, machine, environment, exact
ASV/asv-runner identity when available, sample/statistic linkage, and resolved
campaign identity. The ASV integration must use documented
interfaces where practical; any unavoidable parsing of version-specific ASV
result files must be isolated behind the evidence adapter and covered by fixtures
for the supported ASV version.

**REQ-PERF-017** — Migration to the `0.4` benchmark system must use a verified
vertical slice before predecessor timing/reporting paths are retired. The first
slice must cover `lookup_numbers` at load sizes 1, 100, 1,000, 10,000, 100,000,
and 1,000,000; the current `0.3` beta baseline plus at least one older revision that materially
exercises the historical-adapter boundary; at least one dependency-sensitivity
profile; raw-sample retention; normalized project evidence; the existing
release-regression decision; and a static ASV site build. The predecessor and
ASV paths must be compared for semantic outputs, applicability decisions,
benchmark/load identity, relevant metadata, and release-gate outcome.
`pytest-benchmark`, the standalone timer, the Tox benchmark matrix, and custom
cross-Python reporting must remain runnable and authoritative until their required
case, throughput, comparator, and release-decision evidence has been replaced and
reviewed. Only then may they be retired. Permanent dual benchmark authority after
migration acceptance is not permitted.

**REQ-PERF-018** — The ASV process boundary must be verified against the supported
ASV command/configuration contract. Campaign execution must pass configuration
through the documented subcommand option, and generated configuration must be
located so ASV's configuration-directory working-directory behavior preserves
the intended repository-relative benchmark, environment, result, and HTML paths.
ASV discovery must use a dedicated benchmark package that excludes predecessor
pytest benchmark modules and unrelated repository tooling. Regression coverage
must exercise command construction, configuration lifetime/location, and exact
load-parameter filtering. When ASV is installed in the verification environment,
its own command parser or an equivalent direct-tool check should be used as an
additional oracle.

**REQ-PERF-019** — Authoritative campaign revisions must be single revision
identities, not Git/ASV range expressions. Before ASV execution, each selected
revision must resolve through Git to one immutable commit SHA; unresolved
identities must fail preflight, `run` must select exactly that commit, and the
requested identity plus resolved SHA must remain inspectable evidence. Project
build/install configuration must also keep dependency ownership explicit: the
ASV environment matrix owns NumPy/pandas selection, the project build must place
exactly one installable `feregion` wheel in the ASV build cache, and project
installation must not re-resolve runtime dependencies. Regression coverage must
exercise real Git history semantics and the effective persistent and
campaign-generated ASV build/install commands. The managed benchmark workflow must
constrain ASV 0.6.6 and asv-runner 0.3.1 in the operator dependencies and constrain
the actual timed runner to 0.3.1 during environment installation. It must record the
constraint inputs in the effective plan, avoid reusing pre-pin environment caches,
and fail benchmark preflight with the observed identity if the timed runner is
missing or incompatible. Managed ASV commands must execute through the operator's
Python interpreter. The timing wrapper must reject unsupported operator ASV or
runner versions before writing an effective timing plan. Release eligibility must
verify the operator runner in the retained plan and revision-run record separately
from the observed timed runner. Reference-comparison dependency constraints must remain
in force. Existing historical evidence retains its original observed identity.

**REQ-PERF-020** — Batch benchmark cases must support the maintained 1-2-5 load
sequence from 1 through 50,000,000 points: `1×10^x`, `2×10^x`, and `5×10^x`
for `x = 0..7`. Campaigns may select smaller subsets according to decision value
and host resources. The complete grid is an input/measurement contract, not a
claim that every benchmark host has enough memory for every case. Resource
exhaustion must not be converted into a valid timing result. The release
regression rule must define adjacency from this maintained load order so missing
intermediate measurements cannot create false adjacency.

**REQ-PERF-021** — The repository must maintain predefined campaigns for at least:
a fast current-candidate smoke; the full benchmark suite on `HEAD`; a routine
previous-candidate-versus-`HEAD` release comparison; backward-compatible
historical benchmarking; supported-Python sensitivity; NumPy sensitivity;
pandas sensitivity; and the bounded dependency matrix. The routine release campaign
must require the accepted prior candidate as an explicit execution input and must retain
its resolved immutable identity; it must not infer the baseline from tag ordering or
require a per-candidate source edit. Maintained campaign files are operator interfaces:
their purpose, expected cost, revision policy, and normal trigger must be documented. A
human operations guide must explain the measurement lifecycle, what state each step
creates, why each step exists, which evidence must be retained, how to rerun benchmarks
on later iterations, and how
to distinguish benchmark execution, report generation, preview, and external
publication.


**REQ-PERF-032** — Routine release comparison must resolve the accepted baseline and
candidate to distinct Git commits before planning, timing, comparison, or release-check
evidence can be accepted. Campaign configuration must preserve exact TOML value types
without lossy coercion, and benchmark selectors must not include unselected cases merely
because their names share a prefix.

**REQ-PERF-022** — The operator CLI must provide a project-owned release check
that consumes retained ASV result files without rerunning measurements, writes
normalized benchmark evidence, and applies the maintained release-regression rule. The check must require
exactly two resolved revisions, the fixed `release-history` profile, the
`lookup_geographic_numbers` case, and one unambiguous machine/environment context.
It must return distinct outcomes for pass, triggered regression, and incomplete
or ambiguous evidence. Required selected load sizes at or above 10,000 must all
have comparable measured baseline/candidate evidence before the decision is
complete. Duplicate result identities must be rejected even if their records agree.
Measured timing and throughput must be finite, positive, numeric, and consistent
with the operation count. Required release evidence must bind passed correctness
markers to the exact retained result file and fresh run identity. Unbound historical
records and mixed-session/append records must not qualify a release. The check
must select one sealed session, verify its inventory, retain the effective timing
controls and observed environment identities, and require comparable contracts
across the two revisions and required loads. New qualifying sessions must use the
schema-2 terminal-success receipt and verify declared/result revision membership.
Schema-1 evidence and missing receipts cannot qualify a release. Whole-plan hash equality alone is
neither necessary nor sufficient. A bound measurement is not necessarily eligible;
comparison completeness and release qualification are distinct outcomes.

**REQ-PERF-023** — Every maintained ASV benchmark binding must expose a concise
human-readable display name and a timing-contract source description. The
project must provide an additive `OutputPublisher` summary page in the ASV site
that identifies benchmark/revision/environment coverage, explains the distinction
between ASV regression signals and the project release gate, and links
parameterized cases to useful load-scaling views. The extension must not replace
ASV result storage, graph generation, or regression detection, and must not
modify the installed ASV package. Any ASV-frontend insertion required by the
page must be isolated, idempotent, version-bounded, and regression-tested.

**REQ-PERF-024** — The repository must provide one repeatable release benchmark
workflow that can populate the current candidate's full suite, supported-Python
profile, sparse dependency profile, routine release comparison, and optionally
backward-compatible history; apply measurement repetition/round overrides;
append compatible raw samples to retained diagnostic ASV evidence only; apply the project
release check; and rebuild the complete retained-result report. The ordinary default
must run only the bounded release comparison; integration, promotion/full-scale,
historical, reference, and diagnostic evidence must be selected explicitly when the
change or decision requires them. Report preview and external publication must remain
separate actions. An external GitHub Pages push must require an explicit operator option.
Qualifying runs must use a fresh session, preserve both revisions and sidecars,
and evaluate the selected sealed session before later overlapping campaigns.
Reports must not mutate qualifying evidence. Combined reporting must preserve
source identity for overlapping measurements and must not pool incompatible timing
data. Retained sources with incompatible ASV v2 catalog or machine metadata must
be rendered as separate compatible groups with a complete source-labelled index.
An internally inconsistent source, unsupported schema, damaged seal or unavailable
revision must fail explicitly, not silently omit measurements. All groups must
render before replacing the report or staging the publication branch. Replacement
interruption must preserve a usable previous or newly installed report independently
of disposable projection cleanup; if rollback fails, a stable backup must remain
recoverable. The local publication branch must contain the complete rendered site;
staging must preserve the source checkout and must not push without explicit request.
The complete retained-history report obligation remains subject to real ASV
qualification. Interrupted measurement sessions must not be eligible. Combined reporting must
validate mandatory result-row fields and parameter cardinality under the supported
ASV v2 representation and preserve effective benchmark descriptions. The combined
HTML destination has one managed writer; explicit session reports are separate.
Report and compare diagnostics must hold the managed lock. Local staging must
preserve executable modes as well as bytes; an accepted push is not verified deployment.

**REQ-PERF-025** — Maintained documentation must explain the benchmark system,
operator lifecycle, current observed evidence and its limitations, the choice
between direct ObsPy FE lookup and feregion, and planned benchmark-harness work.
Observed performance summaries must identify their machine/environment basis and
must not convert a single-host measurement into a universal performance claim or
a direct ObsPy speed claim without like-for-like comparative evidence.

**REQ-PERF-026** — The ASV evidence adapter must interpret v2 `samples` as a
parameter-list aligned with the benchmark result list even when an earlier parameter
entry is `null`. It must select the requested parameter before flattening nested
repeat/round sample groups and must never mix samples from another parameter value.
Unsupported nonnumeric sample leaves must fail with a descriptive adapter error.

**REQ-PERF-027** — Benchmark migration parity must be explicit. The maintained
predecessor roles include direct ObsPy scalar comparison, direct pinned-source
comparison, public scalar/batch/name/seismic/pandas cases, pandas in-place timing,
internal split/caller-stacking diagnostics, supported-Python comparison, and
operations-per-second reporting. ASV may replace a role only after an equivalent or
explicitly superseding semantic case is implemented and verified. Normalized ASV
evidence must retain declared operation count and derived operations per second for
throughput-capable cases; elapsed duration alone must not replace the project
throughput metric.

**REQ-PERF-028** — The repository must provide a human-operator command that packages
retained benchmark evidence into one machine-readable handoff archive. The handoff
must include available ASV result JSON, project setup-state and revision-run sidecars,
environment-integrity records, normalized project evidence, predecessor benchmark
JSON/Tox evidence, campaign definitions, benchmark configuration, project metadata,
and repository identity. It must include a manifest with file SHA-256 values and
present/missing evidence-family status. Rebuildable `.asv/html` output must be excluded
by default. Missing optional evidence families must remain explicit rather than making
the handoff command fail when a campaign has not been run. Every manifest size and
SHA-256 must describe the exact byte stream written to the corresponding archive
member; evidence capture must therefore hash while archiving or use an immutable
snapshot that binds both operations to the same bytes.

**REQ-PERF-029** — Before an ASV timing can be accepted, the benchmark environment must
be checked against the dependency profile recorded in its ASV environment metadata.
The check must compare requested versions with installed distribution versions, import
known requested benchmark dependencies, run dependency-consistency checking, and retain
the observed environment result separately from ASV's requested environment identity.
A mismatch, broken required import, or inconsistent dependency set must be classified as
environment/build unavailability and must prevent valid timing evidence. Capability
absence may be `not_applicable` only when the selected profile or historical package
revision does not require/provide that capability; failure of an explicitly requested
comparator dependency must not be converted into `not_applicable`.

**REQ-PERF-030** — Normalized evidence for a campaign must be collected only from ASV environments permitted by that campaign's resolved environment profile. A retained result with the same revision, case, and load but a different environment profile must not be relabeled with the current campaign identity or used by its release decision. If the required profile has no candidate result, the evidence must remain incomplete.

**REQ-PERF-031** — A local static-report rebuild used as migration evidence must retain a machine-readable rebuild record. The record must identify the report command outcome, the retained source-evidence content identity used for the rebuild, and whether generated report output was observed. Incomplete post-install record or cleanup
operations must identify the actual installation effect and recovery instruction.
Report-rebuild records must be included in benchmark evidence handoffs; generated HTML remains rebuildable derived output and is excluded by default.

**REQ-PERF-033** — The `0.6` split-vector public interface must be measured
directly against the existing public `(n, 2)` matrix interface on identical
coordinate values in one comparable environment, with repeated measurements and
correctness checks before timing is accepted. Caller `column_stack` cost may be
reported separately as context but must not be folded into the matrix operation's
own timing. Before beta promotion, the retained evidence must still show a
material split-vector advantage at a maintained large batch load; otherwise the
public-interface rationale must be reassessed. This requirement does not weaken
or replace the existing matrix-path release-regression gate.


## 0.5 optimization investigation

**REQ-OPT-001** — the initial `0.5` alpha checkpoint must be a measurement-only optimization checkpoint. It may add diagnostic benchmark tooling, evidence records, requirements, decisions, and documentation, but it must not change runtime lookup, conversion, name, pandas, CLI, GeoJSON, or public API behavior.

**REQ-OPT-002** — Before selecting an optimization for geographical-ID-to-seismic conversion, the project must measure the public operation separately from numeric bounds validation, historical-name-slot validation, active-geographical membership validation, and direct hierarchy crosswalk gathering on identical prevalidated inputs. The investigation must retain load size, raw repetitions, aggregate statistic, interpreter/dependency identity, and package revision.

**REQ-OPT-003** — Before selecting an optimization for geographical or seismic name conversion, the project must separate identifier validation from direct Unicode name-table gathering and must report per-element cost. A result-materialization cost must not be described as avoidable validation overhead without discriminating evidence.

**REQ-OPT-004** — pandas optimization investigation must separate DataFrame copy, coordinate extraction, split-vector numeric lookup, name materialization, and output-column assignment. Copy and in-place aggregate benchmarks remain required context; stage measurements are diagnostic and do not by themselves change the pandas result contract.

**REQ-OPT-005** — a subsequent `0.5` alpha may implement an optimization only after the initial `0.5` alpha checkpoint evidence identifies a mechanism whose cost is material relative to the complete public operation and a bounded implementation can preserve current semantics. A new public interface, changed result representation, or deprecation requires a separate compatibility/design decision after direct old-versus-candidate interface measurements.

## Packaging, development environment, and license

**REQ-PKG-001** — The package must require Python 3.11 or newer. Automated
repository verification must cover Python 3.11, 3.12, 3.13, 3.14, and 3.15. Python
3.11 remains the minimum supported interpreter. Newer Python versions are
permitted by package metadata but are not verified by this matrix until the
matrix is extended.

**REQ-PKG-002** — NumPy must be the only mandatory third-party runtime
dependency.

**REQ-PKG-003** — pandas and Shapely must be optional dependencies.

**REQ-PKG-004** — The source tree must include the project license and
third-party provenance notices. Those notices must not assign the ObsPy
software license to historical FE source tables unless evidence establishes
that license.

**REQ-PKG-005** — Repository development must use `uv` as the authoritative
environment, dependency, execution, and build frontend. Development-only
dependencies must be declared with dependency groups in `pyproject.toml`.

**REQ-PKG-006** — The repository must not require a Makefile for authoritative
development operations when the equivalent `uv` command is short and explicit.
Authoritative commands must be documented in `README.md` and `docs/testing.md`.

**REQ-PKG-007** — The previously published `test`, `dev`, and `benchmark`
optional dependency extras must remain available for compatibility in this
patch release. Repository development must use dependency groups as the
authoritative dependency source for `uv` workflows.

**REQ-PKG-008** — GitHub Actions CI must run the full test suite with branch
coverage on Python 3.11, 3.12, 3.13, 3.14, and 3.15. A separate quality job must check
Ruff formatting, run Ruff linting, run the configured public typing check, build
distributions, and run dependency-isolated wheel verification.

**REQ-PKG-009** — The repository must contain automated synchronization checks
for the package version and duplicated compatibility dependency declarations.

**REQ-PKG-010** — `uv.lock` must be committed and must not be ignored. Normal
repository and CI environments must treat the committed lock as the resolved
dependency authority. A dependency or project-metadata change that makes the
lock stale must update the lock before locked verification can pass.

**REQ-PKG-011** — Hosted CI must execute the independently installed ObsPy
reference oracle in a job where ObsPy is actually installed. A skip in another
job must not be reported as direct-oracle verification.

**REQ-PKG-012** — Hosted CI must test the package on Python 3.11 against the
declared lower bounds of NumPy, pandas, Shapely, pytest, and pytest-cov. This
lower-bound job is compatibility evidence for the declared ranges; it does not
replace the normal current-dependency matrix.

**REQ-PKG-013** — Wheel verification must inspect the built archive for required
runtime modules, generated assets, metadata, optional-extra declarations, the
`fe-region` entry point, and license/provenance notices before installing the
wheel in a clean dependency-isolated environment. Repository-only tests, tools,
and benchmark harnesses must not appear in the runtime wheel.

**REQ-PKG-014** — The project must maintain an explicit software-quality and
release-gate document. Each material gate must state the claim it controls, the
required evidence, its acceptance condition, exception authority, and retained
evidence. A passing process check must not be promoted into a stronger product
claim.

**REQ-PKG-015** — A prerelease candidate must not be described as release-validated
or promotion-gate complete without an observed hosted-CI run for the exact
candidate source state, including the supported-Python matrix, static checks,
direct ObsPy oracle, lower-bound dependency compatibility, build, and clean
wheel verification. That stronger claim also requires a committed `uv.lock` or
an explicitly approved alternative resolved-dependency record. A prerelease source
handoff with partial verification must disclose the missing evidence instead of
converting it into a pass.

**REQ-PKG-016** — Repository development must include `pre-commit` in the `uv`
development toolchain. The repository pre-commit configuration must run Ruff
formatting and Ruff linting, then execute behavioral tests through a named tox
environment that reuses the repository test definition. The hooks must use the
project `uv` environment rather than maintaining independent hook-managed Python
tool environments, and they must reject a stale project lock instead of
refreshing it implicitly.

**REQ-PKG-017** — Repository tooling must declare a compatible uv version range
that is broad enough for supported developer environments and narrow enough to
exclude an unreviewed major-version contract change. CI must let `setup-uv`
resolve a compatible release from that range instead of pinning one exact uv
build. Normal test, oracle, and quality environments must use `uv sync --locked`,
and commands executed in those environments must use a lock-preserving
`uv run --locked` path. Distribution building must use the supported `uv build`
command without inventing a lock flag that the build command does not accept;
lock freshness is enforced by the preceding locked synchronization. The lower-bound
compatibility job may intentionally bypass the project lock because its purpose is
to exercise the declared minimum direct dependencies.

**REQ-PKG-018** — CI must bound job runtime and cancel obsolete runs for the same
workflow and pull request or branch. Push-triggered CI must run on the default
branch; pull-request CI must run before integration. These controls are resource
and feedback protections, not substitutes for test or compatibility evidence.
Checkout steps must not persist the workflow token when later steps do not need Git credentials.

**REQ-PKG-019** — The repository must provide a tox configuration backed by uv
for local compatibility orchestration. The default matrix must cover CPython
3.11, 3.12, 3.13, 3.14, and 3.15 through explicit Python-factor environment names,
plus a Python 3.11 `minimum` environment that uses uv `lowest-direct`
resolution. Normal compatibility environments must use the repository lock.
The minimum environment must resolve the project
and its test requirements together in one dependency transaction so declared
NumPy and pandas lower bounds cannot be split into an ABI-incompatible pair.
The minimum environment must be recreated for each run so stale tox installer
metadata or packages cannot influence a lower-bound resolution after its runner
or installation strategy changes. Hosted lower-bound CI must execute that same
named minimum environment so local and hosted dependency-range checks do not
maintain separate test definitions.

**REQ-PKG-020** — Because the distributed package ships `py.typed`, local
pre-commit verification and hosted quality verification must run a supported
static type checker over the public package modules and a small
downstream-consumer typing fixture. Ruff remains the lint/format authority; type
checking is a separate evidence class. The downstream fixture must include
representative built-in and NumPy scalar coordinate forms that the runtime
scalar API intentionally supports.

**REQ-PKG-021** — Repository CI must provide a scheduled or manually triggered
live ISC semantic comparison that fetches the declared standards page and
verifies it against the independently retained reviewed semantic identity.
Ordinary pull-request tests must remain network-independent.


**REQ-PKG-022** — A source distribution retained as exact-target package or release evidence must be built from the frozen source-recovery authority. Every source-controlled file represented in the sdist must match the authoritative source bytes exactly. Generated packaging metadata may be additional members but must be identifiable as generated output. A source/sdist mismatch must fail the packaging gate rather than be explained away by matching version metadata or a successful wheel build.

**REQ-PKG-023** — RC entry must be authorized separately from stable-release
acceptance under DEC-093. The entry assessment must identify no known outstanding
major consumer-behavior, scientific-correctness, compatibility, consumer-documentation
or required-release-evidence-invalidating defect. Outstanding qualification,
peripheral maintainer findings and DCR limitations must remain visible with their
consequences and required dispositions. RC entry must not waive applicable exact-source
release-validation gates or authorize external distribution. A later material blocker
must block readiness until corrected and verified; feature development remains frozen.

## Final 0.4 closure

**REQ-CLOSE-001** — Before final `0.4`, maintained user/maintainer documentation must
cover package purpose, representative usage, public inputs/outputs, important nuances
and limitations, optional integrations, compatibility guidance, and performance.
Performance claims must cite retained measurements with workload, environment, version,
method, and interpretation limits rather than imply hardware-independent guarantees.

**REQ-CLOSE-002** — Before final `0.4`, every public behavior already covered by an
adopted project decision requiring removal or a material incompatible change in `0.5`
must have an explicit deprecation path where technically appropriate. The warning must
be suppressible, preserve `0.4` behavior, identify the planned `0.5` transition, and
point to a replacement when one exists. Proposed-only changes must not be deprecated as
if decided.


**REQ-TEST-025** — 0.7 deprecation regressions must verify callable warning
category, replacement, caller frame and one-warning-per-call behavior for all
five root and five engine aliases, including suppressed warnings, warnings as
errors, scalar/matrix/name and invalid input parity. The `Region` runtime import
routes must preserve exact class identity, dataclass/pickle semantics, external
import warning and static typing. Canonical matrix/split and seismic lookup,
pandas/CLI/GeoJSON adapters and FE source comparisons remain independent
regressions; wrapper tests do not replace scientific verification.
