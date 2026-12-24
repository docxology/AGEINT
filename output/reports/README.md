# AGEINT Reports

Committed evidence comes from in-repo producers: the `scripts/audit_*.py --write`
helpers and `run_build()` write `agency_source_coverage`, `claim_calibration`,
`current_artifact_evidence`, `orchestration_contract`, `publication_readiness`,
`reference_quality`, `scholarship_quality`, `source_metadata`, and
`source_refresh_due` (each as `.json` + `.md`), plus `artifact_manifest.json`,
`manuscript_composition.json`, and the `snapshots/reader-template-stage.json`
release receipt. Read `generated_at` or `as_of` before treating any of these as
current.

Reports written by the external template runner — `test_results.*`,
`validation_report.*`, `pipeline_report.*`, `telemetry.*`,
`pause_recommendations.json`, `lessons.*`, `next_run_context.md`,
`log_summary.txt`, `output_statistics.*`, `evidence_registry.json`, and
`snapshots/stage-0*.json` — describe one runner invocation and are not committed
here. They contradict the current suite as soon as a test is added, so regenerate
them with the template runner and do not read this tree for fresh test or
validation counts.
