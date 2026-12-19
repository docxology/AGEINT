from __future__ import annotations

import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Sequence, cast

from curriculum import Curriculum

from ._01_part import FigureKind, FigureSpec, PYTHON_VISUALS
from ._01b_accessibility import FIGURE_ACCESSIBILITY_GUIDANCE
from ._01g_concept_plates import AI_CONCEPTUAL_PLATES
from ._01j_historical_spec import HISTORICAL_ASSETS
from ._02b_mermaid import SYNTHESIS_MERMAID, mermaid_source, placeholder_or_fail, render_mermaid_figure
from ._02c_reader_text import _with_informative_reader_text
from ._02d_quality_audit import write_visual_quality_audit
from ._02e_visual_semantics import _with_visual_semantics
from ._03b_asset_renderers import _render_ai_concept_figure, _render_historical_figure
from ._03l_cover_art import render_cover_art
from ._03s_drawers import _sha256
from ._04_part import DEFAULT_CANVAS_SIZE, _embed_png_metadata, _entry, _markdown_escape, _normalize_png_canvas, _png_asset_is_valid, _relative_posix, _temporary_png_path, _validate_png_asset
from ._06_python_renderers import render_python_figure
from .mermaid_contracts import mermaid_type_contract

FIGURE_REGISTRY_SCHEMA_VERSION = "1.5"


def build_figure_specs(curriculum: Curriculum, manifest: Any) -> list[FigureSpec]:
    """Build deterministic figure specifications from curriculum and manifest data."""
    section_lookup = _section_lookup(manifest)
    specs: list[FigureSpec] = [
        FigureSpec(
            label="fig:ageint-curriculum-map",
            title="AGEINT Curriculum Map",
            caption="The curriculum map links AGEINT parts into a source-backed learning sequence.",
            alt_text="Mermaid diagram showing AGEINT curriculum parts.",
            kind=FigureKind.MERMAID,
            output_path="output/figures/mermaid/ageint-curriculum-map.png",
            source_artifact_path="output/figures/mermaid/ageint-curriculum-map.mmd",
            source_section="orientation.md",
            section_label="sec:curriculum_orientation",
            provenance={"renderer": "mmdc", "source": "data/curriculum/", "diagram": "curriculum_map", "diagram_type": "flowchart"},
        )
    ]

    for part in curriculum.parts:
        part_section = section_lookup[f"part:{part['title'].lower()}"]
        part_slug = Path(part_section.relative_path).parent.name
        specs.append(
            FigureSpec(
                label=f"fig:part-{part_slug}-module-map",
                title=f"{part['title']} Module Map",
                caption=(f"The {part['title']} module map traces the part's chapters as a linear reading sequence."),
                alt_text=f"Flow chart of {part['title']} chapter titles in reading order.",
                kind=FigureKind.MERMAID,
                output_path=f"output/figures/mermaid/part-{part_slug}-module-map.png",
                source_artifact_path=f"output/figures/mermaid/part-{part_slug}-module-map.mmd",
                source_section=part_section.relative_path,
                section_label=part_section.section_label,
                provenance={"renderer": "mmdc", "source": "data/curriculum/", "diagram": "part_module_map", "diagram_type": "flowchart"},
            )
        )

    for diagram in SYNTHESIS_MERMAID:
        section = _resolve_source_section(diagram["source_section"], section_lookup)
        specs.append(
            FigureSpec(
                label=f"fig:{diagram['slug']}",
                title=diagram["title"],
                caption=diagram["caption"],
                alt_text=diagram["alt_text"],
                kind=FigureKind.MERMAID,
                output_path=f"output/figures/mermaid/{diagram['slug']}.png",
                source_artifact_path=f"output/figures/mermaid/{diagram['slug']}.mmd",
                source_section=section.relative_path,
                section_label=section.section_label,
                provenance={
                    "renderer": "mmdc",
                    "source": "data/figures/synthesis_extra.jsonl and generated curriculum maps",
                    "diagram": diagram["diagram"],
                    "diagram_type": diagram.get("diagram_type", "flowchart"),
                    "reader_detail": diagram.get("reader_detail", ""),
                },
            )
        )

    for visual in PYTHON_VISUALS:
        section = _resolve_source_section(visual["source_section"], section_lookup)
        provenance = {"renderer": "python", "renderer_id": visual["renderer"], "source": "data/curriculum/"}
        if "canvas_size" in visual:
            provenance["canvas_size"] = visual["canvas_size"]
        if "orientation_slot" in visual:
            provenance["orientation_slot"] = visual["orientation_slot"]
        specs.append(
            FigureSpec(
                label=f"fig:{visual['slug']}",
                title=visual["title"],
                caption=visual["caption"],
                alt_text=visual["alt_text"],
                kind=FigureKind.PYTHON,
                output_path=f"output/figures/python/{visual['slug']}.png",
                source_section=section.relative_path,
                section_label=section.section_label,
                provenance=provenance,
                semantic_role=str(visual.get("semantic_role", "conceptual_or_audit_visual")),
                evidence_role=str(visual.get("evidence_role", "reader navigation, explanation, or local artifact-audit support")),
                quantitative=bool(visual.get("quantitative", False)),
                unit=str(visual.get("unit", "not_applicable")),
                denominator=str(visual.get("denominator", "not_applicable")),
                counting_rule=str(visual.get("counting_rule", "not_applicable")),
                interpretation_limit=str(
                    visual.get(
                        "interpretation_limit", ("Visual structure is explanatory and not a measured capability score, benchmark result, statistical finding, or hidden source-quality ranking.")
                    )
                ),
            )
        )

    for asset in HISTORICAL_ASSETS:
        section = _resolve_source_section(asset["source_section"], section_lookup)
        specs.append(
            FigureSpec(
                label=f"fig:{asset['slug']}",
                title=asset["title"],
                caption=asset["caption"],
                alt_text=asset["alt_text"],
                kind=FigureKind.HISTORICAL,
                output_path=f"output/figures/historical/{asset['slug']}.png",
                source_section=section.relative_path,
                section_label=section.section_label,
                provenance={
                    "source_url": asset["source_page"],
                    "asset_url": asset["asset_url"],
                    "source_sha256": asset["source_sha256"],
                    "usage": "Public Domain",
                    "source_agency": "U.S. Geological Survey",
                    "date": asset["date"],
                },
            )
        )

    for plate in AI_CONCEPTUAL_PLATES:
        section = _resolve_source_section(plate["source_section"], section_lookup)
        specs.append(
            FigureSpec(
                label=f"fig:{plate['slug']}",
                title=plate["title"],
                caption=plate["caption"],
                alt_text=plate["alt_text"],
                kind=FigureKind.AI_GENERATED,
                output_path=f"output/figures/ai/{plate['slug']}.png",
                source_section=section.relative_path,
                section_label=section.section_label,
                provenance={
                    "model": "local deterministic conceptual renderer",
                    "prompt": plate["prompt"],
                    "visual_text": plate.get("visual_text", ""),
                    "safety": "synthetic, evidence-bounded, no real people, no real targets",
                },
            )
        )
    specs = [_with_visual_semantics(_with_informative_reader_text(spec, curriculum)) for spec in specs]
    _validate_specs(specs)
    return specs


def render_figures(project_root: Path, curriculum: Curriculum, manifest: Any | None = None, *, allow_placeholder_figures: bool = False) -> Path:
    """Render all AGEINT figures and write ``figure_registry.json``."""
    if manifest is None:
        from manuscript_manifest import build_manuscript_manifest

        manifest = build_manuscript_manifest(curriculum)

    root = Path(project_root)
    figures_dir = root / "output" / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    registry_path = figures_dir / "figure_registry.json"
    prior_hashes = _prior_asset_hashes(registry_path)
    specs = build_figure_specs(curriculum, manifest)
    for spec in specs:
        _render_figure_asset(root, curriculum, spec, prior_sha256=prior_hashes.get(spec.output_path), allow_placeholder_figures=allow_placeholder_figures)
    render_cover_art(root, curriculum)

    # Older renderers left this machine-specific file in published output.
    (figures_dir / "mermaid" / "puppeteer-config.json").unlink(missing_ok=True)
    quality_audit = write_visual_quality_audit(root, specs, registry_schema=FIGURE_REGISTRY_SCHEMA_VERSION)
    registry = {
        "project": "AGEINT",
        "schema_version": FIGURE_REGISTRY_SCHEMA_VERSION,
        "figure_count": len(specs),
        "accessibility_guidance": FIGURE_ACCESSIBILITY_GUIDANCE,
        "quality_audit_path": "output/figures/visual_quality_audit.json",
        "quality_summary": quality_audit["summary"],
        "figures": [spec.registry_entry(root) for spec in specs],
    }
    registry_path.write_text(json.dumps(registry, indent=2, sort_keys=True), encoding="utf-8")
    from output_docs import write_figures_output_docs

    write_figures_output_docs(figures_dir)
    return registry_path


def load_figure_registry(path: Path) -> dict[str, Any]:
    """Load a generated figure registry JSON file."""
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def _prior_asset_hashes(path: Path) -> dict[str, str | None]:
    try:
        registry = load_figure_registry(path)
    except (OSError, ValueError):
        return {}
    if not isinstance(registry, dict) or not isinstance(rows := registry.get("figures"), list):
        return {}
    hashes: dict[str, str | None] = {}
    for row in rows:
        if isinstance(row, dict) and isinstance(output_path := row.get("output_path"), str):
            digest = row.get("sha256")
            # Duplicate or malformed digests do not attest an asset.
            hashes[output_path] = digest if output_path not in hashes and isinstance(digest, str) and len(digest) == 64 else None
    return hashes


def figures_for_section(figures: Sequence[dict[str, Any] | FigureSpec], section_relative_path: str) -> list[dict[str, Any]]:
    """Return registry entries assigned to a manuscript section."""
    entries = [_entry(figure) for figure in figures]
    return [entry for entry in entries if entry["source_section"] == section_relative_path]


def figure_markdown(figure: dict[str, Any] | FigureSpec, *, project_root: Path, manuscript_output_dir: Path, section_relative_path: str) -> str:
    """Render a Pandoc-crossref image definition for ``figure``."""
    entry = _entry(figure)
    image_path = project_root / entry["output_path"]
    section_path = manuscript_output_dir / section_relative_path
    rel = _relative_posix(image_path, section_path.parent)
    caption = _markdown_escape(entry["caption"])
    return f"![{caption}]({rel}){{#{entry['label']}}}"


def _section_lookup(manifest: Any) -> dict[str, Any]:
    lookup: dict[str, Any] = {}
    for section in manifest.sections:
        lookup[section.relative_path] = section
        lookup[f"title:{section.title.lower()}"] = section
        if section.kind == "part":
            lookup[f"part:{section.title.lower()}"] = section
        if section.chapter_number is not None:
            lookup[f"chapter:{section.chapter_number}"] = section
        if section.appendix_letter is not None:
            lookup[f"appendix:{section.appendix_letter.lower()}"] = section
    return lookup


def _resolve_source_section(key: str, lookup: dict[str, Any]) -> Any:
    if key.startswith("part:"):
        normalized = f"part:{key.removeprefix('part:').lower()}"
        return lookup[normalized]
    return lookup[key]


def _validate_specs(specs: Sequence[FigureSpec]) -> None:
    labels = [spec.label for spec in specs]
    paths = [spec.output_path for spec in specs]
    if len(labels) != len(set(labels)):
        raise ValueError("AGEINT figure labels must be unique")
    if len(paths) != len(set(paths)):
        raise ValueError("AGEINT figure output paths must be unique")
    for spec in specs:
        if not spec.label.startswith("fig:"):
            raise ValueError(f"Figure label must start with fig:: {spec.label}")
        if not spec.caption or not spec.alt_text or not spec.long_description:
            raise ValueError(f"Figure {spec.label} needs caption, alt text, and long description")
        if not spec.output_path.startswith("output/figures/"):
            raise ValueError(f"Figure {spec.label} must render under output/figures")
        if not spec.provenance:
            raise ValueError(f"Figure {spec.label} needs provenance")
        if spec.kind is FigureKind.MERMAID:
            diagram_type = str(spec.provenance.get("diagram_type", "flowchart") or "flowchart")
            contract = mermaid_type_contract(diagram_type)
            reader_detail = str(spec.provenance.get("reader_detail", "") or "")
            if contract.requires_reader_detail and len(reader_detail.split()) < 12:
                raise ValueError(f"Mermaid figure {spec.label} needs reader_detail for {diagram_type}")
        if not spec.semantic_role or not spec.evidence_role or not spec.interpretation_limit:
            raise ValueError(f"Figure {spec.label} needs visual-semantic metadata")
        if spec.quantitative and (spec.unit == "not_applicable" or spec.denominator == "not_applicable" or spec.counting_rule == "not_applicable"):
            raise ValueError(f"Quantitative figure {spec.label} needs unit, denominator, and counting rule")
        if not spec.quantitative and "not a measured" not in spec.interpretation_limit.lower():
            raise ValueError(f"Conceptual figure {spec.label} needs a non-measurement interpretation limit")


def _render_marker(path: Path) -> Path:
    return path.with_name(path.name + ".rendered")


def _render_proof(render_input: str, png_sha256: str) -> bytes:
    return f"{png_sha256}\n{render_input}\n".encode("utf-8")


def _publish_render_proof(marker: Path, proof: bytes) -> None:
    # Replace the directory entry instead of opening any existing proof for writing.
    temp_file = NamedTemporaryFile(dir=marker.parent, prefix=f".{marker.name}.", suffix=".tmp", delete=False)
    temp_path = Path(temp_file.name)
    try:
        with temp_file:
            temp_file.write(proof)
        temp_path.replace(marker)
    finally:
        temp_path.unlink(missing_ok=True)


def _mermaid_cache_matches(asset: Path, source_path: Path, source: bytes, marker: Path, source_sha256: str, prior_sha256: str | None) -> bool:
    if prior_sha256 is None:
        return False
    try:
        # A registry rebuild can attest a smoke PNG's bytes, but cannot make
        # a restored render marker attest those bytes.
        return marker.read_bytes() == _render_proof(source_sha256, prior_sha256) and source_path.read_bytes() == source and _sha256(asset) == prior_sha256 and not _validate_png_asset(asset).placeholder
    except (OSError, SyntaxError, ValueError):
        return False


def _historical_render_input(provenance: dict[str, str]) -> str:
    return f"{provenance['asset_url']}\n{provenance['source_sha256']}"


def _historical_cache_matches(asset: Path, marker: Path, render_input: str, *, title: str, canvas_size: int = DEFAULT_CANVAS_SIZE) -> bool:
    try:
        if marker.read_bytes() != _render_proof(render_input, _sha256(asset)):
            return False
        # The title is painted into the plate. Check the proof-bound PNG before
        # refreshing metadata, which cannot repaint it or resize the canvas.
        png = _validate_png_asset(asset)
        return not png.placeholder and png.info.get("AGEINT.Title") == title and png.size == (canvas_size, canvas_size)
    except (OSError, SyntaxError, ValueError):
        return False


def _render_figure_asset(root: Path, curriculum: Curriculum, spec: FigureSpec, *, prior_sha256: str | None = None, allow_placeholder_figures: bool = False) -> None:
    """Render one figure through a validated temporary PNG before publishing it."""
    final_path = root / spec.output_path
    final_path.parent.mkdir(parents=True, exist_ok=True)
    source_path = root / spec.source_artifact_path if spec.kind is FigureKind.MERMAID else None
    cache_marker = None
    render_input = ""
    source = b""
    reuse = False
    canvas_size = int(spec.provenance.get("canvas_size", DEFAULT_CANVAS_SIZE))
    if source_path is not None:
        source = mermaid_source(curriculum, spec).encode("utf-8")
        render_input = hashlib.sha256(source).hexdigest()
        cache_marker = _render_marker(source_path)
        reuse = _mermaid_cache_matches(final_path, source_path, source, cache_marker, render_input, prior_sha256)
    elif spec.kind is FigureKind.HISTORICAL:
        render_input = _historical_render_input(spec.provenance)
        cache_marker = _render_marker(final_path)
        reuse = _historical_cache_matches(final_path, cache_marker, render_input, title=spec.title, canvas_size=canvas_size)
    if reuse and cache_marker is not None:
        _embed_png_metadata(final_path, spec)
        _publish_render_proof(cache_marker, _render_proof(render_input, _sha256(final_path)))
        return

    temp_path = _temporary_png_path(final_path)
    real_render = True
    try:
        if source_path is not None:
            real_render = render_mermaid_figure(source_path, source, temp_path, spec.title, allow_placeholder_figures=allow_placeholder_figures)
        elif spec.kind is FigureKind.PYTHON:
            render_python_figure(root, curriculum, spec, temp_path)
        elif spec.kind is FigureKind.HISTORICAL:
            real_render = _render_historical_figure(spec, temp_path, allow_placeholder_figures=allow_placeholder_figures)
        elif spec.kind is FigureKind.AI_GENERATED:
            _render_ai_concept_figure(root, spec, temp_path)
        else:  # pragma: no cover - enum coverage is enforced by spec tests
            raise ValueError(f"Unknown AGEINT figure kind: {spec.kind}")
        if not temp_path.is_file():
            real_render = False
            placeholder_or_fail(temp_path, spec.title, "Figure renderer completed without creating an asset; generated deterministic fallback.", allow_placeholder_figures=allow_placeholder_figures)
        try:
            _normalize_png_canvas(temp_path, size=canvas_size)
        except (OSError, SyntaxError, ValueError) as exc:
            real_render = False
            placeholder_or_fail(temp_path, spec.title, f"Figure renderer produced an unreadable PNG during normalization: {exc}", allow_placeholder_figures=allow_placeholder_figures)
            _normalize_png_canvas(temp_path, size=canvas_size)
        if not _png_asset_is_valid(temp_path):
            real_render = False
            placeholder_or_fail(temp_path, spec.title, "Figure renderer produced an invalid or missing asset; generated deterministic fallback.", allow_placeholder_figures=allow_placeholder_figures)
            _normalize_png_canvas(temp_path, size=canvas_size)
        _embed_png_metadata(temp_path, spec, placeholder=not real_render)
        proof = _render_proof(render_input, _sha256(temp_path)) if real_render and cache_marker is not None else None
        temp_path.replace(final_path)
        if cache_marker is not None:
            if proof is None:
                cache_marker.unlink(missing_ok=True)
            else:
                _publish_render_proof(cache_marker, proof)
    finally:
        temp_path.unlink(missing_ok=True)
