"""Tests for declarative validation and manuscript source inputs."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from shutil import copyfile

import pytest
import yaml

from _data_loaders import validate_declarative_tables
from build_pipeline import source_content_digest
from publication_readiness import collect_source_license_posture

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_ROOT / "scripts" / "validate_declarative_yaml.py"
RENDER_TABLES = ("coursebook_profiles.yaml", "topic_risk_routes.yaml", "safety_artifact_tables.yaml")


def seed_render_tables(root: Path) -> None:
    """Supply the renderer's source tables without replacing scratch overrides."""
    for name in RENDER_TABLES:
        target = root / "data" / name
        if not target.exists():
            copyfile(PROJECT_ROOT / "data" / name, target)


@pytest.fixture
def declarative_project(tmp_path: Path) -> Path:
    for relative in ("docs/manuscript/config.yaml", "data/agency_source_packs.yaml", "data/research_source_packs.yaml"):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(PROJECT_ROOT / relative, target)
    seed_render_tables(tmp_path)
    return tmp_path


@pytest.mark.parametrize(
    ("name", "section", "count"),
    [
        ("coursebook_profiles.yaml", "profiles", "coursebook_profiles"),
        ("topic_risk_routes.yaml", "topic_rules", "topic_risk_rules"),
        ("topic_risk_routes.yaml", "chapter_context_rules", "topic_risk_chapter_rules"),
        ("safety_artifact_tables.yaml", "SAFE_SUBSTITUTION_PATTERNS", "SAFE_SUBSTITUTION_PATTERNS"),
    ],
)
def test_validation_rereads_alternate_tables_and_rejects_invalid_replacements(declarative_project: Path, name: str, section: str, count: str) -> None:
    path = declarative_project / "data" / name
    original = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert validate_declarative_tables(declarative_project)[count] == len(original[section])

    original[section] = original[section][:1]
    path.write_text(yaml.safe_dump(original), encoding="utf-8")
    assert validate_declarative_tables(declarative_project)[count] == 1

    original[section] = {"invalid": "not a row list"}
    path.write_text(yaml.safe_dump(original), encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        validate_declarative_tables(declarative_project)
    assert str(path) in str(exc.value)


@pytest.mark.parametrize("name", RENDER_TABLES)
def test_missing_alternate_table_never_uses_importing_checkout(declarative_project: Path, name: str) -> None:
    path = declarative_project / "data" / name
    path.unlink()
    with pytest.raises(FileNotFoundError) as exc:
        validate_declarative_tables(declarative_project)
    assert exc.value.filename == str(path)


def test_validate_declarative_yaml_script_exits_zero() -> None:
    result = subprocess.run([sys.executable, str(SCRIPT)], cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr or result.stdout
    assert "Declarative YAML validation passed." in result.stdout


def test_example_config_passes_source_license_posture_after_copy(tmp_path: Path) -> None:
    manuscript_dir = tmp_path / "docs" / "manuscript"
    manuscript_dir.mkdir(parents=True)
    config_path = manuscript_dir / "config.yaml"
    copyfile(PROJECT_ROOT / "docs" / "manuscript" / "config.yaml.example", config_path)

    for artifact in ("output/figures/figure_registry.json", "output/reports/source_metadata.json"):
        destination = tmp_path / artifact
        destination.parent.mkdir(parents=True, exist_ok=True)
        copyfile(PROJECT_ROOT / artifact, destination)

    posture = collect_source_license_posture(tmp_path)
    assert posture["ok"], posture["issues"]
    assert posture["license"] == {"book": "CC BY 4.0", "code": "Apache-2.0", "metadata": "CC-BY-4.0"}

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    # Asset paths are consumed after the config is copied into output/manuscript.
    rendered_dir = PROJECT_ROOT / "output" / "manuscript"
    assert (rendered_dir / config["book"]["cover"]["image"]).is_file()
    assert (rendered_dir / config["front_matter"]["page_two_visual"]["image"]).is_file()


@pytest.mark.parametrize("relative_path", ["docs/manuscript/config.yaml", "docs/manuscript/preamble.md", "SIST-Guide-TOC-and-Bibliography-v2.md"])
def test_manuscript_input_add_edit_remove_changes_source_digest(tmp_path: Path, relative_path: str) -> None:
    path = tmp_path / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    missing = source_content_digest(tmp_path)

    path.write_text("first revision\n", encoding="utf-8")
    added = source_content_digest(tmp_path)
    assert added != missing

    path.write_text("second revision\n", encoding="utf-8")
    edited = source_content_digest(tmp_path)
    assert edited not in {added, missing}

    path.unlink()
    assert source_content_digest(tmp_path) == missing
