#!/usr/bin/env python3
"""Generate or check the deterministic curriculum evidence manifest."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from _paths import ensure_project_paths  # noqa: E402

ensure_project_paths(PROJECT_ROOT)

from curriculum_evidence_manifest import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
