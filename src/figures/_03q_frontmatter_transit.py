from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from agency_source_coverage import collect_agency_source_coverage
from curriculum import Curriculum
from source_metadata import collect_source_metadata
from source_refresh_due import collect_source_refresh_due

from ._04_part import _font, _pil_modules, _validate_png_asset
from ._05_visual_style import INK, MUTED, PALETTE, SOFT_PALETTE

FRONTMATTER_OUTPUT_PATH = Path("output/figures/frontmatter/ageint-evidence-transit-map.png")
_STATUS_COLORS = {"pass": ("#3f6212", "#ecfccb"), "fail": ("#991b1b", "#fee2e2"), "count": (MUTED, "#f1f5f9")}


def render_evidence_transit_map(project_root: Path, curriculum: Curriculum, *, figure_count: int, generated_markdown_files: int) -> Path:
    """Render the non-numbered page-two AGEINT evidence transit map."""

    root = Path(project_root)
    output = root / FRONTMATTER_OUTPUT_PATH
    output.parent.mkdir(parents=True, exist_ok=True)

    telemetry = _collect_telemetry(root, curriculum, figure_count=figure_count, generated_markdown_files=generated_markdown_files)
    metadata = _frontmatter_metadata(telemetry)

    image_mod, draw_mod, font_mod, _ = _pil_modules()
    pnginfo_mod = __import__("PIL.PngImagePlugin", fromlist=["PngInfo"])

    size = 2200
    canvas = image_mod.new("RGB", (size, size), "#f8fafc")
    draw = draw_mod.Draw(canvas)

    _draw_map_background(draw, size)
    _draw_header(draw, font_mod)
    _draw_column_labels(draw, font_mod)
    _draw_rails(draw)
    _draw_source_reservoirs(draw, font_mod, telemetry)
    _draw_switchyard(draw, font_mod)
    _draw_verifier_gates(draw, font_mod, telemetry)
    _draw_output_artifacts(draw, font_mod, telemetry)
    _draw_boundary_footer(draw, font_mod)

    png_info = pnginfo_mod.PngInfo()
    for key, value in {
        "AGEINT.Kind": metadata["kind"],
        "AGEINT.Title": metadata["title"],
        "AGEINT.OutputPath": metadata["output_path"],
        "AGEINT.NonNumbered": str(metadata["non_numbered"]).lower(),
        "AGEINT.Description": metadata["description"],
        "AGEINT.Provenance": json.dumps(metadata["provenance"], sort_keys=True),
    }.items():
        png_info.add_text(key, value, zip=len(value) > 180)
    canvas.save(output, format="PNG", compress_level=3, pnginfo=png_info)
    _validate_png_asset(output)
    output.with_suffix(".json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output


def _collect_telemetry(project_root: Path, curriculum: Curriculum, *, figure_count: int, generated_markdown_files: int) -> dict[str, Any]:
    source_metadata = collect_source_metadata(project_root).payload
    source_refresh = collect_source_refresh_due(project_root).payload
    agency_coverage = collect_agency_source_coverage(project_root).payload
    stats = curriculum.stats
    metadata_summary = source_metadata["summary"]
    refresh_summary = source_refresh["summary"]
    agency_summary = agency_coverage["summary"]
    return {
        "curriculum": {
            "parts": stats["parts"],
            "modules": stats["chapters"],
            "appendices": stats["appendices"],
            "patterns": stats["patterns"],
            "references": stats["references"],
        },
        "source_metadata": {
            **_gate_verdict(source_metadata),
            "records": metadata_summary["metadata_records"],
            "intelligence_anchors": metadata_summary["intelligence_anchor_count"],
            "support_anchors": metadata_summary["source_quality_anchor_count"],
            "blank_lanes": metadata_summary["blank_source_lane_count"],
            "blank_tiers": metadata_summary["blank_source_tier_count"],
            "fallback_rows": metadata_summary["fallback_dependent_row_count"],
            "support_semantic_issues": metadata_summary["source_quality_semantic_issue_count"],
        },
        "source_freshness": {
            **_gate_verdict(source_refresh),
            "as_of": source_refresh["as_of"],
            "rows": refresh_summary["row_count"],
            "due_or_stale": refresh_summary["due_or_stale_count"],
            "due_soon": refresh_summary["due_soon_count"],
            "missing_dates": refresh_summary["missing_checked_as_of_count"],
            "future_dates": refresh_summary["flag_counts"].get("future_checked_as_of", 0),
            "unknown_cadence": refresh_summary["unknown_cadence_count"],
        },
        "agency_source_routing": {
            **_gate_verdict(agency_coverage),
            "new_official_us_ic_anchors": agency_summary["new_official_us_ic_anchor_count"],
            "routed": agency_summary["profile_routed_new_anchor_count"],
            "unrouted": agency_summary["unrouted_new_anchor_count"],
            "missing_metadata": agency_summary["missing_required_metadata_count"],
            "global_issues": agency_coverage["global_issue_count"],
        },
        "outputs": {"registered_figures": figure_count, "generated_markdown_files": generated_markdown_files, "status": "count"},
    }


def _gate_verdict(report: dict[str, Any]) -> dict[str, Any]:
    ok = report["ok"]
    return {"ok": ok, "status": "pass" if ok else "fail", "issue_rows": report["issue_row_count"]}


def _frontmatter_metadata(telemetry: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": "front_matter_visual",
        "non_numbered": True,
        "title": "AGEINT Evidence Transit Map",
        "output_path": FRONTMATTER_OUTPUT_PATH.as_posix(),
        "description": (
            "Deterministic non-numbered page-two visual for the AGEINT PDF publishing "
            "information page. The map summarizes artifact telemetry and verification "
            "boundaries without claiming model performance, public release, publication "
            "certification, or learning outcomes."
        ),
        "provenance": {
            "renderer": "python_pillow",
            "source": ("data/curriculum/, source metadata, source refresh due, agency source coverage, generated figure registry, and generated manuscript files"),
            "telemetry": telemetry,
        },
    }


def _draw_map_background(draw: Any, size: int) -> None:
    for offset in range(0, size + 1, 110):
        color = "#e6eef7" if offset % 220 else "#d7e3ef"
        draw.line((offset, 0, offset, size), fill=color, width=2)
        draw.line((0, offset, size, offset), fill=color, width=2)
    draw.rectangle((56, 56, size - 56, size - 56), outline="#94a3b8", width=4)
    draw.rectangle((88, 88, size - 88, size - 88), outline="#d1dbe8", width=2)


def _draw_header(draw: Any, font_mod: Any) -> None:
    draw.rounded_rectangle((150, 135, 2050, 330), radius=44, fill="#0f172a", outline="#334155", width=5)
    draw.text((215, 180), "AGEINT EVIDENCE TRANSIT MAP", fill="#f8fafc", font=_transit_font(font_mod, 58))
    draw.text((218, 255), "source reservoirs -> claim packet station -> verifier gates -> generated artifacts", fill="#cbd5e1", font=_transit_font(font_mod, 29))


def _draw_column_labels(draw: Any, font_mod: Any) -> None:
    labels = [(235, "SOURCE RESERVOIRS", PALETTE[0]), (760, "CLAIM SWITCHYARD", PALETTE[3]), (1275, "VERIFIER GATES", PALETTE[1]), (1770, "OUTPUT ARTIFACTS", PALETTE[2])]
    for x, label, color in labels:
        draw.text((x, 390), label, fill=color, font=_transit_font(font_mod, 27))
        draw.line((x, 428, x + 310, 428), fill=color, width=6)


def _draw_rails(draw: Any) -> None:
    rail_specs = [("#2563eb", 544, 1026), ("#0f766e", 709, 1176), ("#b45309", 874, 1326), ("#7c3aed", 1039, 1476)]
    for color, source_y, gate_y in rail_specs:
        _draw_polyline(draw, ((560, source_y), (700, source_y), (735, source_y), (735, gate_y), (1225, gate_y), (1588, gate_y), (1650, gate_y)), color)


def _draw_source_reservoirs(draw: Any, font_mod: Any, telemetry: dict[str, Any]) -> None:
    curriculum = telemetry["curriculum"]
    metadata = telemetry["source_metadata"]
    agency = telemetry["agency_source_routing"]
    cards = [
        (
            "Curriculum spine",
            f"{curriculum['parts']} parts | {curriculum['modules']} modules",
            (f"{curriculum['appendices']} appendices | {curriculum['patterns']} governed patterns",),
            PALETTE[0],
            480,
        ),
        (
            "Source anchors",
            f"{metadata['records']} anchor metadata records",
            (f"{metadata['intelligence_anchors']} intelligence anchors", f"{metadata['support_anchors']} source-quality support anchors"),
            PALETTE[1],
            645,
        ),
        ("Guide references", f"{curriculum['references']} parsed references", ("Source identity lock preserves AGEINT keys",), PALETTE[2], 810),
        (
            "Agency source packs",
            f"{agency['new_official_us_ic_anchors']} US IC expansion anchors",
            (f"{agency['routed']} anchors routed to profiles",),
            PALETTE[3],
            975,
        ),
    ]
    for title, value, body, color, y in cards:
        _draw_station_card(draw, font_mod, (170, y, 570, y + 128), title, value, body, color)


def _draw_switchyard(draw: Any, font_mod: Any) -> None:
    box = (735, 550, 1145, 1510)
    draw.rounded_rectangle(box, radius=54, fill="#ffffff", outline="#7c3aed", width=6)
    draw.text((815, 615), "CLAIM", fill="#4c1d95", font=_transit_font(font_mod, 48))
    draw.text((795, 670), "PACKET", fill="#4c1d95", font=_transit_font(font_mod, 48))
    draw.text((770, 725), "SWITCHYARD", fill="#4c1d95", font=_transit_font(font_mod, 38))
    packets = [
        (("source key",), "#ede9fe"),
        (("claim scope",), "#dbeafe"),
        (("caveat",), "#fef3c7"),
        (("reviewer",), "#ccfbf1"),
        (("refresh", "trigger"), "#ffe4e6"),
        (("output route",), "#e0f2fe"),
    ]
    for index, (labels, fill) in enumerate(packets):
        x0 = 790 + (index % 2) * 170
        y0 = 850 + (index // 2) * 142
        draw.rounded_rectangle((x0, y0, x0 + 145, y0 + 92), radius=22, fill=fill, outline="#94a3b8", width=3)
        first_y = y0 + (92 - 26 * len(labels)) // 2
        for label_index, label in enumerate(labels):
            y = first_y + 26 * label_index
            _draw_fitted_line(draw, font_mod, (x0 + 12, y, x0 + 133, y + 26), label, size=24, fill=INK, centered=True)
    draw.rounded_rectangle((780, 1295, 1100, 1415), radius=30, fill="#f8fafc", outline="#7c3aed", width=4)
    for index, line in enumerate(("Only bounded, cited,", "reviewable packets", "can leave the yard.")):
        y = 1310 + index * 30
        _draw_fitted_line(draw, font_mod, (800, y, 1080, y + 30), line, size=25, fill=MUTED, centered=True)


def _draw_verifier_gates(draw: Any, font_mod: Any, telemetry: dict[str, Any]) -> None:
    metadata = telemetry["source_metadata"]
    freshness = telemetry["source_freshness"]
    agency = telemetry["agency_source_routing"]
    outputs = telemetry["outputs"]
    gates = [
        (
            "Metadata gate",
            metadata["status"],
            (
                f"{metadata['records']} anchor records | {metadata['issue_rows']} issue rows",
                f"{metadata['blank_lanes']} blank lanes | {metadata['blank_tiers']} blank tiers",
                f"{metadata['fallback_rows']} fallback rows | {metadata['support_semantic_issues']} support issues",
            ),
            PALETTE[1],
        ),
        (
            "Freshness gate",
            freshness["status"],
            (
                f"As of {freshness['as_of']} | {freshness['rows']} source rows",
                f"{freshness['due_or_stale']} due or stale | {freshness['due_soon']} due soon",
                f"{freshness['missing_dates']} missing/invalid dates | {freshness['future_dates']} future dates",
                f"{freshness['unknown_cadence']} unknown cadence | {freshness['issue_rows']} blocking rows",
            ),
            PALETTE[0],
        ),
        (
            "Agency coverage",
            agency["status"],
            (
                f"{agency['routed']} anchors routed to profiles",
                f"{agency['unrouted']} unrouted | {agency['missing_metadata']} missing fields",
                f"{agency['issue_rows']} issue rows | {agency['global_issues']} audit-wide issues",
            ),
            PALETTE[3],
        ),
        (
            "Artifact counts",
            outputs["status"],
            (f"{outputs['registered_figures']} registered figures", f"{outputs['generated_markdown_files']} generated Markdown files"),
            MUTED,
        ),
    ]
    for index, (title, status, lines, color) in enumerate(gates):
        y = 956 + index * 150
        _draw_gate_card(draw, font_mod, (1195, y, 1595, y + 140), title, status, lines, color)


def _draw_output_artifacts(draw: Any, font_mod: Any, telemetry: dict[str, Any]) -> None:
    outputs = telemetry["outputs"]
    artifacts = [
        ("Semantic manuscript", f"{outputs['generated_markdown_files']} generated Markdown files", "Labels, citations, and reader routes", PALETTE[0], 1026),
        ("Figure system", f"{outputs['registered_figures']} numbered registry figures", "Front-matter visuals are not numbered", PALETTE[1], 1176),
        ("Evidence reports", "Source and build audits", "Metadata, freshness, agency coverage, and quality", PALETTE[3], 1326),
        ("PDF front matter", "Cover and page-two map", "Publishing information includes a telemetry caveat", PALETTE[2], 1476),
    ]
    for title, value, body, color, y in artifacts:
        _draw_terminal_card(draw, font_mod, (1615, y - 62, 2045, y + 60), title, value, body, color)


def _draw_boundary_footer(draw: Any, font_mod: Any) -> None:
    draw.rounded_rectangle((155, 2055, 2045, 2130), radius=28, fill="#fff1f2", outline="#be123c", width=4)
    _draw_fitted_line(draw, font_mod, (195, 2072, 495, 2113), "INTERPRETATION LIMIT", size=23, fill="#9f1239")
    _draw_fitted_line(
        draw,
        font_mod,
        (515, 2072, 2005, 2113),
        "Artifact telemetry only; no model performance, learning-outcome, public-release, or publication certification claim.",
        size=25,
        fill="#9f1239",
    )


def _draw_station_card(draw: Any, font_mod: Any, box: tuple[int, int, int, int], title: str, value: str, body: tuple[str, ...], color: str) -> None:
    x0, y0, x1, _ = box
    draw.rounded_rectangle(box, radius=26, fill="#ffffff", outline=color, width=5)
    draw.ellipse((x1 - 50, y0 + 16, x1 - 22, y0 + 44), fill=color)
    _draw_fitted_line(draw, font_mod, (x0 + 25, y0 + 16, x1 - 62, y0 + 44), title.upper(), size=23, fill=color)
    _draw_fitted_line(draw, font_mod, (x0 + 25, y0 + 46, x1 - 23, y0 + 78), value, size=27, fill=INK)
    for index, line in enumerate(body):
        y = y0 + 79 + index * 20
        _draw_fitted_line(draw, font_mod, (x0 + 25, y, x1 - 23, y + 20), line, size=19, fill=MUTED)


def _draw_gate_card(draw: Any, font_mod: Any, box: tuple[int, int, int, int], title: str, status: str, lines: tuple[str, ...], color: str) -> None:
    x0, y0, x1, _ = box
    foreground, badge_fill = _STATUS_COLORS[status]
    accent = color if status == "pass" else foreground
    draw.rounded_rectangle(box, radius=24, fill="#fff7f7" if status == "fail" else "#ffffff", outline=accent, width=5)
    badge = (x1 - 101, y0 + 13, x1 - 22, y0 + 44)
    draw.rounded_rectangle(badge, radius=14, fill=badge_fill, outline=foreground, width=2)
    _draw_fitted_line(draw, font_mod, badge, status.upper(), size=19, fill=foreground, centered=True)
    _draw_fitted_line(draw, font_mod, (x0 + 22, y0 + 12, x1 - 113, y0 + 44), title.upper(), size=23, fill=accent)
    for index, line in enumerate(lines):
        y = y0 + 47 + index * 20
        _draw_fitted_line(draw, font_mod, (x0 + 22, y, x1 - 22, y + 20), line, size=20, fill=INK if index == 0 else MUTED)


def _draw_terminal_card(draw: Any, font_mod: Any, box: tuple[int, int, int, int], title: str, value: str, body: str, color: str) -> None:
    x0, y0, x1, _ = box
    draw.rounded_rectangle(box, radius=24, fill=SOFT_PALETTE[PALETTE.index(color) % len(SOFT_PALETTE)], outline=color, width=4)
    _draw_fitted_line(draw, font_mod, (x0 + 22, y0 + 13, x1 - 22, y0 + 41), title.upper(), size=21, fill=color)
    _draw_fitted_line(draw, font_mod, (x0 + 22, y0 + 43, x1 - 22, y0 + 73), value, size=24, fill=INK)
    _draw_fitted_line(draw, font_mod, (x0 + 22, y0 + 76, x1 - 22, y0 + 104), body, size=18, fill=MUTED)


@cache
def _transit_font(font_mod: Any, size: int) -> Any:
    font = _font(font_mod, size)
    return font if getattr(font, "size", None) == size else font_mod.load_default(size=size)


def _draw_fitted_line(
    draw: Any, font_mod: Any, box: tuple[int, int, int, int], text: str, *, size: int, fill: str, centered: bool = False
) -> None:
    """Draw the complete line, fitting actual glyph bounds rather than cutting characters."""
    x0, y0, x1, y1 = box
    for point_size in range(size, 15, -1):
        font = _transit_font(font_mod, point_size)
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        spare_x = x1 - x0 - (right - left)
        spare_y = y1 - y0 - (bottom - top)
        if spare_x >= 0 and spare_y >= 0:
            draw.text((x0 - left + (spare_x // 2 if centered else 0), y0 - top + spare_y // 2), text, font=font, fill=fill)
            return
    raise ValueError(f"Transit map text does not fit: {text!r}")


def _draw_polyline(draw: Any, points: tuple[tuple[int, int], ...], color: str) -> None:
    for start, end in zip(points, points[1:]):
        draw.line((*start, *end), fill=color, width=14)
        draw.line((*start, *end), fill="#ffffff", width=4)
    for x, y in points:
        draw.ellipse((x - 19, y - 19, x + 19, y + 19), fill="#ffffff", outline=color, width=6)


__all__ = ["FRONTMATTER_OUTPUT_PATH", "render_evidence_transit_map"]
