"""Cheap exit-policy controls using assembled evidence, without reading a PDF."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from artifact_evidence import ArtifactEvidence
from audit_contracts import artifact_evidence_ok_allowing_pdf_findings, audit_contracts, false_certification_control
from pdf_quality import PdfLinkAudit, PdfQualityReport

_MISSING = object()


@pytest.fixture
def audit_cli(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "scripts" / "audit_artifact_evidence.py"
    spec = importlib.util.spec_from_file_location("_ageint_audit_artifact_evidence", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with monkeypatch.context() as bootstrap:
        bootstrap.setattr(sys, "path", sys.path.copy())
        spec.loader.exec_module(module)
    return module


def _evidence(*, pdf_exists: bool = True, stale_pdf: bool = True) -> ArtifactEvidence:
    pdf = PdfQualityReport(
        pdf_path="output/pdf/AGEINT_combined.pdf",
        exists=pdf_exists,
        page_count=4 if pdf_exists else 0,
        text_character_count=3800 if pdf_exists else 0,
        creation_date="",
        pdf_mtime=100 if pdf_exists else 0,
        newest_manuscript_mtime=160 if stale_pdf else 100,
        stale_pdf=stale_pdf,
        banned_phrase_hits=(),
        flagged_pages=(),
        link_audit=PdfLinkAudit(available=pdf_exists),
    )
    checks = {contract.check_id: True for contract in audit_contracts()}
    checks["pdf_quality_ok"] = pdf.ok
    return ArtifactEvidence(
        {
            "ok": all(checks.values()),
            "checks": checks,
            "pdf": pdf.as_dict(),
            "generated_at": "2026-06-14T00:00:00+00:00",
            "citations": {"generated_markdown_files": 3, "generated_markdown_citation_occurrences": 8, "source_sections": 2, "source_zero_citation_sections": 0},
            "scholarship_quality": {
                "summary": {"thin_claim_bearing_files": 0, "single_source_family_claim_bearing_files": 0},
                "sat_method_contract": {"ok": True},
                "analysis_validation_contract": {"ok": True},
                "analysis_validation_lane_contract": {"ok": True},
                "analysis_validation_family_coverage": {"ok": True},
            },
            "source_metadata": {"summary": {"metadata_records": 4, "fallback_dependent_row_count": 0, "blank_source_lane_count": 0, "blank_source_tier_count": 0}},
            "source_refresh_due": {"summary": {"due_or_stale_count": 0, "missing_checked_as_of_count": 0}},
            "agency_source_coverage": {"summary": {"new_official_us_ic_anchor_count": 2, "missing_required_metadata_count": 0, "unrouted_new_anchor_count": 0}},
            "claim_calibration": {"summary": {"candidate_rows": 3, "hard_fail_rows": 0, "warning_rows": 0}},
            "reference_quality": {"summary": {"issue_count": 0, "generic_heading_issues": 0, "citation_context_issues": 0}},
            "figures": {"figure_count": 2, "quality_pass": True},
            "false_certification_control": false_certification_control(),
        }
    )


@pytest.mark.parametrize(("pdf_exists", "stale_pdf"), [(True, False), (True, True), (False, True)], ids=["all-pass", "stale-pdf", "missing-pdf"])
def test_allow_pdf_findings_accepts_complete_evidence(pdf_exists: bool, stale_pdf: bool) -> None:
    payload = _evidence(pdf_exists=pdf_exists, stale_pdf=stale_pdf).payload
    payload["checks"]["additional_check"] = True
    assert artifact_evidence_ok_allowing_pdf_findings(payload) is True


@pytest.mark.parametrize(
    ("path", "value"),
    [
        pytest.param(("checks", "source_metadata_ok"), False, id="mixed-findings"),
        pytest.param(("checks", "additional_check"), False, id="extra-failing-check"),
        pytest.param(("checks", "additional_check"), "pass", id="malformed-extra-check"),
        pytest.param(("checks", "source_metadata_ok"), 1, id="non-bool-pass"),
        pytest.param(("checks", "pdf_quality_ok"), 0, id="non-bool-failure"),
        pytest.param(("checks", "source_metadata_ok"), _MISSING, id="missing-non-pdf-check"),
        pytest.param(("checks", "pdf_quality_ok"), _MISSING, id="missing-pdf-check"),
        pytest.param(("checks",), [], id="malformed-checks"),
        pytest.param(("checks",), _MISSING, id="missing-checks"),
        pytest.param(("ok",), True, id="contradictory-aggregate"),
        pytest.param(("ok",), 0, id="malformed-aggregate"),
        pytest.param(("ok",), _MISSING, id="missing-aggregate"),
        pytest.param(("pdf", "ok"), True, id="contradictory-pdf-verdict"),
        pytest.param(("pdf", "ok"), _MISSING, id="missing-pdf-verdict"),
        pytest.param(("pdf",), _MISSING, id="missing-pdf-evidence"),
        pytest.param(("pdf", "link_audit", "available"), False, id="unexplained-incomplete-link-audit"),
        pytest.param(("pdf", "link_audit"), PdfLinkAudit(available=False, skipped_reason="pypdf could not read PDF annotations").as_dict(), id="link-audit-process-error"),
        pytest.param(("pdf", "link_audit", "skipped_reason"), _MISSING, id="missing-link-audit-status"),
    ],
)
def test_allow_pdf_findings_rejects_blocking_or_invalid_evidence(path: tuple[str, ...], value: Any) -> None:
    payload = _evidence().payload
    section = payload
    for field in path[:-1]:
        section = section[field]
    if value is _MISSING:
        del section[path[-1]]
    else:
        section[path[-1]] = value
    assert artifact_evidence_ok_allowing_pdf_findings(payload) is False


def test_allow_pdf_findings_rejects_non_pdf_only_failure() -> None:
    payload = _evidence(stale_pdf=False).payload
    payload["checks"]["source_metadata_ok"] = False
    payload["ok"] = False
    assert artifact_evidence_ok_allowing_pdf_findings(payload) is False


@pytest.mark.parametrize("output_format", ["json", "markdown"])
def test_flag_waives_only_exit_status(output_format: str, audit_cli: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    evidence = _evidence()
    monkeypatch.setattr(audit_cli, "collect_artifact_evidence", lambda _root: evidence)
    args = ["--format", output_format]

    assert audit_cli.main(args) == 1
    strict = capsys.readouterr()
    assert audit_cli.main([*args, "--allow-pdf-findings"]) == 0
    assert capsys.readouterr() == strict
    if output_format == "json":
        payload = json.loads(strict.out)
        assert payload["ok"] is False
        assert payload["checks"]["pdf_quality_ok"] is False
        assert payload["pdf"]["ok"] is False
    else:
        assert "| OK | false |" in strict.out
        assert "| pdf quality ok | false |" in strict.out


def test_flag_does_not_waive_pdf_process_exception(audit_cli: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_collection(_root: object) -> ArtifactEvidence:
        raise subprocess.CalledProcessError(2, ["pdftotext"])

    monkeypatch.setattr(audit_cli, "collect_artifact_evidence", fail_collection)
    with pytest.raises(subprocess.CalledProcessError):
        audit_cli.main(["--allow-pdf-findings"])
