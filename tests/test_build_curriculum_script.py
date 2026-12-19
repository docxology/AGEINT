"""Tests for the AGEINT build orchestrator."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

import template_resolver
from build_pipeline import BuildResult, generated_output_is_stale, read_build_stamp, run_build, write_build_stamp
from figures._01j_historical_spec import HISTORICAL_ASSETS
from historical_cache import HISTORICAL_CACHE_DIR, seed_historical_cache
from orchestration_contracts import output_build_sentinels, source_freshness_roots
from test_build_stamp import seed_stampable_build
from test_validate_declarative_yaml import RENDER_TABLES, seed_render_tables

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_CONFIG = Path("docs/manuscript/config.yaml")
SOURCE_PACKS = (Path("data/agency_source_packs.yaml"), Path("data/research_source_packs.yaml"))

requires_template_repo = pytest.mark.skipif(template_resolver.resolve_template_repo(PROJECT_ROOT) is None, reason="sibling docxology/template repo not resolvable in this checkout")
REQUIRED_OUTPUT_DOC_DIRS = {
    Path("output"),
    Path("output/data"),
    Path("output/figures"),
    Path("output/manuscript"),
    Path("output/manuscript/appendices"),
    Path("output/manuscript/parts"),
    Path("output/pdf"),
    Path("output/reports"),
    Path("output/slides"),
    Path("output/web"),
}


def _source_project(tmp_path: Path, *, full_data: bool = False) -> Path:
    project = tmp_path / "AGEINT"
    config = project / SOURCE_CONFIG
    config.parent.mkdir(parents=True)
    shutil.copyfile(PROJECT_ROOT / SOURCE_CONFIG, config)
    if full_data:
        shutil.copytree(PROJECT_ROOT / "data", project / "data")
    else:
        (project / "data").mkdir()
        for relative in SOURCE_PACKS:
            shutil.copyfile(PROJECT_ROOT / relative, project / relative)
        seed_render_tables(project)
    return project


def _render_project(tmp_path: Path) -> Path:
    project = _source_project(tmp_path, full_data=True)
    templates = project / "docs" / "manuscript" / "templates"
    templates.mkdir()
    (templates / "chapter.md").write_text("# {{SECTION_TITLE}}\n\n{{VISUAL_SYNTHESIS}}\n\nTEMPLATE SENTINEL\n\n{{SECTION_BODY}}\n", encoding="utf-8")
    seed_historical_cache(PROJECT_ROOT, project)
    return project


@pytest.fixture
def historical_source(tmp_path: Path) -> Path:
    source = tmp_path / "source"
    shutil.copytree(PROJECT_ROOT / HISTORICAL_CACHE_DIR, source / HISTORICAL_CACHE_DIR)
    return source


def test_seed_historical_cache_copies_all_current_pngs_and_proofs(tmp_path: Path) -> None:
    seed_historical_cache(PROJECT_ROOT, tmp_path)

    for spec in HISTORICAL_ASSETS:
        for suffix in (".png", ".png.rendered"):
            relative = HISTORICAL_CACHE_DIR / f"{spec['slug']}{suffix}"
            assert (tmp_path / relative).read_bytes() == (PROJECT_ROOT / relative).read_bytes()


@pytest.mark.parametrize("suffix", [".png", ".png.rendered"], ids=["png", "proof"])
def test_seed_historical_cache_reports_missing_file(tmp_path: Path, historical_source: Path, suffix: str) -> None:
    missing = historical_source / HISTORICAL_CACHE_DIR / f"{HISTORICAL_ASSETS[0]['slug']}{suffix}"
    missing.unlink()

    with pytest.raises(FileNotFoundError, match="Missing historical cache file") as exc:
        seed_historical_cache(historical_source, tmp_path / "project")

    assert str(missing) in str(exc.value)
    assert "README.md#strict-manuscript-rebuild" in str(exc.value)


def test_seed_historical_cache_reports_corrupt_png(tmp_path: Path, historical_source: Path) -> None:
    png = historical_source / HISTORICAL_CACHE_DIR / f"{HISTORICAL_ASSETS[0]['slug']}.png"
    png.write_bytes(b"not a PNG")

    with pytest.raises(ValueError, match="Corrupt historical cache PNG") as exc:
        seed_historical_cache(historical_source, tmp_path / "project")

    assert str(png) in str(exc.value)


@pytest.mark.parametrize("replace_proof", [False, True], ids=["wrong-png-bytes", "wrong-source"])
def test_seed_historical_cache_rejects_mismatched_proof(tmp_path: Path, historical_source: Path, replace_proof: bool) -> None:
    directory = historical_source / HISTORICAL_CACHE_DIR
    png = directory / f"{HISTORICAL_ASSETS[0]['slug']}.png"
    proof = png.with_suffix(".png.rendered")
    other_png = directory / f"{HISTORICAL_ASSETS[1]['slug']}.png"
    shutil.copyfile(other_png, png)
    if replace_proof:
        # Keep the authentic proof for these PNG bytes, but for the wrong historical spec.
        shutil.copyfile(other_png.with_suffix(".png.rendered"), proof)

    with pytest.raises(ValueError, match="Historical cache proof mismatch") as exc:
        seed_historical_cache(historical_source, tmp_path / "project")

    assert str(proof) in str(exc.value)
    assert str(png) in str(exc.value)


@pytest.fixture(scope="module")
def default_build(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, BuildResult]:
    project = _render_project(tmp_path_factory.mktemp("default-build"))
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("PATH", "")
        result = run_build(project, allow_placeholder_figures=True)
    return project, result


def test_default_build_preserves_neutral_template_library(default_build: tuple[Path, BuildResult]) -> None:
    project, result = default_build
    template_file = project / "docs" / "manuscript" / "templates" / "chapter.md"

    assert result.written_source_templates == 0
    assert "TEMPLATE SENTINEL" in template_file.read_text(encoding="utf-8")
    for relative in REQUIRED_OUTPUT_DOC_DIRS:
        assert (project / relative / "README.md").is_file(), relative
        assert (project / relative / "AGENTS.md").is_file(), relative
    assert (project / "output" / "data" / "curriculum_outline.json").is_file()
    assert (project / "output" / "data" / "curriculum" / "metadata.json").is_file()
    assert (project / "output" / "data" / "manuscript_variables.json").is_file()
    assert (project / "output" / "manuscript" / "parts" / "ageint-agentic-intelligence" / "foundations-of-ageint" / "00-overview.md").is_file()
    foundations = (project / "output" / "manuscript" / "parts" / "ageint-agentic-intelligence" / "foundations-of-ageint" / "01-practice-studio.md").read_text(encoding="utf-8")
    assert "#### Lesson 1:" in foundations
    worked = (project / "output" / "manuscript" / "parts" / "ageint-agentic-intelligence" / "foundations-of-ageint" / "01-practice-studio.md").read_text(encoding="utf-8")
    assert "**Filled artifact.**" in worked
    assert "#### Foundations of AGEINT answer quality rubric: source evidence, uncertainty, and safe transfer" in worked
    assert "uses [@fig:" in (project / "output" / "manuscript" / "parts" / "ageint-agentic-intelligence" / "foundations-of-ageint" / "00-overview.md").read_text(encoding="utf-8")
    assert "Generated section context" not in foundations


def test_missing_source_config_fails_the_build(tmp_path: Path) -> None:
    project = _source_project(tmp_path)
    config = project / SOURCE_CONFIG
    config.unlink()

    with pytest.raises(FileNotFoundError) as exc:
        run_build(project)

    assert str(config) in str(exc.value)
    assert not (project / "output").exists()


@pytest.mark.parametrize("content", ["", "{}\n", "- item\n", "paper: [\n"], ids=["empty-file", "empty-mapping", "sequence", "invalid-yaml"])
def test_invalid_source_config_fails_before_writing_output(tmp_path: Path, content: str) -> None:
    project = _source_project(tmp_path)
    config = project / SOURCE_CONFIG
    config.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError) as exc:
        run_build(project)

    assert str(config) in str(exc.value)
    assert not (project / "output").exists()


@pytest.mark.parametrize("front_matter", ["[]", "null"], ids=["sequence", "null"])
def test_invalid_front_matter_fails_before_writing_output(tmp_path: Path, front_matter: str) -> None:
    project = _source_project(tmp_path)
    config = project / SOURCE_CONFIG
    config.write_text(f"front_matter: {front_matter}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="front_matter") as exc:
        run_build(project)

    assert str(config) in str(exc.value)
    assert not (project / "output").exists()


@pytest.mark.parametrize("relative", SOURCE_PACKS, ids=lambda path: path.stem)
@pytest.mark.parametrize(("content", "error"), [(None, FileNotFoundError), ("packs: []\n", ValueError)], ids=["missing", "invalid"])
def test_invalid_required_source_pack_fails_before_writing_output(tmp_path: Path, relative: Path, content: str | None, error: type[Exception]) -> None:
    project = _source_project(tmp_path)
    registry = project / relative
    if content is None:
        registry.unlink()
    else:
        registry.write_text(content, encoding="utf-8")

    with pytest.raises(error) as exc:
        run_build(project)

    assert str(registry) in str(exc.value)
    assert not (project / "output").exists()


@pytest.mark.parametrize("name", RENDER_TABLES)
def test_invalid_alternate_table_fails_before_writing_output(tmp_path: Path, name: str) -> None:
    project = _source_project(tmp_path)
    table = project / "data" / name
    table.write_text("invalid: [\n", encoding="utf-8")

    with pytest.raises(ValueError) as exc:
        run_build(project)

    assert str(table) in str(exc.value)
    assert not (project / "output").exists()


@pytest.mark.parametrize(
    ("name", "section", "field"),
    [
        ("coursebook_profiles.yaml", "profiles", "worked_input"),
        ("topic_risk_routes.yaml", "topic_rules", "category"),
        ("safety_artifact_tables.yaml", "SAFE_SUBSTITUTION_PATTERNS", "motif"),
    ],
)
def test_build_rejects_different_render_tables_even_with_equal_counts(tmp_path: Path, name: str, section: str, field: str) -> None:
    project = _source_project(tmp_path)
    table = project / "data" / name
    payload = yaml.safe_load(table.read_text(encoding="utf-8"))
    payload[section][0][field] = "alternate"
    table.write_text(yaml.safe_dump(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="renderer") as exc:
        run_build(project)

    assert str(table) in str(exc.value)
    assert not (project / "output").exists()


def test_failed_build_cannot_leave_existing_output_fresh(tmp_path: Path) -> None:
    project = _source_project(tmp_path)
    output = seed_stampable_build(project)
    write_build_stamp(project, output)
    assert not generated_output_is_stale(project, output)
    # Fail during initial output writes, after output/README.md has been written.
    (output / "data" / "AGENTS.md").mkdir()
    with pytest.raises(IsADirectoryError, match="AGENTS.md"):
        run_build(project)

    assert (output / "README.md").is_file()
    assert read_build_stamp(output) is None
    assert generated_output_is_stale(project, output)


@requires_template_repo
def test_build_script_resolves_template_repo_without_manual_pythonpath() -> None:
    repo = template_resolver.ensure_template_repo_on_path(PROJECT_ROOT)

    assert repo is not None
    assert (repo / "infrastructure" / "validation" / "cli" / "__init__.py").is_file()
    assert str(repo) in sys.path


def test_build_freshness_uses_registered_stage_contracts(default_build: tuple[Path, BuildResult]) -> None:
    project, result = default_build

    assert Path("data") in source_freshness_roots()
    assert Path("figures/figure_registry.json") in output_build_sentinels()
    assert result.figure_registry_path.is_file()
    assert read_build_stamp(project / "output") is not None
    assert generated_output_is_stale(project, project / "output") is False


def test_explicit_regeneration_rewrites_only_template_library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "")
    project = _render_project(tmp_path)
    template_file = project / "docs" / "manuscript" / "templates" / "chapter.md"

    result = run_build(project, regenerate_source_template_library=True, allow_placeholder_figures=True)

    assert result.written_source_templates == 8
    rewritten = template_file.read_text(encoding="utf-8")
    assert "TEMPLATE SENTINEL" not in rewritten
    assert "{{SECTION_TITLE}}" in rewritten
    assert "{{CHAPTER_031_TITLE}}" not in rewritten


def test_build_curriculum_script_smoke(cli_project: Path) -> None:
    result = subprocess.run([sys.executable, str(cli_project / "scripts" / "build_curriculum.py")], cwd=cli_project, check=False, capture_output=True, text=True, timeout=600)
    combined = f"{result.stdout}\n{result.stderr}"
    assert result.returncode == 0, combined
    assert "parts" in combined.lower()
    assert "modules" in combined.lower() or "chapters" in combined.lower()
