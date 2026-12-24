# AGENTS.md - AGEINT Reports

Use reports for diagnostics and audit evidence. Keep durable fixes in source modules, tests, manifests, or configuration.

Only in-repo producers are committed (`scripts/audit_*.py --write`, `run_build()`). External template-runner outputs (`test_results.*`, `validation_report.*`, `pipeline_report.*`, `telemetry.*`, `output_statistics.*`, `evidence_registry.json`, `snapshots/stage-0*.json`) are per-run evidence and must be regenerated, not read from this tree.
