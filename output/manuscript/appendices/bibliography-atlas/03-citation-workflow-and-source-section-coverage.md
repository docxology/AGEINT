## Citation workflow and source-section coverage

**Section anchor.** [@sec:bibliography_atlas].

AGEINT citations are generated from source data, not patched into generated Markdown.

### Contributor recipe

| Source type | Edit surface | Key format | When to use |
|---|---|---|---|
| Source-guide reference | `data/curriculum/references/` for bibliography rows; `data/curriculum/` for curriculum usage | `ageintNNN` | A parsed guide source supports a curriculum title or section. |
| Curated research anchor | `intelligence-anchors-*.jsonl` in `data/research_anchors/` for records; `src/intelligence_content/`, `data/agency_source_packs.yaml`, and `data/research_source_packs.yaml` for routing | stable descriptive key | A directly verified official, standards, public-domain, or scholarly source supports generated synthesis. |
| Source-quality support anchor | `data/research_anchors/source-quality-anchors.jsonl` for the audits; `SOURCE_QUALITY_ANCHORS` and its defaults in `src/manuscript_variables/_01_part.py` for the manuscript | stable descriptive key | A baseline governance or source-quality standard applies across modules. Keep the audited and manuscript records aligned when changing shared facts. |

Preserve the original `ageint001`–`ageint231` identities in
`data/source_identity/`. Append new guide references after existing keys; do not
renumber them. Use each record's stable key in Pandoc citations. For example,
`ageint137` identifies a guide entry and `official_nist_ai_rmf` identifies
a source-quality support anchor. Use labels to link readers to the
curriculum orientation [@sec:curriculum_orientation] and the curriculum
map [@fig:ageint-curriculum-map].
