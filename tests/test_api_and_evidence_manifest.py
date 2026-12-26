"""Generated API/evidence manifest checks and py-modules inventory sync."""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_py_modules_matches_actual_src_files() -> None:
    data = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    declared = data["tool"]["setuptools"]["py-modules"]
    actual = sorted(path.stem for path in (PROJECT_ROOT / "src").glob("*.py") if path.name != "__init__.py")
    assert sorted(declared) == actual
    assert len(actual) == 43


def test_generated_api_index_is_current() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/build_api_docs.py", "--check"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_curriculum_evidence_manifest_is_current_and_binds_sections() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/build_curriculum_evidence_manifest.py", "--check"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    manifest = json.loads(
        (PROJECT_ROOT / "docs" / "evidence" / "curriculum_evidence_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["schema_version"] == 1
    assert len(manifest["reading_order_sources"]) == 6
    sections = manifest["sections"]
    assert any(section["kind"] == "chapter" for section in sections)
    assert all(section["template"] and section["validation_tests"] for section in sections)
    assert any(section["token_groups"] for section in sections)
