"""Repository documentation contract checks."""

from __future__ import annotations

import json
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_docs_use_working_checkout_template_validation_path() -> None:
    docs = "\n".join(
        path.read_text(encoding="utf-8")
        for path in [
            PROJECT_ROOT / "AGENTS.md",
            PROJECT_ROOT / "docs" / "agent_instructions.md",
            PROJECT_ROOT / "docs" / "faq.md",
            PROJECT_ROOT / "docs" / "quickstart.md",
            PROJECT_ROOT / "docs" / "rendering_pipeline.md",
            PROJECT_ROOT / "docs" / "orchestration_contract.md",
            PROJECT_ROOT / "docs" / "troubleshooting.md",
        ]
    )

    assert "projects/working/AGEINT/output/manuscript" in docs
    assert "projects/AGEINT/output/manuscript" not in docs
    assert "infrastructure.validation.cli prerender projects/working/AGEINT/output/manuscript" in docs


def test_docs_describe_registry_backed_contract_map() -> None:
    docs = "\n".join(
        path.read_text(encoding="utf-8")
        for path in [PROJECT_ROOT / "docs" / "README.md", PROJECT_ROOT / "docs" / "architecture.md", PROJECT_ROOT / "docs" / "orchestration_contract.md", PROJECT_ROOT / "docs" / "quickstart.md"]
    )

    assert "audit_orchestration_contract.py --format json" in docs
    assert "PipelineStageContract" in docs
    assert "AuditContract" in docs
    assert "SourcePackRegistry" in docs
    assert "Mermaid chart types" in docs


def test_docs_figure_counts_match_rendered_registry() -> None:
    registry = json.loads((PROJECT_ROOT / "output" / "figures" / "figure_registry.json").read_text(encoding="utf-8"))
    mermaid_count = sum(1 for figure in registry["figures"] if figure["kind"] == "mermaid")
    jsonl_declared_count = mermaid_count - 17
    docs = "\n".join(path.read_text(encoding="utf-8") for path in [PROJECT_ROOT / "docs" / "output_inventory.md", PROJECT_ROOT / "docs" / "rendering_pipeline.md"])

    assert registry["figure_count"] == 177
    assert mermaid_count == 115
    assert f"{mermaid_count} Mermaid" in docs
    assert f"{jsonl_declared_count} JSONL-declared" in docs
    assert "114 Mermaid" not in docs
    assert "97 JSONL-declared" not in docs


def test_manuscript_status_does_not_pin_a_stale_revision_or_closed_tracker() -> None:
    status = (PROJECT_ROOT / "docs" / "manuscript" / "MANUSCRIPT_STATUS.md").read_text(encoding="utf-8")

    assert "git rev-parse HEAD" not in status
    assert "issues/23" not in status


def _inventory_scripts(path: Path) -> set[str]:
    names: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\|\s*`([^`]+\.py)`\s*\|", line)
        if match:
            names.add(match.group(1))
    return names


def test_script_inventories_match_scripts_directory() -> None:
    actual = {path.name for path in (PROJECT_ROOT / "scripts").glob("*.py")}

    for relative in ("scripts/README.md", "scripts/AGENTS.md"):
        inventory = _inventory_scripts(PROJECT_ROOT / relative)
        assert inventory == actual, f"{relative} inventory drift: missing={sorted(actual - inventory)} extra={sorted(inventory - actual)}"


def test_codemeta_python_floor_matches_pyproject() -> None:
    codemeta = json.loads((PROJECT_ROOT / "codemeta.json").read_text(encoding="utf-8"))
    pyproject = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert codemeta["runtimePlatform"] == "Python 3.11+"
    assert 'requires-python = ">=3.11"' in pyproject


def test_figure_guide_matches_pillow_renderers() -> None:
    guide = (PROJECT_ROOT / "src" / "figures" / "AGENTS.md").read_text(encoding="utf-8")
    pyproject = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert "matplotlib" not in guide
    assert "Pillow" in guide
    assert "pillow" in pyproject
    assert "matplotlib" not in pyproject


def test_assurance_example_figure_link_resolves_in_repo() -> None:
    example = PROJECT_ROOT / "docs" / "examples" / "assurance-note"
    fragment = (example / "02_results.md").read_text(encoding="utf-8")
    links = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", fragment)

    assert links, "assurance example has no figure link"
    for link in links:
        assert (example / link).is_file(), f"unresolved assurance image link: {link}"


def test_assurance_example_staging_rewrites_figure_link() -> None:
    import importlib.util

    path = PROJECT_ROOT / "docs" / "examples" / "assurance-note" / "stage.py"
    spec = importlib.util.spec_from_file_location("_ageint_assurance_stage", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fragment = (path.parent / "02_results.md").read_text(encoding="utf-8")

    rewritten = module.rewrite_figure_link(fragment)

    assert "](../figures/assurance-outcomes.png)" in rewritten
    assert "](assurance-outcomes.png)" not in rewritten


def test_external_runner_reports_are_not_committed() -> None:
    reports = PROJECT_ROOT / "output" / "reports"
    stale = [
        "test_results.json",
        "test_results.md",
        "validation_report.json",
        "validation_report.md",
        "pipeline_report.json",
        "pipeline_report.html",
        "pipeline_report.md",
        "telemetry.json",
        "telemetry.txt",
        "pause_recommendations.json",
        "lessons.jsonl",
        "lessons.md",
        "next_run_context.md",
        "log_summary.txt",
        "output_statistics.json",
        "output_statistics.txt",
        "evidence_registry.json",
    ]

    present = [name for name in stale if (reports / name).exists()]
    assert present == []
    assert sorted((reports / "snapshots").glob("stage-0*.json")) == []

    readme = (reports / "README.md").read_text(encoding="utf-8").lower()
    assert "not committed" in readme
    gitignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "output/reports/test_results.*" in gitignore


def test_docs_headings_are_informative_outside_code_fences() -> None:
    banned = {
        "see also",
        "source rules",
        "required evidence",
        "build command",
        "workflow",
        "gates",
        "contract",
        "verification",
        "layout",
        "resolution",
        "tokens",
        "figures",
        "citations",
        "cross-references",
        "safety boundary",
        "support rows",
        "registry objects",
        "retained records",
        "allowed contexts",
        "safe substitutes",
        "executive verdict",
    }
    failures: list[str] = []
    heading_re = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
    for path in sorted((PROJECT_ROOT / "docs").glob("*.md")):
        in_fence = False
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            match = heading_re.match(line)
            if match and match.group(2).strip().lower() in banned:
                failures.append(f"{path.relative_to(PROJECT_ROOT)}:{line_number}: {line}")

    assert failures == []
