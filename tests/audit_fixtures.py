"""Controlled PDF inputs for audits of an isolated AGEINT project copy."""

from __future__ import annotations

import os
from pathlib import Path

from reportlab.pdfgen import canvas

from pdf_quality import STALE_PDF_TOLERANCE_SECONDS, _newest_pdf_source_mtime

COMBINED_PDF = Path("output/pdf/AGEINT_combined.pdf")


def prepare_audit_pdf(audit_project: Path, *, stale_pdf: bool) -> None:
    """Replace the copied PDF with a readable, clean one of known age."""
    path = audit_project / COMBINED_PDF
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(path), invariant=True)
    pdf.drawString(72, 720, "AGEINT audit fixture.")
    pdf.linkURL("https://example.org/", (72, 715, 185, 732))
    pdf.save()

    newest_source = _newest_pdf_source_mtime(path, audit_project / "output" / "manuscript")
    offset = 2 * STALE_PDF_TOLERANCE_SECONDS
    mtime = newest_source + (-offset if stale_pdf else offset)
    os.utime(path, (mtime, mtime))

    # These reports describe the original PDF, not this one. Keep the real
    # artifact manifest, build stamp, and non-PDF release surfaces intact.
    reports = audit_project / "output" / "reports"
    for name in ("current_artifact_evidence", "pdf_quality", "publication_readiness"):
        for suffix in ("json", "md"):
            (reports / f"{name}.{suffix}").unlink(missing_ok=True)
