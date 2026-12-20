"""Crosswalk authored module citations to the released bibliography and local research records."""

from __future__ import annotations

from datetime import date
from html.parser import HTMLParser
from pathlib import Path
import re
from typing import TYPE_CHECKING

from _jsonl import read_jsonl
from intelligence_content.source_grounding import safe_source_title
from markdown_refs import iter_citation_keys
from rendered_reference_audit import _markdown_fence, load_bib_keys
from source_refresh_due import CADENCE_DAYS

if TYPE_CHECKING:
    from .reader import ReaderPages


class _RenderedCitations(HTMLParser):
    """Read Pandoc citation spans, excluding comments and scripts."""

    def __init__(self) -> None:
        super().__init__()
        self.keys: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        fields = dict(attrs)
        if tag == "span" and "citation" in (fields.get("class") or "").split():
            self.keys.extend((fields.get("data-cites") or "").split())


def page_citations(markdown: str, html: str) -> list[str]:
    """Cross-check every occurrence before deduplicating in reading order."""
    prose = []
    fence = ""
    for line in markdown.splitlines():
        before = fence
        fence = _markdown_fence(line.strip(), fence)
        if not before and not fence:
            prose.append(line)
    keys = list(iter_citation_keys("\n".join(prose)))
    rendered = _RenderedCitations()
    rendered.feed(html)
    rendered.close()
    if keys != rendered.keys:
        raise ValueError("manuscript and reader citation mismatch")
    return list(dict.fromkeys(keys))


def load_anchors(directory: Path, guide: set[str]) -> dict[str, tuple[str, dict]]:
    """Keep curated and support shards separate from the numbered guide."""
    records = {}
    for path in sorted(directory.glob("*.jsonl")):
        if path.name == "source-quality-anchors.jsonl":
            kind = "quality"
        elif path.name.startswith("intelligence-anchors-"):
            kind = "research"
        else:
            continue
        if directory.is_symlink() or path.is_symlink():
            raise ValueError("linked research anchor shard")
        for row in read_jsonl(path):
            key = row.get("key") if isinstance(row, dict) else None
            if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", key) or key in records or key in guide:
                raise ValueError(f"invalid or repeated anchor key in {path.name}")
            records[key] = (kind, row)
    return records


def anchor_metadata(row: dict, kind: str) -> dict[str, str]:
    """Publish only the learner-facing subset. Dates describe the authored record."""
    key = row["key"]
    tokens = {"lane": row.get("source_lane"), "tier": row.get("source_tier"), "type": row.get("source_type"), "pack": row.get("source_pack", "")}
    required = [value for name, value in tokens.items() if name != "pack" or value != ""]
    if any(not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", value) for value in required):
        raise ValueError(f"invalid metadata for {key}")
    if kind == "quality" and (tokens["lane"], tokens["tier"]) != ("source_quality_spine", "source_quality_anchor"):
        raise ValueError(f"invalid source quality metadata for {key}")
    year, checked, cadence = str(row.get("year", "")), row.get("checked_as_of"), row.get("refresh_cadence")
    if not re.fullmatch(r"[0-9]{4}", year) or not isinstance(checked, str) or date.fromisoformat(checked).isoformat() != checked or cadence not in CADENCE_DAYS:
        raise ValueError(f"invalid chronology for {key}")
    title = safe_source_title(row["title"])
    if not title or re.search(r"://|\bwww\.", title, re.IGNORECASE):
        title = f"Source reference {key}"
    return {"id": key, "title": title, "kind": kind, **tokens, "year": year, "checkedAsOf": checked, "cadence": cadence}


class EvidenceIndex:
    """Build the cited subset, keeping curriculum spines untouched."""

    def __init__(self, reader: ReaderPages, guide: set[str]) -> None:
        self.reader = reader
        self.guide = guide
        self.bibliography = load_bib_keys(reader.output)
        self.records = load_anchors(reader.output.parent / "data" / "research_anchors", guide)
        self.anchors: dict[str, dict] = {}

    def _index(self, row: dict, keys: list[str]) -> None:
        ordered = list(dict.fromkeys(keys))
        row["guideCitations"] = [key for key in ordered if key in self.guide]
        row["anchors"] = [key for key in ordered if key not in self.guide]

    def add_module(self, module: dict, names: list[str]) -> None:
        pages = (page for phase in module["phases"] for page in phase["pages"])
        for page, name in zip(pages, names, strict=True):
            keys = page_citations(self.reader.text(name), self.reader.rendered(name))
            for key in keys:
                if key not in self.bibliography or (key not in self.guide and key not in self.records):
                    raise ValueError(f"unresolved citation in {name}")
                if key not in self.guide and key not in self.anchors:
                    kind, record = self.records[key]
                    self.anchors[key] = {**anchor_metadata(record, kind), "href": self.reader.anchor("ref-" + key)}
            page["citations"] = keys
        module_keys = []
        for phase in module["phases"]:
            phase_keys = [key for page in phase["pages"] for key in page["citations"]]
            self._index(phase, phase_keys)
            module_keys.extend(phase_keys)
        self._index(module, module_keys)
