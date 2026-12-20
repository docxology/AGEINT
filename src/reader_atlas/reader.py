"""Project the bound, generated reader onto local navigation and study aids."""

from __future__ import annotations

import hashlib
from html.parser import HTMLParser
from itertools import groupby
import json
from pathlib import Path
import re
from typing import Any

import yaml

from _publication_manifest import _web_page
from intelligence_content import INTELLIGENCE_PROFILES, PRACTICE_LENSES
from intelligence_content.source_grounding import safe_source_title
from safety_contract import text_is_operational

from .evidence import EvidenceIndex
from .study import chapter_phases, learning_aids, mastery_rubric, plain_text

READER = "../output/web/index.html"
_ROUTE_LABELS = (
    ("paths", "Reader paths", "reader-paths"),
    ("glossary", "Glossary and index", "consolidated-glossary-and-index"),
    ("sources", "Source map", "source-lane-map"),
    ("capstone", "Capstone workflow", "capstone-workflow"),
    ("assessment", "Assessment integrity", "assessment-integrity-protocol"),
    ("support", "Learner support", "learner-support-and-accommodation-plan"),
    ("instructor", "Instructor question bank", "instructor-question-bank"),
    ("rubric", "Method and assurance", "method-assurance-reference"),
    ("workbook", "Source verification workbook", "appendix-source-verification-and-claim-ledger-workbook"),
    ("review", "Instructor review pack", "appendix-instructor-capstone-rubric-and-red-team-review-pack"),
)
_PROFILES = {row.identifier: row.title for row in INTELLIGENCE_PROFILES}
_LENSES = {row.identifier: row.title for row in PRACTICE_LENSES}
_HEADING = re.compile(r"^#+ (.+?)(?: \{(?:#(sec:[\w-]+)|\.unnumbered)\})?$", re.MULTILINE)


class _Targets(HTMLParser):
    """Read actual HTML targets, ignoring references, comments and script bodies."""

    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for key, value in attrs:
            if key == "id" and value:
                if value in self.ids:
                    raise ValueError(f"duplicate reader anchor {value}")
                self.ids.add(value)


class ReaderPages:
    """Resolve only existing local reader pages, including split and nested sections."""

    def __init__(self, output: Path) -> None:
        self.output = output
        web = output / "web"
        targets = _Targets()
        targets.feed((web / "index.html").read_text(encoding="utf-8"))
        targets.close()
        self.targets = targets.ids
        self.manuscript = output / "manuscript"
        self.files = {p.relative_to(self.manuscript).as_posix() for p in self.manuscript.rglob("*.md") if p.name not in {"AGENTS.md", "README.md", "preamble.md"}}
        self.html = {p.relative_to(output) for p in web.glob("*.html") if p.name != "index.html"}

    def anchor(self, label: str) -> str:
        if not re.fullmatch(r"[\w:-]+", label, re.ASCII) or label not in self.targets:
            raise ValueError(f"missing reader anchor {label}")
        return f"{READER}#{label}"

    def _page(self, name: str) -> Path:
        if name not in self.files:
            raise ValueError(f"unknown manuscript section {name}")
        page = _web_page(Path("manuscript") / name)
        if page not in self.html:
            raise ValueError(f"missing web page for {name}")
        return page

    def link(self, name: str) -> str:
        return "../output/" + self._page(name).as_posix()

    def rendered(self, name: str) -> str:
        return (self.output / self._page(name)).read_text(encoding="utf-8")

    def text(self, name: str) -> str:
        self.link(name)
        return (self.manuscript / name).read_text(encoding="utf-8")


def guide_title(key: str, title: str) -> str:
    """Retain citation identity without exposing suppressed source wording."""
    return safe_source_title(title) or f"Guide reference {key}"


def _guide(rows: list[dict], reader: ReaderPages) -> dict[int, dict]:
    result = {}
    for row in rows:
        number, key = row["number"], row["key"]
        if type(number) is not int or number in result or key != f"ageint{number:03d}":
            raise ValueError("invalid or repeated guide reference")
        result[number] = {"id": key, "title": guide_title(key, row["title"]), "href": reader.anchor("ref-" + key)}
    return result


def _figures(output: Path, reader: ReaderPages, contexts: dict[str, str]) -> list[dict]:
    inventory = json.loads((output / "figures" / "figure_registry.json").read_text(encoding="utf-8"))
    figures = []
    for row in inventory["figures"]:
        src = row["output_path"]
        if not re.fullmatch(r"output/figures/(?:[\w-]+/)*[\w-]+\.png", src, re.ASCII):
            raise ValueError("invalid local figure path")
        image = output.parent / src
        if not image.is_file() or hashlib.sha256(image.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("figure does not match its registry")
        context = contexts.get(row["section_label"])
        if not context:
            raise ValueError("unresolved figure context")
        figures.append(
            {
                "id": row["label"],
                "title": plain_text(row["title"]),
                "kind": row["kind"],
                "src": "../" + src,
                "href": reader.anchor(row["label"]),
                "alt": plain_text(row["alt_text"]),
                "caption": plain_text(row["caption"]),
                "context": context,
                "limit": plain_text(row["interpretation_limit"]),
            }
        )
    if not figures or len({f["id"] for f in figures}) != len(figures):
        raise ValueError("empty or duplicate figure inventory")
    return figures


def _chapter(reader: ReaderPages, part_id: int, chapter: dict, files: list[str], sources: dict[int, dict]) -> dict:
    phases = chapter_phases(files, reader.link)
    overview = reader.text(files[0])
    title, label = _heading(overview)
    if title != chapter["title"] or not label.startswith("sec:chapter-"):
        raise ValueError("chapter and manuscript disagree")
    outcomes, vocabulary = learning_aids(overview)
    return {
        "id": chapter["number"],
        "part": part_id,
        "title": title,
        "href": reader.anchor(label),
        "profile": _PROFILES[chapter["content_profile"]],
        "lens": _LENSES[chapter["practice_lens"]],
        "phases": phases,
        "outcomes": outcomes,
        "vocabulary": vocabulary,
        "figures": list(dict.fromkeys(re.findall(r"@(fig:[\w-]+)", overview))),
        "sources": [sources[number]["id"] for number in chapter["citations"]],
    }


def _heading(text: str) -> tuple[str, str]:
    match = _HEADING.search(text)
    if not match:
        raise ValueError("missing reader heading")
    # A split bibliography page retains the label before its continuation marker.
    title = re.sub(r" \{#sec:[\w-]+\}", "", match[1])
    return plain_text(title), match[2] or ""


def _unit_title(title: str) -> str:
    # Retain parenthesized abbreviations, including those not yet in the syllabus.
    def word(match: re.Match) -> str:
        if match[0] == "AGEINT" or match[0].startswith("("):
            return match[0]
        if match.start() and match[0] in {"AND", "OF", "IN", "FOR", "THE"}:
            return match[0].lower()
        return match[0].capitalize()

    return re.sub(r"\([A-Z]+\)|[A-Z]+", word, title)


def project_reader(output: Path) -> dict[str, Any]:
    """Collect study content without claiming freshness or publication approval."""
    reader = ReaderPages(output)
    outline = json.loads((output / "data" / "curriculum_outline.json").read_text(encoding="utf-8"))
    config = yaml.safe_load((reader.manuscript / "config.yaml").read_text(encoding="utf-8"))
    sources = _guide(outline["references"], reader)
    evidence = EvidenceIndex(reader, {record["id"] for record in sources.values()})
    pages: list[dict] = []
    contexts: dict[str, str] = {}

    def add_page(name: str, group: str) -> dict:
        title, label = _heading(reader.text(name))
        if group == "Part":
            title = _unit_title(title)
        if label:
            contexts[label] = title
        page = {"title": title, "group": group, "href": reader.link(name)}
        pages.append(page)
        return page

    for row in config["front_matter"]["files"]:
        add_page(row["file"], "Orientation")
    parts, modules = [], []
    for part, unit in zip(outline["parts"], config["units"], strict=True):
        prefix = unit["directory"] + "/"
        intro = add_page(prefix + "unit_intro.md", "Part")
        if intro["title"] != _unit_title(part["title"]):
            raise ValueError("part and manuscript disagree")
        parts.append({"id": part["number"], "roman": part["roman"], "title": intro["title"], "href": intro["href"]})
        files = (prefix + entry["file"] for entry in unit["chapters"])
        groups = groupby(files, key=lambda name: name.rsplit("/", 1)[0])
        for chapter, (_, pieces) in zip(part["chapters"], groups, strict=True):
            names = list(pieces)
            module = _chapter(reader, part["number"], chapter, names, sources)
            evidence.add_module(module, names)
            modules.append(module)
            contexts[module["href"].split("#")[1]] = module["title"]
            for phase in module["phases"]:
                for page in phase["pages"]:
                    pages.append({"title": module["title"] + " – " + page["title"], "group": "Module", "href": page["href"]})
    for row in config["appendices"]["reference"]:
        name = row["file"]
        add_page(name if name == "references.md" else "appendices/" + name, "References" if name == "references.md" or "/" in name else "Appendix")
    if len(pages) != len(reader.files) or len(pages) != len(reader.html) or len({p["href"] for p in pages}) != len(pages):
        raise ValueError("unexpected or repeated reader page")
    for key, items in (("parts", parts), ("chapters", modules), ("references", list(sources.values()))):
        if len(items) != outline["stats"][key] or len({item["id"] for item in items}) != len(items):
            raise ValueError(f"inconsistent or repeated {key}")
    if any(type(item["id"]) is not int or item["id"] < 1 for item in parts + modules):
        raise ValueError("invalid course number")
    figures = _figures(output, reader, contexts)
    if {label for module in modules for label in module["figures"]} - {f["id"] for f in figures}:
        raise ValueError("unknown module figure")
    routes = [{"id": key, "title": title, "href": reader.anchor("sec:" + label)} for key, title, label in _ROUTE_LABELS]
    rubric = mastery_rubric(reader.text("method-assurance-reference.md"))
    result = {"anchors": list(evidence.anchors.values()), "parts": parts, "modules": modules, "figures": figures, "sources": list(sources.values()), "routes": routes, "rubric": rubric, "pages": pages}
    if text_is_operational(json.dumps(result, ensure_ascii=False)):
        raise ValueError("unsafe reader text")
    return result
