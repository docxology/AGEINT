# Test Patterns — AGEINT

## Path bootstrap and optional template integration

`conftest.py` puts `src/` and `tests/` on `sys.path` and discovers the optional
sibling template. The manuscript build and local token substitution do not
require it; template-specific integration tests do.

## Session fixture: `built_output`

Inventory and reader-quality tests share the checkout's `output/` as read-only
test input. If the manuscript directory or figure registry is missing, the
fixture fails with the preparation command. Run the [strict manuscript
rebuild](../README.md#strict-manuscript-rebuild) explicitly to prepare or refresh
those artifacts.

## Session fixture: `verification_instant`

Snapshot tests request `verification_instant` to use the UTC `generated_at`
from the checked-in `output/reports/source_refresh_due.json`. The fixture checks
that its UTC date matches `as_of`. Pass the instant to the code under test or
pin `SOURCE_DATE_EPOCH` only for that test or subprocess. Do not pin the clock
suite-wide or use this fixture for live freshness checks.

## Inventory helpers

`tests/manuscript_quality/inventory_helpers.py` provides:

- `manuscript_dir(built_output)` — path to `output/manuscript/`
- `generated_chapter_files`, `generated_output_files`
- `chapter_text`, `section_text` — load generated markdown for assertions

Split across `test_manuscript_inventory_structure.py` and `test_manuscript_inventory_quality.py` to keep files under the 500-line inventory gate.

## Script smoke tests and audit write isolation

Use `cli_project` for subprocess tests that write build output. It copies source
inputs and the full historical figure directory, including sidecars, into a
per-test scratch project and avoids launching Mermaid/Chrome. Use `audit_project`
for `--write` tests that need existing artifacts: it copies the inputs and
`output/` into a per-test project. Run the script from the scratch copy, not just
with a different working directory: entrypoints derive the project root from
their own path. Assert on the scratch outputs, not the checkout or shared
`built_output`.

## Figure rendering tests

`rendered_figures` copies the figure cache and its registry into a scratch
project and runs offline, without launching Mermaid/Chrome. The
`requires_mermaid` test uses a separate copy, removes only the curriculum map
PNG, and checks that the renderer regenerates it while reusing the other
diagrams.

## Branch coverage

`test_coursebook_branch_coverage.py` uses `monkeypatch.delenv` only for template-repo resolution error paths.

## Coverage commands for template-backed and standalone runs

Use Python 3.15.2 from `.python-version` and `uv sync --locked --extra dev`.
With the sibling template available:

```bash
uv run pytest tests/ --cov=src --cov-fail-under=90
```

Standalone CI uses an 84% floor because template-only integrations can skip.

## See also

- [`../docs/testing_philosophy.md`](../docs/testing_philosophy.md)
