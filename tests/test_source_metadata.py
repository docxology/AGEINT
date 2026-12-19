"""Tests for AGEINT source metadata coverage."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from intelligence_content import current_source_update_rows, source_refresh_rows
from source_metadata import SOURCE_METADATA_BASELINE, collect_source_metadata, render_source_metadata_markdown, source_metadata_figure_rows

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_source_metadata_current_rows_are_explicit() -> None:
    report = collect_source_metadata(PROJECT_ROOT)
    summary = report.payload["summary"]

    assert report.ok is True
    assert summary["metadata_records"] == 472
    assert summary["intelligence_anchor_count"] == 462
    assert summary["source_quality_anchor_count"] == 10
    assert summary["blank_source_lane_count"] == 0
    assert summary["blank_source_tier_count"] == 0
    assert summary["fallback_dependent_row_count"] == 0
    assert summary["source_quality_semantic_issue_count"] == 0
    assert report.payload["baseline_closed"] == SOURCE_METADATA_BASELINE
    assert SOURCE_METADATA_BASELINE["total_blank_rows_closed"] == 119

    markdown = render_source_metadata_markdown(report)
    assert "Total blank rows closed" in markdown
    assert "Source-quality support anchors" in markdown
    assert "Fallback-dependent rows" in markdown


def test_enisa_review_basis_and_full_text_limit_are_visible_in_both_ledgers() -> None:
    for render in (source_refresh_rows, current_source_update_rows):
        row = next(line for line in render().splitlines() if "[@official_enisa_protecting_ics_2011]" in line)
        note = row.rsplit("|", 2)[1].lower()
        assert "full text was not reviewed" in note
        assert "19 december 2011" in note and "announcement" in note
        assert "smart grid security" in note and "bibliography entry 9" in note


def test_source_metadata_flags_blank_lane_or_tier_negative_control(tmp_path: Path) -> None:
    data_dir = tmp_path / "data" / "research_anchors"
    data_dir.mkdir(parents=True)
    row = {
        "key": "official_fixture",
        "title": "Fixture",
        "author": "Fixture",
        "year": "2026",
        "url": "https://example.com",
        "note": "Fixture.",
        "domain": "analytic_tradecraft",
        "source_type": "official_primary",
        "checked_as_of": "2026-06-13",
        "citation_role": "curriculum_anchor",
        "source_lane": "",
        "source_tier": "",
        "refresh_cadence": "annual",
    }
    (data_dir / "intelligence-anchors-001-050.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

    report = collect_source_metadata(tmp_path)

    assert report.ok is False
    assert report.payload["summary"]["blank_source_lane_count"] == 1
    assert report.payload["summary"]["blank_source_tier_count"] == 1
    assert report.payload["summary"]["fallback_dependent_row_count"] == 1
    assert report.payload["issue_rows"][0]["flags"] == ["blank_source_lane", "blank_source_tier"]


def test_source_metadata_flags_source_quality_semantic_mismatch(tmp_path: Path) -> None:
    data_dir = tmp_path / "data" / "research_anchors"
    data_dir.mkdir(parents=True)
    row = {
        "key": "official_support_fixture",
        "title": "Fixture",
        "author": "Fixture",
        "year": "2026",
        "url": "https://example.com",
        "note": "Fixture.",
        "checked_as_of": "2026-06-13",
        "citation_role": "source_quality_anchor",
        "source_lane": "analytic_tradecraft",
        "source_tier": "official_primary",
        "refresh_cadence": "annual",
    }
    (data_dir / "source-quality-anchors.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

    report = collect_source_metadata(tmp_path)

    assert report.ok is False
    assert report.payload["summary"]["source_quality_semantic_issue_count"] == 1
    assert report.payload["issue_rows"][0]["flags"] == ["source_quality_lane_mismatch", "source_quality_tier_mismatch"]


@pytest.mark.parametrize(("key_fields", "flag"), [({}, "missing_key"), ({"key": " \t"}, "missing_key"), ({"key": 42}, "invalid_key")], ids=["missing", "whitespace", "non-string"])
def test_source_metadata_requires_citation_key(tmp_path: Path, key_fields: dict[str, object], flag: str) -> None:
    shard = tmp_path / "data" / "research_anchors" / "intelligence-anchors-001-050.jsonl"
    shard.parent.mkdir(parents=True)
    row = {"source_lane": "analytic_tradecraft", "source_tier": "official_primary", **key_fields}
    shard.write_text("\n" + json.dumps(row) + "\n", encoding="utf-8")

    report = collect_source_metadata(tmp_path)

    assert not report.ok
    assert [(issue["path"], issue["line"], issue["flags"]) for issue in report.payload["issue_rows"]] == [(shard.relative_to(tmp_path).as_posix(), 2, [flag])]
    assert report.payload["summary"][f"{flag}_count"] == 1
    assert report.payload["summary"]["duplicate_key_count"] == 0


def test_source_metadata_rejects_nonstring_and_whitespace_lane_tier(tmp_path: Path) -> None:
    shard = tmp_path / "data" / "research_anchors" / "intelligence-anchors-001-050.jsonl"
    shard.parent.mkdir(parents=True)
    rows = [
        {"key": "bad_lane", "source_lane": True, "source_tier": "official_primary"},
        {"key": "bad_tier", "source_lane": "analytic_tradecraft", "source_tier": ["official_primary"]},
        {"key": "blank_fields", "source_lane": "\t \n", "source_tier": " \u00a0"},
    ]
    shard.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    report = collect_source_metadata(tmp_path)

    assert not report.ok
    assert [(row["line"], row["flags"]) for row in report.payload["issue_rows"]] == [(1, ["invalid_source_lane"]), (2, ["invalid_source_tier"]), (3, ["blank_source_lane", "blank_source_tier"])]
    summary = report.payload["summary"]
    assert summary["invalid_source_lane_count"] == summary["invalid_source_tier_count"] == 1
    assert summary["blank_source_lane_count"] == summary["blank_source_tier_count"] == 1
    assert summary["fallback_dependent_row_count"] == 0


@pytest.mark.parametrize(
    ("fields", "flags"),
    [
        ({"source_lane": None, "source_tier": "official_primary"}, ["invalid_source_lane"]),
        ({"source_lane": "analytic_tradecraft", "source_tier": False}, ["invalid_source_tier"]),
        ({"source_lane": "analytic_tradecraft"}, ["blank_source_tier"]),
        ({"source_lane": False, "source_tier": None}, ["invalid_source_lane", "invalid_source_tier"]),
    ],
    ids=["null-lane", "false-tier", "missing-tier", "both-falsey"],
)
def test_source_metadata_counts_runtime_fallback_once_per_row(tmp_path: Path, fields: dict[str, object], flags: list[str]) -> None:
    shard = tmp_path / "data" / "research_anchors" / "intelligence-anchors-001-050.jsonl"
    shard.parent.mkdir(parents=True)
    row = {"key": "fixture", "domain": "analytic_tradecraft", "source_type": "official_primary", **fields}
    shard.write_text(json.dumps(row) + "\n", encoding="utf-8")

    report = collect_source_metadata(tmp_path)

    assert not report.ok
    assert report.payload["issue_rows"][0]["flags"] == flags
    assert report.payload["summary"]["fallback_dependent_row_count"] == 1


def test_source_metadata_reports_every_occurrence_of_each_duplicate_key(tmp_path: Path) -> None:
    data_dir = tmp_path / "data" / "research_anchors"
    data_dir.mkdir(parents=True)
    first, second, support = ("intelligence-anchors-001-050.jsonl", "intelligence-anchors-051-100.jsonl", "source-quality-anchors.jsonl")
    for filename, keys in ((first, ("shared", "another", "unique")), (second, ("another", "shared")), (support, ("shared",))):
        fields = {"source_lane": "source_quality_spine", "source_tier": "source_quality_anchor"} if filename == support else {"source_lane": "analytic_tradecraft", "source_tier": "official_primary"}
        (data_dir / filename).write_text("".join(json.dumps({"key": key, **fields}) + "\n" for key in keys), encoding="utf-8")

    report = collect_source_metadata(tmp_path)

    assert not report.ok
    expected = [(first, 1, "shared"), (first, 2, "another"), (second, 1, "another"), (second, 2, "shared"), (support, 1, "shared")]
    assert [(row["path"], row["line"], row["key"], row["flags"]) for row in report.payload["issue_rows"]] == [
        (f"data/research_anchors/{filename}", line, key, ["duplicate_key"]) for filename, line, key in expected
    ]
    assert report.payload["issue_row_count"] == report.payload["summary"]["duplicate_key_count"] == 5
    assert report.payload["summary"]["metadata_records"] == 6
    markdown = render_source_metadata_markdown(report)
    assert "| Rows with duplicate citation keys | 5 |" in markdown
    for filename, line, key in expected:
        assert f"| data/research_anchors/{filename} | {line} | {key} | duplicate_key |" in markdown


@pytest.mark.parametrize("blank_shard", [False, True])
def test_source_metadata_fails_closed_for_empty_registry(tmp_path: Path, blank_shard: bool) -> None:
    if blank_shard:
        shard = tmp_path / "data" / "research_anchors" / "intelligence-anchors-001-050.jsonl"
        shard.parent.mkdir(parents=True)
        shard.write_text("\n \t\n", encoding="utf-8")

    report = collect_source_metadata(tmp_path)

    assert not report.ok
    assert report.payload["summary"]["metadata_records"] == 0
    assert report.payload["issue_rows"] == []
    markdown = render_source_metadata_markdown(report)
    assert "| OK | false |" in markdown
    assert "| Metadata records | 0 |" in markdown


def test_source_metadata_figure_rows_expose_manifest_gate() -> None:
    rows = source_metadata_figure_rows(PROJECT_ROOT)
    flat = " ".join(cell for _, cells in rows for cell in cells)

    assert "source_metadata_ok" in flat
    assert "119 legacy blanks closed" not in flat
    assert "109 legacy blanks closed" in flat
    assert "10 rows" in flat


def test_audit_source_metadata_script_writes_json_contract(audit_project: Path) -> None:
    reports = audit_project / "output" / "reports"
    json_path = reports / "source_metadata.json"
    md_path = reports / "source_metadata.md"
    json_path.unlink(missing_ok=True)
    md_path.unlink(missing_ok=True)

    result = subprocess.run(
        [sys.executable, str(audit_project / "scripts" / "audit_source_metadata.py"), "--format", "json", "--write"], cwd=audit_project, check=False, capture_output=True, text=True, timeout=180
    )
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["summary"]["fallback_dependent_row_count"] == 0
    assert payload["summary"]["source_quality_anchor_count"] == 10
    assert payload["summary"]["intelligence_anchor_count"] == 462
    assert json_path.is_file()
    assert md_path.is_file()
