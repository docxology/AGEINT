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
_RECEIPT = Path("reports/snapshots/reader-template-stage.json")
_COMPOSITION = Path("reports/manuscript_composition.json")
_WEB_ASSETS = {Path("web/assets/source-web-fonts.js"), Path("web/favicon.ico")}
_WEB_COMBINED = Path("web/_combined_manuscript.md")
_PDF_SOURCES = {Path(f"pdf/_combined_manuscript.{suffix}") for suffix in ("md", "tex", "bbl")}
_REQUIRED = {_PDF, *_PDF_SOURCES, _WEB_COMBINED, Path("web/index.html"), Path("manuscript/config.yaml"), Path("figures/figure_registry.json")}
_RENDER_COMMAND = ["scripts/pipeline/stage_03_render.py", "--project", "AGEINT", "--skip-manuscript-hydration"]
_COMMIT = re.compile(r"[0-9a-f]{40}")
_ENTRY_PATH = re.compile(r"output/(?:[\w-][\w.-]*/)*[\w-][\w.-]*", re.ASCII)
# The template suffix binds a nested section name to its source path.
# Byte integrity is checked separately against the digest in the entry.
_WEB_SECTION = re.compile(r"output/web/[A-Za-z0-9][\w.-]{0,159}~[0-9a-f]{64}\.html", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}")


class _Fingerprint(NamedTuple):
    size: int
    digest: str

    @classmethod
    def from_bytes(cls, content: bytes) -> _Fingerprint:
        return cls(len(content), hashlib.sha256(content).hexdigest())


class _Entry(NamedTuple):
    stage: int
    stage_name: str
    timestamp: datetime
    fingerprint: _Fingerprint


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
    # The two assets recorded only by the template are checked separately.
    # Any other web file needs matching rows in both inventories.
    return tree == "web" and relative.name not in build._OUTPUT_DOC_NAMES and relative not in _WEB_ASSETS


def _instant(timestamp: Any) -> datetime:
    if not isinstance(timestamp, str):
        raise ValueError("missing stage time")
    instant = datetime.fromisoformat(timestamp)
    if instant.tzinfo is None:
        raise ValueError("missing stage time zone")
    return instant


def _entry_fields(row: Any) -> tuple[Path, int, str, str, _Fingerprint]:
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
    return Path(name.removeprefix("output/")), stage, label, timestamp, _Fingerprint(size, digest)


def _release_entries(rows: list[Any]) -> dict[Path, _Entry]:
    # Entries are stage deltas, not a single flat inventory. A later stage can
    # supersede an earlier digest, but two values in one stage are ambiguous.
    latest: dict[Path, _Entry] = {}
    seen: set[tuple[Path, int]] = set()
    for row in rows:
        relative, stage, label, timestamp, fingerprint = _entry_fields(row)
        instant = _instant(timestamp)
        if not _release_path(relative):
            continue
        if (relative, stage) in seen:
            raise ValueError("duplicate release entry within one stage")
        seen.add((relative, stage))
        if relative not in latest or latest[relative].stage < stage:
            latest[relative] = _Entry(stage, label, instant, fingerprint)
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


def _matches(path: Path, entry: _Fingerprint) -> bool:
    with path.open("rb") as stream:
        return os.fstat(stream.fileno()).st_size == entry.size and hashlib.file_digest(stream, "sha256").hexdigest() == entry.digest


def _binding_issues(output: Path, entries: dict[Path, _Entry]) -> list[str]:
    pdf = entries.get(_PDF)
    if pdf is None or pdf.stage_name != "PDF Rendering":
        return ["missing external PDF rendering entry"]
    issues: Counter[str] = Counter()
    mirror = output.parent / "AGEINT.pdf"
    if not stat.S_ISREG(mirror.lstat().st_mode) or not _matches(mirror, pdf.fingerprint):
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
        elif not entry.fingerprint.size or not _matches(output / relative, entry.fingerprint):
            issues[f"{tree}: size or SHA-256 mismatch"] += 1
    if not has_chapter or not has_png:
        issues["missing manuscript text or figure images"] += 1
    if required - entries.keys():
        issues["missing required reader, source, or figure registry"] += 1
    for path in entries:
        issues[f"{path.parts[0]}: missing release file"] += 1
    return [f"{issue} ({count})" for issue, count in sorted(issues.items())]


def _producer_valid(producer: Any, entries: dict[Path, _Entry]) -> bool:
    if (
        not isinstance(producer, dict)
        or type(producer.get("exit_code")) is not int
        or producer["exit_code"] != 0
        or producer.get("template_stable_issues") != []
        or type(producer.get("template_stable_count")) is not int
        or producer.get("render_command") != _RENDER_COMMAND
        or any(not isinstance(producer.get(key), str) or not _COMMIT.fullmatch(producer[key]) for key in ("ageint_base", "template_commit"))
    ):
        return False
    start, finish = _instant(producer.get("started_utc")), _instant(producer.get("finished_utc"))
    pdf = entries[_PDF]
    if not start <= finish <= pdf.timestamp:
        return False
    for path, entry in entries.items():
        if path.parts[0] in build._BUILD_OUTPUT_SUFFIXES:
            if entry.stage >= pdf.stage or entry.timestamp > start:
                return False
        elif entry.timestamp != pdf.timestamp:
            return False
    return True


def _regular_bytes(path: Path) -> bytes:
    build._require_output_directory(path.parent)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise OSError("not a regular evidence file")
    return path.read_bytes()


def _template_inventory(output: Path, producer: dict[str, Any], pdf: _Entry) -> dict[Path, _Fingerprint]:
    """The template's stable inventory has one stage and intentionally blank timestamps."""
    raw = _regular_bytes(output / _RECEIPT)
    if hashlib.sha256(raw).hexdigest() != producer.get("template_stage_sha256"):
        raise ValueError("template receipt digest mismatch")
    receipt = json.loads(raw, object_pairs_hook=_unique_fields)
    if not isinstance(receipt, dict) or receipt.get("inventory_mode") != "stable-local-output-v1" or receipt.get("issues") != []:
        raise ValueError("invalid template inventory")
    rows = receipt.get("entries")
    if not isinstance(rows, list) or not rows or len(rows) != producer["template_stable_count"]:
        raise ValueError("incomplete template inventory")
    inventory = {}
    for row in rows:
        relative, stage, label, timestamp, fingerprint = _entry_fields(row)
        if relative in inventory or stage != pdf.stage or label != pdf.stage_name or timestamp != "":
            raise ValueError("ambiguous template stage")
        inventory[relative] = fingerprint
    return inventory


def _matching_inventories(entries: dict[Path, _Entry], native: dict[Path, _Fingerprint]) -> bool:
    # The template omits the PDF's combined sources and copied references.
    # AGEINT records those separately. Live reports and directory guides may
    # change after the render and are outside both comparisons.
    sources = {Path("pdf") / p.name: e.fingerprint for p, e in entries.items() if p.parent == Path("manuscript") and p.suffix == ".bib"}
    copies = {p: e.fingerprint for p, e in entries.items() if p.parts[0] == "pdf" and p.suffix == ".bib"}
    if not sources or copies != sources:
        return False
    stable = {p: fingerprint for p, fingerprint in native.items() if _release_path(p)}
    expected = {p: entry.fingerprint for p, entry in entries.items() if p not in _PDF_SOURCES and p not in copies}
    return stable == expected


def _stamp_matches(output: Path, original: Any, entries: dict[Path, _Entry], native: dict[Path, _Fingerprint]) -> bool:
    # A strict rebuild of verifier-only changes updates the source digest.
    # Keep the original render stamp bound to the receipt and require every
    # managed path and byte to yield the same output digest today.
    current = build.read_build_stamp(output)
    if not current or not isinstance(original, dict) or type(original.get("schema_version")) is not int or original["schema_version"] != current["schema_version"]:
        return False
    if not isinstance(original.get("source_digest"), str) or not _SHA256.fullmatch(original["source_digest"]):
        return False
    original_bytes = (json.dumps(original, indent=2, sort_keys=True) + "\n").encode()
    if native.get(build.BUILD_STAMP_PATH) != _Fingerprint.from_bytes(original_bytes):
        return False
    # Match build_pipeline._content_digest using the already verified file digests.
    digest = hashlib.sha256()
    for path in sorted(entries, key=lambda p: p.parts):
        if path.parts[0] in build._BUILD_OUTPUT_SUFFIXES:
            digest.update(path.as_posix().encode() + b"\0")
            digest.update(bytes.fromhex(entries[path].fingerprint.digest))
    return digest.hexdigest() == original.get("output_digest") == current["output_digest"]


def _web_page(source: Path) -> Path:
    """Replay template web_section_filename on checkout-relative manuscript names."""
    raw = f"{source.parent.name}__{source.stem}"
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", raw).strip("-._") or "section"
    identity = source.relative_to("manuscript")
    if len(identity.parts) > 1 or stem != raw:
        stem = f"{stem[:160]}~{hashlib.sha256(identity.as_posix().encode()).hexdigest()}"
    return Path("web") / f"{stem}.html"


def _composition_matches(output: Path, entries: dict[Path, _Entry], native: dict[Path, _Fingerprint]) -> bool:
    """Derive page identities and the template v1 composition from the configured reading order."""
    ordered = list(build._ordered_manuscript_paths(output, set(entries)))
    sections = {p for p in entries if p.parts[0] == "manuscript" and p.suffix == ".md" and p.name not in build.MANUSCRIPT_SUPPORT_MARKDOWN}
    if not ordered or len(ordered) != len(sections) or set(ordered) != sections:
        return False
    pages = {_web_page(source) for source in ordered} | {Path("web/index.html")}
    if len(pages) != len(ordered) + 1 or pages != {p for p in entries if p.parent == Path("web") and p.suffix == ".html"}:
        return False

    raw = _regular_bytes(output / _COMPOSITION)
    if native.get(_COMPOSITION) != _Fingerprint.from_bytes(raw):
        return False
    rows = []
    digest = hashlib.sha256()
    for ordinal, path in enumerate(ordered, 1):
        name = f"output/{path.as_posix()}"
        size, sha = entries[path].fingerprint
        rows.append({"ordinal": ordinal, "path": name, "size_bytes": size, "sha256": sha})
        digest.update(f"{ordinal}\0{name}\0{size}\0{sha}\n".encode())
    combined = f"output/{_WEB_COMBINED.as_posix()}"
    size, sha = entries[_WEB_COMBINED].fingerprint
    actual = json.loads(raw, object_pairs_hook=_unique_fields)
    # The original reader uses v2. The v3 renderer rebases inline figure destinations.
    if not isinstance(actual, dict) or actual.get("algorithm") not in ("web-renderer-source-context-v2", "web-renderer-source-context-v3"):
        return False
    expected = {
        "schema_version": "template-manuscript-composition-v1",
        "algorithm": actual["algorithm"],
        "project": "AGEINT",
        "input_root_kind": "hydrated",
        "ordered_inputs": rows,
        "ordered_inputs_sha256": digest.hexdigest(),
        "combined_path": combined,
        "combined_size_bytes": size,
        "combined_sha256": sha,
        "binding_sha256": hashlib.sha256(f"{digest.hexdigest()}\0{combined}\0{sha}\n".encode()).hexdigest(),
    }
    # JSON comparison distinguishes booleans and floats from integer ordinals.
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def _render_issues(output: Path, producer: Any, entries: dict[Path, _Entry]) -> list[str]:
    if not _producer_valid(producer, entries):
        return ["invalid external render producer or stage timing"]
    native = _template_inventory(output, producer, entries[_PDF])
    if not _matching_inventories(entries, native):
        return ["release inventory disagrees with template stage or bibliography sources"]
    if not _stamp_matches(output, producer.get("stamp"), entries, native):
        return ["managed inputs do not match the recorded render stamp"]
    for asset in _WEB_ASSETS:
        content = _regular_bytes(output / asset)
        if not content or native.get(asset) != _Fingerprint.from_bytes(content):
            return ["reader asset does not match template stage"]
    if not _composition_matches(output, entries, native):
        return ["reader pages or composition disagree with ordered manuscript inputs"]
    return []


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
        return _binding_issues(output, entries.copy()) or _render_issues(output, payload.get("producer"), entries)
    except OSError:
        return ["missing, unsafe or unreadable release file or directory"]
    except (ValueError, TypeError, RecursionError, OverflowError):
        return ["invalid template receipt or render evidence"]
