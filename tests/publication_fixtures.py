"""Small, byte-bound release inputs for publication preflight tests."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from typing import Any

from PIL import Image

from audit_fixtures import prepare_audit_pdf
import build_pipeline as build

MANIFEST = Path("output/reports/artifact_manifest.json")
RECEIPT = Path("output/reports/snapshots/reader-template-stage.json")
COMPOSITION = Path("output/reports/manuscript_composition.json")
INTRO_PAGE = f"output/web/orientation__introduction~{sha256(b'orientation/introduction.md').hexdigest()}.html"


def _fingerprint(path: Path) -> dict[str, Any]:
    content = path.read_bytes()
    return {"sha256": sha256(content).hexdigest(), "size_bytes": len(content)}


def write_receipt(root: Path, manifest: dict[str, Any], receipt: dict[str, Any]) -> None:
    """Bind the exact stage record, so tests can exercise validation beyond the outer hash."""
    target = root / RECEIPT
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest["producer"].update(template_stage_sha256=_fingerprint(target)["sha256"], template_stable_count=len(receipt["entries"]))
    (root / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")


def _write_composition(root: Path, names: list[str]) -> None:
    ordered = [{"ordinal": i, "path": f"output/manuscript/{name}", **_fingerprint(root / "output/manuscript" / name)} for i, name in enumerate(names, 1)]
    ordered_bytes = "".join("{ordinal}\0{path}\0{size_bytes}\0{sha256}\n".format(**row) for row in ordered).encode()
    digest = sha256(ordered_bytes).hexdigest()
    combined = "output/web/_combined_manuscript.md"
    fingerprint = _fingerprint(root / combined)
    data = {
        "schema_version": "template-manuscript-composition-v1",
        "algorithm": "web-renderer-source-context-v2",
        "project": "AGEINT",
        "input_root_kind": "hydrated",
        "ordered_inputs": ordered,
        "ordered_inputs_sha256": digest,
        "combined_path": combined,
        "combined_size_bytes": fingerprint["size_bytes"],
        "combined_sha256": fingerprint["sha256"],
        "binding_sha256": sha256(f"{digest}\0{combined}\0{fingerprint['sha256']}\n".encode()).hexdigest(),
    }
    (root / COMPOSITION).write_text(json.dumps(data), encoding="utf-8")


def prepare_bound_render(root: Path) -> dict[str, Any]:
    """Create a scratch reader and both stage records with actual file digests."""
    output = root / "output"
    for name in ("data", "manuscript/orientation", "figures", "pdf", "web/assets", "reports"):
        (output / name).mkdir(parents=True, exist_ok=True)
    manuscript = output / "manuscript"
    names = ["fixture.md", "orientation/unit_intro.md", "orientation/introduction.md"]
    for name in names:
        (manuscript / name).write_text(f"# {Path(name).stem}\n\nClean text.\n", encoding="utf-8")
    config = {"front_matter": {"files": [{"file": "fixture.md"}]}, "units": [{"directory": "orientation", "chapters": [{"file": "introduction.md"}]}], "appendices": {"reference": []}}
    (manuscript / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
    (manuscript / "references.bib").write_text("@book{fixture, title={Fixture}}\n", encoding="utf-8")
    figure = output / "figures" / "fixture.png"
    Image.new("RGB", (32, 32), "navy").save(figure)
    row = {"label": "fig:fixture", "kind": "python", "provenance": {"source": "fixture"}, "output_path": "output/figures/fixture.png", "sha256": sha256(figure.read_bytes()).hexdigest()}
    (figure.parent / "figure_registry.json").write_text(json.dumps({"schema_version": "1.5", "figures": [row]}), encoding="utf-8")
    combined = "\n".join((manuscript / name).read_text(encoding="utf-8") for name in names)
    (output / "pdf" / "_combined_manuscript.md").write_text(combined, encoding="utf-8")
    (output / "pdf" / "_combined_manuscript.tex").write_text("\\section{Fixture}\nClean text.\n", encoding="utf-8")
    (output / "pdf" / "_combined_manuscript.bbl").write_text("\\bibitem{fixture} Fixture.\n", encoding="utf-8")
    copyfile(manuscript / "references.bib", output / "pdf/references.bib")
    (output / "web" / "_combined_manuscript.md").write_text(combined, encoding="utf-8")
    unit = f"output/web/orientation__unit_intro~{sha256(b'orientation/unit_intro.md').hexdigest()}.html"
    for page in ("output/web/index.html", "output/web/manuscript__fixture.html", unit, INTRO_PAGE):
        (root / page).write_bytes(b"<p>Introduction</p>")
    assets = ["output/web/favicon.ico", "output/web/assets/source-web-fonts.js"]
    for asset in assets:
        (root / asset).write_bytes(b"Web resource")
    _write_composition(root, names)
    prepare_audit_pdf(root, stale_pdf=False)
    copyfile(output / "pdf" / "AGEINT_combined.pdf", root / "AGEINT.pdf")

    inputs = set(build._iter_managed_output_paths(output, build._BUILD_OUTPUT_SUFFIXES))
    stamp = {"schema_version": 2, "source_digest": "e" * 64, "output_digest": build._content_digest(output, inputs)}
    (output / build.BUILD_STAMP_PATH).write_text(json.dumps(stamp, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    before = {"stage_num": 2, "stage_name": "Project Analysis", "timestamp": "2026-06-14T00:01:00+00:00", "contract_match": True}
    after = {"stage_num": 3, "stage_name": "PDF Rendering", "timestamp": "2026-06-14T00:06:00+00:00", "contract_match": True}
    entries = [{**before, "path": f"output/{path}", **_fingerprint(output / path)} for path in sorted(inputs)]
    for directory in ("pdf", "web"):
        for path in sorted((output / directory).iterdir()):
            if path.is_file() and path.name != "favicon.ico":
                entries.append({**after, "path": path.relative_to(root).as_posix(), **_fingerprint(path)})
    native = [{**entry, **after, "timestamp": ""} for entry in entries if not entry["path"].startswith(("output/pdf/references", "output/pdf/_combined_manuscript."))]
    for extra in (*assets, COMPOSITION.as_posix(), "output/data/build_stamp.json"):
        native.append({**after, "timestamp": "", "path": extra, **_fingerprint(root / extra)})
    producer = {
        "ageint_base": "a" * 40,
        "template_commit": "b" * 40,
        "render_command": ["scripts/pipeline/stage_03_render.py", "--project", "AGEINT", "--skip-manuscript-hydration"],
        "stamp": stamp,
        "exit_code": 0,
        "started_utc": "2026-06-14T00:02:00+00:00",
        "finished_utc": "2026-06-14T00:05:00+00:00",
        "template_stable_issues": [],
    }
    payload = {"producer": producer, "entries": entries, "issues": []}
    write_receipt(root, payload, {"inventory_mode": "stable-local-output-v1", "entries": native, "issues": []})
    return payload
