"""Reusable audit contracts for AGEINT evidence and readiness reports."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


_PDF_QUALITY_CHECK_ID = "pdf_quality_ok"


@dataclass(frozen=True)
class AuditContract:
    """One fail-closed audit surface and its negative-control obligation."""

    contract_id: str
    check_id: str
    title: str
    report_paths: tuple[str, ...]
    purpose: str
    negative_control: str
    publication_readiness_gate: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "contract_id": self.contract_id,
            "check_id": self.check_id,
            "title": self.title,
            "report_paths": list(self.report_paths),
            "purpose": self.purpose,
            "negative_control": self.negative_control,
            "publication_readiness_gate": self.publication_readiness_gate,
        }


AUDIT_CONTRACTS: tuple[AuditContract, ...] = (
    AuditContract(
        contract_id="generated_output_freshness",
        check_id="generated_output_fresh",
        title="Generated output freshness",
        report_paths=("output/reports/current_artifact_evidence.json",),
        purpose="Require core generated outputs to exist and the current source content to match the recorded build digest.",
        negative_control="Change the contents of a source-owned route, template, or figure file after a stamped build without rebuilding; the evidence manifest must fail freshness.",
        publication_readiness_gate=True,
    ),
    AuditContract(
        contract_id="rendered_reference_resolution",
        check_id="rendered_references_resolve",
        title="Rendered reference resolution",
        report_paths=("output/reports/current_artifact_evidence.json",),
        purpose="Reject unresolved rendered references and local Markdown targets in generated artifacts.",
        negative_control="Insert a generated link to a local .md or .markdown target; rendered-reference evidence must fail.",
        publication_readiness_gate=True,
    ),
    AuditContract(
        contract_id="reference_quality",
        check_id="reference_quality_ok",
        title="Reference quality",
        report_paths=("output/reports/reference_quality.json", "output/reports/reference_quality.md"),
        purpose="Reject generic headings, raw citation-key cells, weak cross-links, and citation-only table rows.",
        negative_control="Restore a generic generated scaffold heading, incomplete lesson cross-link, or citation-only table row.",
        publication_readiness_gate=True,
    ),
    AuditContract(
        contract_id="stale_output_scan",
        check_id="stale_output_scans_clean",
        title="Stale output scan",
        report_paths=("output/reports/current_artifact_evidence.json",),
        purpose="Catch known stale strings that previously certified outdated rendered output.",
        negative_control="Restore the old source-section coverage table header or stale scholarly source phrase.",
        publication_readiness_gate=True,
    ),
    AuditContract(
        contract_id="pdf_quality",
        check_id=_PDF_QUALITY_CHECK_ID,
        title="PDF quality",
        report_paths=("output/reports/current_artifact_evidence.json", "output/reports/pdf_quality.json"),
        purpose="Reject stale PDFs, bad PDF links, and unsafe annotation targets.",
        negative_control="Make the PDF older than the combined manuscript or add a file: PDF target.",
        publication_readiness_gate=True,
    ),
    AuditContract(
        contract_id="figure_quality",
        check_id="figure_quality_ok",
        title="Figure quality",
        report_paths=("output/figures/visual_quality_audit.json",),
        purpose="Require readable, square-normalized visual assets with caption, alt text, long description, and provenance.",
        negative_control="Remove figure alt text, provenance, or readable PNG metadata from a registered figure.",
        publication_readiness_gate=True,
    ),
    AuditContract(
        contract_id="citation_source_section_coverage",
        check_id="citation_source_sections_covered",
        title="Citation source-section coverage",
        report_paths=("output/reports/current_artifact_evidence.json",),
        purpose="Require source sections to retain at least one supporting citation.",
        negative_control="Collapse a source section to zero citations while retaining claim-bearing text.",
        publication_readiness_gate=True,
    ),
    AuditContract(
        contract_id="scholarship_quality",
        check_id="scholarship_quality_ok",
        title="Scholarship quality",
        report_paths=("output/reports/scholarship_quality.json", "output/reports/scholarship_quality.md"),
        purpose="Keep claim-bearing manuscript sections triangulated and method-boundary terms present.",
        negative_control="Remove the SAT figure reference, analysis-validation matrix reference, or one required claim class from orientation prose.",
        publication_readiness_gate=True,
    ),
    AuditContract(
        contract_id="source_metadata",
        check_id="source_metadata_ok",
        title="Source metadata explicitness",
        report_paths=("output/reports/source_metadata.json", "output/reports/source_metadata.md"),
        purpose="Require every source-anchor row to carry explicit lane, tier, checked-date, and refresh metadata.",
        negative_control="Add one curated source-anchor row with an empty source_lane or source_tier.",
        publication_readiness_gate=True,
    ),
    AuditContract(
        contract_id="source_refresh_due",
        check_id="source_refresh_due_ok",
        title="Source refresh due",
        report_paths=("output/reports/source_refresh_due.json", "output/reports/source_refresh_due.md"),
        purpose="Reject stale or undated source anchors before local readiness is certified.",
        negative_control="Set checked_as_of blank or past the allowed cadence for one source row.",
        publication_readiness_gate=True,
    ),
    AuditContract(
        contract_id="agency_source_coverage",
        check_id="agency_source_coverage_ok",
        title="Agency source coverage",
        report_paths=("output/reports/agency_source_coverage.json", "output/reports/agency_source_coverage.md"),
        purpose="Require new official US IC anchors to carry agency, pack, lane, tier, and deterministic profile routing.",
        negative_control="Add a new official US IC anchor without source_agency, source_pack, or pack routing.",
        publication_readiness_gate=True,
    ),
    AuditContract(
        contract_id="claim_calibration",
        check_id="claim_calibration_ok",
        title="Claim calibration",
        report_paths=("output/reports/claim_calibration.json", "output/reports/claim_calibration.md"),
        purpose="Reject unsupported proof, p-value, measured-performance, and weak-source-only high-risk claims.",
        negative_control="Add an unsupported measured-performance, p-value, or proof-language claim backed only by weak context.",
        publication_readiness_gate=True,
    ),
)


def audit_contracts() -> tuple[AuditContract, ...]:
    """Return all AGEINT audit contracts in evidence-report order."""
    return AUDIT_CONTRACTS


def audit_contract_by_check_id() -> dict[str, AuditContract]:
    """Return audit contracts keyed by evidence ``checks`` id."""
    return {contract.check_id: contract for contract in AUDIT_CONTRACTS}


def publication_readiness_audit_check_ids() -> tuple[str, ...]:
    """Return unique readiness gate check ids in evidence-report order."""
    return tuple(dict.fromkeys(contract.check_id for contract in AUDIT_CONTRACTS if contract.publication_readiness_gate))


def artifact_evidence_ok_allowing_pdf_findings(payload: object) -> bool:
    """Accept complete, consistent artifact evidence with at most a PDF finding."""
    if not isinstance(payload, dict):
        return False
    checks = payload.get("checks")
    if not isinstance(checks, dict) or any(contract.check_id not in checks for contract in AUDIT_CONTRACTS):
        return False

    pdf_ok = checks.get(_PDF_QUALITY_CHECK_ID)
    if pdf_ok is not True and pdf_ok is not False:
        return False
    for check_id, passed in checks.items():
        if not isinstance(check_id, str) or (check_id != _PDF_QUALITY_CHECK_ID and passed is not True):
            return False
    # Every other check passed, so the unwaived aggregate must match the PDF gate.
    if payload.get("ok") is not pdf_ok:
        return False

    pdf = payload.get("pdf")
    if not isinstance(pdf, dict) or pdf.get("ok") is not pdf_ok:
        return False
    exists = pdf.get("exists")
    if exists is not True and (exists is not False or pdf_ok):
        return False
    # The link audit records its own process errors rather than raising them.
    link_audit = pdf.get("link_audit")
    return isinstance(link_audit, dict) and link_audit.get("available") is exists and link_audit.get("skipped_reason") == ""


def false_certification_control() -> dict[str, Any]:
    """Return an aggregate false-certification scenario derived from contracts."""
    return {
        "scenario": (
            "A reviewer trusts a copied PDF, citation count, current-evidence note, or green local report without proving that all registered audits passed against the same rebuilt artifact set."
        ),
        "negative_control": " ".join(contract.negative_control for contract in AUDIT_CONTRACTS),
        "audit_contracts": [contract.as_dict() for contract in AUDIT_CONTRACTS],
    }


def audit_contract_report() -> dict[str, Any]:
    """Return machine-readable audit contract metadata."""
    return {"schema_version": "1.0", "contract_count": len(AUDIT_CONTRACTS), "contracts": [contract.as_dict() for contract in AUDIT_CONTRACTS]}


__all__ = [
    "AUDIT_CONTRACTS",
    "AuditContract",
    "artifact_evidence_ok_allowing_pdf_findings",
    "audit_contract_by_check_id",
    "audit_contract_report",
    "audit_contracts",
    "false_certification_control",
    "publication_readiness_audit_check_ids",
]
