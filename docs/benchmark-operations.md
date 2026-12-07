# Benchmark operations

This guide explains how to operate the `feregion` ASV benchmark system and why each step exists. The benchmark harness is development tooling, not runtime API.


## Benchmark authority in 0.4

Reviewed post-b3 evidence satisfies `REQ-PERF-017`. ASV plus the project-owned
campaign/evidence/regression layers are the primary release-performance authority for
`0.4`. The predecessor standalone timer, `pytest-benchmark` suite, Tox Python matrix,
and release comparator remain runnable for compatibility, investigation, and historical
provenance. See `benchmark-migration-parity.md`.

Authoritative ASV setup additionally requires the hash-verified pinned FE source
tables because benchmark correctness is checked against the independent source
scanner before timing:

```bash
uv run --locked python -m tools.fetch_obspy_fe_data
```

Normalized ASV evidence retains both elapsed seconds and derived
`operations_per_second` for throughput-capable cases. Release decisions use throughput
slowdown, not duration increase.

## 1. Mental model

The benchmark system has two owners:

- `feregion` owns benchmark semantics, deterministic workloads, historical compatibility adapters, campaign intent, normalized evidence, the project-specific regression decision, and a small project summary page.
- ASV owns environment creation, historical package build/install, timing, raw samples, result history, generic graphing, regression detection, and static-site generation.

A campaign is an operator-facing request. A result file is measurement evidence. A report is a derived view over retained results. Publishing changes external state and is a separate action.

Do not infer a performance regression from measurements made on different machines or dependency environments unless a declared comparison contract explicitly permits it. ASV's native Regressions page is a sensitive investigation surface. The project release gate is `python -m benchmarks.campaign check` and uses the stricter `feregion` rule.

## 2. Maintained load grid

Batch benchmarks support the 1-2-5 engineering grid from 1 through 50,000,000 points:

```text
1, 2, 5,
10, 20, 50,
100, 200, 500,
1,000, 2,000, 5,000,
10,000, 20,000, 50,000,
100,000, 200,000, 500,000,
1,000,000, 2,000,000, 5,000,000,
10,000,000, 20,000,000, 50,000,000
```

The grid is a supported benchmark-input contract, not a promise that every host can run every case. The raw coordinate matrix for 50,000,000 points alone is about 800 MB as `float64`, before results, pandas objects, ASV process overhead, or allocator overhead. Use `head-full` only on a host with enough memory. Resource exhaustion is infrastructure evidence, not a valid timing measurement.

## 3. Predefined campaigns

The repository maintains these canonical campaigns under `benchmarks/campaigns/`:

| Campaign | Purpose | Normal use |
| --- | --- | --- |
| `smoke.toml` | Small `HEAD` integration run | First real-ASV check after benchmark-system or packaging changes |
| `release-compare.toml` | Explicit accepted baseline versus `HEAD` on the fixed release environment | Routine bounded regression gate before a new candidate |
| `release-history.toml` | Backward-compatible history across representative package generations | Periodic/public history and adapter validation |
| `head-full.toml` | Every maintained case over the complete 1-2-5 load grid on `HEAD` | High-confidence/full-scale runs; intentionally expensive |
| `numpy-sensitivity.toml` | Selected NumPy versions on `HEAD` | Focused NumPy support/performance investigations |
| `pandas-sensitivity.toml` | Selected pandas versions on `HEAD` | Focused pandas adapter investigations |
| `python-supported.toml` | Supported CPython versions on `HEAD` | Interpreter sensitivity/support checks |
| `dependency-matrix.toml` | Sparse maintained NumPy/pandas union | Promotion/support evidence without a full Cartesian product |
| `reference-comparison.toml` | Direct ObsPy and pinned-source comparison | Reference/oracle investigations and promotion evidence |
| `diagnostics.toml` | Split-vector, caller-stacking, and pandas in-place diagnostics | Targeted investigation only |
| `optimization-diagnostics.toml` | Aggregate current-revision conversion/name/pandas/split context for the `0.5` investigation | Run before selecting or remeasuring a `0.5` optimization; not a release gate |

`release-compare.toml` intentionally contains the stable `__BASELINE__` placeholder.
The operator must supply the accepted prior candidate with `--baseline`. The CLI resolves
that identity to an immutable commit and retains it in the content-addressed effective
plan before timing begins. The repository does not infer the baseline from tag ordering
and does not require a source edit merely because a new candidate was accepted.

The focused NumPy and pandas campaign files remain useful for targeted investigations.
The promotion workflow uses the sparse `dependency-matrix` campaign instead so it can
populate the maintained union in one pass.

## 4. Prepare one machine

Use a stable benchmark host when results will support a release decision. Avoid comparing results across changing power policies, heavy background workloads, containers with materially different CPU quotas, or different physical machines.

Install the locked benchmark environment and validate the ASV suite:

```bash
uv sync --locked --group benchmark
uv run --locked --group benchmark asv --version
PIP_CONSTRAINT="$PWD/benchmarks/constraints/runner.txt" \
  uv run --locked --group benchmark asv check --config asv.conf.json
```

The benchmark group pins ASV 0.6.6 and asv-runner 0.3.1 in the operator environment.
Managed commands launch ASV with the wrapper's Python interpreter. An unsupported
operator installation fails before the timing plan is written. Use the locked
benchmark group, rather than a separately installed ASV executable on PATH.
Retained evidence must identify the supported operator runner in both its plan and
revision-run record; the actual timed runner is a separate required observation.
ASV installs a separate runner in the timed environment. Managed campaign commands
set `PIP_CONSTRAINT` to `benchmarks/constraints/runner.txt` (the reference profile
includes that file and its extra pins). This replaces an ambient pip constraint for
the managed subprocess. Use the explicit constraint above for direct `asv check`;
use managed campaign commands for authoritative timing. The runner-specific cache
`.asv/env/runner-0.3.1` is separate from prior caches. A mismatch fails preflight
with the observed version. Inspect the retained environment record, stop active
writers, and recreate only the affected managed environment before retrying; retain
all prior results and session manifests. Do not bypass eligibility or delete evidence.
Evidence export includes the environment metadata in both cache layouts, not the
virtualenv executables or installed packages.

ASV records machine metadata in its normal machine configuration. Keep the machine identity stable for results that will be compared over time.

## 5. Inspect before measuring

Always plan a maintained campaign before running it:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign plan benchmarks/campaigns/smoke.toml
```

`plan` does not benchmark anything. It validates cases/load sizes/profile names, resolves every requested Git identity to one immutable commit SHA, and prints the exact campaign contract. This catches missing tags and accidental Git range syntax before ASV creates environments or builds packages.

For authoritative runs, the CLI automatically writes one content-addressed effective plan under `.asv/feregion-plans/` before timing begins. Revision-run records link to that plan, including effective timing overrides, sample-append mode, machine/comparability policy, report requests, source-config hash, and benchmark-tool identity.

## 5a. Diagnose historical-tag visibility

Historical and release-comparison campaigns require their named Git revisions to exist in
the checkout. The CI benchmark-contract job validates source/tool integration with the
`smoke` campaign and therefore does not depend on locally maintained historical tags. A
workflow that actually runs historical campaigns still needs those tags on the remote it
checks out.

If a local tag push reports success but GitHub or another runner cannot resolve the tag,
compare the fetch and push destinations instead of repeating the benchmark command:

```bash
git remote get-url --all origin
git remote get-url --push --all origin
git config --get-all remote.origin.pushurl || true
git show-ref --tags | grep 'refs/tags/v0.4.0' || true
git ls-remote --tags origin 'refs/tags/v0.4.0*'
```

A tag that is visible in `git show-ref` but absent from `git ls-remote` was not created on
the remote queried by `origin`. If `git push` reports success while those commands refer to
different URLs, inspect `remote.origin.pushurl` or another push target. A server-side tag
rule normally rejects the push explicitly; do not treat a local `Everything up-to-date`
message against a different push destination as proof that the public repository contains
the tag.

## 6. Run the smoke campaign

Run this after changing packaging, the benchmark harness, historical adapters, or ASV configuration:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign run benchmarks/campaigns/smoke.toml
```

This checks the real path through Git resolution, ASV environment construction, project-only wheel build, installation, benchmark discovery, correctness setup, timing, raw-sample recording, and result persistence. A passing unit test of the wrapper is not a substitute for this integration check.

Inspect retained results when useful:

```bash
uv run --locked --group benchmark asv show HEAD --config asv.conf.json
find .asv/results -maxdepth 3 -type f -print
```

## 7. Routine candidate regression workflow

The routine release comparison requires an explicit accepted prior candidate. Use a tag
when it is reliably available on the benchmark host, or use the exact accepted commit SHA.
Do not let the harness guess the baseline from the newest tag.

Plan and measure:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign plan benchmarks/campaigns/release-compare.toml \
  --baseline <accepted-prior-candidate>

uv run --locked --group benchmark \
  python -m benchmarks.campaign run benchmarks/campaigns/release-compare.toml \
  --baseline <accepted-prior-candidate>
```

Record the printed 32-character release session identifier. Each qualifying run
creates a fresh session under `.asv/feregion-sessions/`; prior sessions are preserved.

ASV's generic comparison is useful for inspection:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign compare benchmarks/campaigns/release-compare.toml \
  --baseline <accepted-prior-candidate> --session <session-id>
```

The project release gate is separate. It reconstructs normalized evidence from retained
the selected sealed session and applies the maintained >25% throughput-slowdown rule at two adjacent
1-2-5 load sizes of at least 10,000 points:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign check benchmarks/campaigns/release-compare.toml \
  --baseline <accepted-prior-candidate> --session <session-id>
```

Exit status is:

- `0`: the comparison is complete and the project regression trigger is not crossed;
- `1`: the comparison is complete and the project regression trigger is crossed;
- `2`: evidence is incomplete or ambiguous.

The command writes normalized evidence under `dist/benchmarks/` by default. Evidence is
bound to the campaign's declared environment profile: same-case results from another
profile are ignored rather than relabeled. If retained results contain more than one
comparable machine, add `--machine <asv-machine-name>` to the `check` command.

A project `check` result is not a causal explanation. Investigate a trigger before
deciding whether it represents code, dependency, machine, or measurement change.

## 8. Populate release evidence with one workflow

`benchmarks.release_workflow` provides one synchronous entry point with proportional
scopes. Every refresh requires the accepted prior candidate explicitly and always runs
the bounded release gate, project check, and report rebuild.

For an ordinary candidate whose change does not require broader benchmark evidence:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.release_workflow refresh --baseline <accepted-prior-candidate>
```

The default `release` scope runs only `release-compare.toml`. It deliberately does not
run the 2M-50M full grid, support matrices, reference comparison, or diagnostics.

For benchmark/package integration changes, add the real smoke path:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.release_workflow refresh \
  --baseline <accepted-prior-candidate> --scope integration
```

For a promotion or other decision that requires the broader maintained portfolio:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.release_workflow refresh \
  --baseline <accepted-prior-candidate> --scope promotion
```

`promotion` adds smoke, full `HEAD`, sparse dependency, supported-Python, and direct
reference-comparison campaigns. Add backward-compatible history only when required:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.release_workflow refresh \
  --baseline <accepted-prior-candidate> --scope promotion --history
```

Diagnostics are investigation evidence and are never implicit. Add `--diagnostics` only
when the decision needs them.

Measurement controls remain available for evidence strengthening:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.release_workflow refresh \
  --baseline <accepted-prior-candidate> --scope promotion \
  --repetitions 15 --rounds 7
```

`--repetitions` and `--rounds` override campaign timing controls for that execution.
A stronger release measurement creates a new session with the selected controls;
`refresh --append-samples` is rejected. For diagnostic append use:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign run benchmarks/campaigns/diagnostics.toml \
  --append-samples
```

Do not append after changing benchmark semantics, workload, revision or environment.
Diagnostic results cannot qualify a release.

The wrapper never publishes externally. It checks the release session before any
later overlapping campaigns, builds its separate diagnostic report, and stops the
broader measurement sequence if the check is incomplete or triggered. A failed
measurement does not seal eligible evidence. Report failure is reported separately;
a nonzero release-check status is preserved. All completed refresh scopes rebuild the combined history site, even when the
release check triggers. The check result remains authoritative.

## 9. Backward-compatible historical benchmarking

The maintained historical campaign deliberately includes releases from different API generations:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign plan benchmarks/campaigns/release-history.toml

uv run --locked --group benchmark \
  python -m benchmarks.campaign run benchmarks/campaigns/release-history.toml
```

Modern benchmark definitions remain in control while ASV installs each selected historical package revision. The project adapter maps stable semantic cases to historical public interfaces. A capability that genuinely did not exist is skipped/not applicable; it must not be emulated or silently replaced by a different operation.

Historical campaigns are not expected to make every benchmark available at every revision. Missing capability and infrastructure/build failure are different states and must remain distinguishable.

## 10. Full HEAD and sensitivity campaigns

The routine release gate intentionally stops at 1,000,000 points so it remains practical to rerun on every candidate. The upper 2M–50M scaling points belong to `head-full` or a purpose-built investigation campaign.

The complete current implementation can be measured with:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign run benchmarks/campaigns/head-full.toml
```

This is intentionally expensive. Start with `smoke` and use `head-full` when the decision justifies the runtime and memory cost.

Focused dependency/interpreter campaigns are:

```bash
uv run --locked --group benchmark python -m benchmarks.campaign run benchmarks/campaigns/numpy-sensitivity.toml
uv run --locked --group benchmark python -m benchmarks.campaign run benchmarks/campaigns/pandas-sensitivity.toml
uv run --locked --group benchmark python -m benchmarks.campaign run benchmarks/campaigns/python-supported.toml
uv run --locked --group benchmark python -m benchmarks.campaign run benchmarks/campaigns/dependency-matrix.toml
```

The dependency matrix is a sparse union of the maintained NumPy and pandas sweeps. It is not a NumPy×pandas Cartesian product.

## 10a. Reference comparison and targeted diagnostics

Run the current-revision direct comparator campaign when ObsPy-versus-feregion or
source-scanner evidence matters:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign run benchmarks/campaigns/reference-comparison.toml
```

This profile requests ObsPy 1.4.2, NumPy 1.26.4, pandas 2.1.4, and Setuptools 81.0.0.
The campaign wrapper applies `benchmarks/constraints/reference-comparison.txt` as a
process-level pip constraint so ASV's sequential `pip --upgrade` operations cannot
change those requested versions. It measures feregion scalar lookup, direct ObsPy scalar lookup, direct pinned-source
scalar lookup, feregion batch lookup, and the pinned-source batch-equivalent scan on
common deterministic workloads. b2 verifies requested-versus-installed versions,
required imports, and `pip check` before timing is accepted. A broken explicitly
requested ObsPy environment is an environment/build failure, not `not_applicable`.

Run targeted diagnostics with:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign run benchmarks/campaigns/diagnostics.toml
```

These cases retain private split-vector, caller-stacking, and pandas in-place evidence.
They are diagnostic contracts, not public runtime API.

For the `0.6` public matrix-versus-split decision, retain the exact direct large-batch
procedure separately from the general ASV gate:

```bash
python -m benchmarks.public_split_benchmark \
  --sizes 100000 1000000 5000000 \
  --repetitions 9 \
  --output public-split-large-batch-benchmark.json
```

This procedure needs only the package base environment. It records its deterministic seed,
loads, warmup, correctness checks, matrix/stack timing boundaries, raw samples, and
forward/reverse alternating operation order. It is `REQ-PERF-033` interface evidence; it
does not replace the ASV release-regression gate.

For the `0.5` mechanism investigation, retain aggregate ASV context with:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign run benchmarks/campaigns/optimization-diagnostics.toml
```

Then use `benchmarks/optimization_probe.py` only for current-source stage decomposition.
Its JSON is investigation evidence, not normalized release-gate evidence. The probe keeps
input preparation outside each timed stage and labels the environment/package version in
its output.

## 10b. Predecessor compatibility/reference tooling

The predecessor benchmark stack is retained for compatibility checks, investigation, and
historical provenance. It is not the primary release-performance authority. Run it only
when that compatibility/reference evidence is needed.

Prepare the verified source cache and benchmark dependencies:

```bash
uv run --locked python -m tools.fetch_obspy_fe_data
uv sync --locked --group benchmark
```

Run the predecessor pytest-benchmark and standalone paths:

```bash
uv run --locked --group benchmark pytest benchmarks --benchmark-only \
  --benchmark-json=benchmark.json
uv run --locked --group benchmark python -m benchmarks.run_benchmark \
  --output benchmark-standalone.json
```

Run its supported-Python compatibility matrix when required:

```bash
uv run --locked --group matrix --group benchmark tox run \
  -e benchmark-py311,benchmark-py312,benchmark-py313,benchmark-py314,benchmark-py315,\
benchmark-report
```

A retained predecessor release comparison can be reconstructed from two compatible raw
JSON records:

```bash
uv run --locked --group benchmark python -m benchmarks.compare_releases \
  --baseline baseline.json --candidate candidate.json --fail-on-trigger
```

Do not use this compatibility path as a second release authority. Preserve its final
machine-readable evidence when it materially supports investigation or historical review.

## 11. Rebuild and understand the report without rerunning measurements

Retained `.asv/results` are shared diagnostic history. Intact sealed sessions under
`.asv/feregion-sessions/` are separate qualifying evidence. `.asv/html` is derived
output. Rebuild the indexed site from retained ASV v2 measurements with:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.release_workflow report
```

This constructs a disposable source-labelled ASV v2 projection and delegates to
`asv publish --no-pull`; it does not run benchmarks. Select `env-FEREGION_REPORT_SOURCE`
and `env-FEREGION_REPORT_ENVIRONMENT` to distinguish independent sessions and shared
diagnostic results. Overlapping measurements remain separate; no raw samples are
combined. `feregion-history-sources.json` records the source mapping, digests and
failed/started-session exclusions. Compatible sources share a native report.
Sources with conflicting benchmark catalogs or machine metadata use separate
`group-NNN/index.html` pages listed by the landing page. Each group has its own
source map. An internally inconsistent source, unsupported schema, missing revision
or damaged seal blocks the complete rebuild; recover the original metadata rather
than relabel measurements. If any group fails, the previous complete site remains.
Check the command status; a previous site is not evidence of a successful new build. The local feregion ASV plugin adds:

- human-readable benchmark display/source metadata used by ASV;
- a `feregion summary` page beside the native ASV views;
- benchmark/revision/regression counts;
- environment coverage;
- recent tags/commits; and
- curated links that open parameterized benchmarks with `size` as the x-axis.

The extension is additive. Native ASV Grid/List/Graph/Regressions views remain the detailed technical explorer. The project does not modify the installed ASV package.

To verify that report generation is independent of measurement, use a disposable
restoration checkout with no existing derived HTML and rebuild:

```bash
uv run --locked --group benchmark python -m benchmarks.release_workflow report
```

Preview through ASV's HTTP server rather than opening `index.html` directly.
Do not assume that the advertised loopback URL establishes a loopback-only bind:
the pinned ASV implementation was observed in source review to bind an
unspecified address. Use only a trusted environment or network access controls;
external reachability and an explicit bind option have not been verified:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.release_workflow preview
```

Inspect the project summary, benchmark descriptions, scaling views, revision/tag history, environment selectors, missing/skipped values, and native Regressions page before publication.

Do not delete `.asv/results` merely because a report was built. For reproducibility,
preserve `.asv/results`, `.asv/feregion-state`, `.asv/feregion-runs`,
`.asv/feregion-plans`, `.asv/feregion-environments`, `.asv/feregion-sessions`
(including each complete session manifest and payload), and `.asv/feregion-reports`
together. The sidecars retain
correctness, failure-state, requested-versus-observed environment meaning, and local
report-rebuild provenance that raw ASV timing JSON does not encode by itself.

Quiesce all managed and external evidence writers before export. The exporter
does not acquire the managed writer lock. Create one machine-readable handoff
without derived HTML with:

```bash
uv run --locked --group benchmark python -m benchmarks.evidence_bundle
```

The command writes a timestamped ZIP under `dist/benchmarks/` by default. Use
`--output PATH.zip` when another destination is required. The archive contains a JSON
manifest with SHA-256 values and present/missing evidence-family status, available raw
ASV results/state/run/environment/report records, normalized evidence, predecessor
benchmark outputs, campaign definitions, configuration, and repository identity. Missing
optional evidence families remain explicit and do not prevent creating a partial handoff.
Unreadable existing subtrees and inconsistent terminal session inventories fail
explicitly before replacement of an existing ZIP. Preserve damaged evidence
separately for diagnosis; do not edit the seal or receipt to make export succeed.
Generated `.asv/html` remains excluded because the retained report record identifies the
local rebuild outcome without treating derived HTML as authoritative evidence.

### Restore and rebuild retained history

1. Quiesce all writers; retain the evidence ZIP plus the actual Git history,
   committed dependency lock and exact source/configuration identities named by the
   manifest. The evidence ZIP alone does not contain the measured Git objects.
2. In a fresh disposable checkout with those revision objects available, inspect
   `benchmark-evidence-manifest.json`; verify every inventory entry's byte count
   and SHA-256 against the archive. Reject duplicate/unsafe paths or missing entries.
   Do not overwrite a different existing evidence root. Restore archived
   `asv/results`, `asv/feregion-sessions`, `asv/feregion-state`, `asv/feregion-runs`,
   `asv/feregion-plans`, `asv/feregion-environments`, `asv/feregion-reports` and
   session-report provenance, when present, beneath `.asv/` with the same relative
   paths. Preserve configuration/normalized/predecessor evidence separately; cache
   metadata is evidence, not an executable virtual environment.
3. Check restored source inventories and sealed-session identity using the
   recorded campaign and `campaign check --session`. Missing required data remains
   incomplete. Do not rerun timing merely to repair a report.
4. Install the locked report toolchain and run `release_workflow report`, then
   `preview`. Compare the new source map with the preserved source inventory,
   verify every group and explicit failed/started exclusion, and verify that the
   original measurement files have not changed. A failed rebuild leaves evidence
   intact; diagnose missing revisions, metadata or damaged seals before retrying.

## 12. Publish to GitHub Pages

Publishing is an external state change. Benchmark completion and report generation do not authorize or prove publication.

Prerequisites:

1. The intended benchmark results are retained and reviewed.
2. `python -m benchmarks.release_workflow report` succeeds.
3. `python -m benchmarks.release_workflow preview` shows the expected summary/history/regressions.
4. The Git remote named `origin` points to the intended repository.
5. Repository GitHub Pages settings are configured to serve the `gh-pages` branch (or the project has an equivalent approved static-host workflow).
6. You have authority to update the publication branch.

Stage/update the local `gh-pages` branch without pushing:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.release_workflow publish
```

Review the generated publication commit before external mutation:

```bash
git log -1 --stat gh-pages
git show gh-pages:index.html >/dev/null
```

Publish only with an explicit push option:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.release_workflow publish --push
```

The managed workflow renders all report groups before staging the exact site in
an isolated Git index. Staging retains the previous local `gh-pages` tip as parent,
verifies the staged file inventory and bytes, and refuses a checked-out publication
branch or a conflicting ref update. It does not contact origin. Configure the Git
commit identity before staging. The `--push` form explicitly pushes the updated
branch without force; a remote divergence must be resolved by the authorized
operator, not an automatic overwrite. After local staging and review, an operator
may instead use `git push origin gh-pages` directly.

Verify remote state:

```bash
git ls-remote --heads origin gh-pages
```

Finally open the repository's configured GitHub Pages URL and verify that the expected project summary, latest revision/tag, benchmark graphs, and regression page are visible. Record the observed URL/commit/time when publication status matters to a delivery or release claim.

Do not use the published branch as a substitute for preserving `.asv/results`: the published site is derived presentation, not the complete measurement evidence.

## 13. Observed evidence and interpretation

`docs/benchmark-results.md` records the current bounded evidence snapshot, including Python, NumPy, pandas, release-to-release behavior, absolute batch timings, and the distinction between native ASV regression signals and the project gate.

`docs/obspy-or-feregion.md` translates the available package capabilities and benchmark evidence into user selection guidance without claiming an unmeasured direct speedup over ObsPy.

`docs/benchmark-roadmap.md` records planned or investigatory harness/reporting work that is not part of the implemented contract.

These documents are supporting evidence/guidance. Retained ASV result/state/run/
environment/report evidence is the raw measurement and provenance basis for the primary
`0.4` benchmark path. Predecessor standalone/pytest/Tox evidence remains retained for
compatibility checks, investigation, and historical comparison.

## 14. Per-iteration checklist

For a routine new alpha/beta candidate:

1. Commit the candidate source. ASV benchmarks commits, not uncommitted working-tree edits.
2. Identify the explicitly accepted prior candidate tag or exact commit; do not edit campaign source merely to advance the baseline.
3. Update `release-history.toml` only when the candidate should become part of maintained historical coverage.
4. Run the constrained `asv check` from section 4 and a real `smoke` after
   benchmark/package integration changes.
5. Run the bounded release refresh with `--baseline <accepted-prior-candidate>`; choose `--scope integration` or `--scope promotion` only when the decision needs broader evidence.
6. Add `--history`, `--diagnostics`, or higher repetition/round counts only for a stated evidence need.
7. Inspect `campaign check`; investigate any trigger or incomplete state.
8. Preview the rebuilt site when report presentation is part of the decision.
9. Publish only when authorized; verify resulting external state.
10. Retain effective plans, normalized comparison evidence, and underlying ASV result history needed for later review.

A small documentation-only correction normally does not justify a benchmark refresh at
all. Select the least expensive evidence set that can support the claim being made.

## 15. ASV references used by this runbook

- ASV usage and result-history model: <https://asv.readthedocs.io/en/stable/using.html>
- ASV configuration reference: <https://asv.readthedocs.io/en/stable/asv.conf.json.html>
- ASV command reference, including `compare`, `publish`, `preview`, and `gh-pages`: <https://asv.readthedocs.io/en/stable/commands.html>

The project wrapper remains authoritative for `feregion` campaign semantics and the release gate. These ASV references define the external tool behavior on which the wrapper relies.

### Fresh timing evidence after the corrective beta

### Session preservation and recovery

For each qualifying run, the campaign owns the result namespace and sidecars. A
terminal manifest records the session inventory. `check --session` verifies the
seal and requires raw samples, supported ASV v2 statistics and matching material
controls, not just passed setup markers. Unknown tool versions are diagnostic
until qualified. Without `--session`, shared results may be normalized for
inspection but the release decision is incomplete. Do not write exports into a
session or mutate its contents. Preserve failed/started sessions for diagnosis;
rerun with a new identity. A managed measurement lock serializes project commands.
After an interruption, inspect the lock owner and child processes; remove a stale
lock only after independently establishing that no writer remains. Do not run
external ASV writers concurrently. No crash-durability guarantee is made.

A separate session report can be rebuilt without touching sealed evidence:

```bash
uv run --locked --group benchmark \
  python -m benchmarks.campaign report benchmarks/campaigns/release-compare.toml \
  --baseline <accepted-prior-candidate> --session <session-id>
```

Open `.asv/feregion-session-reports/<session-id>/html/index.html` locally. The
ordinary `report` and publication staging commands render the same complete grouped
projection; `preview` serves the last successfully installed site. The report
installation uses `.asv/html-previous`, a stable sibling backup. After interruption,
verify that no managed or external writer remains before removing a stale lock.
Run `report` again: if the installed site is absent, the backup is restored before
new rendering; if both exist and the installed index is present, the previous
backup can be discarded under the managed lock. If recovery reports ambiguity or
rollback failure, preserve both directories and inspect the reported paths. Do not
remove the backup while the installed site is absent. No power-loss durability is
claimed. A bounded real ASV vertical slice must verify actual raw samples, repeated
refresh, distinct-revision recovery and grouped rendering before full runs. The
predecessor review observed compatible native reporting; the new grouped path
requires its own native verification.
Standalone schema-8 reports retain canonical/legacy-only route identity; older
summaries remain diagnostic. Python 3.11 has the separate NumPy 2.4.6 stratum;
3.12–3.15 request 2.5.2, both with pandas 3.0.6.

## DEC-090 integrity and recovery refinement

New qualifying runs create schema-2 session manifests and a separate `success.json`
terminal-success receipt. Preserve both, all payloads and actual Git revisions in
an evidence export. A manifest marked sealed without a receipt is unconfirmed,
not qualifying; the combined source map lists that exclusion. Do not repair by
editing the manifest or manufacturing a receipt. Preserve the incomplete session
and rerun under a new session ID after inspecting the writer lock. Existing
schema-1 sealed histories are labelled `legacy-session-<id>` and remain diagnostic;
they cannot qualify a new release. Mismatched receipts and undeclared result
revisions fail explicitly. The receipt detects managed-writer integrity failures,
not intentional rewriting of both records by a privileged local actor.

Use `python -m benchmarks.release_workflow report` for combined HTML. Unscoped
`campaign report` is rejected; a session-specific `campaign report --session ...`
uses separate derived diagnostic HTML and cannot replace the combined site. Report
and compare diagnostics take the managed lock; do not run external writers. A
status 2 after installation may mean a new complete site already exists but a
record or cleanup operation is incomplete. Read the explicit diagnostic, inspect
`.asv/html/index.html`, `.asv/html-previous` and `.asv/feregion-reports/`, then
retry the managed report after checking active writers. An incomplete rebuild
record does not prove a completed rebuild; no automatic publication follows it.
An explicit publication command renders its own complete site, verifies local
Git bytes and executable modes, and stages the local branch. A successful
`--push` reports only Git acceptance; inspect actual public deployment separately.

Campaign IDs consist of lowercase ASCII alphanumeric components separated by
single dots or hyphens, at most 80 characters, excluding reserved device names.
Report validation supports pinned ASV v2 compact rows (optional trailing fields
can be absent) and aligned diagnostic null/NaN entries. Different effective
benchmark descriptions use separate groups. Do not edit original history to
make a projection pass.

## DEC-091 managed filesystem containment

Use a trusted repository checkout and the maintained managed commands. Evidence
paths below the selected repository root must not contain symbolic links,
Windows reparse points, non-directory parents, special files or multiply linked
regular evidence files. Use ordinary, canonical explicit output paths; do not
write normalized or standalone diagnostic outputs, ZIP exports, or derived
projections into raw/sealed ASV authority. The managed measurement namespace is
shared `.asv` or a canonical session directory. Virtualenv interiors may contain
normal interpreter links; do not place untrusted environment-cache entries or
machine/tool configuration in the checkout.

If a command reports `unsafe evidence path`, inspect the named path without
following it. Quiesce all writers and preserve the existing evidence before
repairing directory layout. Do not delete or follow an unexpected link as an
automatic recovery action. Rerun only after the actual location and ownership are
established. A pre-existing lock belongs to its recorded writer; the managed
commands do not steal it. An interrupted lock creation can leave an incomplete
lock, which requires the same stale-lock inspection as any interrupted command.
Record writers use exclusive temporary siblings; an interrupted command can
leave a temporary file. Do not turn such a file into a success receipt. Preserve
failed/unconfirmed sessions and retry measurements in a new session.

When restoring an evidence bundle, inspect ZIP member names and types before
extracting; reject absolute/parent-traversal/duplicate paths, symbolic links,
special entries, and existing redirected destination components. Restore into a
fresh ordinary directory and verify all member sizes and hashes. No automatic
restore command or power-loss transaction is provided. Native ASV/Git tools and
installed dependencies are trusted; direct unmanaged ASV invocations, external
concurrent writers, and hostile filesystem changes are outside this contract.


## DEC-092 preservation and initialization recovery

An export reconciles archived terminal payload hashes with the archived session
manifest. An absent optional family remains allowed; an enumeration/read failure
or incomplete terminal inventory does not produce a successful export. Complete
failed and unconfirmed sessions remain diagnostic. Standalone comparison output
must be disjoint from all selected input reports, including aliases.

A new session becomes discoverable only after its complete initial manifest is
published with the session directory. If begin fails before that rename, no
canonical session exists. If interrupted afterward, preserve the started session
and use a fresh ID. With all writers quiescent, inspect any abandoned
`.asv/feregion-session-init-*` workspace before cleanup; never promote its contents
or manufacture a receipt. An existing canonical session missing a manifest is
still a damaged session, not an automatically ignored startup workspace. Keep
original evidence and investigate its identity before operator repair.
