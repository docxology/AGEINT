# AGEINT Project Agent Guide

AGEINT is a published curriculum project: the repository is public at
`github.com/docxology/AGEINT` and v0.1 is deposited on Zenodo. Treat its contents
as public. The earlier "keep this local-only until parent confidentiality checks
pass" posture described a pre-release state and no longer holds.

Start with the [checkout setup](README.md#run-a-checkout) and
[workflow contracts](.github/workflows/README.md). The manuscript build is
standalone; the template's token injector is used when importable and a local
injector handles the standalone case. The sibling template still owns PDF
rendering and is needed for some integration tests.

What still needs an explicit ask from Daniel is any *release-class* outward
action — cutting a release, minting a DOI, or publishing to an archive. Routine
pushes of content/doc work to `main` under a standing dispatch (e.g. a fleet
brief) are normal operation, not release actions.

## Repository safeguards

Keep secrets out of tracked files. Never force-push, move tags, bypass
failing gates or hand-edit generated artifacts. Change the source and
regenerate outputs with their documented commands.

## System map

```mermaid
flowchart LR
    subgraph "Source inputs"
        G["data/curriculum shards"]
        T["neutral templates"]
        A["verified source anchors"]
    end
    subgraph "Implementation"
        S["src packages + build_pipeline"]
        C["thin scripts"]
        Q["tests"]
    end
    subgraph "Generated outputs"
        D["data JSON"]
        M["semantic manuscript"]
        F["square figure registry"]
    end
    G --> S
    T --> S
    A --> S
    S --> D
    S --> M
    S --> F
    C --> S
    Q --> S
```

## Ground truth

- Runtime source spine: `data/curriculum/`.
- Optional historical guide filename: `SIST-Guide-TOC-and-Bibliography-v2.md` is recognized when present, but normal builds do not require restoring it.
- Source identity lock: `data/source_identity/` for `ageint001` through `ageint231`.
- Source-authoring surfaces: `data/curriculum/`, `docs/manuscript/templates/*.md`,
  `src/manuscript_manifest/`, and `src/intelligence_content/`.
- Generated manuscript: `output/manuscript/`.
- Generated figures and registry: `output/figures/figure_registry.json`.
- Bibliography surfaces: `docs/manuscript/references-*.bib` and `output/manuscript/references-*.bib`.
- [Measured curriculum scope](README.md#measured-curriculum-scope): distinguish
  the 462 research anchors from the source-quality support anchors. The
  published-counts gate independently recounts the curriculum shards and
  figure registry and fails on drift from the published build counts.
- Source metadata is explicit in `data/research_anchors/`.
  `scripts/audit_source_metadata.py` and `source_metadata_ok` in artifact
  evidence must fail on any new blank `source_lane` or `source_tier`.
- Both `data/agency_source_packs.yaml` and `data/research_source_packs.yaml`
  are required routing inputs. For `data/research_anchors/intelligence-anchors-249-304.jsonl`,
  `source_agency` and `source_pack` are required; the agency audit and
  `agency_source_coverage_ok` must fail missing or unrouted agency anchors.
- Backlog: [`TODO.md`](TODO.md#open) for next actions; `tasks.yaml` for taskboard
  state. Do not duplicate open work items elsewhere.
- PDF render: [external template pipeline](README.md#validate-or-render-the-external-pdf).
  Do not add pandoc/xelatex to an AGEINT script. PDF-only findings remain
  informational here; the strict manuscript rebuild itself is blocking.

## Editing rules

- Keep scripts thin. Business logic belongs in `src/`, not in `scripts/`.
- Never call `datetime.now()` in code that writes a generated artifact. Use
  `build_clock.build_timestamp()` / `build_clock.build_date()`, which honour
  `SOURCE_DATE_EPOCH`. Direct wall-clock calls make committed reports drift on
  their own — date-relative fields age past thresholds with no source change —
  and make every rebuild differ, which is what stops the freshness gates from
  meaning anything. Pin a build with `SOURCE_DATE_EPOCH=<unix-seconds>` to get
  byte-comparable output.
- Regenerate from the AGEINT root after source-guide, source-anchor, template,
  figure, or renderer edits. Use the [strict build](README.md#strict-manuscript-rebuild)
  for maintained output; smoke runs may produce placeholders.
- Keep concrete chapter titles, visible generated section titles, counts,
  citations, paths, figures, and cross-references generated from data and
  manifest code.
- Improve generated section structure and body content in
  `src/manuscript_manifest/`, source profiles/anchors in
  `src/intelligence_content/`, or neutral templates, not in
  `output/manuscript`.
- Keep the six numbered Markdown files in `docs/manuscript/` for the standard summary. Do not add numbered textbook chapters there. Build the book under `output/manuscript/`.
- Preserve citation keys `ageintNNN` when the numbered source identity is unchanged.
- Append new source-guide references after the locked range; do not renumber existing references.
- Use Pandoc citation keys and Pandoc-crossref labels; do not hard-code Figure, Section, or Equation numbers.
- Use label-backed section and figure prose references such as
  `[@sec:curriculum_orientation]` and `[@fig:ageint-curriculum-map]`
  rather than literal target names when pointing readers elsewhere.
- Topic-lesson fragments include a generated **Learning-path links** row (unit
  module map figure, module overview section, curriculum atlas) via
  `markdown_refs.lesson_educational_crossrefs()`.
- Keep all dual-use material defensive, educational, accountable, synthetic, and evidence-bounded: no live targets, evasion recipes, exploit instructions, manipulation playbooks, covert-action procedures, or unsafe cyber-physical actions.
- Treat Perplexity as discovery or second opinion only. Final citations must point to directly verified official, standards, public-domain, or scholarly sources encoded in `src/intelligence_content/` or parsed from the guide.
- Use `docs/citation_workflow.md` as the canonical workflow for choosing citation surfaces, preserving keys, rebuilding, counting, and validating citation coverage.
- Deep-pass source lanes include accessibility/digital inclusion, procurement/vendor governance, agent incident response, AI red-team assurance, public-sector transparency, rights-impact privacy review, model card reporting, dataset documentation, algorithmic transparency reporting, records retention/auditability, secure release/change control, risk exception governance, learner support/accommodations, assurance evaluation evidence, and procurement performance monitoring.
- Generated and inserted figures should remain roughly square; the renderer normalizes PNG assets and tests enforce readable aspect-ratio bounds.
- Advisory overlays: `domain_profile.yaml` replaces the numerical `experiment_plan.yaml` pattern used by code-centric exemplars.
- Combined multi-project pytest: `[tool.template] skip_combined_pytest = true` in `pyproject.toml` because the session-scoped build fixture is expensive; the per-project 90% gate remains authoritative.
- Documentation: AGEINT uses an extended domain doc set under `docs/` plus thin hub stubs (agent_instructions, testing_philosophy, etc.) instead of numbered source manuscript chapters.

## Verification

For documentation-only work on the synthetic assurance example, follow
[the isolated verification guide](docs/offline_assurance.md). It produces its own
receipt and leaves the native curriculum and published artifacts untouched.

Use Python 3.15.2 from `.python-version` and `uv sync --locked --extra dev`.
Install Poppler for `pdfinfo` and `pdftotext`; install `mmdc` and the pinned
Chrome shell for real figure checks. Follow the [setup commands](README.md#run-a-checkout)
and start with focused tests for the changed contracts. The full local gate
with the template available is `uv run pytest tests/ --cov=src --cov-fail-under=90`.
Standalone CI uses an 84% floor because some integration tests skip.

Use a fixed `SOURCE_DATE_EPOCH` for comparing build snapshots. Unset it to
check real source freshness. A valid due, stale, or invalid-row report exits `1`
for direct callers; the scheduled workflow still compares and reports its
findings. Do not use pinned results to claim current source or PDF readiness.

Banned generic fallback phrases must stay absent from generated manuscript after rebuild:

```bash
rg "defensible claim whose meaning|treats each source topic through|parsed AGEINT source spine" output/manuscript/
```

For manuscript checks from the template repo root, also run:

```bash
uv run python -m infrastructure.validation.cli markdown projects/working/AGEINT/output/manuscript --repo-root .
uv run python -m infrastructure.validation.cli prerender projects/working/AGEINT/output/manuscript --repo-root .
```

## Package documentation

| Path | AGENTS.md |
| --- | --- |
| `src/` | [src/AGENTS.md](src/AGENTS.md) |
| `src/intelligence_content/` | [src/intelligence_content/AGENTS.md](src/intelligence_content/AGENTS.md) |
| `src/figures/` | [src/figures/AGENTS.md](src/figures/AGENTS.md) |
| `scripts/` | [scripts/AGENTS.md](scripts/AGENTS.md) |
| `tests/` | [tests/AGENTS.md](tests/AGENTS.md) |
| `docs/` | [docs/AGENTS.md](docs/AGENTS.md) |
| `data/` | [data/AGENTS.md](data/AGENTS.md) |
| `docs/manuscript/` | [docs/manuscript/AGENTS.md](docs/manuscript/AGENTS.md) |
