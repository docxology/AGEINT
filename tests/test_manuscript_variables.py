"""Tests for AGEINT manuscript variable generation."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

from build_pipeline import run_build
from curriculum import load_curriculum
from intelligence_content import INTELLIGENCE_RESEARCH_ANCHORS
from manuscript_variables import generate_variables, reference_bibtex_files, save_variables, write_bibtex_files

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_save_variables_writes_sorted_json(tmp_path: Path) -> None:
    target = tmp_path / "variables.json"
    payload = {"B": "two", "A": "one"}

    path = save_variables(payload, target)

    assert path == target
    written = json.loads(target.read_text(encoding="utf-8"))
    assert list(written.keys()) == sorted(payload.keys())


def test_write_bibtex_files_replaces_legacy_combined_bib(tmp_path: Path) -> None:
    target = tmp_path / "manuscript"
    target.mkdir()
    (target / "references.bib").write_text("@misc{legacy}", encoding="utf-8")
    (target / "references-stale.bib").write_text("@misc{stale}", encoding="utf-8")

    write_bibtex_files(target, {"references-source-guide-001-050.bib": "@misc{ageint001, title = {One}}"})

    assert not (target / "references.bib").exists()
    assert not (target / "references-stale.bib").exists()
    assert (target / "references-source-guide-001-050.bib").is_file()


def test_source_bibliography_survives_shard_refresh_and_is_stamped(tmp_path: Path) -> None:
    from orchestration_contracts import source_freshness_roots

    source = tmp_path / "docs" / "manuscript"
    source.mkdir(parents=True)
    authored = source / "references.bib"
    content = b"@misc{standard, title={Standard reader}}\r\n"
    authored.write_bytes(content)
    (source / "references-obsolete.bib").write_bytes(b"stale")
    shards = {"references-guide.bib": "@misc{chapter}"}
    write_bibtex_files(source, shards, preserve_source=True)
    assert authored.read_bytes() == content
    assert not (source / "references-obsolete.bib").exists()
    assert (source / "references-guide.bib").read_text() == shards["references-guide.bib"]
    assert authored.relative_to(tmp_path) in source_freshness_roots()


def test_generated_reader_keeps_the_standard_bibliography(built_output: Path) -> None:
    source = PROJECT_ROOT / "docs" / "manuscript" / "references.bib"
    assert (built_output / "manuscript" / source.name).read_bytes() == source.read_bytes()


def test_reference_bibtex_files_include_research_anchor_shards() -> None:
    curriculum = load_curriculum(PROJECT_ROOT / "data" / "curriculum")
    files = reference_bibtex_files(curriculum.references)

    last_anchor = len(INTELLIGENCE_RESEARCH_ANCHORS)
    last_start = ((last_anchor - 1) // 50) * 50 + 1
    assert any(name.startswith("references-research-anchors-") for name in files)
    assert f"references-research-anchors-{last_start:03d}-{last_anchor:03d}.bib" in files
    assert "references-source-quality.bib" in files


def test_run_build_writes_variables_json(cli_project: Path) -> None:
    result = run_build(cli_project)

    assert result.variables_path.is_file()
    payload = json.loads(result.variables_path.read_text(encoding="utf-8"))
    assert int(payload["CURRICULUM_CHAPTER_COUNT"]) == 51


def test_generate_variables_matches_curriculum_stats() -> None:
    variables = generate_variables(PROJECT_ROOT)

    assert variables["CURRICULUM_PART_COUNT"] == "16"
    assert variables["CURRICULUM_CHAPTER_COUNT"] == "51"
    assert int(variables["INTELLIGENCE_RESEARCH_ANCHOR_COUNT"]) >= 172
    assert "never hand-edit `output/manuscript/`" in variables["CITATION_WORKFLOW_GUIDE"]
    assert "| Source sections | 723 |" in variables["CITATION_WORKFLOW_GUIDE"]
    assert "723 source sections" in variables["SOURCE_CITATION_COVERAGE_SUMMARY"]
    assert "| Section | Module and source section | Citations | Citation links |" in variables["SOURCE_SECTION_CITATION_ROWS"]


def test_bibtex_preserves_display_credits_as_literals() -> None:
    authors = ["Jones, M., Smith, A., & Lee, R.", "Doe, Jane; Bloggs, Ł.", "Research {Office} and Partners", "Jane Doe, Jo Bloggs, and Kim Lee"]
    entries = [{"key": f"demo{i}", "title": "Record", "author": credit} for i, credit in enumerate(authors)]
    bib = reference_bibtex_files(entries)["references-source-guide-custom.bib"]
    assert [line for line in bib.splitlines() if line.startswith("  author =")] == [
        r"  author = {{Jones, M., Smith, A., \& Lee, R.}},",
        "  author = {{Doe, Jane; Bloggs, L.}},",
        "  author = {{Research Office and Partners}},",
        "  author = {{Jane Doe, Jo Bloggs, and Kim Lee}},",
    ]


@pytest.mark.skipif(not shutil.which("bibtex") or not shutil.which("kpsewhich"), reason="BibTeX and TeX required")
def test_all_reference_shards_compile_with_plainnat(tmp_path: Path) -> None:
    if subprocess.run(["kpsewhich", "plainnat.bst"], capture_output=True, timeout=15).returncode:
        pytest.skip("plainnat.bst required")
    files = reference_bibtex_files(load_curriculum(PROJECT_ROOT / "data" / "curriculum").references)
    write_bibtex_files(tmp_path, files)
    databases = ",".join(Path(name).stem for name in sorted(files))
    (tmp_path / "reader.aux").write_text(
        "\\relax\n\\citation{*}\n\\bibstyle{plainnat}\n\\bibdata{" + databases + "}\n",
        encoding="utf-8",
    )
    result = subprocess.run(["bibtex", "reader"], cwd=tmp_path, capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, (result.stdout + result.stderr)[-2000:]
    assert (tmp_path / "reader.bbl").read_text(encoding="utf-8").count(r"\bibitem") == sum(text.count("@misc{") for text in files.values())
