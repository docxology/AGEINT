"""Tests for AGEINT claim-calibration and source-strength gates."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from claim_calibration import collect_claim_calibration, render_claim_calibration_markdown
from source_support_strength import SourceSupportProfile, source_support_strength, support_profiles_for_keys

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _write_markdown(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_jsonl(path: Path, *rows: dict[str, str | int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{json.dumps(row)}\n" for row in rows), encoding="utf-8")


def test_claim_calibration_current_generated_output_passes(built_output: Path) -> None:
    report = collect_claim_calibration(built_output / "manuscript", project_root=PROJECT_ROOT)

    assert report.ok is True
    summary = report.payload["summary"]
    assert summary["candidate_rows"] > 0
    assert summary["hard_fail_rows"] == 0
    assert summary["boundary_allowed_rows"] > 0
    assert "empirical_or_evaluation" in summary["claim_class_counts"]
    assert "artifact_readiness" in summary["claim_class_counts"]

    markdown = render_claim_calibration_markdown(report)
    assert "Claim Calibration" in markdown
    assert "Hard-Fail Rows" in markdown
    assert "Source support distribution" in markdown


def test_claim_calibration_flags_unsupported_performance_claim(tmp_path: Path) -> None:
    _write_markdown(tmp_path / "chapter.md", "# Chapter\n\nAGEINT proves measured performance and statistically significant learning gains.\n")

    report = collect_claim_calibration(tmp_path, project_root=PROJECT_ROOT)

    assert report.ok is False
    assert report.payload["summary"]["hard_fail_rows"] == 1
    row = report.payload["hard_fail_rows"][0]
    assert row["claim_class"] == "empirical_or_evaluation"
    assert row["disposition"] == "fail"
    assert "direct official, standards, scholarly, law/policy, or source-quality support" in row["fix_hint"]


def test_claim_calibration_rejects_apparent_authority_without_primary_support(tmp_path: Path) -> None:
    context_tier = "practitioner_or_vendor_context"
    _write_jsonl(
        tmp_path / "data" / "research_anchors" / "scratch.jsonl",
        {"key": "official_vendor_standards_brief", "source_tier": context_tier, "source_type": "secondary_commentary", "source_lane": "standards", "title": "Vendor brief on official standards"},
        {"key": "official_release", "source_tier": "metadata_only_context", "source_type": "official_announcement", "source_lane": "standards"},
    )
    _write_jsonl(
        tmp_path / "data" / "curriculum" / "references" / "source-guide-scratch.jsonl",
        {"number": 1, "url": "https://www.iso.org/", "source_tier": context_tier},
        {"number": 2, "url": "https://www.iso.org/", "source_tier": "metadata_only_context"},
    )
    expected = {
        "official_unregistered_result": "unknown",
        "scholarly_unregistered_result": "unknown",
        "standard_unregistered_result": "unknown",
        "official_vendor_standards_brief": context_tier,
        "official_release": "metadata_only_context",
        "ageint001": context_tier,
        "ageint002": "metadata_only_context",
    }
    manuscript = tmp_path / "manuscript"
    _write_markdown(manuscript / "chapter.md", "# Chapter\n\n" + "\n\n".join(f"A classroom note reports statistically significant capability improvement [@{key}]." for key in expected))

    report = collect_claim_calibration(manuscript, project_root=tmp_path)

    assert report.ok is False
    assert {row["citation_keys"][0]: row["source_support_profiles"][0]["strength"] for row in report.payload["hard_fail_rows"]} == expected
    assert all(row["source_support_profiles"][0]["weak_context"] for row in report.payload["hard_fail_rows"])


def test_enisa_announcement_has_neither_issuer_nor_standards_lane_authority() -> None:
    announcement, report, standard = support_profiles_for_keys(
        ["official_enisa_protecting_ics_2011", "official_enisa_threat_landscape_2024", "official_nerc_cip_standards"], PROJECT_ROOT
    )

    assert announcement.source_tier == announcement.strength == "metadata_only_context"
    assert announcement.family == "metadata"
    assert announcement.weak_context and not announcement.primary_support
    assert report.primary_support and report.strength == "official_primary"
    assert standard.primary_support and standard.strength == "standard_primary"


def test_claim_calibration_cannot_use_enisa_metadata_as_direct_evidence(tmp_path: Path) -> None:
    key = "official_enisa_protecting_ics_2011"
    _write_markdown(
        tmp_path / "chapter.md",
        f"The study proves measured performance [@{key}].\n\n"
        f"The study defines the score as $s = a + b$ [@{key}].\n\n"
        f"The method improves accuracy [@{key}].\n\n"
        f"The study establishes a current standard [@{key}].\n\n"
        f"Compare the historical announcement with the CIP standard [@{key}; @official_nerc_cip_standards].\n",
    )

    report = collect_claim_calibration(tmp_path, project_root=PROJECT_ROOT)

    assert not report.ok
    assert [(row["claim_class"], row["disposition"]) for row in report.payload["rows"]] == [
        ("empirical_or_evaluation", "fail"),
        ("formalism_or_statistical_expression", "fail"),
        ("empirical_or_evaluation", "review"),
        ("governance_or_rights", "review"),
        ("governance_or_rights", "pass"),
    ]
    assert report.payload["summary"]["source_support_distribution"] == {"metadata_only_context": 5, "standard_primary": 1}


def test_equation_citations_with_locators_still_require_primary_support(tmp_path: Path) -> None:
    _write_markdown(
        tmp_path / "chapter.md",
        "The score is $s = a + b$ [@official_nerc_cip_standards, p. 4].\n\n"
        "The score is $s = a + b$ [@official_enisa_protecting_ics_2011, p. 4].\n",
    )
    rows = collect_claim_calibration(tmp_path, project_root=PROJECT_ROOT).payload["rows"]
    assert [(row["citation_keys"], row["disposition"]) for row in rows] == [
        (["official_nerc_cip_standards"], "pass"),
        (["official_enisa_protecting_ics_2011"], "fail"),
    ]


def test_claim_calibration_rejects_weak_source_only_statistical_claim(tmp_path: Path) -> None:
    _write_markdown(tmp_path / "chapter.md", "# Chapter\n\nA classroom note reports a p-value and statistically significant capability improvement [@ageint053].\n")

    report = collect_claim_calibration(tmp_path, project_root=PROJECT_ROOT)

    assert report.ok is False
    row = report.payload["hard_fail_rows"][0]
    assert row["citation_keys"] == ["ageint053"]
    assert row["source_support_profiles"][0]["strength"] in {"practitioner_or_vendor_context", "social_or_video_context", "mirror_or_copy_context", "source_guide_context"}


def test_claim_calibration_allows_explicit_boundary_language(tmp_path: Path) -> None:
    _write_markdown(tmp_path / "chapter.md", "# Chapter\n\nAGEINT is not a benchmark proving measured performance; it is a design and assurance framework [@official_nist_ai_rmf].\n")

    report = collect_claim_calibration(tmp_path, project_root=PROJECT_ROOT)

    assert report.ok is True
    assert report.payload["summary"]["boundary_allowed_rows"] == 1
    assert report.payload["rows"][0]["disposition"] == "boundary_allowed"


def test_claim_calibration_allows_negated_benchmark_metadata_language(tmp_path: Path) -> None:
    _write_markdown(
        tmp_path / "source-lane-map.md",
        "# Source Lane Map\n\n"
        "| Lane | Scope |\n"
        "|---|---|\n"
        "| agentic_ai_security_governance | Agentic AI adoption context, not an AGEINT benchmark. |\n"
        "| current_threat_baseline | Public warning context, not operational targeting or AGEINT benchmark evidence. |\n",
    )

    report = collect_claim_calibration(tmp_path, project_root=PROJECT_ROOT)

    assert report.ok is True
    assert report.payload["summary"]["candidate_rows"] == 2
    assert report.payload["summary"]["boundary_allowed_rows"] == 2
    assert {row["disposition"] for row in report.payload["rows"]} == {"boundary_allowed"}


def test_claim_calibration_allows_empirical_requirement_lists(tmp_path: Path) -> None:
    _write_markdown(
        tmp_path / "methods.md",
        "# Methods\n\n"
        "Stronger empirical language requires a direct benchmark, study, field "
        "evaluation, incident dataset, or scholarly empirical source.\n\n"
        "Artifact telemetry is not a learning-outcome estimate, operational-performance "
        "benchmark, or universal safety claim.\n\n"
        "The audit fails unsupported proof-language, measured-performance claims, "
        "p-value or significance language, and decorative formalisms.\n",
    )

    report = collect_claim_calibration(tmp_path, project_root=PROJECT_ROOT)

    assert report.ok is True
    assert report.payload["summary"]["candidate_rows"] == 3
    assert report.payload["summary"]["boundary_allowed_rows"] == 3
    assert {row["disposition"] for row in report.payload["rows"]} == {"boundary_allowed"}


def test_claim_calibration_skips_headings_with_performance_terms(tmp_path: Path) -> None:
    _write_markdown(tmp_path / "chapter.md", "# Performance and capability vocabulary\n\nThe body states a bounded design reminder [@official_nist_ai_rmf].\n")

    report = collect_claim_calibration(tmp_path, project_root=PROJECT_ROOT)

    assert report.ok is True
    assert report.payload["summary"]["candidate_rows"] == 0


def test_claim_calibration_script_writes_json_contract(audit_project: Path) -> None:
    assert (audit_project / "output" / "manuscript").is_dir()
    reports = audit_project / "output" / "reports"
    json_path = reports / "claim_calibration.json"
    md_path = reports / "claim_calibration.md"
    json_path.unlink(missing_ok=True)
    md_path.unlink(missing_ok=True)

    result = subprocess.run(
        [sys.executable, str(audit_project / "scripts" / "audit_claim_calibration.py"), "--format", "json", "--write"], cwd=audit_project, check=False, capture_output=True, text=True, timeout=180
    )
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["summary"]["hard_fail_rows"] == 0
    assert json_path.is_file()
    assert md_path.is_file()


def test_source_support_strength_classifies_curated_and_source_guide_keys() -> None:
    official = source_support_strength("official_nist_ai_rmf", PROJECT_ROOT)
    standard = source_support_strength("official_nist_fips_197_aes", PROJECT_ROOT)
    scholarly = source_support_strength("scholarly_rethlefsen_2021_prisma_s", PROJECT_ROOT)
    commentary = source_support_strength("official_csa_nist_ai_agent_red_teaming_standards", PROJECT_ROOT)
    weak = source_support_strength("ageint053", PROJECT_ROOT)

    assert official.strength == "source_quality_anchor"
    assert official.primary_support is True
    assert standard.strength == "standard_primary"
    assert standard.primary_support is True
    assert scholarly.strength == "scholarly_primary"
    assert scholarly.primary_support is True
    assert commentary.strength == "practitioner_or_vendor_context"
    assert commentary.primary_support is False
    assert commentary.weak_context is True
    assert weak.primary_support is False
    assert weak.weak_context is True


def test_source_guide_strength_matches_hosts_at_domain_boundaries(tmp_path: Path) -> None:
    cases = (
        ("https://ISO.ORG.:443/standards", "standard_primary"),
        ("//standards.iso.org/standard", "standard_primary"),
        ("https://NVLPUBS.NIST.GOV.:8443/report", "source_guide_primary"),
        ("https://www.army.mil:443/report", "source_guide_primary"),
        ("https://imitation-iso.org/standard", "source_guide_context"),
        ("https://nist.gov.example.com/report", "source_guide_context"),
        ("https://iso.org@example.com/standard", "source_guide_context"),
        ("https://example.com:iso.org/standard", "source_guide_context"),
        ("https://example.com\\@iso.org/standard", "source_guide_context"),
        ("https://iso.org:invalid/standard", "source_guide_context"),
        ("https://[v1.iso.org]/standard", "source_guide_context"),
    )
    _write_jsonl(tmp_path / "data" / "curriculum" / "references" / "source-guide-scratch.jsonl", *({"number": number, "url": url} for number, (url, _) in enumerate(cases, 1)))

    for number, (url, expected_strength) in enumerate(cases, 1):
        profile = source_support_strength(f"ageint{number:03d}", tmp_path)
        assert profile.strength == expected_strength, url


def test_support_profiles_for_keys_preserves_order_and_unknowns() -> None:
    profiles = support_profiles_for_keys(["ageint053", "official_nist_ai_rmf", "missing_key"], PROJECT_ROOT)

    assert [profile.key for profile in profiles] == ["ageint053", "official_nist_ai_rmf", "missing_key"]
    assert all(isinstance(profile, SourceSupportProfile) for profile in profiles)
    assert profiles[-1].strength == "unknown"
    assert profiles[-1].weak_context is True
