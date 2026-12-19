"""Small, byte-bound release inputs for publication preflight tests."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from typing import Any

from PIL import Image

from audit_fixtures import prepare_audit_pdf

MANIFEST = Path("output/reports/artifact_manifest.json")


def prepare_bound_render(root: Path) -> dict[str, Any]:
    """Create a scratch render with the external runner's staged entry format."""
    output = root / "output"
    for name in ("manuscript", "figures", "pdf", "web", "reports"):
        (output / name).mkdir(parents=True, exist_ok=True)
    manuscript = output / "manuscript"
    chapter = "# Fixture\n\nClean text.\n"
    (manuscript / "fixture.md").write_text(chapter, encoding="utf-8")
    (manuscript / "config.yaml").write_text("paper: {title: Fixture}\n", encoding="utf-8")
    (manuscript / "references.bib").write_text("@book{fixture, title={Fixture}}\n", encoding="utf-8")
    figure = output / "figures" / "fixture.png"
    Image.new("RGB", (32, 32), "navy").save(figure)
    row = {"label": "fig:fixture", "kind": "python", "provenance": {"source": "fixture"}, "output_path": "output/figures/fixture.png", "sha256": sha256(figure.read_bytes()).hexdigest()}
    (figure.parent / "figure_registry.json").write_text(json.dumps({"schema_version": "1.5", "figures": [row]}), encoding="utf-8")
    (output / "pdf" / "_combined_manuscript.md").write_text(chapter, encoding="utf-8")
    (output / "pdf" / "_combined_manuscript.tex").write_text("\\section{Fixture}\nClean text.\n", encoding="utf-8")
    (output / "web" / "_combined_manuscript.md").write_text(chapter, encoding="utf-8")
    prepare_audit_pdf(root, stale_pdf=False)
    copyfile(output / "pdf" / "AGEINT_combined.pdf", root / "AGEINT.pdf")

    entries = []
    for number, stage, directories in ((4, "Project Tests", ("manuscript", "figures")), (6, "PDF Rendering", ("pdf", "web"))):
        for directory in directories:
            for path in sorted((output / directory).iterdir()):
                content = path.read_bytes()
                entries.append(
                    {
                        "contract_match": True,
                        "path": path.relative_to(root).as_posix(),
                        "sha256": sha256(content).hexdigest(),
                        "size_bytes": len(content),
                        "stage_name": stage,
                        "stage_num": number,
                        "timestamp": f"2026-06-14T00:0{number}:00+00:00",
                    }
                )
    payload: dict[str, Any] = {"entries": entries, "issues": []}
    (root / MANIFEST).write_text(json.dumps(payload), encoding="utf-8")
    return payload
