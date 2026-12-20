# AGEINT workflows

Use the [checkout guide](../../README.md#run-a-checkout) to install the locked
dev dependencies (`uv sync --locked --extra dev`), Poppler, and the strict
Mermaid render tools.

| Workflow | What it checks |
| --- | --- |
| [CI](ci.yml) | Runs locked Ruff lint. Tests run on Python 3.15.2, 3.12 and 3.11 (84% coverage floor without the sibling checkout). Content gates check the committed reader and verify the [atlas catalog](../../docs/reader_atlas.md) against it. |
| [Manuscript Build & Validate](manuscript.yml) | Tests the offline atlas in the pinned Chrome shell before rebuilding the manuscript, figures, and data with real Mermaid PNGs (`AGEINT_REQUIRE_RENDERED_FIGURES=1`). The standalone injector handles Markdown when the sibling template cannot be imported. A failed rebuild blocks downstream tests and audits; committed output is not restored as a substitute. |
| [Source-refresh freshness](source-freshness.yml) | Checks source age at real UTC time on the weekly schedule or manual dispatch. Compares report findings to the [committed baseline](../../output/reports/source_refresh_due.json), uploads the snapshot, and opens a drift issue only if one is not already open. |

## Build clock and freshness clock

On pull requests to `main`, the manuscript workflow checks out the proposed
head commit, not GitHub's temporary merge commit. Its drift report includes
new, modified and deleted files under `output/` and the source bibliography.

The manuscript workflow pins `SOURCE_DATE_EPOCH` to the checked-out commit's
timestamp for the rebuild. With Node selected from `.node-version`,
`@mermaid-js/mermaid-cli@12.2.0` provides `mmdc`, which renders the strict
figures with `chrome-headless-shell@131.0.6778.204`. The rebuild must succeed;
byte drift from committed output is reported for review rather than
automatically committed.

The fresh artifact-evidence aggregate checks source freshness using the
live clock. Due, stale, or invalid source data blocks the content gates.
The separate scheduled freshness workflow uses a direct JSON audit: it exits
`0` for an OK report and `1` for a valid report with blocking findings. The
workflow keeps a valid exit-`1` snapshot for comparison, upload, and issue
reporting rather than aborting on the findings it is meant to detect. Changing
timestamps and elapsed-day counters alone are not drift. Operational failures,
unreadable snapshots, and invalid JSON do not count as valid findings.
Both snapshots must contain source rows. An empty baseline or a run that
examined no sources fails before upload or issue creation.

## External PDF boundary

No workflow here runs the template repository's pandoc/xelatex PDF render.
Poppler (`pdfinfo` and `pdftotext`) inspects the existing PDF. The dedicated
PDF quality and publication-readiness reports are informational in both
workflows. A readable PDF is not proof of a current render: publication
preflight requires matching external manifest entries for the manuscript,
figures and rendered files. A standalone rebuild cannot supply that evidence.

Both workflows keep controlled PDF tests in the blocking suite
(`pytest tests/ -m 'not external_pdf'` with the 84% standalone coverage floor).
The three tests that inspect the externally rendered release PDF run separately
(`pytest tests/test_pdf_quality.py -m external_pdf`), without coverage and
without blocking the workflow. Both manuscript test steps require a successful
strict rebuild. The full local suite remains unfiltered: `uv run pytest tests/
--cov=src --cov-fail-under=90` includes the external PDF tests.

Both CI and Manuscript Build & Validate run a fresh `audit_artifact_evidence.py`
aggregate with `--allow-pdf-findings`. The flag changes only the process exit
code: if `pdf_quality_ok` is the sole failing check, the command exits `0`
but the report still records `ok: false`. Any non-PDF check failure blocks the
workflow, whether or not PDF quality also fails. Local invocations are strict
by default. The manuscript workflow adds `--write`: the artifact-evidence
producer writes the six [component reports](../../scripts/README.md#artifact-evidence-and-ci-exit-status)
and uses those same observations in the aggregate.

See the [external render instructions](../../README.md#validate-or-render-the-external-pdf)
and [release preflight guide](../../docs/publication_readiness.md). A passing
workflow or preflight does not authorize publication.
