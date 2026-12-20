# Citation Workflow: source keys, curated anchors, and generated bibliography checks

Use this workflow to add, review, and count AGEINT citations. Edit the source
records and routing; never hand-edit generated Markdown, BibTeX, or reports.

## Choose the source type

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

## Review the source, then record the evidence

1. Open the cited work on the issuing agency's, standards body's, publisher's,
   or official project's site, or in the authoritative public-domain or scholarly
   repository that hosts it. Match its title, issuing body or authors, and
   version or publication status where relevant. Read enough of the accessible
   content to verify the recorded `claim_scope`. A successful HTTP response,
   search snippet, discovery tool, or third-party summary does not verify a
   source. An abstract or overview can support only what it actually shows.
2. If the URL fails or redirects, look for the canonical first-party location
   of the **same work**. Update the URL and keep the key only after confirming
   the identity and scope there. A successor edition or related work is not a
   relocation. If access fails or identity or scope remains uncertain, leave
   the URL and verification fields unchanged and report the key, URL, and
   specific reason for the unresolved review. Do not bypass access controls.
3. After direct review, set `checked_as_of` to the actual UTC review date
   (`YYYY-MM-DD`), not the work's publication date or the snapshot date.
   Record the review method in `verification_method` and use a concise
   `verification_note` to say what you actually matched and what scope or
   version the material supports. Mention relevant limits or a confirmed
   relocation; don't repeat the curriculum-use `note` or imply full-text review
   if only an abstract was available. Keep `source_lane`, `source_tier`,
   `claim_scope`, `refresh_cadence`, `refresh_trigger`, `stakeholder_role`,
   `assurance_use`, and `rights_dimension` explicit. Revisit the scope when a
   meaningful change triggers review, even if the row is not yet due.

## Count and verify citations

In the source Markdown, write `[@ageint137]` or `[@official_nist_ai_rmf]`
for citations and `[@sec:curriculum_orientation]` or
`[@fig:ageint-curriculum-map]` for cross-references. Omit the backticks
in the manuscript so Pandoc can resolve each link.

From the AGEINT root, run the citation counter after rebuilding to compare
source sections with generated Markdown. Use `--format json` when a tool needs
to consume the result.

```bash
uv run python scripts/count_citations.py --format markdown
uv run pytest tests/test_citation_workflow.py tests/test_manuscript_crossrefs.py -q --no-cov
```

With the sibling template checkout available, run the full project test gate:
`uv run pytest tests/ --cov=src --cov-fail-under=90`. See the
[checkout audit guide](../README.md#audit-the-checkout) for the other project
checks. If a generated section is thin or lacks citations, fix the source
records, routing, [`src/manuscript_manifest/`](../src/manuscript_manifest/), or
[neutral templates](manuscript/templates/) and rebuild.

## Audit against today's date or refresh a pinned snapshot

From the AGEINT root, use the [live audit command](../README.md#audit-the-checkout)
without `SOURCE_DATE_EPOCH` or `--write` to check anchor dates and cadences
against real UTC time. A valid report can exit `1` and still identify which
rows are due, stale, or invalid. The audit does not fetch URLs, verify content,
or change `checked_as_of`; use its findings to prioritize direct review.

After reviewing sources and editing their records, regenerate maintained
artifacts using a single `SOURCE_DATE_EPOCH` for the intended snapshot. Use an
epoch whose UTC date is no earlier than any review date in the snapshot; when
replaying a saved report, use its original epoch and matching inputs. From the
AGEINT root, in a shell with that epoch exported:

1. Run the [strict manuscript rebuild](../README.md#strict-manuscript-rebuild)
   with the selected epoch. If refreshing PDF evidence, complete the
   [external PDF render and copy](../README.md#validate-or-render-the-external-pdf)
   before auditing it.
2. Run `uv run python scripts/audit_artifact_evidence.py --write --format markdown`.
   This writes the supporting reports, including `source_metadata` and
   `source_refresh_due`, before writing `current_artifact_evidence`. For a
   due-date baseline refresh alone, run
   `uv run python scripts/audit_source_refresh_due.py --write --format json`
   with the snapshot epoch instead; it writes only the JSON and Markdown
   due-date reports.
3. If also refreshing [publication preflight](publication_readiness.md), run
   `uv run python scripts/audit_publication_readiness.py --write --format markdown`
   after the evidence refresh with the same epoch.

Read the saved due-date report's `as_of` before interpreting its findings. A
pinned snapshot records a selected date; it is neither a current freshness
check nor a substitute for direct source review.
