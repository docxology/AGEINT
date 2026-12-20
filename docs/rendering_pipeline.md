# Rendering Pipeline - AGEINT manuscript build, PDF render, and validation gates

AGEINT builds semantic Markdown, references, and figures without the template
checkout. It does not use numbered source chapters in `docs/manuscript/`.
The separate template PDF pipeline prefers generated Markdown under
`output/manuscript/` and refreshes its config and BibTeX from `docs/manuscript/`.

## Build before render: refresh manuscript and figures once

Follow the [locked setup and source preflight](quickstart.md#checkout-setup-locked-runtime-and-source-preflight).
From the AGEINT root, use the [strict rebuild](../README.md#strict-manuscript-rebuild)
for maintained output. `build_curriculum.py` renders figures and the manuscript
in one pass: don't also run `generate_figures.py` or re-run the build through
the template's all-stage pipeline before rendering the PDF.

## Pre-flight validation: markdown and prerender checks before PDF work

From the sibling template root with AGEINT linked at `projects/working/AGEINT`,
validate the generated manuscript, then run the PDF stage and verify its PDF:

```bash
uv run python -m infrastructure.validation.cli markdown projects/working/AGEINT/output/manuscript --repo-root .
uv run python -m infrastructure.validation.cli prerender projects/working/AGEINT/output/manuscript --repo-root .
uv run python scripts/03_render_pdf.py --project working/AGEINT
uv run python -m infrastructure.validation.cli pdf projects/working/AGEINT/output/pdf/AGEINT_combined.pdf
```

Run `uv run python scripts/05_copy_outputs.py --project working/AGEINT` only
when the template-side copied package is needed. The local render lives at
`output/pdf/AGEINT_combined.pdf` in AGEINT. AGEINT CI does not rerender it;
PDF-only findings are informational there, not a substitute for the blocking
manuscript rebuild and non-PDF checks.

## Mermaid figures: strict diagram rendering, hashes, and placeholder policy

The published inventory includes 115 Mermaid figures: 17 curriculum and part
module maps plus 98 JSONL-declared synthesis, boundary, chapter, part,
cross-cutting, and appendix diagrams. For the checkout's counts, read
`output/figures/figure_registry.json` and group rows by `kind`. The graphical
abstract is the Python-rendered `ageint-graphical-abstract` atlas, not Mermaid.

Strict mode reuses a diagram only if the saved `.mmd` matches the current
themed source, its `.mmd.rendered` marker binds that source to the final PNG,
and the readable PNG's SHA-256 matches the previous registry entry for that output
path. Missing or mismatched proof requires a real `mmdc` render; strict mode
fails instead of substituting a text plate. A smoke fallback is not cached as a
real render.

Use the pinned Chrome shell in the [strict tool setup](../README.md#strict-manuscript-rebuild).
Each `mmdc` invocation uses a temporary Puppeteer config, not a published
figure artifact. The external template PDF stage also needs its own render
tools (including `pandoc-crossref`); AGEINT figures are already rasterized.

Run strict figure tests:

```bash
uv run pytest tests/test_figures.py -m requires_mermaid -v
```

## Cover, abstract, and TOC policy: front matter, claim boundaries, and navigation depth

The PDF title page uses deterministic non-numbered cover art from
`output/figures/cover/ageint-cover-synthesis.png`, with a JSON sidecar beside
it. The cover is rendered by `src/figures/` and referenced from
`docs/manuscript/config.yaml` as `book.cover.image`; it is not registered in
`output/figures/figure_registry.json` and should not be cited as a manuscript
figure.

The abstract is a single plaintext Synthetic Analytic Tradecraft contract: one
Markdown paragraph after
`# Abstract: Synthetic Analytic Tradecraft contract {#sec:abstract}`, roughly
1,200-1,600 rendered words, with source-quality and research-anchor counts integrated into
the prose rather than emitted as standalone spine paragraphs. It should not
regain a `Graphical Abstract` subsection, an artifact-path note, a course-path
note, an embedded image token, or raw spine variables. The governed-system map
formerly used as graphical-abstract support now belongs in orientation material.
The abstract may claim source traceability, evidence-packet discipline,
negative controls, human review, rollback, and refresh triggers; it must not
frame citation counts, page counts, figure counts, validator passes, or link
audits as a benchmark for model capability, learning outcomes, operational
effectiveness, statistical significance, or safety performance.

The PDF table of contents intentionally exposes H1/H2 entries only through
`\setcounter{tocdepth}{2}` in `docs/manuscript/preamble.md`. H3/H4 scaffolds remain
available in body text and generated HTML, but they are hidden from the PDF TOC
to keep navigation useful at the manuscript scale. Generated modules expose three
chapter-specific H2 landmarks: source/profile frame, practice-lens path, and
assurance handoff. The repeated orientation, practice, evidence, governance, and
assessment scaffolds, plus teaching details such as topic lessons, transfer
architecture, evidence spine, reviewer route, and learning-path links, stay as
chapter-specific H3/H4 body headings rather than generic repeated TOC labels.
The same preamble owns TOC spacing controls so entries such as
`42.10 Evidence...` do not collapse into `42.10Evidence...`.

A successful PDF render and validation feed the
[local publication preflight](publication_readiness.md); they do not perform
or approve a release.

## Local artifact evidence: read the report for the build being inspected

From the AGEINT root, run `uv run python scripts/audit_artifact_evidence.py --format markdown`
to inspect the generated artifacts and existing PDF. Add `--write` to refresh
`output/reports/current_artifact_evidence.json` and `.md` and their supporting
audit reports. Check `generated_at` and `checks`, then read the `citations`,
`figures`, and `pdf` sections for manuscript counts, figure quality, PDF
staleness, page count, and link findings. Use `output/figures/visual_quality_audit.json`
for figure-specific findings. These are measurements of the inspected output,
not release or performance claims.

An audit run with `SOURCE_DATE_EPOCH` set uses the pinned snapshot clock.
Check `as_of` in `output/reports/source_refresh_due.json` before interpreting a
saved report. For live source freshness, run
`(unset SOURCE_DATE_EPOCH; uv run python scripts/audit_source_refresh_due.py --format json)`.

## Related documentation: output inventory and manuscript syntax

- [`output_inventory.md`](output_inventory.md)
- [`manuscript/SYNTAX.md`](manuscript/SYNTAX.md)
