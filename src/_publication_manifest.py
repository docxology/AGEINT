"""Read-only binding of AGEINT release files to the external runner's staged manifest."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from typing import Any, NamedTuple

import build_pipeline as build

MANIFEST_PATH = Path("output/reports/artifact_manifest.json")
_PDF = Path("pdf/AGEINT_combined.pdf")
_REQUIRED = {_PDF, Path("pdf/_combined_manuscript.md"), Path("pdf/_combined_manuscript.tex"), Path("figures/figure_registry.json")}
_ENTRY_PATH = re.compile(r"output/(?:[\w-][\w.-]*/)*[\w-][\w.-]*", re.ASCII)
# The template suffix binds a nested section name to its source path.
# Byte integrity is checked separately against the digest in the entry.
_WEB_SECTION = re.compile(r"output/web/[A-Za-z0-9][\w.-]{0,159}~[0-9a-f]{64}\.html", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}")


class _Entry(NamedTuple):
    stage: int
    stage_name: str
    timestamp: datetime
    size: int
    digest: str


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate manifest field")
    return fields


def _release_path(relative: Path) -> bool:
    """Exclude navigation docs, build scratch, and independently refreshed audit reports."""
    tree = relative.parts[0]
    if tree in build._BUILD_OUTPUT_SUFFIXES:
        # A build stamp is local bookkeeping. Obsolete renderer configuration
        # in the external manifest, by contrast, is a stale release entry.
        return relative.suffix in build._BUILD_OUTPUT_SUFFIXES[tree] and relative.name not in build._OUTPUT_DOC_NAMES and relative != build.BUILD_STAMP_PATH
    if tree == "pdf":
        return relative.suffix in {".pdf", ".bib"} or relative.name in {"_combined_manuscript.md", "_combined_manuscript.tex", "_combined_manuscript.bbl"}
    return tree == "web" and (relative.suffix == ".html" or relative.name == "_combined_manuscript.md")


def _release_entries(rows: list[Any]) -> dict[Path, _Entry]:
    # Entries are stage deltas, not a single flat inventory. A later stage can
    # supersede an earlier digest, but two values in one stage are ambiguous.
    latest: dict[Path, _Entry] = {}
    seen: set[tuple[Path, int]] = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("contract_match") is not True:
            raise ValueError("invalid manifest entry")
        name, digest, size = row.get("path"), row.get("sha256"), row.get("size_bytes")
        stage, label, timestamp = row.get("stage_num"), row.get("stage_name"), row.get("timestamp")
        if (
            not isinstance(name, str)
            or not (_ENTRY_PATH.fullmatch(name) or _WEB_SECTION.fullmatch(name))
            or not isinstance(digest, str)
            or not _SHA256.fullmatch(digest)
            or type(size) is not int
            or size < 0
            or type(stage) is not int
            or stage < 1
            or not isinstance(label, str)
            or not label.strip()
            or not isinstance(timestamp, str)
        ):
            raise ValueError("invalid manifest entry fields")
        instant = datetime.fromisoformat(timestamp)
        if instant.tzinfo is None:
            raise ValueError("missing stage time zone")
        relative = Path(name.removeprefix("output/"))
        if not _release_path(relative):
            continue
        if (relative, stage) in seen:
            raise ValueError("duplicate release entry within one stage")
        seen.add((relative, stage))
        if relative not in latest or latest[relative].stage < stage:
            latest[relative] = _Entry(stage, label, instant, size, digest)
    return latest


def _release_files(output: Path) -> Iterator[Path]:
    # Only the local inventory supplies paths to open. Manifest names are
    # lookup keys, never arguments to filesystem operations.
    yield from build._iter_managed_output_paths(output, build._BUILD_OUTPUT_SUFFIXES, allow_missing_roots=True)
    for tree in ("pdf", "web"):
        directory = output / tree
        try:
            build._require_output_directory(directory)
        except FileNotFoundError:
            continue
        pending = [Path(tree)]
        while pending:
            parent = pending.pop()
            with os.scandir(output / parent) as files:
                for file in files:
                    relative = parent / file.name
                    if file.is_symlink():
                        raise OSError("linked release entry")
                    if file.is_dir(follow_symlinks=False):
                        pending.append(relative)
                    elif _release_path(relative):
                        if not file.is_file(follow_symlinks=False):
                            raise OSError("not a regular release file")
                        yield relative


def _matches(path: Path, entry: _Entry) -> bool:
    with path.open("rb") as stream:
        return os.fstat(stream.fileno()).st_size == entry.size and hashlib.file_digest(stream, "sha256").hexdigest() == entry.digest


def _binding_issues(output: Path, entries: dict[Path, _Entry]) -> list[str]:
    pdf = entries.get(_PDF)
    if pdf is None or pdf.stage_name != "PDF Rendering":
        return ["missing external PDF rendering entry"]
    issues: Counter[str] = Counter()
    mirror = output.parent / "AGEINT.pdf"
    if not stat.S_ISREG(mirror.lstat().st_mode) or not _matches(mirror, pdf):
        issues["root PDF does not match the external render"] += 1
    required = _REQUIRED.copy()
    has_chapter = has_png = False
    for relative in _release_files(output):
        tree = relative.parts[0]
        required.discard(relative)
        if tree == "manuscript" and relative.suffix == ".md" and relative.name not in build.MANUSCRIPT_SUPPORT_MARKDOWN:
            has_chapter = True
        if tree == "figures" and relative.suffix == ".png":
            has_png = True
        entry = entries.pop(relative, None)
        if entry is None:
            issues[f"{tree}: file without a manifest entry"] += 1
        elif entry.stage == pdf.stage and entry.stage_name != pdf.stage_name:
            issues[f"{tree}: inconsistent PDF rendering stage name"] += 1
        elif tree in {"pdf", "web"} and entry.stage != pdf.stage:
            issues[f"{tree}: not bound to the PDF rendering stage"] += 1
        elif entry.stage > pdf.stage or entry.timestamp > pdf.timestamp:
            issues[f"{tree}: input recorded after PDF rendering"] += 1
        elif not _matches(output / relative, entry):
            issues[f"{tree}: size or SHA-256 mismatch"] += 1
    if not has_chapter or not has_png:
        issues["missing manuscript text or figure images"] += 1
    if required - entries.keys():
        issues["missing required PDF, combined sources, or figure registry"] += 1
    for path in entries:
        issues[f"{path.parts[0]}: missing release file"] += 1
    return [f"{issue} ({count})" for issue, count in sorted(issues.items())]


def release_manifest_issues(project_root: Path) -> list[str]:
    """Return public diagnostics without copying arbitrary runner output or paths."""
    output = project_root / "output"
    path = project_root / MANIFEST_PATH
    try:
        build._require_output_directory(output)
        build._require_output_directory(path.parent)
        if not stat.S_ISREG(path.lstat().st_mode):
            return ["artifact manifest is not a regular file"]
        payload = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    except FileNotFoundError:
        return ["missing artifact manifest"]
    except (OSError, ValueError, RecursionError):
        return ["invalid or unreadable artifact manifest"]
    if not isinstance(payload, dict) or not isinstance(payload.get("issues"), list):
        return ["invalid artifact manifest: expected an issues list"]
    if payload["issues"]:
        return ["external runner reported an artifact issue"] * len(payload["issues"])
    rows = payload.get("entries")
    if not isinstance(rows, list) or not rows:
        return ["invalid artifact manifest: expected nonempty entries"]
    try:
        entries = _release_entries(rows)
    except ValueError:
        return ["invalid or ambiguous artifact manifest entry"]
    try:
        return _binding_issues(output, entries)
    except OSError:
        return ["unsafe or unreadable release file or directory"]
