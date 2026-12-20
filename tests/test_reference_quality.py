"""Tests for generated reference, title, and citation-context quality audit."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from reference_quality import collect_reference_quality, render_reference_quality_markdown, write_reference_quality

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_reference_quality_current_outputs_are_green(built_output: Path) -> None:
    report = collect_reference_quality(PROJECT_ROOT)
    payload = report.payload

    assert payload["project"] == "AGEINT"
    assert payload["schema_version"] == "1.0"
    assert report.ok is True
    assert payload["summary"]["issue_count"] == 0
    assert payload["summary"]["generic_heading_issues"] == 0
    assert payload["summary"]["citation_context_issues"] == 0
    assert payload["summary"]["markdown_file_link_issues"] == 0
    assert payload["summary"]["raw_literal_citation_issues"] == 0

    markdown = render_reference_quality_markdown(report)
    assert "reference_quality_ok" in markdown
    assert "Citation-context issues" in markdown


def test_reference_quality_flags_reader_quality_negative_controls(tmp_path: Path) -> None:
    _write(
        tmp_path / "output" / "manuscript" / "chapter.md",
        "\n".join(
            [
                "# Chapter {#sec:chapter-fixture}",
                "",
                "### Module architecture and transfer contract",
                "",
                "See [local notes](notes.md).",
                "",
                "**Learning-path links.** Unit module map; module overview; curriculum atlas.",
                "",
                "| Citation links |",
                "|---|",
                "| [@official_fixture] |",
                "",
                "Use `@ageint001` as a raw key.",
            ]
        ),
    )
    _write(tmp_path / "output" / "manuscript" / "references-fixture.bib", "@misc{official_fixture, title={Fixture}}\n")

    report = collect_reference_quality(tmp_path)
    issue_names = {row["issue"] for row in report.payload["issue_rows"]}

    assert report.ok is False
    assert "markdown_file_link" in issue_names
    assert "generic_detail_heading" in issue_names
    assert "citation_table_row_without_context" in issue_names
    assert "raw_literal_citation_key" in issue_names
    assert any(issue.startswith("incomplete_cross_link:") for issue in issue_names)


def test_reference_quality_allows_contextual_citation_tables_and_linked_crossrefs(tmp_path: Path) -> None:
    _write(
        tmp_path / "output" / "manuscript" / "chapter.md",
        "\n".join(
            [
                "# Chapter {#sec:chapter}",
                "",
                "### Chapter evidence spine: source roles, citation support, and claim limits",
                "",
                "**Learning-path links.** Unit module map [@fig:part-fixture-module-map]; module overview [@sec:chapter-fixture]; curriculum atlas [@sec:curriculum_orientation].",
                "",
                "| Source title | Citation links |",
                "|---|---|",
                "| Official fixture source with lane and role context | [@official_fixture] |",
            ]
        ),
    )
    _write(tmp_path / "output" / "manuscript" / "references-fixture.bib", "@misc{official_fixture, title={Fixture}}\n")

    report = collect_reference_quality(tmp_path)

    assert report.ok is True
    assert report.payload["summary"]["issue_count"] == 0


def test_reference_quality_writer_and_script_emit_json_contract(audit_project: Path) -> None:
    reports = audit_project / "output" / "reports"
    json_path = reports / "reference_quality.json"
    md_path = reports / "reference_quality.md"
    json_path.unlink(missing_ok=True)
    md_path.unlink(missing_ok=True)

    written_json, written_md, report = write_reference_quality(audit_project)

    assert report.ok is True
    assert written_json == json_path
    assert written_md == md_path
    assert json_path.is_file()
    assert md_path.is_file()

    json_path.unlink()
    md_path.unlink()
    result = subprocess.run(
        [sys.executable, str(audit_project / "scripts" / "audit_reference_quality.py"), "--format", "json", "--write"], cwd=audit_project, check=False, capture_output=True, text=True, timeout=180
    )
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["summary"]["issue_count"] == 0
    assert json_path.is_file()
    assert md_path.is_file()


def test_rendered_diagnostics_keep_the_entire_line_and_refresh_between_calls(tmp_path: Path) -> None:
    """The aggregate needs full diagnostics, while the report keeps short snippets."""
    path = tmp_path / "output/manuscript/section.md"
    line = "A very long passage " * 18 + "mentions Example Topic and [@unknown]."
    _write(path, "# Example Topic\n" + line)
    _write(path.parent / "references-fixture.bib", "@book{known, title={Known}}\n")
    report = collect_reference_quality(tmp_path)
    assert report.payload["summary"]["rendered_reference_issues"] == 2
    assert [row["snippet"] for row in report.payload["issue_rows"]] == [line[:220], line[:220]]
    assert report.rendered_violations == (
        f"output/manuscript/section.md:2: unresolved citation key [@unknown]: {line}",
        f"output/manuscript/section.md:2: generated title in prose [Example Topic]: {line}",
    )
    assert "rendered_violations" not in report.payload
    _write(path, "# Example Topic\nSee [@known].")
    clean = collect_reference_quality(tmp_path)
    assert clean.ok and not clean.rendered_violations
    assert len(report.rendered_violations) == 2


def test_title_matching_preserves_priority_boundaries_and_all_unprotected_occurrences(tmp_path: Path) -> None:
    from rendered_reference_audit import audit_rendered_references

    _write(
        tmp_path / "manuscript/notes.md",
        "\n".join(
            [
                "# Alpha",
                "# Bravo",
                "# Alpha Beta",
                "# Beta Gamma Delta",
                "# C++ (API)?",
                "# Café Toolkit",
                "Bravo precedes Alpha.",
                "Use Alpha Beta Gamma Delta.",
                "**Alpha Beta lesson** and Alpha Beta.",
                "XAlpha Alpha_3 3Alpha C+++ API Café Toolkits",
                "ÉAlpha…",
                "Use C++ (API)? today.",
                "Try Café Toolkit.",
                "**In Alpha Beta training** and Bravo.",
                "**Alpha Beta**",
                "~~~",
                "Alpha Beta",
                "~~~",
            ]
        ),
    )
    assert [(v.line_number, v.title) for v in audit_rendered_references(tmp_path)] == [
        (7, "Alpha"),
        (8, "Beta Gamma Delta"),
        (9, "Alpha Beta"),
        (11, "Alpha"),
        (12, "C++ (API)?"),
        (13, "Café Toolkit"),
        (14, "Bravo"),
        (15, "Alpha Beta"),
    ]


def test_emphasis_boundaries_on_lines_without_title_candidates_are_still_processed(tmp_path: Path) -> None:
    from rendered_reference_audit import audit_rendered_references

    _write(tmp_path / "manuscript/notes.md", "# Example Topic\n")
    _write(tmp_path / "web/notes.html", "<p><strong>Preface\nExample Topic\nend</strong>\nExample Topic</p>\n")
    _write(tmp_path / "pdf/_combined_manuscript.tex", "\\textbf{Preface\nExample Topic\nend}\nExample Topic\n")
    assert [(v.path.suffix, v.line_number, v.title) for v in audit_rendered_references(tmp_path)] == [(".tex", 4, "Example Topic"), (".html", 4, "Example Topic")]


def test_prose_checks_are_independent_of_available_titles(tmp_path: Path) -> None:
    from rendered_reference_audit import audit_rendered_references

    _write(tmp_path / "manuscript/notes.md", "# A\nSee Figure 3 and {{MISSING}} and \\ref{x}.\n")
    assert [(v.line_number, v.reason) for v in audit_rendered_references(tmp_path)] == [(2, "hard-coded numbered reference"), (2, "raw LaTeX reference"), (2, "unresolved reference token")]
