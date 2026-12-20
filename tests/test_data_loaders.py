"""Tests for declarative YAML loaders in ``src/_data_loaders.py``."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from shutil import copyfile
from textwrap import dedent

import pytest

from _data_loaders import (
    artifact_keyword_routes,
    artifact_risk_category_prompts,
    category_concept_frames,
    concept_keyword_routes,
    domain_concept_routes,
    evidence_category_prompts,
    evidence_keyword_routes,
    merged_concept_keyword_routes,
    misconception_fallbacks,
    misconception_risk_templates,
    module_architecture,
    risk_why_failure_hints,
    topic_prompt_routes_payload,
    topic_rotation_templates_payload,
    topic_risk_routes_payload,
    why_it_matters_templates,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_absent_concept_route_supplement_loads_and_validates(cli_project: Path) -> None:
    (cli_project / "data" / "concept_routes_supplement.yaml").unlink(missing_ok=True)
    loader_check = dedent("""\
        import sys
        from pathlib import Path

        import yaml

        sys.path.insert(0, "src")
        from _data_loaders import (
            category_concept_frames,
            concept_keyword_routes,
            concept_keyword_routes_b,
            domain_concept_routes,
            merged_concept_keyword_routes,
        )

        payload = yaml.safe_load(Path("data/concept_routes.yaml").read_text(encoding="utf-8"))
        primary = tuple((tuple(row["keywords"]), row["frame"]) for row in payload["concept_keyword_routes"])
        assert primary
        assert concept_keyword_routes() == primary
        assert merged_concept_keyword_routes() == primary
        assert concept_keyword_routes_b() == ()
        assert domain_concept_routes() == ()
        assert category_concept_frames() == {}
        """)
    for command in (("-c", loader_check), ("scripts/validate_declarative_yaml.py",)):
        result = subprocess.run([sys.executable, *command], cwd=cli_project, capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr or result.stdout


@pytest.mark.parametrize(
    ("filename", "content", "error"),
    [
        ("concept_routes.yaml", None, "FileNotFoundError"),
        ("concept_routes_supplement.yaml", "[]\n", "Expected mapping"),
        ("concept_routes_supplement.yaml", "{}\n", "Missing concept-route section"),
    ],
    ids=["missing-primary", "invalid-supplement-mapping", "missing-supplement-sections"],
)
def test_concept_routes_reject_missing_primary_or_invalid_supplement(tmp_path: Path, filename: str, content: str | None, error: str) -> None:
    (tmp_path / "src").mkdir()
    copyfile(PROJECT_ROOT / "src" / "_data_loaders.py", tmp_path / "src" / "_data_loaders.py")
    data = tmp_path / "data"
    data.mkdir()
    copyfile(PROJECT_ROOT / "data" / "concept_routes.yaml", data / "concept_routes.yaml")
    path = data / filename
    if content is None:
        path.unlink()
    else:
        path.write_text(content, encoding="utf-8")

    loader_check = "import sys; sys.path.insert(0, 'src'); from _data_loaders import merged_concept_keyword_routes; merged_concept_keyword_routes()"
    result = subprocess.run([sys.executable, "-c", loader_check], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert result.returncode != 0
    assert error in result.stderr


def test_concept_route_loaders_return_non_empty_tuples() -> None:
    assert concept_keyword_routes()
    assert domain_concept_routes()
    assert merged_concept_keyword_routes()


def test_category_concept_frames_maps_categories() -> None:
    frames = category_concept_frames()
    assert frames
    assert all(isinstance(key, str) and isinstance(value, str) for key, value in frames.items())


def test_module_architecture_returns_four_fields() -> None:
    inputs, transforms, outputs, failures = module_architecture("agentic_ai_governance")
    assert inputs
    assert transforms
    assert outputs
    assert failures


def test_module_architecture_falls_back_to_default_profile() -> None:
    inputs, transforms, outputs, failures = module_architecture("unknown_profile_slug")
    assert all((inputs, transforms, outputs, failures))


def test_topic_risk_routes_payload_has_rule_lists() -> None:
    payload = topic_risk_routes_payload()
    assert len(payload["topic_rules"]) >= 30
    assert len(payload["chapter_context_rules"]) >= 8


def test_transfer_task_keyword_routes_loaded() -> None:
    from _data_loaders import transfer_task_keyword_routes

    routes = transfer_task_keyword_routes()
    assert routes
    assert any("active inference" in keywords for keywords, _ in routes)


def test_topic_prompt_routes_payload_has_required_sections() -> None:
    payload = topic_prompt_routes_payload()
    for key in ("evidence_category_prompts", "evidence_keyword_routes", "artifact_keyword_routes", "artifact_risk_category_prompts"):
        assert isinstance(payload[key], list)
        assert payload[key]


def test_topic_prompt_route_loaders_return_non_empty() -> None:
    assert evidence_category_prompts()
    assert evidence_keyword_routes()
    assert artifact_keyword_routes()
    assert artifact_risk_category_prompts()


def test_topic_rotation_templates_payload_has_required_sections() -> None:
    payload = topic_rotation_templates_payload()
    for key in ("why_it_matters_templates", "risk_why_failure_hints", "misconception_fallbacks", "misconception_risk_templates", "misconception_keyword_routes", "transfer_task_keyword_routes"):
        assert isinstance(payload[key], list)
        assert payload[key]


def test_topic_rotation_template_loaders_return_non_empty() -> None:
    assert why_it_matters_templates()
    assert risk_why_failure_hints()
    assert misconception_fallbacks()
    assert misconception_risk_templates()
    from _data_loaders import misconception_keyword_routes

    assert misconception_keyword_routes()


def test_coursebook_profiles_payload_returns_fourteen_rows() -> None:
    from _data_loaders import coursebook_profiles_payload

    rows = coursebook_profiles_payload()
    assert len(rows) == 14
    sample = rows[0]
    assert sample["identifier"]
    assert sample["vocabulary"]


def test_build_coursebook_profiles_returns_typed_profiles() -> None:
    from intelligence_content._06_part import COURSEBOOK_PROFILES

    assert len(COURSEBOOK_PROFILES) == 14
    sample = COURSEBOOK_PROFILES["analytic_tradecraft"]
    assert sample.identifier == "analytic_tradecraft"
    assert sample.vocabulary


def test_safety_artifact_table_names_match_yaml() -> None:
    from _data_loaders import SAFETY_ARTIFACT_TABLE_NAMES, safety_artifact_tables_payload

    payload = safety_artifact_tables_payload()
    assert set(payload) == set(SAFETY_ARTIFACT_TABLE_NAMES)
    assert len(SAFETY_ARTIFACT_TABLE_NAMES) == 17


def test_safety_artifact_table_loader_returns_rows() -> None:
    from _data_loaders import safety_artifact_table

    rows = safety_artifact_table("SAFE_SUBSTITUTION_PATTERNS")
    assert rows
    assert "motif" in rows[0]
