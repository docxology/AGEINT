# Quickstart: AGEINT build, validation, and editing entry points

## Checkout setup: locked runtime and source preflight

From the AGEINT root, use the Python 3.15.2 runtime selected by
[`.python-version`](../.python-version):

```bash
uv python install 3.15.2
uv sync --locked --extra dev
uv run python scripts/validate_declarative_yaml.py
```

The standalone manuscript build needs neither the sibling template nor the
historical SIST guide. It does require a non-empty YAML mapping in
`docs/manuscript/config.yaml` and valid routing packs in both
`data/agency_source_packs.yaml` and `data/research_source_packs.yaml`. Restore
missing tracked inputs; for a new fork, copy and customize
[`config.yaml.example`](manuscript/config.yaml.example) if you need a starting config.
The build checks these inputs before writing generated output.

## Build and audit: smoke or strict manuscript output

Choose one build. For a smoke run that may use placeholder figures:

```bash
uv run python scripts/build_curriculum.py
```

For maintained output, install [the strict Mermaid tools](../README.md#strict-manuscript-rebuild)
and require real figures:

```bash
SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)" \
  AGEINT_REQUIRE_RENDERED_FIGURES=1 uv run python scripts/build_curriculum.py
```

A full build already renders figures. Run `uv run python scripts/generate_figures.py`
**instead** only for figures-only work; set `AGEINT_REQUIRE_RENDERED_FIGURES=1`
there too if checking real diagrams.

```bash
uv run python scripts/audit_orchestration_contract.py --format json
(unset SOURCE_DATE_EPOCH; uv run python scripts/audit_source_refresh_due.py --format json)
uv run pytest tests/test_source_identity.py
```

The epoch pins the snapshot clock; the separate audit uses live UTC and exits
`1` on a valid report with due, stale, or invalid rows. For the full project
coverage gate with the sibling available, use
`uv run pytest tests/ --cov=src --cov-fail-under=90`; standalone CI uses 84%.
Install Poppler for tests and audits that read PDFs.

## External PDF: validate the generated manuscript separately

Run Markdown and prerender validation from the sibling template root, with
AGEINT linked at `projects/working/AGEINT`. Follow the
[rendering pipeline](rendering_pipeline.md#pre-flight-validation-markdown-and-prerender-checks-before-pdf-work)
for PDF rendering and validation; neither is part of the standalone build.

## Editing workflow: update source surfaces, rebuild, and run gates

When the historical SIST guide is absent, edit curriculum content in
`data/curriculum/parts/*/chapters/*/chapter.json` and related shards first.
Each chapter shard carries `content_profile` and `practice_lens` identifiers
that drive manifest rendering. Rebuild after shard, template, or `src/` edits.

Regenerate the neutral source template library only when intentionally changing source templates:

```bash
uv run python scripts/build_curriculum.py --regenerate-source-template-library
```

The normal build refreshes curriculum data, variables, figure assets and their
registry, BibTeX, folder docs, and semantic manuscript output under
`output/manuscript/parts/<part-slug>/<chapter-slug>/`. Use the template-regeneration
flag only when the neutral template library itself should be reset from code.

Outputs under `output/` are generated. If a generated file looks wrong, update
curriculum shards, `src/manuscript_manifest/`, `src/intelligence_content/`,
other `src/` helpers, or `docs/manuscript/templates/`, then rebuild instead of
editing generated Markdown or PNGs directly.
