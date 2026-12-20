"""Exercise the reader projection against real chapter splits and existing local assets."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from reader_atlas import build_atlas
from reader_atlas.catalog import catalog_script, publish_catalog
from reader_atlas.reader import ReaderPages, project_reader
from safety_contract import BLOCKED_OPERATIONAL_PHRASES, text_is_operational


@pytest.fixture(scope="module")
def projection(built_output: Path) -> dict:
    # A manuscript-only CI rebuild intentionally has no matching external render.
    # Test its structure here. The committed-output gate checks the complete binding.
    return project_reader(built_output)


def test_reader_includes_every_module_and_each_page_of_split_practice(projection: dict, built_output: Path) -> None:
    outline = json.loads((built_output / "data" / "curriculum_outline.json").read_text(encoding="utf-8"))
    expected = [(part["number"], chapter["number"], chapter["title"]) for part in outline["parts"] for chapter in part["chapters"]]
    assert [(m["part"], m["id"], m["title"]) for m in projection["modules"]] == expected
    assert len(projection["parts"]) == len(outline["parts"])
    assert len(projection["rubric"]) == 5
    assert projection["rubric"][-1]["title"] == "Safety posture"
    links = set()
    for module in projection["modules"]:
        assert [phase["id"] for phase in module["phases"]] == ["overview", "practice", "evidence", "governance", "assessment"]
        assert module["profile"] and module["lens"] and module["outcomes"] and module["vocabulary"]
        assert all(item["term"] and item["definition"] for item in module["vocabulary"])
        assert "**" not in str(module["outcomes"])
        assert set(module["figures"]) <= {f["id"] for f in projection["figures"]}
        assert set(module["sources"]) <= {r["id"] for r in projection["sources"]}
        for phase in module["phases"]:
            assert phase["pages"]
            for page in phase["pages"]:
                assert page["href"] not in links
                links.add(page["href"])
    for source in (built_output / "manuscript").glob("parts/*/*/*.md"):
        if source.name not in {"README.md", "AGENTS.md"}:
            signature = hashlib.sha256(source.relative_to(built_output / "manuscript").as_posix().encode()).hexdigest()
            assert any(href.endswith(f"~{signature}.html") for href in links)
    assert len(links) == 258
    assert {m["id"]: len(m["phases"][1]["pages"]) for m in projection["modules"] if len(m["phases"][1]["pages"]) > 1} == {32: 3, 33: 2}


def test_local_routes_figures_and_guide_references_are_complete(projection: dict, built_output: Path) -> None:
    assert len(projection["figures"]) == 177
    assert len(projection["sources"]) == 312
    assert len(projection["pages"]) == 330
    assert {r["id"] for r in projection["routes"]} == {"paths", "glossary", "sources", "capstone", "assessment", "support", "instructor", "rubric", "workbook", "review"}
    assert {r["id"] for r in projection["sources"]} == {f"ageint{number:03d}" for number in range(1, 313)}
    for figure in projection["figures"]:
        assert figure["alt"] and figure["context"] and figure["limit"] and figure["caption"]
        assert figure["src"].startswith("../output/figures/")
        assert (built_output.parent / figure["src"][3:]).is_file()
    for key in ("pages", "parts", "modules", "figures", "routes", "sources"):
        for row in projection[key]:
            assert row["href"].startswith("../output/web/")
            assert (built_output.parent / row["href"][3:].partition("#")[0]).is_file()
    assert "raw" not in projection["modules"][0]
    assert not text_is_operational(json.dumps(projection))


def test_unsafe_credit_is_not_published_and_script_cannot_close_itself() -> None:
    from reader_atlas.reader import guide_title

    assert guide_title("ageint001", next(iter(BLOCKED_OPERATIONAL_PHRASES))) == "Guide reference ageint001"
    values = {"label": '</script><img src=x>\u2028\u2029&"'}
    script = catalog_script(values)
    assert script.startswith("window.AGEINT_ATLAS = ") and script.endswith(";\n")
    assert all(text not in script for text in ["<", ">", "&", "\u2028", "\u2029"])
    assert json.loads(script.removeprefix("window.AGEINT_ATLAS = ").removesuffix(";\n")) == values


def test_catalog_check_never_rewrites_drift_or_follows_links(tmp_path: Path) -> None:
    target = tmp_path / "atlas" / "catalog.js"
    with pytest.raises(ValueError, match="missing"):
        publish_catalog(tmp_path, "ok\n", check=True)
    assert not target.parent.exists()
    publish_catalog(tmp_path, "ok\n", check=False)
    publish_catalog(tmp_path, "ok\n", check=True)
    with pytest.raises(ValueError, match="stale"):
        publish_catalog(tmp_path, "changed\n", check=True)
    assert target.read_bytes() == b"ok\n"
    preserved = tmp_path / "retained"
    target.rename(preserved)
    target.symlink_to(preserved)
    with pytest.raises(ValueError, match="link"):
        publish_catalog(tmp_path, "new\n", check=False)
    assert preserved.read_bytes() == b"ok\n"
    outside = tmp_path / "another"
    outside.mkdir()
    (outside / "atlas").symlink_to(target.parent, target_is_directory=True)
    with pytest.raises(ValueError, match="link"):
        publish_catalog(outside, "new\n", check=False)


def test_unbound_reader_never_overwrites_an_existing_catalog(tmp_path: Path) -> None:
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    existing = atlas / "catalog.js"
    existing.write_text("preserved", encoding="utf-8")
    with pytest.raises(ValueError, match="manifest"):
        build_atlas(tmp_path)
    assert existing.read_text(encoding="utf-8") == "preserved"


def test_page_index_rejects_missing_pages_ambiguous_anchors_and_path_escape(tmp_path: Path) -> None:
    web = tmp_path / "web"
    web.mkdir()
    index = web / "index.html"
    index.write_text('<div id="sec:one"></div><div\nid="sec:one"></div>', encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        ReaderPages(tmp_path)
    index.write_text('<script>const x = \'<div id="sec:missing">\';</script><h1 id="sec:one">One</h1>', encoding="utf-8")
    pages = ReaderPages(tmp_path)
    assert pages.anchor("sec:one").endswith("#sec:one")
    with pytest.raises(ValueError, match="missing"):
        pages.anchor("sec:missing")
    for name in ["../escape.md", "/etc/escape.md", "parts/../../escape.md", "missing.md"]:
        with pytest.raises(ValueError):
            pages.link(name)


def test_reader_names_are_clean_and_terms_are_definitions(projection: dict) -> None:
    assert projection["parts"][0]["title"] == "Foundations of Intelligence Tradecraft"
    assert any("AGEINT" in p["title"] for p in projection["parts"])
    assert all("{#" not in page["title"] for page in projection["pages"])
    assert all(not row["definition"].startswith("Key terms:") for module in projection["modules"] for row in module["vocabulary"])


@pytest.mark.parametrize("files", [["00-overview.md", "01-practice-studio-02.md", "01-practice-studio-01.md"], ["00-overview.md"], ["00-overview.md", "02-evidence-contract.md"]])
def test_never_silently_reorder_or_drop_studio_fragments(files: list[str]) -> None:
    from reader_atlas.study import chapter_phases

    with pytest.raises(ValueError):
        chapter_phases(files, str)


def test_unrecognized_reader_prose_is_not_an_implicit_fallback() -> None:
    from reader_atlas.study import learning_aids, mastery_rubric, plain_text

    with pytest.raises(ValueError, match="unsafe"):
        plain_text(next(iter(BLOCKED_OPERATIONAL_PHRASES)))
    with pytest.raises(ValueError, match="missing learning"):
        learning_aids("### Unrelated text")
    with pytest.raises(ValueError, match="no learning"):
        learning_aids("### Module learning outcomes: a heading without items")
    with pytest.raises(ValueError, match="malformed"):
        mastery_rubric("## Competency and mastery rubric: missing table\nUnrelated text")


def test_missing_web_page_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "index.html").write_text("<h1>Reader</h1>", encoding="utf-8")
    (tmp_path / "manuscript").mkdir()
    (tmp_path / "manuscript" / "abstract.md").write_text("# Introduction", encoding="utf-8")
    with pytest.raises(ValueError, match="missing web page"):
        ReaderPages(tmp_path).link("abstract.md")


def test_evidence_matches_every_rendered_module_page_and_keeps_guide_spines(projection: dict, built_output: Path) -> None:
    import re

    anchors = {a["id"] for a in projection["anchors"]}
    guide = {r["id"] for r in projection["sources"]}
    assert not guide & anchors
    outline = json.loads((built_output / "data" / "curriculum_outline.json").read_text(encoding="utf-8"))
    chapters = [chapter for part in outline["parts"] for chapter in part["chapters"]]
    for module, chapter in zip(projection["modules"], chapters, strict=True):
        assert module["sources"] == [f"ageint{number:03d}" for number in chapter["citations"]]
        module_keys = []
        for phase in module["phases"]:
            phase_keys = []
            for page in phase["pages"]:
                section = (built_output.parent / page["href"][3:]).read_text(encoding="utf-8")
                keys = [k for group in re.findall('data-cites="([^"]+)"', section) for k in group.split()]
                assert page["citations"] == list(dict.fromkeys(keys))
                assert set(keys) <= anchors | guide
                phase_keys.extend(keys)
            assert phase["anchors"] == [key for key in dict.fromkeys(phase_keys) if key in anchors]
            assert phase["guideCitations"] == [key for key in dict.fromkeys(phase_keys) if key in guide]
            module_keys.extend(phase_keys)
        assert module["anchors"] == [key for key in dict.fromkeys(module_keys) if key in anchors]
        assert module["guideCitations"] == [key for key in dict.fromkeys(module_keys) if key in guide]
    assert len({key for m in projection["modules"] for key in m["guideCitations"]}) == 301
    assert {key for m in projection["modules"] for key in m["anchors"]} == anchors
    assert sum(len(m["anchors"]) for m in projection["modules"]) == 399


def test_anchor_metadata_includes_only_authored_fields_and_verified_local_targets(projection: dict, built_output: Path) -> None:
    from collections import Counter

    from intelligence_content.source_grounding import safe_source_title

    rows = {}
    for shard in (built_output.parent / "data" / "research_anchors").glob("*.jsonl"):
        for record in map(json.loads, shard.read_text(encoding="utf-8").splitlines()):
            rows[record["key"]] = ("quality" if shard.name == "source-quality-anchors.jsonl" else "research", record)
    assert Counter(a["kind"] for a in projection["anchors"]) == {"research": 80, "quality": 9}
    index = (built_output / "web" / "index.html").read_text(encoding="utf-8")
    for anchor in projection["anchors"]:
        key = anchor["id"]
        kind, row = rows[key]
        assert anchor == {
            "id": key,
            "kind": kind,
            "title": safe_source_title(row["title"]),
            "href": "../output/web/index.html#ref-" + key,
            "lane": row["source_lane"],
            "tier": row["source_tier"],
            "type": row["source_type"],
            "year": str(row["year"]),
            "pack": row.get("source_pack", ""),
            "checkedAsOf": row["checked_as_of"],
            "cadence": row["refresh_cadence"],
        }
        assert f'id="ref-{key}"' in index
        assert "://" not in json.dumps(anchor)
