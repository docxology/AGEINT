# API reference — AGEINT

AGEINT's importable code lives as flat top-level modules under `src/` (43 modules enumerated in `pyproject.toml` `py-modules`) plus package subdirectories; `scripts/` contains the build and audit entry points. The primary user-facing interface is the command-line build:

```bash
uv sync --locked --extra dev
uv run python scripts/build_curriculum.py
uv run ruff check src tests scripts
```

- [index.md](index.md) — module and script map with real paths.
