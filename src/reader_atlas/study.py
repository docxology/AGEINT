"""Read only learner outcomes, vocabulary and rubric rows from the maintained Markdown."""

from __future__ import annotations

from collections.abc import Callable
from itertools import groupby
from pathlib import PurePosixPath
import re

from safety_contract import text_is_operational

_PHASES = (
    ("00-overview", "overview", "Overview"),
    ("01-practice-studio", "practice", "Practice studio"),
    ("02-evidence-contract", "evidence", "Evidence contract"),
    ("03-governance-boundary", "governance", "Governance boundary"),
    ("04-assessment-route", "assessment", "Assessment route"),
)


def chapter_phases(files: list[str], link: Callable[[str], str]) -> list[dict]:
    """Use explicit ordinal suffixes to keep long studios in reading order."""
    grouped = groupby(files, key=lambda name: re.sub(r"-\d+$", "", PurePosixPath(name).stem))
    result = []
    for (base, key, title), (prefix, items) in zip(_PHASES, grouped, strict=True):
        names = list(items)
        expected = [base] if len(names) == 1 else [f"{base}-{n:02}" for n in range(1, len(names) + 1)]
        if prefix != base or [PurePosixPath(name).stem for name in names] != expected:
            raise ValueError(f"unexpected page sequence for {title}")
        pages = [{"title": title if len(names) == 1 else f"{title} {n} of {len(names)}", "href": link(name)} for n, name in enumerate(names, 1)]
        result.append({"id": key, "title": title, "pages": pages})
    return result


def plain_text(value: str) -> str:
    text = " ".join(value.replace("**", "").replace("`", "").split())
    if not text or text_is_operational(text):
        raise ValueError("missing or unsafe study text")
    return text


def _section(text: str, title: str) -> list[str]:
    """Find the requested heading, stopping before the next Markdown heading."""
    lines = text.splitlines()
    heading = re.compile(r"^#{2,4} .*?\b" + re.escape(title) + ":", re.IGNORECASE)
    for index, line in enumerate(lines):
        if heading.match(line):
            start = index + 1
            stop = next((n for n in range(start, len(lines)) if lines[n].startswith("#")), len(lines))
            return lines[start:stop]
    raise ValueError(f"missing {title} heading")


def _rows(lines: list[str], headers: tuple[str, str]) -> list[tuple[str, str]]:
    cells = [tuple(plain_text(field) for field in line[1:-1].split("|")) for line in lines if line.startswith("| ") and line.endswith("|")]
    if len(cells) < 2 or cells[0] != headers or any(len(row) != 2 for row in cells):
        raise ValueError("missing or malformed study table")
    return [(term, definition) for term, definition in cells[1:]]


def learning_aids(overview: str) -> tuple[list[str], list[dict]]:
    outcomes = [plain_text(line[2:]) for line in _section(overview, "learning outcomes") if line.startswith("- ")]
    if not outcomes:
        raise ValueError("no learning outcomes")
    rows = _rows(_section(overview, "core vocabulary"), ("Term", "Working definition"))
    # The final rows can be clipped topic prompts with keywords rather than definitions.
    vocabulary = [{"term": term, "definition": definition} for term, definition in rows if not definition.startswith("Key terms:")]
    if not vocabulary:
        raise ValueError("no defined vocabulary")
    return outcomes, vocabulary


def mastery_rubric(reference: str) -> list[dict]:
    rows = _rows(_section(reference, "Competency and mastery rubric"), ("Competency", "Evidence of mastery"))
    return [{"title": title, "evidence": evidence} for title, evidence in rows]
