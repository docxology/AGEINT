"""Tests for composable citation workflow helpers."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

from citation_workflow import (
    generated_markdown_citation_inventory,
    render_citation_workflow_markdown,
    render_source_section_citation_rows,
    source_citation_cell,
    source_citation_coverage_summary,
    source_citation_spine,
    source_citation_spine_inline,
    source_key,
    source_section_citation_inventory,
)
from curriculum import load_curriculum
from manuscript_quality.inventory_helpers import manuscript_dir

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA = PROJECT_ROOT / "data" / "curriculum"


def test_source_keys_and_citation_spines_are_stable() -> None:
    assert source_key(1) == "ageint001"
    assert source_key(312) == "ageint312"
    assert source_citation_spine([137, 137, 155], limit=2) == "[@ageint137]; [@ageint155]."
    assert source_citation_spine_inline([137, 137, 155], limit=2) == "[@ageint137]; [@ageint155]"
    assert source_citation_cell([137, 137, 155]) == "[@ageint137]; [@ageint155]"
    assert source_citation_cell([]) == "-"
    assert source_citation_spine([], fallback="No source.") == "No source."
    assert source_citation_spine_inline([], fallback="No source") == "No source"


def test_source_section_inventory_paths_match_curriculum_shards() -> None:
    curriculum = load_curriculum(DATA)
    rows = source_section_citation_inventory(curriculum)
    unique_paths = {row.path for row in rows}

    assert unique_paths
    for relative_path in unique_paths:
        assert (PROJECT_ROOT / relative_path).is_file(), relative_path


def test_source_section_inventory_matches_current_curriculum() -> None:
    curriculum = load_curriculum(DATA)
    rows = source_section_citation_inventory(curriculum)
    summary = source_citation_coverage_summary(curriculum)

    assert len(rows) == 723
    assert summary.section_count == 723
    assert summary.citation_occurrences == 1468
    assert summary.zero_citation_sections == 0
    assert summary.unique_citation_keys == 301
    assert dict(summary.citation_count_distribution) == {1: 275, 2: 154, 3: 291, 4: 3}


def test_rendered_workflow_markdown_has_portable_authoring_surfaces() -> None:
    curriculum = load_curriculum(DATA)
    rendered = render_citation_workflow_markdown(curriculum)
    _, recipe_and_coverage = rendered.split("\n### Contributor recipe\n", 1)
    recipe, _ = recipe_and_coverage.split("\n### Current citation coverage by source section\n", 1)

    assert "`data/curriculum/`" in recipe
    assert "`data/research_anchors/`" in recipe
    assert "`src/intelligence_content/`" in recipe
    assert "never hand-edit `output/manuscript/`" in recipe
    # The recipe is also printed in the atlas. Keep examples resolvable.
    assert "`[@" not in recipe
    assert "[@sec:curriculum_orientation]" in recipe
    assert "[@fig:ageint-curriculum-map]" in recipe

    local_targets = []
    for target in re.findall(r"\]\(\s*<?([^\s>)]+)", recipe):
        url = urlsplit(target)
        if url.path and not (url.scheme or url.netloc):
            local_targets.append(target)
    assert local_targets == []

    assert "| Source sections | 723 |" in rendered
    assert "| Section | Module and source section | Citations | Citation links |" in rendered
    assert "|---:|---|---:|---|" in rendered


def test_source_section_rows_use_linked_pdf_friendly_columns() -> None:
    curriculum = load_curriculum(DATA)
    rendered = render_source_section_citation_rows(curriculum)

    assert "| Chapter | Section | Source title | Citation count | Citation keys |" not in rendered
    assert "| Section | Module and source section | Citations | Citation links |" in rendered
    assert "|---:|---|---:|---|" in rendered
    assert "The Nature of Intelligence - V2 source-lane extension" in rendered
    assert "[@ageint238]; [@ageint237]; [@ageint270]" in rendered


def test_ledger_counts_keys_not_page_locators_or_crossrefs(tmp_path: Path) -> None:
    text = "[@ageint001, pp. 4, 7; @ageint002, ch. 2] [@sec:topic] [@ageint001, p. 8] `[@example]`"
    (tmp_path / "lesson.md").write_text(text, encoding="utf-8")
    [row] = generated_markdown_citation_inventory(tmp_path)
    assert row.citation_keys == ("ageint001", "ageint002")
    assert row.citation_count == 3


def test_generated_markdown_inventory_reports_topic_lesson_citations(built_output: Path) -> None:
    rows = generated_markdown_citation_inventory(manuscript_dir(built_output))
    topic_rows = [row for row in rows if row.family == "practice-studio"]

    assert topic_rows
    assert sum(row.citation_count for row in topic_rows) > 0
