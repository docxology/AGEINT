"""Pytest configuration for AGEINT curriculum tests."""

from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT / "tests"))

from _paths import ensure_project_paths  # noqa: E402

ensure_project_paths(PROJECT_ROOT)

from template_resolver import ensure_template_repo_on_path  # noqa: E402

ensure_template_repo_on_path(PROJECT_ROOT)

import pytest  # noqa: E402

from historical_cache import seed_historical_cache  # noqa: E402


def _copy_project_sources(project: Path) -> None:
    ignore = shutil.ignore_patterns(".git", ".venv", "venv", "__pycache__", ".pytest_cache")
    for directory in ("src", "scripts", "data", "docs"):
        shutil.copytree(PROJECT_ROOT / directory, project / directory, ignore=ignore)
    for filename in ("pyproject.toml", "uv.lock", ".python-version", ".node-version", "README.md", "LICENSE", "CITATION.cff", "codemeta.json", "domain_profile.yaml", "tasks.yaml"):
        shutil.copy2(PROJECT_ROOT / filename, project)
    guide = PROJECT_ROOT / "SIST-Guide-TOC-and-Bibliography-v2.md"
    if guide.is_file():
        shutil.copy2(guide, project)


@pytest.fixture
def cli_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Copy build inputs for a smoke test that does not launch Mermaid/Chrome."""
    project = tmp_path / "AGEINT"
    _copy_project_sources(project)
    seed_historical_cache(PROJECT_ROOT, project)

    empty_path = tmp_path / "empty-path"
    empty_path.mkdir()
    monkeypatch.setenv("PATH", str(empty_path))
    monkeypatch.delenv("AGEINT_REQUIRE_RENDERED_FIGURES", raising=False)
    return project


@pytest.fixture
def audit_project(tmp_path: Path) -> Path:
    """Copy current inputs and artifacts for an audit that writes reports."""
    project = tmp_path / "audit" / "AGEINT"
    _copy_project_sources(project)
    output = PROJECT_ROOT / "output"
    if output.is_dir():
        shutil.copytree(output, project / "output")
    return project


@pytest.fixture(scope="session")
def built_output() -> Path:
    """Read prepared checkout output without building or refreshing it."""
    output = PROJECT_ROOT / "output"
    if not (output / "manuscript").is_dir() or not (output / "figures" / "figure_registry.json").is_file():
        pytest.fail(
            "Tests require output/manuscript/ and output/figures/figure_registry.json.\n"
            "From the AGEINT root, prepare them with:\n"
            '  SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)" '
            "AGEINT_REQUIRE_RENDERED_FIGURES=1 uv run python scripts/build_curriculum.py\n"
            "See README.md#strict-manuscript-rebuild for renderer prerequisites.",
            pytrace=False,
        )
    return output


@pytest.fixture(scope="session")
def verification_instant() -> datetime:
    """Use the checked-in source-refresh report's UTC instant for snapshot checks."""
    path = PROJECT_ROOT / "output" / "reports" / "source_refresh_due.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    instant = datetime.fromisoformat(report["generated_at"])
    assert instant.utcoffset() is not None, f"{path}: generated_at must include a UTC offset"
    instant = instant.astimezone(timezone.utc)
    assert instant.date().isoformat() == report["as_of"], f"{path}: generated_at UTC date must match as_of"
    return instant
