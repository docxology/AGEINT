# AGEINT Manuscript Source

This folder is the canonical manuscript source directory. It holds the
configuration, preamble, bibliography, and the neutral source template library
under `templates/`. The resolved, numbered manuscript is generated under
`output/manuscript/`; that generated tree is disposable and must not be edited
by hand. `scripts/build_curriculum.py` reads this directory and regenerates the
resolved tree. See [`MANUSCRIPT_STATUS.md`](MANUSCRIPT_STATUS.md) for the
repo type, revision, scope, evidence, and configured publication decision.

## Sections

AGEINT does not store numbered source files in this directory. Numbering is
assigned by the curriculum build, so the list below names the generated section
families in render order and points at their canonical source.

| Order | Section family | Source | Generated location |
| --- | --- | --- | --- |
| 00–09 | Orientation: how to use the atlas, thesis, reader paths, curriculum map, runtime inventory, related work, analysis/validation protocol, glossary/index, research profiles, intelligence-practice lenses | `templates/orientation.md` plus `src/manuscript_manifest/` variables | `output/manuscript/orientation/00_…`–`09_…` |
| I–XVI | Sixteen curriculum parts containing 51 semantic chapter modules | `templates/part.md`, `templates/chapter.md`, `data/curriculum/` | `output/manuscript/parts/<part-slug>/unit_intro.md` and chapter modules |
| Method | Method appendices: method assurance reference, AT&CK/kill-chain templates, cryptographic methods, framework patterns, instructor capstone review | `templates/appendix.md`, `templates/method_assurance_reference.md` | `output/manuscript/appendices/` |
| End | References, bibliography atlas, and citation surfaces | `templates/references.md`, `templates/bibliography_atlas.md` | `output/manuscript/references.md` and `output/manuscript/appendices/bibliography-atlas/` |

The source templates are tokenized and generic. Concrete module titles, labels,
section maps, source spines, research briefs, visual synthesis blocks, and
navigation references are injected by `src/manuscript_manifest/` and
`src/manuscript_variables/`.

## Bibliography

The bibliography is deliberately split across eighteen currently generated
files rather than merged into one `.bib`. The render pipeline reads every
`references-*.bib` shard, and the build removes stale shards rather than
producing a merged bibliography:

- ten `references-research-anchors-*.bib` shards covering curated research
  anchors 001–462;
- seven `references-source-guide-*.bib` shards covering source-guide references
  001–312;
- one `references-source-quality.bib` for source-quality support anchors.

Add official or scholarly anchors in `src/` and rebuild rather than editing any
bibliography entry by hand. Do not fabricate a merged bibliography.

## Render and verify

Prerequisites: a locked Python environment (`uv sync --frozen`) and the
repository's own build entry point. The combined PDF is rendered by the pinned
shared template from a template checkout; this repository owns only the build
and validation scripts.

```bash
# From the AGEINT root: regenerate numbered sections, config, and bib shards.
uv run python scripts/build_curriculum.py

# Optional strict Mermaid figure render (no deterministic text plates).
AGEINT_REQUIRE_RENDERED_FIGURES=1 uv run python scripts/build_curriculum.py
```

For publication, [record the inventory](../rendering_pipeline.md#recording-the-release-inventory)
across the run. From the pinned template checkout with this repository linked under
`projects/working/AGEINT`, run the shared render and validation stages:

```bash
uv run --locked python scripts/pipeline/stage_03_render.py --project AGEINT --skip-manuscript-hydration
uv run --locked python -m infrastructure.validation.cli pdf projects/working/AGEINT/output/pdf/AGEINT_combined.pdf
```

Generated sections appear only under `output/manuscript/`; the PDF lands at
`output/pdf/AGEINT_combined.pdf` (or the template-side working copy before it is
copied back). See [`../rendering_pipeline.md`](../rendering_pipeline.md) for the
full stage list and validation commands. There is no root `manuscript/`
duplicate in this repository: `output/manuscript/` is generated, and this
directory is the only maintained manuscript source.

## Standard reading-order sources

The six files listed in `config.yaml` `files` (`00_abstract.md`, `01_introduction.md`, `02_methods.md`, `03_results.md`, `04_discussion.md`, `99_references.md`) are the repository-level record required by the docxology public-repository standard. They summarize purpose, structure, and verification without duplicating or replacing the generated numbered textbook under `output/manuscript/`. `references.bib` holds repository-level citations only; the eighteen `references-*.bib` shards remain the canonical bibliography for the full build.
