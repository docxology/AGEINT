#!/usr/bin/env python3
"""Build or check the local study catalog without refreshing the external reader."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from _paths import ensure_project_paths  # noqa: E402

ensure_project_paths(PROJECT_ROOT)

from reader_atlas import build_atlas  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail on missing or stale atlas/catalog.js without writing any files.")
    args = parser.parse_args(argv)
    try:
        catalog = build_atlas(PROJECT_ROOT, check=args.check)
    except (OSError, ValueError) as exc:
        print(f"Atlas verification failed: {exc}", file=sys.stderr)
        return 1
    action = "Checked" if args.check else "Built"
    print(f"{action} atlas/catalog.js for {len(catalog['modules'])} modules and {len(catalog['pages'])} reader pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
