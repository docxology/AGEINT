# AGENTS.md — `AGEINT/output/reports/snapshots`

Release receipt and runner snapshots.

## Layout
- `reader-template-stage.json` — pinned release receipt bound by `src/_publication_manifest.py`; committed.
- `stage-01-clean-output-directories.json` … `stage-08-copy-outputs.json` — per-stage runner snapshots; not committed.

## Gotchas
- The runner snapshots are per-run evidence: regenerate them by re-running the pipeline, never edit them by hand.
- AGEINT is a public repository (Zenodo DOI 10.5281/zenodo.20732274); only the pinned receipt is committed here.

