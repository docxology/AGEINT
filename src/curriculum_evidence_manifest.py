"""Generate the deterministic curriculum evidence manifest for AGEINT."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import yaml

from curriculum import load_curriculum
from manuscript_manifest import build_manuscript_manifest

_TOKEN = re.compile(r"\{\{[^{}]+\}\}|<<[A-Z][A-Z0-9_]+>>")
_DEFAULT_TESTS = (
    "tests/test_manuscript_manifest.py",
    "tests/test_manuscript_inventory_quality.py",
    "tests/test_manuscript_crossrefs.py",
)
_KIND_TESTS = {
    "abstract": _DEFAULT_TESTS,
    "orientation": (*_DEFAULT_TESTS, "tests/test_manuscript_variables.py"),
    "method": _DEFAULT_TESTS,
    "part": _DEFAULT_TESTS,
    "chapter": (*_DEFAULT_TESTS, "tests/test_curriculum.py"),
    "appendix": _DEFAULT_TESTS,
    "references": _DEFAULT_TESTS,
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_manifest(project_root: Path) -> dict[str, object]:
    root = Path(project_root).resolve()
    config_path = root / "docs" / "manuscript" / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    reading_order = []
    for name in config.get("files", []):
        path = root / "docs" / "manuscript" / name
        reading_order.append({"path": f"docs/manuscript/{name}", "sha256": _sha256(path)})
    manifest = build_manuscript_manifest(load_curriculum(root / "data" / "curriculum"))
    sections = []
    for section in manifest.sections:
        template_rel = f"docs/manuscript/templates/{section.template_name}"
        template_path = root / template_rel
        template_text = template_path.read_text(encoding="utf-8") if template_path.is_file() else ""
        tests = [rel for rel in _KIND_TESTS.get(section.kind, _DEFAULT_TESTS) if (root / rel).is_file()]
        sections.append(
            {
                "order": section.order,
                "kind": section.kind,
                "title": section.title,
                "relative_path": section.relative_path,
                "section_label": section.section_label,
                "template": template_rel,
                "template_sha256": _sha256(template_path) if template_path.is_file() else None,
                "token_groups": sorted(set(_TOKEN.findall(template_text))),
                "validation_tests": tests,
            }
        )
    return {
        "schema_version": 1,
        "generator": "scripts/build_curriculum_evidence_manifest.py",
        "project": "AGEINT",
        "manuscript_config": {
            "path": "docs/manuscript/config.yaml",
            "sha256": _sha256(config_path),
        },
        "bibliography": {
            "path": "docs/manuscript/references.bib",
            "sha256": _sha256(root / "docs" / "manuscript" / "references.bib"),
        },
        "reading_order_sources": reading_order,
        "curriculum_data": {
            "metadata": {"path": "data/curriculum/metadata.json", "sha256": _sha256(root / "data" / "curriculum" / "metadata.json")},
            "stats": {"path": "data/curriculum/stats.json", "sha256": _sha256(root / "data" / "curriculum" / "stats.json")},
        },
        "sections": sections,
    }


def render_manifest(project_root: Path) -> str:
    """Keep one record per line for readable diffs and bounded inventories."""
    manifest = build_manifest(project_root)
    sections = manifest.pop("sections")
    header = json.dumps(manifest, indent=2).removesuffix("\n}")
    rows = ",\n".join("    " + json.dumps(section) for section in sections)
    return header + ',\n  "sections": [\n' + rows + "\n  ]\n}\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--check", action="store_true", help="fail if the committed manifest is stale")
    args = parser.parse_args(argv)
    target = args.root / "docs" / "evidence" / "curriculum_evidence_manifest.json"
    rendered = render_manifest(args.root)
    if args.check:
        current = target.read_text(encoding="utf-8") if target.is_file() else ""
        if current != rendered:
            print(f"curriculum evidence manifest is stale: regenerate {target}")
            return 1
        print(f"curriculum evidence manifest current: {target}")
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered, encoding="utf-8")
    print(f"wrote {target}")
    return 0
