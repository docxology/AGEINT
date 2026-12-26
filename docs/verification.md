# Verification — AGEINT

Run these commands from a clean checkout after `uv sync --locked --extra dev`:

```bash
uv sync --locked --extra dev
uv run ruff check src tests scripts
uv run pytest tests/ -m "not external_pdf" --cov=src --cov-report=term-missing
uv run python scripts/build_curriculum.py
```

CI (`.github/workflows/ci.yml`) runs the locked lint and test jobs on Python 3.11, 3.12, and 3.15.2. `tests/external_pdf` checks require Poppler and the separately rendered release PDF and are excluded from the standard offline pytest run. Manuscript metadata is validated by the docxology public-repository standard checker; `docs/manuscript/config.yaml` records the reading-order sources, and the full generated textbook remains under `output/manuscript/` (ignored). Record exact command output when changing results, figures, or manuscript claims.
