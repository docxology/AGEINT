"""Tests for declarative validation and manuscript source inputs."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from shutil import copyfile

import pytest
import yaml

from build_pipeline import source_content_digest
from publication_readiness import collect_source_license_posture

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_ROOT / "scripts" / "validate_declarative_yaml.py"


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
