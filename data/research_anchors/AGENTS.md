# AGENTS.md — `AGEINT/data/research_anchors`

## Layout

- `intelligence-anchors-*.jsonl` holds the curated research records loaded by
  [`src/intelligence_content/`](../../src/intelligence_content/).
- [`source-quality-anchors.jsonl`](source-quality-anchors.jsonl) holds the
  audited source-quality support records. The manuscript uses a separate list
  and defaults in
  [`src/manuscript_variables/_01_part.py`](../../src/manuscript_variables/_01_part.py).
  Keep shared facts aligned when editing a support record.
- Use one JSON object per line. Preserve stable keys, shard and row order, and
  existing formatting when reviewing records. Keep lane, tier, and refresh
  metadata explicit; follow the [data guide](../AGENTS.md) for source-pack routing.

## Review rules

Use the [citation workflow](../../docs/citation_workflow.md) for direct source
review and report generation. Change `checked_as_of` only after verifying the
same work and its claim scope at the first-party source. Record what was
verified in `verification_note`; leave unresolved records unchanged and report
their keys, URLs, and access or evidence limits. The due-date audit checks
recorded dates and cadence, not the source content.
