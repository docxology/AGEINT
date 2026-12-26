# AGEINT Scripts

This folder contains thin AGEINT orchestration entrypoints: argparse, path
bootstrap, status output, and one delegated call into `src/`. Business logic
lives in `src/`; see [`AGENTS.md`](AGENTS.md) for the thin-orchestrator
contract and [`CONVENTIONS.md`](CONVENTIONS.md) for pipeline-stage rules.

- Owner: project build and hydration workflow.
- Status: manual code; scripts should call `src/` and infrastructure helpers.
- Source of truth: `src/build_pipeline.py`, `src/curriculum.py`, `src/manuscript_manifest/`, and `src/manuscript_variables/`.
- Main command: `uv run python scripts/build_curriculum.py`.
- Safety: scripts orchestrate defensive educational rendering only.

## Inventory

| Script | Purpose | Delegates to | Command |
| --- | --- | --- | --- |
| `build_curriculum.py` | Full build: data mirror, variables, BibTeX, figures, manuscript | `src/build_pipeline.run_build` | `uv run python scripts/build_curriculum.py` |
| `generate_figures.py` | Figure-only refresh and figure registry | `src/build_pipeline.run_build_figures`, `src/figures` | `uv run python scripts/generate_figures.py` |
| `build_atlas.py` | Offline reader atlas catalog check/regeneration | `src/reader_atlas` | `uv run --no-sync python scripts/build_atlas.py [--check]` |
| `build_api_docs.py` | Generated API/script index check or refresh | `src/api_docs` | `uv run --no-sync python scripts/build_api_docs.py [--check]` |
| `build_curriculum_evidence_manifest.py` | Deterministic curriculum evidence manifest check or refresh | `src/curriculum_evidence_manifest` | `uv run --no-sync python scripts/build_curriculum_evidence_manifest.py [--check]` |
| `z_generate_manuscript_variables.py` | Template-compatibility shim (runs the full build) | `src/build_pipeline.run_build` | `uv run python scripts/z_generate_manuscript_variables.py` |
| `setup_hook.py` | Output doc scaffolding after clean | `src/output_docs.write_output_directory_docs` | `uv run python scripts/setup_hook.py` |
| `audit_orchestration_contract.py` | Stage, audit, source-pack, and Mermaid contract report | `src/orchestration_audit` | `uv run python scripts/audit_orchestration_contract.py [--write]` |
| `audit_source_metadata.py` | Source-anchor metadata coverage report | `src/source_metadata` | `uv run python scripts/audit_source_metadata.py [--write]` |
| `audit_agency_source_coverage.py` | US IC agency-source pack coverage report | `src/agency_source_coverage` | `uv run python scripts/audit_agency_source_coverage.py [--write]` |
| `audit_claim_calibration.py` | Generated-manuscript claim calibration report | `src/claim_calibration` | `uv run python scripts/audit_claim_calibration.py [--write]` |
| `audit_scholarship_quality.py` | Generated-manuscript scholarship quality report | `src/scholarship_quality` | `uv run python scripts/audit_scholarship_quality.py [--write]` |
| `audit_reference_quality.py` | Generated-reference quality report | `src/reference_quality` | `uv run python scripts/audit_reference_quality.py [--write]` |
| `audit_publication_readiness.py` | Publication-readiness preflight report | `src/publication_readiness` | `uv run python scripts/audit_publication_readiness.py [--write]` |
| `audit_source_refresh_due.py` | Source-refresh due-date readiness report | `src/source_refresh_due` | `uv run python scripts/audit_source_refresh_due.py [--write]` |
| `audit_artifact_evidence.py` | Fresh artifact evidence manifest and aggregate verdict | `src/artifact_evidence` | `uv run python scripts/audit_artifact_evidence.py [--write] [--allow-pdf-findings]` |
| `audit_pdf_quality.py` | Rendered-PDF staleness, banned phrases, and link checks (informational in CI; PDF rendered by the sibling template repo) | `src/pdf_quality` | `uv run python scripts/audit_pdf_quality.py` |
| `audit_heading_support.py` | Heading reference-support audit | `src/rendered_heading_support` | `uv run python scripts/audit_heading_support.py` |
| `check_rendered_references.py` | Hard-coded section-reference scan of rendered output | `src/rendered_reference_audit.audit_rendered_references` | `uv run python scripts/check_rendered_references.py [output_root]` |
| `count_citations.py` | Source and generated-markdown citation counts | `src/citation_workflow`, `src/curriculum.load_curriculum` | `uv run python scripts/count_citations.py` |
| `generate_risk_routes_yaml.py` | Validates `data/topic_risk_routes.yaml` through the loader (name is historical) | `src/_data_loaders.topic_risk_routes_payload` | `uv run python scripts/generate_risk_routes_yaml.py` |
| `validate_declarative_yaml.py` | Validates authoritative declarative YAML tables | `src/_data_loaders.validate_declarative_tables` | `uv run python scripts/validate_declarative_yaml.py` |
| `generate_topic_prompt_routes_yaml.py` | Regenerates `data/topic_prompt_routes.yaml` from canonical tables (regenerable, idempotent) | `src/topic_route_tables.write_topic_prompt_routes_yaml` | `uv run python scripts/generate_topic_prompt_routes_yaml.py` |
| `generate_topic_rotation_templates_yaml.py` | Regenerates `data/topic_rotation_templates.yaml` from canonical tables (regenerable, idempotent) | `src/topic_route_tables.write_topic_rotation_templates_yaml` | `uv run python scripts/generate_topic_rotation_templates_yaml.py` |
| `generate_prompt_parity_fixture.py` | Regenerates `tests/fixtures/topic_prompt_parity.json` | `src/intelligence_content` prompt resolvers | `uv run python scripts/generate_prompt_parity_fixture.py` |
| `generate_rotation_parity_fixture.py` | Regenerates `tests/fixtures/topic_rotation_parity.json` | `src/intelligence_content` rotation resolvers | `uv run python scripts/generate_rotation_parity_fixture.py` |

`build_curriculum.py` delegates to `src/build_pipeline.run_build`, which refreshes
parsed JSON, mirrored output data, runtime variables, BibTeX, the figure registry,
and the semantic manuscript. The figure command is useful for focused visual checks
when source data already exists. `z_generate_manuscript_variables.py` exists for
template compatibility and delegates to the full build rather than maintaining a
parallel path.

## Artifact evidence and CI exit status

`audit_artifact_evidence.py` collects fresh observations rather than reusing
saved verdicts. With `--write`, it refreshes `current_artifact_evidence.{json,md}`
and six component report pairs under `output/reports/`: `agency_source_coverage`,
`claim_calibration`, `reference_quality`, `scholarship_quality`, `source_metadata`,
and `source_refresh_due`. The aggregate uses the same observations as those
component reports. Without `--write`, it reports to stdout and leaves the saved
reports unchanged.

The default is strict: any failing aggregate check exits `1`. CI uses
`--allow-pdf-findings` to exit `0` only when the otherwise failing aggregate
has `pdf_quality_ok` as its sole failing check. That flag changes neither the
checks nor the report verdict (`ok: false`). A failing non-PDF check still
blocks, even if PDF quality also fails. The dedicated PDF quality and
publication-readiness reports are informational in CI, not substitutes for
the fresh aggregate or the strict local release preflight.

One-time migration helpers live under [`archive/`](archive/README.md); normal builds
do not invoke them.
