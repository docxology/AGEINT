"""Reader-facing cover, abstract, and TOC contracts."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from shutil import copy2
from textwrap import indent

from PIL import Image, PngImagePlugin
import pytest
import yaml

from curriculum import load_curriculum
from figures._03l_cover_art import COVER_BOUNDARY_TERMS, COVER_DOMAIN_LABELS, COVER_FOREGROUND_REGIONS, COVER_MIN_FONT_SIZE
from figures._03q_frontmatter_transit import render_evidence_transit_map
from manuscript_quality.inventory_helpers import manuscript_dir
from manuscript_manifest._05_part import _write_generated_config
from manuscript_manifest._heading_titles import chapter_detail_titles, chapter_scaffold_titles

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'-]*", text))


def _boxes_overlap(first: tuple[int, int, int, int], second: tuple[int, int, int, int]) -> bool:
    return not (first[2] <= second[0] or second[2] <= first[0] or first[3] <= second[1] or second[3] <= first[1])


def test_cover_layout_contract_expands_int_domains_without_foreground_overlap() -> None:
    assert COVER_MIN_FONT_SIZE >= 24
    assert COVER_DOMAIN_LABELS == ("HUMINT", "SIGINT", "OSINT", "GEOINT/IMINT", "FININT", "CYBINT/CTI", "TECHINT/MASINT", "CI", "COGSEC", "ALL-SOURCE FUSION")
    assert COVER_BOUNDARY_TERMS == ("DEFENSIVE", "EDUCATIONAL", "ACCOUNTABLE", "SYNTHETIC", "EVIDENCE-BOUNDED")

    region_names = [name for name, _ in COVER_FOREGROUND_REGIONS]
    assert len(region_names) == len(set(region_names))
    for name, box in COVER_FOREGROUND_REGIONS:
        x0, y0, x1, y1 = box
        assert 80 <= x0 < x1 <= 2320, name
        assert 80 <= y0 < y1 <= 2320, name

    overlaps: list[str] = []
    for index, (first_name, first_box) in enumerate(COVER_FOREGROUND_REGIONS):
        for second_name, second_box in COVER_FOREGROUND_REGIONS[index + 1 :]:
            if _boxes_overlap(first_box, second_box):
                overlaps.append(f"{first_name} overlaps {second_name}")
    assert overlaps == []


def test_cover_art_is_generated_non_numbered_and_configured(built_output: Path) -> None:
    cover = built_output / "figures" / "cover" / "ageint-cover-synthesis.png"
    metadata_path = cover.with_suffix(".json")
    config_path = manuscript_dir(built_output) / "config.yaml"
    registry_path = built_output / "figures" / "figure_registry.json"

    assert cover.is_file()
    assert metadata_path.is_file()
    with Image.open(cover) as image:
        assert isinstance(image, PngImagePlugin.PngImageFile)
        width, height = image.size
        png_text = dict(image.text)
    with Image.open(cover) as image:
        image.verify()
    assert width >= 1800
    assert height >= 1800
    assert max(width / height, height / width) <= 1.15

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["kind"] == "cover_art"
    assert metadata["non_numbered"] is True
    assert "placeholder" not in json.dumps(metadata).lower()
    assert metadata["output_path"] == "output/figures/cover/ageint-cover-synthesis.png"
    assert metadata["domain_labels"] == list(COVER_DOMAIN_LABELS)
    assert metadata["boundary_terms"] == list(COVER_BOUNDARY_TERMS)
    assert metadata["minimum_font_size"] == COVER_MIN_FONT_SIZE
    assert png_text["AGEINT.DomainLabels"] == "|".join(COVER_DOMAIN_LABELS)
    assert png_text["AGEINT.BoundaryTerms"] == "|".join(COVER_BOUNDARY_TERMS)
    assert "AUTHORIZED" not in png_text["AGEINT.BoundaryTerms"]
    assert "NON-OPERATIONAL" not in png_text["AGEINT.BoundaryTerms"]
    assert "conceptual domain map" in metadata["description"]
    assert "performance or completeness claim" in metadata["description"]

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert config["book"]["cover"]["image"] == "../figures/cover/ageint-cover-synthesis.png"
    assert config["book"]["title"] == config["paper"]["title"]
    assert config["book"]["subtitle"] == config["paper"]["subtitle"]

    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    registry_payload = json.dumps(registry)
    assert "output/figures/cover/ageint-cover-synthesis.png" not in registry_payload
    assert "fig:ageint-cover-synthesis" not in registry_payload


def test_page_two_visual_is_generated_non_numbered_and_configured(built_output: Path) -> None:
    visual = built_output / "figures" / "frontmatter" / "ageint-evidence-transit-map.png"
    metadata_path = visual.with_suffix(".json")
    config_path = manuscript_dir(built_output) / "config.yaml"
    registry_path = built_output / "figures" / "figure_registry.json"

    assert visual.is_file()
    assert metadata_path.is_file()
    with Image.open(visual) as image:
        assert isinstance(image, PngImagePlugin.PngImageFile)
        width, height = image.size
        png_text = dict(image.text)
    with Image.open(visual) as image:
        image.verify()
    assert width >= 1800
    assert height >= 1800
    assert max(width / height, height / width) <= 1.15
    assert png_text["AGEINT.Kind"] == "front_matter_visual"
    assert png_text["AGEINT.NonNumbered"] == "true"

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["kind"] == "front_matter_visual"
    assert metadata["non_numbered"] is True
    assert metadata["output_path"] == "output/figures/frontmatter/ageint-evidence-transit-map.png"
    assert metadata["provenance"]["telemetry"]["outputs"]["generated_markdown_files"] > 0
    assert metadata["provenance"]["telemetry"]["outputs"]["registered_figures"] > 0
    assert "page_count" not in json.dumps(metadata)
    assert "link_count" not in json.dumps(metadata)

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    visual_config = config["front_matter"]["page_two_visual"]
    assert visual_config["image"] == "../figures/frontmatter/ageint-evidence-transit-map.png"
    assert "artifact telemetry only" in visual_config["caption"]

    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    registry_payload = json.dumps(registry)
    assert "output/figures/frontmatter/ageint-evidence-transit-map.png" not in registry_payload
    assert "fig:ageint-evidence-transit-map" not in registry_payload


@pytest.mark.parametrize(
    ("days_after_check", "invalid_field", "expected_ok"),
    [
        pytest.param(0, None, (True, True, True), id="clean"),
        pytest.param(730, None, (True, False, True), id="refresh-due"),
        pytest.param(0, "source_tier", (False, True, True), id="support-tier-mismatch"),
        pytest.param(0, "source_pack", (True, True, False), id="agency-pack-mismatch"),
    ],
)
def test_page_two_transit_map_records_actual_verdicts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    days_after_check: int,
    invalid_field: str | None,
    expected_ok: tuple[bool, bool, bool],
) -> None:
    checked_at = datetime(2026, 11, 23, tzinfo=timezone.utc)
    as_of = checked_at + timedelta(days=days_after_check)
    monkeypatch.setenv("SOURCE_DATE_EPOCH", str(int(as_of.timestamp())))

    data = PROJECT_ROOT / "data"
    scratch_data = tmp_path / "data"
    scratch_anchors = scratch_data / "research_anchors"
    scratch_anchors.mkdir(parents=True)
    for filename in ("agency_source_packs.yaml", "research_source_packs.yaml"):
        copy2(data / filename, scratch_data / filename)
    for shard in (data / "research_anchors").glob("*.jsonl"):
        rows = [json.loads(line) for line in shard.read_text(encoding="utf-8").splitlines() if line.strip()]
        for row in rows:
            row["checked_as_of"] = checked_at.date().isoformat()
        if invalid_field == "source_tier" and shard.name == "source-quality-anchors.jsonl":
            rows[0]["source_tier"] = "official_primary"
        if invalid_field == "source_pack" and shard.name == "intelligence-anchors-249-304.jsonl":
            rows[0]["source_pack"] = "unsupported-pack"
        (scratch_anchors / shard.name).write_text("".join(f"{json.dumps(row)}\n" for row in rows), encoding="utf-8")

    curriculum = load_curriculum(data / "curriculum")
    visual = render_evidence_transit_map(tmp_path, curriculum, figure_count=7, generated_markdown_files=11)
    provenance = json.loads(visual.with_suffix(".json").read_text(encoding="utf-8"))["provenance"]
    with Image.open(visual) as image:
        assert isinstance(image, PngImagePlugin.PngImageFile)
        assert json.loads(image.text["AGEINT.Provenance"]) == provenance
    telemetry = provenance["telemetry"]

    for key, ok in zip(("source_metadata", "source_freshness", "agency_source_routing"), expected_ok, strict=True):
        assert telemetry[key]["ok"] is ok
        assert telemetry[key]["status"] == ("pass" if ok else "fail")
    freshness = telemetry["source_freshness"]
    assert freshness["as_of"] == as_of.date().isoformat()
    assert freshness["rows"] == telemetry["source_metadata"]["records"]
    if days_after_check:
        assert 0 < freshness["due_or_stale"] == freshness["issue_rows"]
    else:
        assert freshness["due_or_stale"] == freshness["issue_rows"] == 0
    if invalid_field == "source_tier":
        assert telemetry["source_metadata"]["blank_tiers"] == 0
        assert telemetry["source_metadata"]["issue_rows"] == 1
    if invalid_field == "source_pack":
        agency = telemetry["agency_source_routing"]
        assert agency["unrouted"] == agency["missing_metadata"] == 0
        assert agency["issue_rows"] == 1
    assert telemetry["outputs"] == {"registered_figures": 7, "generated_markdown_files": 11, "status": "count"}


@pytest.mark.parametrize(
    ("source_front_matter", "expected_options"),
    [
        pytest.param("front_matter: {files: [{file: source.md}], include_front_matter: false}\n", {}, id="ordering-only"),
        pytest.param("front_matter: {}\n", {}, id="empty-mapping"),
        pytest.param(
            '"front_matter":\n'
            "  files:\n"
            "    - file: source.md\n"
            "  include_front_matter: false\n"
            "  page_two_visual: {image: ../figures/visual.png, title: Evidence Map}\n"
            "  show_notes: false\n",
            {"page_two_visual": {"image": "../figures/visual.png", "title": "Evidence Map"}, "show_notes": False},
            id="quoted-key-with-options",
        ),
    ],
)
def test_generated_config_replaces_source_front_matter(
    tmp_path: Path, source_front_matter: str, expected_options: dict[str, object]
) -> None:
    source_dir = tmp_path / "docs" / "manuscript"
    source_dir.mkdir(parents=True)
    (source_dir / "config.yaml").write_text(
        "book: {title: Sample book}\n" + source_front_matter + "metadata: {front_matter: nested value}\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "output" / "manuscript"
    out_dir.mkdir(parents=True)

    _write_generated_config(
        tmp_path,
        out_dir,
        ["abstract.md", "orientation/00-overview.md"],
        [{"id": "sample-unit", "directory": "parts/sample-unit", "chapters": ["chapter.md"]}],
        ["appendices/reference.md"],
    )

    generated_text = (out_dir / "config.yaml").read_text(encoding="utf-8")
    document = yaml.compose(generated_text)
    assert isinstance(document, yaml.MappingNode)
    keys = [key.value for key, _ in document.value]
    assert keys.count("front_matter") == 1

    config = yaml.safe_load(generated_text)
    assert config["front_matter"] == {
        **expected_options,
        "include_front_matter": True,
        "files": [{"file": "abstract.md"}, {"file": "orientation/00-overview.md"}],
    }
    assert config["book"] == {"title": "Sample book"}
    assert config["metadata"] == {"front_matter": "nested value"}
    assert config["units"] == [{"id": "sample-unit", "directory": "parts/sample-unit", "chapters": [{"file": "chapter.md"}]}]
    assert config["appendices"] == {"include_reference": True, "reference": [{"file": "appendices/reference.md"}]}


@pytest.mark.parametrize("merged", [False, True], ids=["explicit", "merged"])
def test_generated_config_preserves_aliases_when_replacing_front_matter(tmp_path: Path, merged: bool) -> None:
    source_dir = tmp_path / "docs" / "manuscript"
    source_dir.mkdir(parents=True)
    source_front_matter = (
        "front_matter:\n"
        "  include_front_matter: false\n"
        "  files: [{file: source.md}]\n"
        "  page_two_visual: &visual {image: ../figures/visual.png}\n"
        "  alternate_visual: *visual\n"
        "  cover_details: *id001\n"
    )
    if merged:
        source_front_matter = "<<:\n" + indent(source_front_matter, "  ")
    (source_dir / "config.yaml").write_text(
        "book: &id001 {title: Sample book}\npaper: *id001\n" + source_front_matter,
        encoding="utf-8",
    )

    _write_generated_config(tmp_path, tmp_path, ["abstract.md"], [], [])

    config = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert config["book"] == {"title": "Sample book"}
    assert config["paper"] is config["book"]
    front_matter = config["front_matter"]
    assert front_matter == {
        "include_front_matter": True,
        "files": [{"file": "abstract.md"}],
        "page_two_visual": {"image": "../figures/visual.png"},
        "alternate_visual": {"image": "../figures/visual.png"},
        "cover_details": {"title": "Sample book"},
    }
    assert front_matter["alternate_visual"] is front_matter["page_two_visual"]
    assert front_matter["cover_details"] is config["book"]


def test_generated_config_handles_source_with_only_flow_style_front_matter(tmp_path: Path) -> None:
    source_dir = tmp_path / "docs" / "manuscript"
    source_dir.mkdir(parents=True)
    (source_dir / "config.yaml").write_text("{'front_matter': {}}\n", encoding="utf-8")

    _write_generated_config(tmp_path, tmp_path, ["abstract.md"], [], [])

    generated = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert generated["front_matter"] == {"include_front_matter": True, "files": [{"file": "abstract.md"}]}


@pytest.mark.parametrize("invalid_front_matter", ["null", "false", "[]", "not a mapping"])
def test_generated_config_rejects_nonmapping_front_matter(tmp_path: Path, invalid_front_matter: str) -> None:
    source_dir = tmp_path / "docs" / "manuscript"
    source_dir.mkdir(parents=True)
    (source_dir / "config.yaml").write_text(f"front_matter: {invalid_front_matter}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="front_matter must be a mapping"):
        _write_generated_config(tmp_path, tmp_path, [], [], [])


def test_abstract_is_single_substantial_plaintext_section(built_output: Path) -> None:
    abstract = (manuscript_dir(built_output) / "abstract.md").read_text(encoding="utf-8")
    abstract_template = (PROJECT_ROOT / "docs" / "manuscript" / "templates" / "abstract.md").read_text(encoding="utf-8")

    assert "\n## Graphical Abstract" not in abstract
    assert "graphical abstract" not in abstract.lower()
    assert "{{VISUAL_SYNTHESIS}}" not in abstract
    assert "{{SOURCE_QUALITY_SPINE}}" not in abstract_template
    assert "{{INTELLIGENCE_RESEARCH_SPINE}}" not in abstract_template
    assert "This front-matter section" not in abstract
    assert "Artifact path: `abstract.md`" not in abstract
    assert "Course path:" not in abstract
    assert "![" not in abstract
    assert not re.search(r"^##\s+", abstract, flags=re.MULTILINE)

    body = abstract.split("{#sec:abstract}", 1)[1]
    paragraphs = [block for block in re.split(r"\n\s*\n", body.strip()) if block.strip()]
    assert len(paragraphs) == 1
    assert 1_200 <= _word_count(body) <= 1_600
    for phrase in ("Synthetic Analytic Tradecraft", "source keys", "claim calibration", "negative controls", "refresh triggers", "human review", "rollback", "evidence packet", "not a benchmark"):
        assert phrase in body


def test_orientation_order_prioritizes_reader_navigation(built_output: Path) -> None:
    orientation_files = [path.name for path in sorted((manuscript_dir(built_output) / "orientation").glob("*.md"))]

    assert orientation_files[:5] == [
        "00-how-to-use-this-atlas-navigation-path-evidence-checks-and-verifier-handoff-sec-how-to-use-this-atlas.md",
        "01-synthetic-analytic-tradecraft-thesis-synthetic-fixtures-source-discipline-and-reviewable-claims-sec-synthetic-analytic-tradecraft-thesis.md",
        "02-reader-paths-instructor-learner-reviewer-and-maintainer-handoffs-sec-reader-paths.md",
        "03-curriculum-map-parts-modules-and-source-backed-route-choices-sec-curriculum-map.md",
        "04-runtime-inventory-generated-counts-anchors-and-method-appendices-sec-runtime-inventory.md",
    ]


def test_early_orientation_creative_visuals_are_slotted_before_late_inventory(built_output: Path) -> None:
    orientation_dir = manuscript_dir(built_output) / "orientation"
    placements = {
        "00-how-to-use-this-atlas": "fig:ageint-reader-route-compass",
        "01-synthetic-analytic-tradecraft-thesis": "fig:ageint-synthetic-tradecraft-workbench",
        "04-runtime-inventory": "fig:ageint-source-constellation-map",
        "06-analysis-validation-protocol": "fig:ageint-assurance-cockpit",
    }
    orientation_files = sorted(orientation_dir.glob("*.md"))
    joined = "\n\n".join(path.read_text(encoding="utf-8") for path in orientation_files)
    late_inventory = next(orientation_dir.glob("*orientation-figures-and-course-links*.md"))
    late_text = late_inventory.read_text(encoding="utf-8")

    for prefix, label in placements.items():
        fragment = next(path for path in orientation_files if path.name.startswith(prefix))
        text = fragment.read_text(encoding="utf-8")
        figure_definition = f"{{#{label}}}"
        assert figure_definition in text
        assert figure_definition not in late_text
        assert joined.count(figure_definition) == 1
        assert joined.index(figure_definition) < joined.index("## Orientation figures and course links")


def test_repeated_generated_heading_names_are_reader_specific(built_output: Path) -> None:
    text = "\n\n".join(path.read_text(encoding="utf-8") for path in sorted(manuscript_dir(built_output).rglob("*.md")) if path.name not in {"README.md", "AGENTS.md", "preamble.md"})
    retired_headings = ("## Module architecture", "## Evidence and source canon", "## Research-backed synthesis", "## Agentic translation boundary", "## Review checklist", "## Cross-links")
    for heading in retired_headings:
        assert not re.search(rf"^{re.escape(heading)}$", text, flags=re.MULTILINE)

    for heading in (
        "Module architecture and transfer contract",
        "Evidence canon and source spine",
        "Source-backed analytic synthesis",
        "Agentic translation: assist, approve, block",
        "Governance, rights, and assurance",
        "Assessment artifacts and capstone pathway",
        "Refresh, safety, and source maps",
        "Reviewer challenge checklist",
        "Learning-path cross-links",
    ):
        assert not re.search(rf"^## {re.escape(heading)}$", text, flags=re.MULTILINE)
        assert not re.search(rf"^### {re.escape(heading)}$", text, flags=re.MULTILINE)

    chapter_path = manuscript_dir(built_output) / "parts" / "ageint-agentic-intelligence" / "foundations-of-ageint" / "00-overview.md"
    chapter = "\n\n".join(fragment.read_text(encoding="utf-8") for fragment in sorted(chapter_path.parent.glob("*.md")))
    title = "Foundations of AGEINT"
    chapter_h2 = [line.removeprefix("## ").strip() for line in chapter.splitlines() if line.startswith("## ") and not line.startswith("### ")]
    assert len(chapter_h2) == 3
    assert any(heading.endswith(f" frame for {title}: source context, topic focus, and reader task") for heading in chapter_h2)
    assert any(heading.endswith(f" path for {title}: lesson cluster, safe artifact, and review") for heading in chapter_h2)
    assert f"{title} assurance handoff: evidence, governance, refresh, and capstone" in chapter_h2
    for scaffold in chapter_scaffold_titles(title).values():
        assert f"### {scaffold}" in chapter
    for detail in chapter_detail_titles(title).values():
        assert f"### {detail}" in chapter


def test_appendix_toc_headings_are_appendix_specific(built_output: Path) -> None:
    text = "\n\n".join(path.read_text(encoding="utf-8") for path in sorted((manuscript_dir(built_output) / "appendices").rglob("*.md")))
    for bare_heading in (
        "Purpose",
        "Allowed inputs",
        "Excluded actions",
        "Expected artifacts",
        "Safe artifact schema",
        "Input/output contract",
        "Failure cases",
        "Rubric scoring bands",
        "Validation rubric",
    ):
        assert not re.search(rf"^## {re.escape(bare_heading)}$", text, flags=re.MULTILINE)

    assert re.search(r"^### .+ operating purpose$", text, flags=re.MULTILINE)
    assert re.search(r"^### .+ failure cases and required responses$", text, flags=re.MULTILINE)
    assert re.search(r"^## .+ workbook scope: purpose, safety envelope, and reuse decision$", text, flags=re.MULTILINE)
