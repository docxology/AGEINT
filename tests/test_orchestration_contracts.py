"""Contract-registry tests for AGEINT orchestration and extension seams."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from contextvars import Context
from dataclasses import replace
from pathlib import Path

import pytest

from audit_contracts import audit_contracts, publication_readiness_audit_check_ids
from build_pipeline import BuildConfig, run_build, run_build_figures
from figures.mermaid_contracts import mermaid_type_contracts, validate_mermaid_source_contract
from intelligence_content import INTELLIGENCE_PROFILES, INTELLIGENCE_RESEARCH_ANCHORS, expanded_profile_anchor_keys
from intelligence_content.source_packs import source_pack_contract_report, source_pack_registry, source_pack_snapshot
from orchestration_audit import collect_orchestration_contract, render_orchestration_contract_markdown
from orchestration_contracts import output_build_sentinels, pipeline_stage_contracts, source_freshness_roots, validate_pipeline_stage_contracts
from test_validate_declarative_yaml import seed_render_tables

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_pipeline_stage_registry_is_complete_acyclic_and_derives_freshness_contracts() -> None:
    validate_pipeline_stage_contracts()
    stages = pipeline_stage_contracts()
    stage_ids = {stage.stage_id for stage in stages}

    assert {"source_validation", "curriculum_build", "variables_and_bibliography", "figures", "manuscript_render", "evidence_transit", "artifact_reports"} <= stage_ids
    assert Path("data") in source_freshness_roots()
    assert Path("src") in source_freshness_roots()
    assert Path("figures/figure_registry.json") in output_build_sentinels()
    assert Path("reports/current_artifact_evidence.json") not in output_build_sentinels()
    assert all(stage.strict_gate for stage in stages)
    assert all(stage.failure_mode for stage in stages)


def test_audit_registry_declares_report_paths_negative_controls_and_readiness_gates() -> None:
    contracts = audit_contracts()
    check_ids = {contract.check_id for contract in contracts}

    assert {
        "reference_quality_ok",
        "scholarship_quality_ok",
        "source_metadata_ok",
        "source_refresh_due_ok",
        "agency_source_coverage_ok",
        "claim_calibration_ok",
        "figure_quality_ok",
        "pdf_quality_ok",
        "rendered_references_resolve",
        "stale_output_scans_clean",
    } <= check_ids
    for contract in contracts:
        assert contract.report_paths
        assert contract.negative_control
        assert contract.purpose
    assert "reference_quality_ok" in publication_readiness_audit_check_ids()
    assert "agency_source_coverage_ok" in publication_readiness_audit_check_ids()


def test_source_pack_registry_validates_known_keys_and_source_class_errors(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "agency_source_packs.yaml").write_text("packs:\n  agency_pack:\n    - official_known\n", encoding="utf-8")
    (data_dir / "research_source_packs.yaml").write_text("packs:\n  research_pack:\n    - scholarly_missing\nprofile_routes:\n  analytic_tradecraft:\n    - research_pack\n", encoding="utf-8")

    report = source_pack_contract_report(tmp_path, known_source_keys={"official_known"})

    assert report["issue_count"] == 1
    assert report["issues"][0]["source_class"] == "research"
    assert report["issues"][0]["issue"] == "unknown_source_key"

    (data_dir / "research_source_packs.yaml").write_text("packs:\n  research_pack:\n    - scholarly_known\n    - scholarly_known\n", encoding="utf-8")
    with pytest.raises(ValueError, match="research source packs entry research_pack has duplicate"):
        source_pack_registry("research", tmp_path)


@pytest.mark.parametrize("source_class", ["agency", "research"])
def test_source_pack_contract_report_names_each_missing_registry(tmp_path: Path, source_class: str) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    other_class = "research" if source_class == "agency" else "agency"
    (data_dir / f"{other_class}_source_packs.yaml").write_text("packs:\n  valid_pack: [known_key]\n", encoding="utf-8")
    missing_path = data_dir / f"{source_class}_source_packs.yaml"

    with pytest.raises(FileNotFoundError) as exc_info:
        source_pack_contract_report(tmp_path)

    assert exc_info.value.filename == str(missing_path)


@pytest.mark.parametrize("source_class", ["agency", "research"])
@pytest.mark.parametrize("payload", ["", "{}", "packs: {}", "packs: []"])
def test_source_pack_registry_requires_nonempty_packs(tmp_path: Path, source_class: str, payload: str) -> None:
    path = tmp_path / "data" / f"{source_class}_source_packs.yaml"
    path.parent.mkdir()
    path.write_text(payload, encoding="utf-8")

    with pytest.raises(ValueError, match="non-empty 'packs' mapping") as exc_info:
        source_pack_registry(source_class, tmp_path)

    assert str(path) in str(exc_info.value)


@pytest.mark.parametrize(
    ("entry", "diagnostic"),
    [
        ("1: [known_key]", "id must be a non-empty string"),
        ('"": [known_key]', "id must be a non-empty string"),
        ('" ": [known_key]', "id must be a non-empty string"),
        ("valid_pack: []", "at least one key"),
        ("valid_pack: [false]", "source key must be a non-empty string"),
        ("valid_pack: [123]", "source key must be a non-empty string"),
        ('valid_pack: [null]', "source key must be a non-empty string"),
        ('valid_pack: [""]', "source key must be a non-empty string"),
        ('valid_pack: [" spaced_key"]', "source key must be a non-empty string"),
    ],
)
def test_source_pack_registry_rejects_invalid_pack_entries(tmp_path: Path, entry: str, diagnostic: str) -> None:
    path = tmp_path / "data" / "agency_source_packs.yaml"
    path.parent.mkdir()
    path.write_text(f"packs:\n  {entry}\n", encoding="utf-8")

    with pytest.raises(ValueError, match=diagnostic) as exc_info:
        source_pack_registry("agency", tmp_path)

    assert str(path) in str(exc_info.value)


@pytest.mark.parametrize(
    ("routes", "error", "diagnostic"),
    [
        ("[]", ValueError, "profile_routes must be a mapping"),
        ('{"": [valid_pack]}', ValueError, "route id must be a non-empty string"),
        ('{" ": [valid_pack]}', ValueError, "route id must be a non-empty string"),
        ("{false: [valid_pack]}", ValueError, "route id must be a non-empty string"),
        ("{profile: []}", ValueError, "at least one pack id"),
        ("{profile: [123]}", ValueError, "pack id must be a non-empty string"),
        ('{profile: [""]}', ValueError, "pack id must be a non-empty string"),
        ("{profile: [valid_pack, valid_pack]}", ValueError, "duplicate pack ids"),
        ("{profile: [missing_pack]}", KeyError, "Unknown research source packs for profile: missing_pack"),
    ],
)
def test_research_source_pack_registry_rejects_invalid_profile_routing(tmp_path: Path, routes: str, error: type[Exception], diagnostic: str) -> None:
    path = tmp_path / "data" / "research_source_packs.yaml"
    path.parent.mkdir()
    path.write_text(f'packs:\n  valid_pack: [known_key]\n  "123": [another_key]\nprofile_routes: {routes}\n', encoding="utf-8")

    with pytest.raises(error, match=diagnostic) as exc_info:
        source_pack_registry("research", tmp_path)

    assert str(path) in str(exc_info.value)


def test_current_source_pack_registry_routes_known_anchor_keys() -> None:
    known_keys = {anchor.key for anchor in INTELLIGENCE_RESEARCH_ANCHORS}
    report = source_pack_contract_report(PROJECT_ROOT, known_source_keys=known_keys)

    assert report["issue_count"] == 0
    by_class = {registry["source_class"]: registry for registry in report["registries"]}
    assert by_class["agency"]["pack_count"] >= 1
    assert by_class["research"]["profile_route_count"] >= 1
    assert all(not Path(registry["path"]).is_absolute() for registry in report["registries"])


def _write_source_packs(root: Path, revision: str) -> None:
    data = root / "data"
    data.mkdir(parents=True, exist_ok=True)
    (data / "agency_source_packs.yaml").write_text(f"packs:\n  agency_pack: [{revision}_agency]\n", encoding="utf-8")
    (data / "research_source_packs.yaml").write_text(f"packs:\n  research_pack: [{revision}_research]\nprofile_routes:\n  scoped_profile: [research_pack]\n", encoding="utf-8")


@pytest.mark.parametrize("build", [run_build, run_build_figures])
def test_builds_pin_pack_routes_and_release_them_on_failure(tmp_path: Path, build: Callable[..., object]) -> None:
    root = tmp_path / "checkout"
    _write_source_packs(root, "initial")
    seed_render_tables(root)
    config_path = root / "docs" / "manuscript" / "config.yaml"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("title: Test manuscript\n", encoding="utf-8")

    alias = tmp_path / "checkout-link"
    alias.symlink_to(root, target_is_directory=True)
    profile = replace(INTELLIGENCE_PROFILES[0], identifier="scoped_profile", anchor_keys=("base_key",), source_pack_ids=("agency_pack",))
    initial_keys = ("base_key", "initial_research", "initial_agency")

    class EditPacksBeforeCurriculum(BuildConfig):
        def resolve_source_path(self, project_root: Path) -> Path:
            _write_source_packs(project_root, "edited")
            assert expanded_profile_anchor_keys(profile) == initial_keys
            assert expanded_profile_anchor_keys(profile, alias) == initial_keys
            return super().resolve_source_path(project_root)

    with pytest.raises(FileNotFoundError, match="No AGEINT curriculum source found"):
        build(root, config=EditPacksBeforeCurriculum())

    edited_keys = ("base_key", "edited_research", "edited_agency")
    assert expanded_profile_anchor_keys(profile, root) == edited_keys
    with source_pack_snapshot(root):
        assert expanded_profile_anchor_keys(profile) == edited_keys


def test_source_pack_snapshot_is_root_local_and_restores_the_outer_scope(tmp_path: Path) -> None:
    outer, inner = tmp_path / "outer", tmp_path / "inner"
    _write_source_packs(outer, "outer")
    _write_source_packs(inner, "inner")
    outside_packs = source_pack_registry("agency").packs

    with source_pack_snapshot(outer):
        assert source_pack_registry("agency").packs == {"agency_pack": ("outer_agency",)}
        assert source_pack_registry("agency", inner).packs == {"agency_pack": ("inner_agency",)}
        assert Context().run(source_pack_registry, "agency").packs == outside_packs

        with pytest.raises(RuntimeError, match="inner build failed"):
            with source_pack_snapshot(inner):
                assert source_pack_registry("agency").packs == {"agency_pack": ("inner_agency",)}
                raise RuntimeError("inner build failed")

        assert source_pack_registry("agency").packs == {"agency_pack": ("outer_agency",)}

    assert source_pack_registry("agency").packs == outside_packs


def test_mermaid_type_contracts_cover_supported_types_and_fail_bad_sources() -> None:
    types = {contract.diagram_type for contract in mermaid_type_contracts()}

    assert {"flowchart", "stateDiagram-v2", "sequenceDiagram", "journey", "timeline", "quadrantChart"} <= types
    validate_mermaid_source_contract("sequenceDiagram", "sequenceDiagram\n    A->>B: check\n", "reader detail with enough words to explain the exchange, evidence handoff, and reviewer boundary")
    with pytest.raises(ValueError, match="must start"):
        validate_mermaid_source_contract("timeline", "flowchart TB\n    A-->B\n", "timeline reader detail with enough words")
    with pytest.raises(ValueError, match="reader_detail"):
        validate_mermaid_source_contract("journey", "journey\n    title Review\n", "thin")


def test_orchestration_contract_report_and_cli_expose_all_contract_families() -> None:
    payload = collect_orchestration_contract(PROJECT_ROOT)
    markdown = render_orchestration_contract_markdown(payload)
    payload_text = json.dumps(payload, sort_keys=True)

    assert payload["pipeline"]["stage_count"] >= 8
    assert payload["audits"]["contract_count"] >= 10
    assert payload["source_packs"]["registry_count"] == 2
    assert payload["mermaid"]["diagram_type_count"] >= 6
    assert PROJECT_ROOT.as_posix() not in payload_text
    assert PROJECT_ROOT.as_posix() not in markdown
    assert "AGEINT Contract Map" in markdown
    assert "Pipeline Contract" in markdown
    assert "Audit Contracts" in markdown
    assert "Source-Pack Contracts" in markdown
    assert "Mermaid Diagram Types" in markdown

    result = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "audit_orchestration_contract.py"), "--format", "json"], cwd=PROJECT_ROOT, check=False, capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0, result.stdout + result.stderr
    cli_payload = json.loads(result.stdout)
    assert cli_payload["ok"] is True
    assert cli_payload["audits"]["contract_count"] == payload["audits"]["contract_count"]
    assert PROJECT_ROOT.as_posix() not in result.stdout
