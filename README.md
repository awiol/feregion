# feregion

`feregion` maps longitude/latitude coordinates to Flinn-Engdahl (FE)
geographical regions and their parent seismic regions. It provides scalar,
NumPy batch, hierarchy-conversion, pandas, CSV, and optional GeoJSON interfaces.

Normal lookup uses packaged processed data. Runtime lookup, names, hierarchy
conversion, and GeoJSON generation do not require ObsPy, ISC network access, or
another source service. pandas and Shapely remain optional interface dependencies.

For task-oriented usage, API selection, edge cases, error behavior, optional
integrations, and evidence-bounded performance guidance, see `docs/user-guide.md`.
For the maintained user-oriented release history, including rationale, practical
impact, compatibility notes, and usage examples for every minor line, see
`docs/whats-new.md`. `CHANGELOG.md` remains the concise release-by-release
historical record.

The current development line is a release candidate undergoing qualification.
This designation does not establish stable-release acceptance or authorize external
distribution; see `docs/feregion-quality-assurance.md` for the evidence gates.

## Install with uv

Add the core package:

```bash
uv add feregion
```

Add an optional interface when needed:

```bash
uv add 'feregion[pandas]'
uv add 'feregion[geo]'
```

For a Git checkout with its committed lock:

```bash
uv sync --locked
```

A clean source handoff intentionally omits `uv.lock`. An unlocked `uv sync` may
create a local dependency solution for inspection, but that state is not normal
repository verification evidence. The repository uses `uv` directly and does
not use a Makefile.

## Choosing an API and 0.7 compatibility

Choose the interface that matches the coordinate representation already held
and the desired geographical or seismic result. The matrix and split-vector
interfaces are both canonical; do not reshape input solely to select one.
Historical generic geographical function/method aliases and `Region` are
still supported in 0.7, but now issue `DeprecationWarning` and should be
replaced by their explicit geographical names. The full migration table is in
[the user guide](docs/user-guide.md#07-migration-historical-geographical-names).

## Python API

Prefer the explicit geographical and seismic interfaces in new code:

```python
import numpy as np
import feregion

feregion.lookup_geographic_number(12.0, 48.0)
# 543

feregion.lookup_geographic_region(12.0, 48.0)
# GeographicRegion(number=543, name='GERMANY')

coordinates = np.array(
    [
        [12.0, 48.0],
        [-60.0, -30.0],
    ]
)
geographic = feregion.lookup_geographic_numbers(coordinates)
# array([543, 133], dtype=uint16)

# If longitude and latitude already exist separately, do not stack them only
# to satisfy the matrix API.
longitude = coordinates[:, 0].copy()
latitude = coordinates[:, 1].copy()
split_geographic = feregion.lookup_geographic_numbers_from_vectors(longitude, latitude)
# array([543, 133], dtype=uint16)

feregion.geographic_numbers_to_names(geographic)
# array(['GERMANY', 'NORTHEASTERN ARGENTINA'], dtype='<U...')

feregion.lookup_seismic_number(12.0, 48.0)
# 36

feregion.lookup_seismic_region(12.0, 48.0)
# SeismicRegion(number=36, name='Northwestern Europe')

feregion.geographic_to_seismic_number(543)
# 36
```

Choose the batch form that matches the representation you already have:

| Existing input | Geographical lookup | Seismic lookup |
|---|---|---|
| `(n, 2)` coordinates | `lookup_geographic_numbers()` | `lookup_seismic_numbers()` |
| separate 1-D longitude/latitude vectors | `lookup_geographic_numbers_from_vectors()` | `lookup_seismic_numbers_from_vectors()` |

Both batch forms use the same FE ownership kernel. Do not reshape data solely to
select the other interface. `docs/user-guide.md` gives the complete task-oriented
API-selection table and describes result dtypes, validation, boundary behavior,
conversions, errors, pandas, CLI, GeoJSON, custom engines, and performance evidence.

A coordinate array always uses `[longitude, latitude]` column order. By package
convention, these values are interpreted as WGS84 geographic degrees. The
package does not transform coordinates between CRSs, and the WGS84 convention
is separate from the historical FE degree-grid definition. Use batch lookup
when throughput matters. The matrix batch functions accept `(n, 2)` coordinate arrays.
The additive split-vector functions accept separate equal-length one-dimensional longitude and
latitude vectors and do not broadcast them; both forms remain supported. Split vectors are
primarily useful when the caller already owns separate arrays rather than when an existing
matrix would have to be split only for the call.

Scalar lookup accepts Python integer/float values and NumPy integer/floating
scalars. Boolean scalar values and Boolean coordinate-array dtypes are rejected.
Actively masked NumPy coordinate arrays and region-number arrays are rejected;
all-false masks are accepted. Array dtype validation occurs after array coercion. Direct geographical
number-to-name and geographical-to-seismic operations accept only identifiers
that are active in the lookup table; retired identifiers 172, 299, and 550 are
not valid direct geographical inputs even though historical name slots are
retained in the packaged source-derived name array.

The old generic geographical functions (`lookup_number`, `lookup_region`,
`lookup_numbers`, `number_to_name`, `numbers_to_names`), matching methods on
`FlinnEngdahlLookup`, and the `Region` alias from either `feregion` or
`feregion.types` are **deprecated in 0.7, not removed**. They remain
functional but issue `DeprecationWarning`; code that treats warnings as errors
must migrate or explicitly filter the warning. For scalar, matrix, split-vector,
name conversion, and region-value replacements, use the
[0.7 migration table](docs/user-guide.md#07-migration-historical-geographical-names).
There is **no scheduled removal version**. Neither matrix nor split-vector
lookup, `get_default_lookup()`, nor the GeoJSON `lookup=` parameter is deprecated.

Plural region-number conversion functions accept NumPy-compatible array-like
values and always return NumPy arrays. A scalar input returns a
zero-dimensional array. Use `geographic_number_to_name()`,
`geographic_to_seismic_number()`, or `seismic_number_to_name()` when a
Python scalar result is required.

Packaged geographical names are derived from pinned ObsPy `names.asc`; packaged
seismic names retain the declared ISC FE standards spelling. The project does
not claim that either source provides the unique historical FE naming convention.

Explicit `FlinnEngdahlLookup(table, names)` construction remains valid and is
geographical-only. Supplying the optional seismic arrays adds hierarchy
capability; a custom geographical-only engine does not silently borrow packaged
seismic data.

## pandas

```python
import pandas as pd

frame = pd.DataFrame({"longitude": [12.0, -60.0], "latitude": [48.0, -30.0]})

from feregion.pandas import lookup_dataframe

result = lookup_dataframe(frame)
result_with_names = lookup_dataframe(frame, include_names=True)
seismic = lookup_dataframe(frame, level="seismic", include_names=True)
```

The adapter requires distinct, unique longitude and latitude columns. Boolean
coordinate columns are rejected. Supported numeric dtypes retain their source precision through validation and FE
cell-ownership selection, including extended floating dtypes. This prevents a
wide floating value immediately beside an integer-degree boundary from being
rounded into the adjacent FE cell. Output columns are additive and cannot replace existing input
columns.

## Command line

```bash
uv run --locked fe-region point 12 48 --name
uv run --locked fe-region point 12 48 --level seismic --name
uv run --locked fe-region csv input.csv -o output.csv --level seismic --include-names
uv run --locked --extra geo fe-region geojson .cache/regions.geojson \
  --level seismic --properties seismic_number seismic_name
```

Filesystem CSV input must be valid UTF-8 and satisfy strict CSV syntax. CSV
headers must contain unique field names. Every data row must contain exactly
the number of fields declared by the header. Filesystem output uses atomic
publication through a temporary sibling and `os.replace()`. Existing destination
permission bits are preserved. New files use normal process-umask semantics.

A failed filesystem conversion does not publish a new partial destination.
stdout is a streaming sink and can contain earlier rows if a later row fails.
The filesystem guarantee does not claim crash durability, directory fsync, ACL
preservation, or owner preservation.

## GeoJSON generation

With the packaged lookup, GeoJSON emits 754 geographical features or 50
seismic features from the same one-degree cell grid. Geometry level and feature
annotations are independent. Default features contain the selected level's
`number` and `name`.

CLI examples:

```bash
# Default geographical regions with number and name.
uv run --locked --extra geo fe-region geojson .cache/geographic.geojson

# Compact seismic output with several properties after one option.
uv run --locked --extra geo fe-region geojson .cache/seismic.geojson \
  --level seismic --properties seismic_number seismic_name --no-metadata

# Include active geographical children as number/name objects and pretty-print.
uv run --locked --extra geo fe-region geojson .cache/seismic-with-children.geojson \
  --level seismic --properties seismic_number seismic_name geographic_regions \
  --label number-name --indent 2

# Ask for every property valid at the selected level.
uv run --locked --extra geo fe-region geojson .cache/geographic-full.geojson \
  --properties all --indent 2
```

The older repeatable `--property NAME` form remains supported for scripts, but
`--properties NAME [NAME ...]` is the preferred form when selecting several
fields. At seismic level, geographical child membership is represented only by
`geographic_regions`, whose value is a list such as
`[{"number": 543, "name": "GERMANY"}, ...]`. Scalar geographical properties and
the old parallel `geographic_numbers` / `geographic_names` lists are rejected.

Python API examples:

```python
from feregion.geojson import regions_geojson, write_regions_geojson

# Geographical features with explicit parent seismic fields.
geographic = regions_geojson(
    properties=(
        "geographic_number",
        "geographic_name",
        "seismic_number",
        "seismic_name",
    ),
    label="number-name",
)

# Seismic features with structured geographical child regions.
seismic = regions_geojson(
    level="seismic",
    properties=("seismic_number", "seismic_name", "geographic_regions"),
)

# Write a compact machine-oriented seismic file.
write_regions_geojson(
    "seismic.geojson",
    level="seismic",
    properties=("number",),
    include_metadata=False,
)
```

The Python GeoJSON API also accepts explicit lookup engines; their feature
populations and cross-level membership follow that engine. Collection metadata
identifies FE-1995 only when the selected engine is the packaged default
instance. Other explicit engines use null scheme/revision fields rather than
inferred provenance. The geometry is **area-equivalent**. Numeric lookup is
authoritative for coordinates exactly on integer cell boundaries because
ordinary closed polygons cannot encode every directional FE point-boundary rule.

## Development and verification

Run the canonical lock-preserving local checks with `uv`:

```bash
uv sync --locked --group dev
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest -q
uv run --locked pytest -q --cov=feregion --cov-branch --cov-report=term-missing
uv build
```

`uv build` has no lock flag; lock freshness is established by the preceding
`uv sync --locked`. Use unlocked dependency operations only when intentionally
creating or refreshing `uv.lock`, not as verification evidence.

Run the local compatibility matrix before a compatibility-sensitive push:

```bash
uv sync --locked --group dev
uv run --locked --group matrix tox run
```

The tox-uv matrix uses the standard `py311` through `py315`
environment names plus a Python 3.11 `minimum` environment. Normal compatibility
environments are lock-backed. The `minimum` environment intentionally bypasses
the lock and resolves the project plus its `test` extra together with
`lowest-direct`, so NumPy and pandas lower bounds are selected in one dependency
transaction. The environment prints its resolved Python, NumPy, pandas, Shapely,
and pytest versions before running tests. The special lower-bound environment is
recreated for each run so stale tox installer state cannot affect resolution. Run
only that environment with `uv run --locked --group matrix tox run -e minimum`.
uv-backed tox environments can use uv-managed Python interpreters, so the required
interpreters do not all need to be installed manually in advance.

GitHub Actions verifies Python 3.11 through 3.15. Dedicated jobs also run the
installed ObsPy oracle and the same tox-uv minimum-dependency environment. A separate
quality job runs Ruff, mypy public typing, distribution builds, wheel archive
inspection, and dependency-isolated wheel verification. A scheduled/manual job
performs the live ISC semantic comparison without making pull-request tests
network-dependent.

`uv.lock` is committed and is the dependency-resolution authority for normal
repository and CI environments. Use `--locked` in verification workflows so a
stale lock fails instead of being refreshed implicitly.

## Upstream FE source data

Generated runtime assets are version-controlled. Downloaded upstream source
material is not. Maintainers retrieve both source families before complete
asset regeneration:

```bash
uv run --locked python -m tools.fetch_obspy_fe_data
uv run --locked python -m tools.fetch_isc_fe_regions
uv run --locked python -m tools.build_assets
```

The ObsPy fetcher pins tag `1.4.2` at immutable commit
`a629e8c021052904b6b8d62699d03f2a3721ae63` and verifies source-file SHA-256
values. The ISC fetcher parses the declared FE standards page, validates all 50 seismic
regions and 754 active geographical memberships, and compares the normalized
content with a literal reviewed semantic SHA-256. The digest is not recomputed
automatically from the Python hierarchy declarations it protects, so a coherent
name/membership edit cannot silently redefine the expected source.
`tools/build_assets.py` converts verified retrieved sources into the four runtime
arrays shipped with the package.

The source-data license status remains unresolved where an explicit reuse grant
has not been established. See `src/feregion/data/metadata.json` and
`THIRD_PARTY_NOTICES.md`.

## Development checks

Use the repository development environment and install the Git hooks once:

```bash
uv sync --locked --group dev
uv run --locked pre-commit install
```

The pre-commit pipeline formats Python files with Ruff, runs Ruff lint checks,
runs mypy over the public package modules and downstream-consumer typing fixture,
and then delegates behavioral tests to tox's `local` environment. Hosted quality
verification runs the same static evidence because the wheel ships `py.typed`. Run the
commit-time pipeline manually with:

```bash
uv run --locked pre-commit run --all-files
```

## Benchmarks

The ASV-derived path is the primary benchmark authority; the 0.4 migration is closed.

The `0.4` benchmark system owns stable semantic cases, historical adapters, a maintained
1-2-5 load grid, environment/comparability checks, retained raw samples and provenance,
and a project release-regression decision. ASV provides revision/environment mechanics,
timing, history, and the derived static report.

Operational benchmark commands are intentionally single-sourced in
`docs/benchmark-operations.md`. In particular, the routine release gate requires the
accepted prior candidate explicitly at execution time; advancing a candidate no longer
requires editing benchmark campaign source. The ordinary refresh is bounded, while
integration, promotion, history, and diagnostics are selected only when the decision
needs that evidence.

`benchmarks/README.md` describes benchmark architecture and contributor-facing semantics.
`docs/benchmark-results.md` summarizes bounded observed evidence,
`docs/obspy-or-feregion.md` gives user-selection guidance, `docs/user-guide.md`
turns current performance evidence into task-oriented API guidance, and
`docs/benchmark-migration-parity.md` preserves the completed migration record.

For the 0.6 beta promotion source, the maintained exact `0.5.0b6` to exact
`0.6.0a5` release comparison completed without triggering the project regression
rule. The comparison and its ten-round follow-up remain same-host observations;
they are not hardware-independent guarantees.

The predecessor standalone/pytest-benchmark/Tox tools remain available for compatibility,
investigation, and historical provenance; they are not co-equal release authority.

The `0.5` line used that benchmark authority for measurement-first runtime optimization. Its alpha series identified and implemented bounded geographical validation, seismic validation, and pandas name-output improvements while preserving the existing public contract. `DEC-070` kept the `(n, 2)` matrix batch API supported and reserved an additive split-vector interface for successor design. `DEC-074` adopts that interface for `0.6` without deprecating the matrix route; `DEC-075` records the initial rebase onto `0.5.0b5`, and `DEC-076` records normalization onto committed `0.5.0b6`. The originating measurements remain recorded in `docs/optimization-investigation.md`, and current public split measurements are release evidence rather than a universal speed guarantee.

## Clean repository handoff

To hand the current repository source to another reviewer or agent without local
caches, environments, run output, IDE files, or `uv.lock`, run:

```bash
uv run --locked python -m tools.export_repository
```

The exporter packages only Git-tracked paths, but reads their current
working-tree bytes, so tracked Ruff/pre-commit edits do not need a special
filesystem cleanup first. By default it writes
`dist/feregion-v<version>-<YYYY-MM-DD>-handoff.zip`, using the package version
from `pyproject.toml` and the current UTC date. It warns about non-ignored
untracked files; stage or commit genuine new source before handoff, or use
`--fail-on-untracked` to require a clean tracked-source boundary. Use `--output`
when a workflow requires another destination.

## Project documents

The maintained contract set uses stable filenames. Git history records document revisions:

- `docs/feregion-requirements.md`;
- `docs/feregion-engineering-requirements.md`;
- `docs/feregion-repository-delivery-requirements.md`;
- `docs/feregion-design.md`;
- `docs/feregion-quality-assurance.md`;
- `docs/feregion-decisions.md`; and
- `docs/feregion-verification-traceability.md`.

`docs/testing.md` is the general maintainer procedure and `docs/benchmark-operations.md` is the benchmark operator runbook. When behavior changes, update the affected maintained documents in the same repository change.

## License and provenance

`feregion` has been developed with extensive generative-AI assistance under
human-directed requirements, design, evaluation, and release control. See
`AI_PROVENANCE.md` for the project-level development-provenance statement and its
limitations.

The `feregion` project is distributed under LGPL-3.0-only. That project license
does not by itself establish the license of upstream FE source data. See
`THIRD_PARTY_NOTICES.md` and `src/feregion/data/metadata.json` for the recorded
provenance and limitation.
