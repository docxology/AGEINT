"""Canonical AGEINT build pipeline."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

import yaml

from _data_loaders import validate_manuscript_inputs, validated_render_table_digests
from curriculum import Curriculum, build_curriculum, write_compact_curriculum_payload, write_curriculum_shards
from figures import FigureKind, load_figure_registry, render_evidence_transit_map, render_figures
from intelligence_content.source_packs import _source_pack_snapshot_digests, source_pack_snapshot
from manuscript_manifest import render_manuscript
from manuscript_templates import write_template_library
from manuscript_variables import generate_variables, reference_bibtex_files, save_variables, write_bibtex_files
from orchestration_contracts import output_build_sentinels, source_freshness_roots, validate_pipeline_stage_contracts
from output_docs import write_output_directory_docs
from published_counts_gate import verify_published_counts

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_OUTPUT_DOC_NAMES = {"AGENTS.md", "README.md"}
MANUSCRIPT_SUPPORT_MARKDOWN = _OUTPUT_DOC_NAMES | {"preamble.md"}

# See the matching constant/comment in src/pdf_quality.py: a fresh git
# checkout writes every tracked file at roughly the same instant in
# tree-walk order, not logical source-before-output order, so a strict `>`
# mtime comparison can spuriously read as "stale" from checkout-ordering
# noise alone. Confirmed live via a real `git clone` of this repo. A
# genuine edit-then-rebuild gap is seconds to minutes; this tolerance only
# absorbs checkout noise.
STALE_OUTPUT_TOLERANCE_SECONDS = 30.0

# A committed stamp binds the build's source inputs and managed outputs without
# relying on mtimes, which git does not preserve.
BUILD_STAMP_PATH = Path("data/build_stamp.json")
_BUILD_STAMP_SCHEMA_VERSION = 2
_SHA256_HEX = re.compile(r"[0-9a-f]{64}")
_SHARD_SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
_NUMBERED_SHARD_DIR = rf"[0-9]{{2,}}-{_SHARD_SLUG}"
_CURRICULUM_SHARD_PATH = re.compile(
    r"(?:metadata|stats|patterns)\.json"
    rf"|parts/{_NUMBERED_SHARD_DIR}/(?:part\.json|chapters/{_NUMBERED_SHARD_DIR}/(?:chapter\.json|sections\.jsonl))"
    rf"|appendices/[a-z]-{_SHARD_SLUG}\.json"
    r"|references/source-guide-[0-9]{3,}-[0-9]{3,}\.jsonl"
)
_BUILD_OUTPUT_SUFFIXES = {"data": {".json", ".jsonl"}, "figures": {".json", ".mmd", ".png"}, "manuscript": {".bib", ".md", ".yaml"}}
# Render proofs are excluded by suffix; the old Puppeteer config and hidden
# temporary PNGs are also implementation scratch, not assets.
_IGNORED_OUTPUT_PATHS = {BUILD_STAMP_PATH, Path("figures/mermaid/puppeteer-config.json")}


@dataclass(frozen=True)
class BuildConfig:
    """Runtime build flags for AGEINT pipeline entrypoints."""

    require_rendered_figures: bool = False
    source_path: Path | None = None

    @classmethod
    def from_env(cls) -> BuildConfig:
        return cls(require_rendered_figures=os.environ.get("AGEINT_REQUIRE_RENDERED_FIGURES", "") == "1")

    @property
    def allow_placeholder_figures(self) -> bool:
        return not self.require_rendered_figures

    def resolve_source_path(self, project_root: Path) -> Path:
        if self.source_path is not None:
            return self.source_path
        return project_root / "SIST-Guide-TOC-and-Bibliography-v2.md"


class BuildResult(NamedTuple):
    """Result paths and counts from an AGEINT build."""

    curriculum: Curriculum
    written_source_templates: int
    variables_path: Path
    figure_registry_path: Path
    output_manuscript: Path


def _iter_files(path: Path) -> Iterator[Path]:
    if path.is_file():
        yield path
    elif path.is_dir():
        depth = len(path.parts)
        for candidate in path.rglob("*"):
            if not any(part in {"__pycache__", ".pytest_cache"} or part.endswith(".egg-info") for part in candidate.parts[depth:-1]) and candidate.is_file():
                yield candidate


def _source_paths(project_root: Path) -> set[Path]:
    # Parent walks skip symlinked directories. Scan each registered root and
    # deduplicate overlaps without resolving their checkout-relative names.
    return {candidate for root in source_freshness_roots() for candidate in _iter_files(project_root / root)}


def _content_digest(root: Path, paths: Iterable[Path], *, expected_digests: tuple[tuple[Path, bytes], ...] = ()) -> str:
    """Hash relative names and bytes, checking any pinned inputs in the same pass."""
    pending = dict(expected_digests)
    digest = hashlib.sha256()
    for relative in sorted(paths, key=lambda path: path.parts):
        digest.update(relative.as_posix().encode("utf-8"))
        digest.update(b"\0")
        with (root / relative).open("rb") as file:
            actual = hashlib.file_digest(file, "sha256").digest()
        expected = pending.pop(relative, None)
        if expected is not None and actual != expected:
            raise ValueError(f"Source input changed after it was loaded: {root / relative}")
        digest.update(actual)
    if pending:
        raise FileNotFoundError(f"Missing pinned source input: {root / next(iter(pending))}")
    return digest.hexdigest()


def source_content_digest(project_root: Path) -> str:
    """Return a stable digest of every source input the build reads."""
    return _content_digest(project_root, (path.relative_to(project_root) for path in _source_paths(project_root)))


def _require_output_directory(path: Path) -> None:
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise OSError(f"Build output is not a regular directory: {path}")


def _iter_managed_output_paths(output: Path, trees: Iterable[str], *, allow_missing_roots: bool = False) -> Iterator[Path]:
    # Check the output tree, not its ancestors: the checkout itself may be linked.
    try:
        _require_output_directory(output)
    except FileNotFoundError:
        if allow_missing_roots:
            return
        raise
    for tree in trees:
        try:
            _require_output_directory(output / tree)
        except FileNotFoundError:
            if allow_missing_roots:
                continue
            raise
        suffixes = _BUILD_OUTPUT_SUFFIXES[tree]
        pending = [Path(tree)]
        while pending:
            directory = pending.pop()
            # Propagate scan errors rather than certifying an incomplete walk.
            with os.scandir(output / directory) as entries:
                for entry in entries:
                    if entry.name.startswith(".") or entry.name in _OUTPUT_DOC_NAMES or entry.name in {"__pycache__", "scratch", "tmp"}:
                        continue
                    relative = directory / entry.name
                    if relative in _IGNORED_OUTPUT_PATHS or relative.suffix == ".rendered":
                        continue
                    if entry.is_symlink():
                        raise OSError(f"Linked build output: {output / relative}")
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(relative)
                    elif relative.suffix in suffixes:
                        if not entry.is_file(follow_symlinks=False):
                            raise OSError(f"Build output is not a regular file: {output / relative}")
                        yield relative


def _check_managed_output_layout(output: Path, trees: Iterable[str] = _BUILD_OUTPUT_SUFFIXES) -> None:
    for _ in _iter_managed_output_paths(output, trees, allow_missing_roots=True):
        pass


def _managed_output_paths(output: Path) -> set[Path]:
    paths = set(_iter_managed_output_paths(output, _BUILD_OUTPUT_SUFFIXES))
    for relative in output_build_sentinels():
        if relative.name not in _OUTPUT_DOC_NAMES and relative not in paths:
            raise FileNotFoundError(f"Missing build output: {output / relative}")
    return paths


def _ordered_manuscript_paths(output: Path, paths: set[Path]) -> Iterator[Path]:
    manuscript = Path("manuscript")
    config_path = output / manuscript / "config.yaml"
    try:
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        for row in config["front_matter"]["files"]:
            yield manuscript / row["file"]

        has_chapter = False
        for unit in config["units"]:
            directory = manuscript / unit["directory"]
            yield directory / "unit_intro.md"
            for row in unit["chapters"]:
                has_chapter = True
                yield directory / row["file"]
        if not has_chapter:
            raise ValueError(f"No ordered chapters in {config_path}")

        for row in config["appendices"]["reference"]:
            # Appendix fragments are under appendices/, while references are
            # ordered in the same list but written at the manuscript root.
            relative = manuscript / row["file"]
            appendix = manuscript / "appendices" / row["file"]
            yield relative if relative in paths and appendix not in paths else appendix
    except (KeyError, TypeError, yaml.YAMLError) as exc:
        raise ValueError(f"Invalid manuscript ordering in {config_path}") from exc


def _regular_build_stamp(output: Path) -> Path:
    stamp_path = output / BUILD_STAMP_PATH
    _require_output_directory(output)
    _require_output_directory(stamp_path.parent)
    if not stat.S_ISREG(stamp_path.lstat().st_mode):
        raise OSError(f"Build stamp is not a regular file: {stamp_path}")
    return stamp_path


def _write_build_stamp_payload(output: Path, payload: dict[str, object]) -> Path:
    stamp_path = output / BUILD_STAMP_PATH
    output.mkdir(parents=True, exist_ok=True)
    _require_output_directory(output)
    stamp_path.parent.mkdir(exist_ok=True)
    try:
        _regular_build_stamp(output)
    except FileNotFoundError:
        pass

    # Replace the directory entry instead of opening an existing stamp for writing.
    with TemporaryDirectory(dir=stamp_path.parent, prefix=".build-stamp-") as scratch:
        new_stamp = Path(scratch) / stamp_path.name
        new_stamp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        new_stamp.replace(stamp_path)
    return stamp_path


def write_build_stamp(project_root: Path, output: Path) -> Path:
    """Bind a completed build's managed artifacts to its inputs."""
    return _write_build_stamp(project_root, output, table_digests=None)


def _write_build_stamp(project_root: Path, output: Path, *, table_digests: tuple[tuple[Path, bytes], ...] | None) -> Path:
    paths = _managed_output_paths(output)
    for relative in _ordered_manuscript_paths(output, paths):
        if relative.suffix != ".md" or relative not in paths:
            raise FileNotFoundError(f"Missing ordered manuscript output: {output / relative}")

    registry_path = output / "figures" / "figure_registry.json"
    figures = load_figure_registry(registry_path)["figures"]
    if not figures:
        raise ValueError(f"No registered figures in {registry_path}")
    for figure in figures:
        relative = Path("figures") / Path(figure["output_path"]).relative_to("output/figures")
        if relative.suffix != ".png" or relative not in paths:
            raise FileNotFoundError(f"Missing registered figure output: {output / relative}")
        if figure["kind"] == FigureKind.MERMAID:
            source = figure.get("source_artifact_path")
            if not source:
                raise ValueError(f"Missing registered Mermaid source path for {figure['output_path']} in {registry_path}")
            relative = Path("figures") / Path(source).relative_to("output/figures")
            if relative.suffix != ".mmd" or relative not in paths:
                raise FileNotFoundError(f"Missing registered Mermaid source: {output / relative}")

    # The build writes the canonical shards to the source tree before mirroring
    # them. Require that inventory by name without loading the curriculum again.
    source_paths = _source_paths(project_root)
    curriculum_root = project_root / "data" / "curriculum"
    for path in source_paths:
        if path.is_relative_to(curriculum_root) and _CURRICULUM_SHARD_PATH.fullmatch(path.relative_to(curriculum_root).as_posix()):
            relative = path.relative_to(project_root)
            if relative not in paths:
                raise FileNotFoundError(f"Missing mirrored curriculum shard: {output / relative}")

    pack_digests = _source_pack_snapshot_digests(project_root)
    try:
        # Direct stamp writers have no preflight snapshot; check their inputs too.
        pins = pack_digests + (table_digests or validated_render_table_digests(project_root))
        source_digest = _content_digest(project_root, (path.relative_to(project_root) for path in source_paths), expected_digests=pins)
    except (OSError, ValueError):
        # Never leave a stamp for bytes other than those used by the renderer.
        _write_build_stamp_payload(output, {"status": "in_progress"})
        raise

    return _write_build_stamp_payload(output, {"schema_version": _BUILD_STAMP_SCHEMA_VERSION, "source_digest": source_digest, "output_digest": _content_digest(output, paths)})


def _unique_stamp_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    payload: dict[str, object] = {}
    for key, value in pairs:
        if key in payload:
            raise ValueError(f"Duplicate build stamp key: {key}")
        payload[key] = value
    return payload


def read_build_stamp(output: Path) -> dict[str, object] | None:
    """Return a valid build stamp, or None when absent, invalid, or unsupported."""
    try:
        stamp_path = _regular_build_stamp(output)
        loaded = json.loads(stamp_path.read_text(encoding="utf-8"), object_pairs_hook=_unique_stamp_keys)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(loaded, dict):
        return None
    version = loaded.get("schema_version")
    if not isinstance(version, int) or isinstance(version, bool) or version != _BUILD_STAMP_SCHEMA_VERSION:
        return None
    for key in ("source_digest", "output_digest"):
        digest = loaded.get(key)
        if not isinstance(digest, str) or _SHA256_HEX.fullmatch(digest) is None:
            return None
    return loaded


def generated_output_is_stale(project_root: Path, output: Path) -> bool:
    """Return true when the source inputs or managed build outputs changed.

    Prefers a content comparison against the build stamp. Git does not preserve
    mtimes, so after any clone or checkout every file carries roughly the
    checkout time in arbitrary order, and an mtime comparison stops meaning
    "source changed after the build" — which is why freshness could report drift
    on a tree that was in fact coherent.

    The mtime heuristic remains a fallback only for trees without a stamp.
    A present but invalid stamp cannot certify a successful build.
    """

    validate_pipeline_stage_contracts()
    stamp = read_build_stamp(output)
    if stamp is not None:
        try:
            return stamp["source_digest"] != source_content_digest(project_root) or stamp["output_digest"] != _content_digest(output, _managed_output_paths(output))
        except (OSError, UnicodeError):
            return True
    try:
        _regular_build_stamp(output)
    except FileNotFoundError:
        pass  # Legacy output, with no stamp at all.
    except OSError:
        return True  # Could not establish that no stamp exists.
    else:
        return True

    try:
        sentinels = [(output / path).lstat() for path in output_build_sentinels()]
        if any(not stat.S_ISREG(sentinel.st_mode) for sentinel in sentinels):
            return True
        _check_managed_output_layout(output)
        latest_source = max((path.stat().st_mtime for path in _source_paths(project_root)), default=0.0)
        oldest_sentinel = min(sentinel.st_mtime for sentinel in sentinels)
    except OSError:
        return True
    return latest_source == 0.0 or latest_source > oldest_sentinel + STALE_OUTPUT_TOLERANCE_SECONDS


def _mirror_curriculum_data(curriculum: Curriculum, destination: Path) -> None:
    write_curriculum_shards(curriculum.payload, destination / "curriculum")
    write_compact_curriculum_payload(curriculum.payload, destination / "curriculum_outline.json")


def _generated_markdown_file_count(output_manuscript: Path) -> int:
    return sum(1 for path in output_manuscript.rglob("*.md") if path.name not in MANUSCRIPT_SUPPORT_MARKDOWN)


def run_build(project_root: Path = PROJECT_ROOT, *, regenerate_source_template_library: bool = False, allow_placeholder_figures: bool | None = None, config: BuildConfig | None = None) -> BuildResult:
    """Load curriculum data, refresh generated outputs, and render the manuscript."""
    root = Path(project_root)
    from template_resolver import ensure_template_repo_on_path

    build_config = config or BuildConfig.from_env()
    validate_pipeline_stage_contracts()
    ensure_template_repo_on_path(root)

    with source_pack_snapshot(root):
        validate_manuscript_inputs(root)
        table_digests = validated_render_table_digests(root)
        if allow_placeholder_figures is None:
            allow_placeholder_figures = build_config.allow_placeholder_figures
        output = root / "output"
        _check_managed_output_layout(output)
        # Invalidate before mutating artifacts. Removing the stamp instead would
        # let a partial build be accepted by the legacy mtime fallback.
        _write_build_stamp_payload(output, {"status": "in_progress"})
        write_output_directory_docs(root)
        source = build_config.resolve_source_path(root)
        data_path = root / "data" / "curriculum"
        curriculum = build_curriculum(source, data_path)
        _mirror_curriculum_data(curriculum, output / "data")

        written_templates = 0
        if regenerate_source_template_library:
            written = write_template_library(root / "docs" / "manuscript" / "templates")
            written_templates = len(written)

        variables = generate_variables(root)
        bibtex_files = reference_bibtex_files(curriculum.references)
        source_manuscript = root / "docs" / "manuscript"
        write_bibtex_files(source_manuscript, bibtex_files, preserve_source=True)
        variables_path = save_variables(variables, output / "data" / "manuscript_variables.json")
        figure_registry_path = render_figures(root, curriculum, allow_placeholder_figures=allow_placeholder_figures)
        figure_registry = load_figure_registry(figure_registry_path)["figures"]
        output_manuscript = render_manuscript(root, curriculum, variables, figure_registry)
        render_evidence_transit_map(root, curriculum, figure_count=len(figure_registry), generated_markdown_files=_generated_markdown_file_count(output_manuscript))
        write_bibtex_files(output_manuscript, bibtex_files)
        # Stage 03 copies every source bibliography. Bind the standard reader's
        # bibliography before stamping so the renderer leaves those bytes intact.
        authored = source_manuscript / "references.bib"
        if authored.is_file():
            (output_manuscript / authored.name).write_bytes(authored.read_bytes())
        # Gate: published counts must match a fresh re-count of the source data
        # and the figure registry, or the build fails on drift.
        verify_published_counts(root, curriculum_stats=curriculum.stats, figure_count=len(figure_registry))
        # A valid stamp certifies the complete output, including the counts gate.
        _write_build_stamp(root, output, table_digests=table_digests)
        return BuildResult(curriculum, written_templates, variables_path, figure_registry_path, output_manuscript)


def run_build_figures(project_root: Path = PROJECT_ROOT, curriculum: Curriculum | None = None, *, allow_placeholder_figures: bool | None = None, config: BuildConfig | None = None) -> Path:
    """Refresh only AGEINT figure assets and the registry."""
    root = Path(project_root)
    from template_resolver import ensure_template_repo_on_path

    build_config = config or BuildConfig.from_env()
    ensure_template_repo_on_path(root)
    _check_managed_output_layout(root / "output", ("figures",))
    with source_pack_snapshot(root):
        if allow_placeholder_figures is None:
            allow_placeholder_figures = build_config.allow_placeholder_figures
        if curriculum is None:
            source = build_config.resolve_source_path(root)
            data_path = root / "data" / "curriculum"
            curriculum = build_curriculum(source, data_path)
        return render_figures(root, curriculum, allow_placeholder_figures=allow_placeholder_figures)
