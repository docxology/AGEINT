"""Check evidence boundaries on short, local manuscript and citation excerpts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from safety_contract import BLOCKED_OPERATIONAL_PHRASES


def test_citations_keep_authored_order_and_ignore_examples_and_nonbibliographic_references() -> None:
    from reader_atlas.evidence import page_citations

    prose = "See [-@example, p. 10; @other] [@example]. [@fig:sample] `[@literal]`\n~~~\n[@literal]\n~~~\n"
    rendered = '<span class="citation" data-cites="example other"></span><span data-cites="example" class="citation"></span>'
    assert page_citations(prose, rendered) == ["example", "other"]
    with pytest.raises(ValueError, match="citation mismatch"):
        page_citations(prose, "<!-- " + rendered + " -->")
    with pytest.raises(ValueError, match="citation mismatch"):
        page_citations(prose, rendered.replace("example other", "example elsewhere"))


def test_reject_missing_ambiguous_or_guide_colliding_research_keys(tmp_path: Path) -> None:
    from reader_atlas.evidence import load_anchors

    shard = tmp_path / "intelligence-anchors-001-002.jsonl"
    record = json.dumps({"key": "guide"})
    for text in (record, record + "\n" + record, "{}"):
        shard.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match="anchor key"):
            load_anchors(tmp_path, {"guide"} if text == record else set())


def test_suppress_withheld_titles_and_reject_untrusted_metadata(built_output: Path) -> None:
    from reader_atlas.evidence import anchor_metadata

    shard = built_output.parent / "data" / "research_anchors" / "source-quality-anchors.jsonl"
    row = json.loads(shard.read_text(encoding="utf-8").splitlines()[0])
    for title in (next(iter(BLOCKED_OPERATIONAL_PHRASES)), "Visit https://example.invalid/"):
        anchor = anchor_metadata({**row, "title": title}, "quality")
        assert anchor["title"] == "Source reference " + row["key"]
    for key, value in (
        ("source_lane", ""),
        ("source_pack", "https://example.invalid/"),
        ("source_tier", "incorrect"),
        ("checked_as_of", "2026-02-30"),
        ("year", "recent"),
        ("refresh_cadence", "sometimes"),
    ):
        with pytest.raises(ValueError):
            anchor_metadata({**row, key: value}, "quality")


def test_sources_must_match_the_local_build_stamp_even_when_the_reader_is_unchanged(tmp_path: Path) -> None:
    from build_pipeline import source_content_digest
    from reader_atlas.catalog import verified_source_digest

    shard = tmp_path / "data" / "research_anchors" / "source-quality-anchors.jsonl"
    shard.parent.mkdir(parents=True)
    shard.write_text('{"key":"example"}\n', encoding="utf-8")
    stamp = tmp_path / "output" / "data" / "build_stamp.json"
    stamp.parent.mkdir(parents=True)
    digest = source_content_digest(tmp_path)
    stamp.write_text(json.dumps({"schema_version": 2, "source_digest": digest, "output_digest": "0" * 64}), encoding="utf-8")
    assert verified_source_digest(tmp_path) == digest
    shard.write_text('{"key":"replacement"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="source inputs"):
        verified_source_digest(tmp_path)


def test_cited_guides_are_separate_from_spines_and_dangling_citations_fail(tmp_path: Path) -> None:
    from _publication_manifest import _web_page
    from reader_atlas.evidence import EvidenceIndex
    from reader_atlas.reader import ReaderPages

    output = tmp_path / "output"
    manuscript = output / "manuscript"
    manuscript.mkdir(parents=True)
    (output / "web").mkdir()
    (output / "web" / "index.html").write_text('<div id="ref-guide"></div>', encoding="utf-8")
    (manuscript / "chapter.md").write_text("[@guide]", encoding="utf-8")
    page = output / _web_page(Path("manuscript/chapter.md"))
    page.write_text('<span class="citation" data-cites="guide"></span>', encoding="utf-8")
    reader = ReaderPages(output)
    module = {"sources": ["uncited"], "phases": [{"pages": [{"href": reader.link("chapter.md")}]}]}
    with pytest.raises(ValueError, match="unresolved"):
        EvidenceIndex(reader, {"guide"}).add_module(module, ["chapter.md"])
    (manuscript / "references-guide.bib").write_text("@misc{guide, title={Example}}", encoding="utf-8")
    with pytest.raises(ValueError, match="unresolved"):
        EvidenceIndex(reader, set()).add_module(module, ["chapter.md"])
    EvidenceIndex(reader, {"uncited", "guide"}).add_module(module, ["chapter.md"])
    assert module["guideCitations"] == ["guide"]
    assert module["sources"] == ["uncited"]
    assert module["anchors"] == []
