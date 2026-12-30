# AGEINT — Agentic Intelligence Curriculum

[Run a checkout](#run-a-checkout) · [Manuscript source](docs/manuscript/README.md) ·
[Documentation index](docs/README.md) · [CI workflows](.github/workflows/README.md)

<p align="center">
  <a href="https://github.com/docxology/AGEINT/actions/workflows/ci.yml"><img alt="ci.yml workflow status on main" src="https://github.com/docxology/AGEINT/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://doi.org/10.5281/zenodo.20732274"><img alt="Digital Object Identifier (DOI), concept record: 10.5281/zenodo.20732274" src="https://zenodo.org/badge/DOI/10.5281/zenodo.20732274.svg"></a>
  <a href="LICENSE"><img alt="License: Code Apache-2.0, text CC BY 4.0" src="https://img.shields.io/badge/license-code%20Apache--2.0%20%7C%20text%20CC%20BY%204.0-blue"></a>
  <img alt="Requires Python 3.11 or newer" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
</p>

<p align="center">
  <img src="output/figures/python/ageint-graphical-abstract.png" alt="AGEINT Synthetic Tradecraft System Atlas. Bounded agentic assistance (retrieve, reason, tool, memory, handoff) feeds a central synthetic analytic tradecraft core, surrounded by collection and assurance domains such as HUMINT, SIGINT, OSINT, GEOINT, FININT, cyber, cognitive security and governance. Outputs pass a human review gate to products, halts, citations, figures, PDF, metadata and red-team checks, all resting on a source spine and evidence floor." width="560">
</p>

AGEINT is a modular curriculum for Agentic Intelligence: atlas, library, course,
textbook, cookbook, and playbook. The sharded curriculum builds into a semantic
manuscript, registry-backed figures, generated BibTeX, and auditable runtime
variables from a standalone checkout. The combined PDF is rendered separately
by the sibling [template repository](https://github.com/docxology/template).

The project is deliberately evidence-bounded. It can teach intelligence
tradecraft, IC-cycle governance, OSINT/GEOINT integrity, FININT/economic
security, declassified intelligence history, agentic-AI governance, cognitive
security, counterintelligence, cyber defense, and ICS/OT readiness, but all
examples stay educational, synthetic, accountable, defensive, and bounded by
legal and human oversight constraints.

## Explore the curriculum offline

Open [the study atlas](atlas/index.html) from your local checkout. Search by
topic or source key, follow a module through all five learning phases, and
inspect figures alongside their interpretation limits. Add modules to a plan
to print a worksheet with the review rubric. Use **Evidence** to trace a source
across modules, or practice vocabulary with a recall deck built from your plan.
The [atlas guide](docs/reader_atlas.md)
covers keyboard navigation, progress export and catalog verification.

## Citation and DOI

- **Repository:** <https://github.com/docxology/AGEINT>
- **Concept DOI (cite this — resolves to the latest version):** [10.5281/zenodo.20732274](https://doi.org/10.5281/zenodo.20732274)
- **Version DOI (Edition 0.1):** [10.5281/zenodo.20732275](https://doi.org/10.5281/zenodo.20732275)
- **License:** text CC BY 4.0; code Apache-2.0

> Friedman, Daniel Ari. *AGEINT: Agentic Intelligence — A Modular Atlas, Library,
> Course, Textbook, Cookbook, and Playbook for Agentic Intelligence* (Edition 0.1,
> 2026). Active Inference Institute. <https://github.com/docxology/AGEINT>.
> <https://doi.org/10.5281/zenodo.20732274>.

The identifiers above describe the published book. Development builds show
the calendar version and carry no release DOI. Cite the commit you used.
See the [version guide](docs/guides/versioning-and-releases.md) for the
original records and the distinction between the two editions.

## Run a checkout

From the repository root, with [uv](https://docs.astral.sh/uv/) installed:

```bash
uv python install 3.15.2
uv sync --locked --extra dev
```

[`.python-version`](.python-version) selects the primary runtime, and `--locked`
fails rather than updating `uv.lock`. CI also tests Python 3.12 and the
minimum supported Python 3.11 (`requires-python = ">=3.11"`).
For PDF-reading tests and audits, install Poppler so `pdfinfo` and `pdftotext`
are on `PATH` (`brew install poppler` on macOS; `sudo apt-get install poppler-utils`
on Debian/Ubuntu). Poppler inspects PDFs; it does not render them.

```bash
uv run python scripts/build_curriculum.py  # smoke build; may write placeholder figures
uv run ruff check src tests scripts
```

The build uses the sibling template's token injection when importable, and
substitutes manuscript tokens locally otherwise. A standalone checkout needs
neither that sibling nor the historical SIST guide. The build writes into the
checkout; keep smoke output with placeholder plates out of maintained artifacts.

### Strict manuscript rebuild

Use Node from [`.node-version`](.node-version), then install `mmdc` and the
Chrome build used by the [manuscript workflow](.github/workflows/manuscript.yml):

```bash
npm install -g @mermaid-js/mermaid-cli@12.2.0
npx --yes puppeteer@23.11.1 browsers install chrome-headless-shell@131.0.6778.204
SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)" \
  AGEINT_REQUIRE_RENDERED_FIGURES=1 uv run python scripts/build_curriculum.py
```

Ensure `mmdc` is on `PATH`. The renderer prefers that shell in the Puppeteer
cache; set `CHROME_EXECUTABLE_PATH` if it is installed elsewhere. Strict mode
fails rather than writing placeholder plates. A smoke build can still produce
placeholders, but they fail the figure-quality evidence check. Use
`AGEINT_REQUIRE_RENDERED_FIGURES=1 uv run python scripts/generate_figures.py`
for a figures-only render.

The build stamp is written after verification, including the published-counts
gate. `SOURCE_DATE_EPOCH` fixes the build clock and the as-of date of reports;
use the same epoch, inputs, and toolchain when comparing rebuilds. A pinned
snapshot is not a check of today's source freshness. The workflow requires
the strict rebuild to succeed before validating its output; it does not
fall back to committed artifacts.

### Audit the checkout

```bash
# Real UTC time, even if a reproducibility epoch is exported in your shell.
(unset SOURCE_DATE_EPOCH; uv run python scripts/audit_source_refresh_due.py --format json)

(unset SOURCE_DATE_EPOCH; uv run python scripts/audit_artifact_evidence.py --format markdown)
(unset SOURCE_DATE_EPOCH; uv run python scripts/audit_publication_readiness.py --format markdown --skip-parent-guard)
```

The freshness command prints the report even when it exits `1` on due, stale,
or invalid source rows; `0` means the report is OK. Missing or malformed JSON
is not a freshness result. Review findings and verify sources before changing
their `checked_as_of` dates. Add `--write` when intentionally refreshing the
JSON and Markdown copies under `output/reports/`. The checked-in freshness
baseline records its own `as_of` date; replaying it with a pinned clock and
matching inputs is not a substitute for the live check.

The artifact-evidence audit collects fresh observations and exits nonzero on
any failing check by default, including PDF quality. Add `--write` to refresh
the aggregate and its six component reports from those same observations.
Use `--skip-parent-guard` only for a standalone checkout, not for release
preflight inside the sibling template.

A clean PDF text and link audit only describes the PDF on disk. Publication
preflight also checks the external artifact manifest against the current
manuscript, figures and PDF files. If they differ, refresh the render and
manifest together in the template checkout. Skipping the parent guard does
not waive the manifest check.

With the sibling template checkout available, the project coverage gate is
`uv run pytest tests/ --cov=src --cov-fail-under=90`. The standalone CI runs
use `--cov-fail-under=84` because some integration tests require the sibling.
For specific changes, start with the affected tests and the corresponding
commands in [`scripts/README.md`](scripts/README.md).

### Validate or render the external PDF

The template writes `output/pdf/AGEINT_combined.pdf`. Mirror that exact file
to `AGEINT.pdf` after validation. For publication preflight, start with the
[render inventory procedure](docs/rendering_pipeline.md#recording-the-release-inventory)
before running the commands below from the sibling template root with
AGEINT linked at `projects/working/AGEINT`.

```bash
uv run python -m infrastructure.validation.cli markdown projects/working/AGEINT/output/manuscript --repo-root .
uv run python -m infrastructure.validation.cli prerender projects/working/AGEINT/output/manuscript --repo-root .
uv run --locked python scripts/pipeline/stage_03_render.py --project AGEINT --skip-manuscript-hydration
uv run --locked python -m infrastructure.validation.cli pdf projects/working/AGEINT/output/pdf/AGEINT_combined.pdf
```

AGEINT CI does not render or refresh the PDF. The dedicated PDF and publication
readiness reports are informational in CI. The fresh artifact-evidence aggregate
blocks on any non-PDF failure: CI passes `--allow-pdf-findings` to
`audit_artifact_evidence.py`, which changes only the exit code when the sole
failing check is `pdf_quality_ok`. The report still records `ok: false`.
See the [workflow guide](.github/workflows/README.md) for the CI policy.
A strict rebuild, PDF render, or local preflight is not a release.

## Source and outputs

| Edit | Read the result |
| --- | --- |
| [Curriculum shards](data/curriculum/) | `output/data/curriculum_outline.json` |
| [Manuscript config and neutral templates](docs/manuscript/) and [manifest code](src/manuscript_manifest/) | `output/manuscript/` |
| [Research anchors](data/research_anchors/), [profiles](src/intelligence_content/), and [runtime variables](src/manuscript_variables/) | `docs/manuscript/references-*.bib`, `output/manuscript/references-*.bib`, and source reports |
| [Figure code](src/figures/) and [figure source assets](data/figures/) | `output/figures/figure_registry.json` and registered PNGs |

`SIST-Guide-TOC-and-Bibliography-v2.md` is an optional historical input. When
it is absent, edit the shards. Do not hand-edit generated manuscript, figures,
or BibTeX. Use `--regenerate-source-template-library` only when intentionally
resetting the neutral source templates from `src/manuscript_templates.py`.

## Measured curriculum scope

- Parts: 16
- Chapters: 51
- Methods appendices: 9
- AGEINT patterns: 20
- Parsed references: 312
- Curated official/scholarly/professional research anchors: 462
- Source-quality support anchors: 10
- Registered figures: 177 (115 Mermaid, 52 Python, 4 historical, 6 AI-generated; square-normalized canvases; current registry has no placeholder plates and every row carries caption, alt text, long-description metadata, PNG metadata, and visual-semantics fields)
- Non-numbered generated visuals: 1 deterministic Python-rendered title-page cover at `output/figures/cover/ageint-cover-synthesis.png` and 1 front-matter Evidence Transit Map at `output/figures/frontmatter/ageint-evidence-transit-map.png` (both live outside the numbered registry)

The figures above describe the measured curriculum, not the edition's page
count or the current status of its sources. Inspect the built outline with
`uv run python -c "import json; print(json.load(open('output/data/curriculum_outline.json'))['stats'])"`.
The [published-counts gate](src/published_counts_gate.py) independently recounts
parts, chapters, appendices, patterns, and unique guide references from shards
and registered figures from the registry. A mismatch with the published build
counts fails the rebuild. See the [output inventory](docs/output_inventory.md)
for the artifact contract and [`TODO.md`](TODO.md#retained-verification-2026-09-07)
for the dated measured pass.

For current findings, [run the audits](#audit-the-checkout) rather than treating
the retained [artifact-evidence report](output/reports/current_artifact_evidence.json)
or [publication-readiness report](output/reports/publication_readiness.json) as
live. For next actions, see [`TODO.md`](TODO.md#open); [`tasks.yaml`](tasks.yaml)
is the taskboard record.

## Architecture

[`src/build_pipeline.py`](src/build_pipeline.py) coordinates source validation,
figure rendering, semantic manuscript and bibliography generation, and
verification. Stable chapter titles and reader-facing section structures
derive from source and manifest data. Cross-references are label-backed
(`[@sec:...]`, `[@fig:...]`, `[@ageintNNN]`); lesson **Learning-path links**
point to the unit map, module overview, and curriculum atlas.

The [orchestration contract](docs/orchestration_contract.md) maps the build
stages, audit surfaces, source packs, and Mermaid contracts. Scholarship,
source metadata and agency coverage, claim calibration, and reference quality
checks surface different kinds of findings. Single-source-family rows warrant
review but are not by themselves blockers. Artifact measurements are not
benchmarks of capability, learning outcomes, operational effectiveness, or safety.

## Scholarship posture

Perplexity may be used for discovery and second opinions; cite directly verified
official, standards, public-domain, or scholarly sources. Preserve the locked
`ageint001` through `ageint231` identities; add new guide references after the
locked range without renumbering. Refresh anchor evidence when URLs, standards
versions, legal text, or supported claim scope change. Use the canonical
[citation workflow](docs/citation_workflow.md) for editing, rebuilding, counting,
and checking coverage.

The [source refresh ledger](docs/source_refresh_ledger.md) records earlier
verification and source-integration passes; the
[citation expansion review](docs/citation_expansion_2026_06_16.md) records the
June 2026 import and deferred candidates. See [ISA.md](ISA.md) for dated build
and audit evidence and the [archived scope notes](https://github.com/docxology/AGEINT/blob/6a9ebe25e194d98ee5c065ee78cca9a74578f612/README.md#scholarship-posture)
for earlier source and figure counts. The
[citation-provenance replay](docs/evidence/citation-provenance.md) verifies a
particular retained snapshot offline, not the current checkout's claim
support or refresh status.

## Public readiness

[Edition 0.1](https://github.com/docxology/AGEINT/releases/tag/v0.1.0) was
published on June 17, 2026. Use the [version DOI](https://doi.org/10.5281/zenodo.20732275)
for that edition. Current source and generated reports are maintained on the
default branch and can describe later snapshots.

For a new candidate, follow the
[publication-readiness guide](docs/publication_readiness.md) to validate and
render the PDF, refresh the evidence, and run the local preflight. A passing
preflight informs a release decision; it does not authorize or execute one.
For an independently reproducible check with synthetic data, use the
[offline assurance example](docs/offline_assurance.md).

## Safety posture

Dual-use subjects are represented as history, governance, tabletop exercises,
synthetic-data labs, public-domain imagery, source-integrity review, and
defensive analysis. Do not add live target lists, operational collection steps,
evasion recipes, exploit instructions, persuasion playbooks, or unsafe
cyber-physical procedures.
