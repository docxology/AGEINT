# API index — AGEINT

`pyproject.toml` declares 43 flat `src/` modules as the installable package `ageint_curriculum`. Public entry points are exercised through `scripts/build_curriculum.py` and the test suite under `tests/`.

| Module | Location |
| --- | --- |
| `_curriculum_shards` | `src/_curriculum_shards.py` |
| `_data_loaders` | `src/_data_loaders.py` |
| `_jsonl` | `src/_jsonl.py` |
| `_markdown_split` | `src/_markdown_split.py` |
| `_paths` | `src/_paths.py` |
| `_publication_manifest` | `src/_publication_manifest.py` |
| `_slug` | `src/_slug.py` |
| `agency_source_coverage` | `src/agency_source_coverage.py` |
| `analysis_validation` | `src/analysis_validation.py` |
| `artifact_evidence` | `src/artifact_evidence.py` |
| `audit_contracts` | `src/audit_contracts.py` |
| `build_clock` | `src/build_clock.py` |
| `build_pipeline` | `src/build_pipeline.py` |
| `citation_workflow` | `src/citation_workflow.py` |
| `claim_calibration` | `src/claim_calibration.py` |
| `curriculum` | `src/curriculum.py` |
| `manuscript_injection` | `src/manuscript_injection.py` |
| `manuscript_templates` | `src/manuscript_templates.py` |
| `markdown_cell` | `src/markdown_cell.py` |
| `markdown_refs` | `src/markdown_refs.py` |
| `orchestration_audit` | `src/orchestration_audit.py` |
| `orchestration_contracts` | `src/orchestration_contracts.py` |
| `output_docs` | `src/output_docs.py` |
| `pdf_quality` | `src/pdf_quality.py` |
| `prose_policy` | `src/prose_policy.py` |
| `publication_readiness` | `src/publication_readiness.py` |
| `published_counts_gate` | `src/published_counts_gate.py` |
| `reference_quality` | `src/reference_quality.py` |
| `rendered_heading_support` | `src/rendered_heading_support.py` |
| `rendered_reference_audit` | `src/rendered_reference_audit.py` |
| `rendered_reference_emphasis` | `src/rendered_reference_emphasis.py` |
| `safety_contract` | `src/safety_contract.py` |
| `scholarship_quality` | `src/scholarship_quality.py` |
| `schema_gate` | `src/schema_gate.py` |
| `source_identity` | `src/source_identity.py` |
| `source_metadata` | `src/source_metadata.py` |
| `source_refresh_due` | `src/source_refresh_due.py` |
| `source_support_strength` | `src/source_support_strength.py` |
| `template_resolver` | `src/template_resolver.py` |
| `topic_route_tables` | `src/topic_route_tables.py` |
| `unit_education` | `src/unit_education.py` |

## Scripts

| Script | Purpose |
| --- | --- |
| `scripts/build_curriculum.py` | Build the numbered manuscript, figures, tables, and bibliography shards into `output/manuscript/` |
| `scripts/` | Audit, rendering, and maintenance entry points; see `scripts/CONVENTIONS.md` and `docs/rendering_pipeline.md` |
