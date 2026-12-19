"""Tests for rendered PDF quality auditing."""

from __future__ import annotations

import errno
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from pdf_quality import STALE_PDF_TOLERANCE_SECONDS, PdfPhraseHit, PdfQualityReport, audit_pdf_quality, extract_pdf_text, pdf_metadata, render_pdf_quality_markdown, report_json

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_MTIME = 1_700_000_000
requires_poppler = pytest.mark.skipif(not shutil.which("pdftotext") or not shutil.which("pdfinfo"), reason="pdftotext and pdfinfo required for PDF quality tests")


def _write_pdf(path: Path, pages: list[str]) -> None:
    pdf = canvas.Canvas(str(path), invariant=True)
    for index, text in enumerate(pages):
        pdf.drawString(72, 720, text)
        if index < len(pages) - 1:
            pdf.showPage()
    pdf.save()


def _write_pdf_with_uri(path: Path, text: str, uri: str) -> None:
    pdf = canvas.Canvas(str(path))
    pdf.drawString(72, 720, text)
    pdf.linkURL(uri, (72, 700, 300, 735), relative=0)
    pdf.save()


@pytest.mark.external_pdf
@requires_poppler
def test_pdf_quality_script_reports_clean_rendered_pdf() -> None:
    pdf = PROJECT_ROOT / "output" / "pdf" / "AGEINT_combined.pdf"
    if not pdf.is_file():
        pytest.skip("Rendered combined PDF not present")
    result = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "audit_pdf_quality.py"), "--pdf", str(pdf), "--format", "json"], cwd=PROJECT_ROOT, check=False, capture_output=True, text=True, timeout=180
    )

    assert result.stdout, result.stderr
    payload = json.loads(result.stdout)

    # A local rebuild can update the render inputs without refreshing the external PDF.
    combined_sources = (pdf.with_name("_combined_manuscript.md"), pdf.with_name("_combined_manuscript.tex"))
    newest_source_mtime = max((path.stat().st_mtime for path in combined_sources if path.is_file()), default=None)
    if newest_source_mtime is None:
        manuscript = PROJECT_ROOT / "output" / "manuscript"
        newest_source_mtime = max((path.stat().st_mtime for path in manuscript.rglob("*.md") if path.name not in {"AGENTS.md", "README.md"}), default=0.0)
    stale_pdf = newest_source_mtime > pdf.stat().st_mtime + STALE_PDF_TOLERANCE_SECONDS

    assert result.returncode == (1 if stale_pdf else 0), result.stderr
    assert payload["ok"] is (not stale_pdf)
    assert payload["stale_pdf"] is stale_pdf
    assert payload["page_count"] > 0
    assert payload["text_character_count"] > 0
    assert payload["flagged_pages"] == []
    assert payload["banned_phrase_hits"] == []
    assert payload["link_audit"]["ok"] is True
    assert payload["link_audit"]["bad_target_count"] == 0


@pytest.mark.external_pdf
@requires_poppler
def test_rendered_pdf_has_no_markdown_file_links() -> None:
    pypdf = pytest.importorskip("pypdf")
    pdf = PROJECT_ROOT / "output" / "pdf" / "AGEINT_combined.pdf"
    if not pdf.is_file():
        pytest.skip("Rendered combined PDF not present")

    reader = pypdf.PdfReader(str(pdf))
    markdown_links: list[str] = []
    for page_index, page in enumerate(reader.pages, 1):
        for annotation_ref in page.get("/Annots") or []:
            annotation = annotation_ref.get_object()
            action = annotation.get("/A")
            if not action:
                continue
            target = str(action.get("/URI") or action.get("/D") or "")
            if ".md" in target.lower() or ".markdown" in target.lower():
                markdown_links.append(f"page {page_index}: {target}")

    assert markdown_links == []


@pytest.mark.external_pdf
@requires_poppler
def test_rendered_pdf_has_no_raw_cross_reference_tokens() -> None:
    pdf = PROJECT_ROOT / "output" / "pdf" / "AGEINT_combined.pdf"
    if not pdf.is_file():
        pytest.skip("Rendered combined PDF not present")

    text = extract_pdf_text(pdf)
    raw_tokens = re.findall(r"\[@(?:sec|fig|eq):[A-Za-z0-9_.:-]+\]|@(?:sec|fig|eq):[A-Za-z0-9_.:-]+", text)

    assert raw_tokens == []


@pytest.mark.parametrize(("source_offset", "stale"), [(STALE_PDF_TOLERANCE_SECONDS, False), (STALE_PDF_TOLERANCE_SECONDS + 1, True)])
def test_pdf_quality_script_reports_controlled_freshness(tmp_path: Path, source_offset: float, stale: bool) -> None:
    pdf = tmp_path / "render.pdf"
    _write_pdf(pdf, ["Evidence review for readers."])
    os.utime(pdf, (FIXTURE_MTIME, FIXTURE_MTIME))
    source = tmp_path / "_combined_manuscript.tex"
    source.write_text("Evidence review for readers.", encoding="utf-8")
    source_mtime = FIXTURE_MTIME + source_offset
    os.utime(source, (source_mtime, source_mtime))

    result = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "audit_pdf_quality.py"), "--pdf", str(pdf), "--format", "json"], cwd=tmp_path, check=False, capture_output=True, text=True, timeout=15
    )

    assert result.returncode == int(stale), result.stderr
    payload = json.loads(result.stdout)
    assert payload["exists"] is True
    assert payload["page_count"] == 1
    assert payload["text_character_count"] > 0
    assert payload["pdf_mtime"] == FIXTURE_MTIME
    assert payload["newest_manuscript_mtime"] == source_mtime
    assert payload["stale_pdf"] is stale
    assert payload["ok"] is (not stale)


def test_pdf_quality_reports_missing_pdf_as_not_ok(tmp_path: Path) -> None:
    report = audit_pdf_quality(tmp_path / "missing.pdf", manuscript_dir=tmp_path / "missing-manuscript")

    assert report.exists is False
    assert report.ok is False
    assert report.stale_pdf is True
    assert report.page_count == 0
    assert report.newest_manuscript_mtime == 0.0
    assert report.link_audit.available is False


def test_pdf_quality_rejects_directory_in_place_of_pdf(tmp_path: Path) -> None:
    pdf = tmp_path / "render.pdf"
    pdf.mkdir()

    with pytest.raises(OSError, match="not a regular file"):
        audit_pdf_quality(pdf)


def test_pdf_quality_propagates_pdf_parent_path_error(tmp_path: Path) -> None:
    parent = tmp_path / "not-a-directory"
    parent.touch()

    with pytest.raises(NotADirectoryError):
        audit_pdf_quality(parent / "render.pdf")


@pytest.mark.parametrize(("target", "expected_errno"), [("missing.pdf", errno.ENOENT), ("render.pdf", errno.ELOOP)])
def test_pdf_quality_rejects_invalid_pdf_symlinks(tmp_path: Path, target: str, expected_errno: int) -> None:
    pdf = tmp_path / "render.pdf"
    pdf.symlink_to(target)

    with pytest.raises(OSError) as exc:
        audit_pdf_quality(pdf)
    assert exc.value.errno == expected_errno


def test_pdf_quality_rejects_directory_in_place_of_combined_source(tmp_path: Path) -> None:
    (tmp_path / "_combined_manuscript.md").mkdir()

    with pytest.raises(OSError, match="not a regular file"):
        audit_pdf_quality(tmp_path / "missing.pdf")


def test_pdf_quality_propagates_bad_combined_source_even_with_other_candidate(tmp_path: Path) -> None:
    (tmp_path / "_combined_manuscript.md").write_text("# Combined source", encoding="utf-8")
    tex = tmp_path / "_combined_manuscript.tex"
    tex.symlink_to(tex.name)

    with pytest.raises(OSError) as exc:
        audit_pdf_quality(tmp_path / "missing.pdf")
    assert exc.value.errno == errno.ELOOP


@pytest.mark.parametrize("subpath", [Path("."), Path("nested")])
def test_pdf_quality_propagates_invalid_manuscript_root(tmp_path: Path, subpath: Path) -> None:
    not_a_directory = tmp_path / "manuscript"
    not_a_directory.touch()

    with pytest.raises(NotADirectoryError):
        audit_pdf_quality(tmp_path / "missing.pdf", manuscript_dir=not_a_directory / subpath)


def test_pdf_freshness_ignores_linked_manuscript_directories(tmp_path: Path) -> None:
    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    lesson = manuscript / "lesson.md"
    lesson.touch()
    os.utime(lesson, (FIXTURE_MTIME, FIXTURE_MTIME))
    outside = tmp_path / "other"
    outside.mkdir()
    newer = outside / "other.md"
    newer.touch()
    os.utime(newer, (FIXTURE_MTIME + 60, FIXTURE_MTIME + 60))
    (manuscript / "linked").symlink_to(outside, target_is_directory=True)

    report = audit_pdf_quality(tmp_path / "missing.pdf", manuscript_dir=manuscript)
    assert report.newest_manuscript_mtime == FIXTURE_MTIME


def test_pdf_quality_propagates_markdown_source_stat_failure(tmp_path: Path) -> None:
    manuscript = tmp_path / "manuscript"
    chapter = manuscript / "chapter"
    chapter.mkdir(parents=True)
    (chapter / "lesson.md").symlink_to("missing-source.md")

    with pytest.raises(FileNotFoundError):
        audit_pdf_quality(tmp_path / "missing.pdf", manuscript_dir=manuscript)


@requires_poppler
def test_audit_pdf_quality_flags_banned_phrase_on_page(tmp_path: Path) -> None:
    pdf_path = tmp_path / "flagged.pdf"
    _write_pdf(pdf_path, ["Chapter overview with curriculum-safe prose.", "This page still contains a TODO marker for reviewers."])

    report = audit_pdf_quality(pdf_path, banned_phrases=("TODO",))

    assert report.exists is True
    assert report.ok is False
    assert report.page_count >= 2
    assert report.text_character_count > 0
    assert report.flagged_pages == (2,)
    assert report.banned_phrase_hits
    assert report.banned_phrase_hits[0].phrase == "TODO"
    assert report.banned_phrase_hits[0].page == 2


@requires_poppler
def test_audit_pdf_quality_ignores_words_containing_banned_tokens(tmp_path: Path) -> None:
    pdf_path = tmp_path / "token-substring.pdf"
    _write_pdf(pdf_path, ["Todoist, ORCID identifiers, and Notion are ordinary source text."])

    report = audit_pdf_quality(pdf_path, banned_phrases=("TODO", "ORCID:"))

    assert report.ok is True
    assert report.banned_phrase_hits == ()


@requires_poppler
def test_audit_pdf_quality_clean_pdf_is_ok(tmp_path: Path) -> None:
    pdf_path = tmp_path / "clean.pdf"
    _write_pdf(pdf_path, ["Curriculum-safe analyst workbook content."])

    report = audit_pdf_quality(pdf_path)

    assert report.ok is True
    assert report.banned_phrase_hits == ()
    assert report.flagged_pages == ()
    assert report.stale_pdf is False
    assert report.link_audit.ok is True
    assert report.link_audit.bad_target_count == 0


@requires_poppler
def test_audit_pdf_quality_flags_markdown_uri_targets(tmp_path: Path) -> None:
    pdf_path = tmp_path / "bad-link.pdf"
    _write_pdf_with_uri(pdf_path, "Reader-facing link fixture.", "https://example.test/source.md")

    report = audit_pdf_quality(pdf_path)

    assert report.ok is False
    assert report.link_audit.uri_links == 1
    assert report.link_audit.bad_target_count == 1
    assert report.link_audit.bad_targets[0].issue == "forbidden_uri_target"
    assert report.link_audit.bad_targets[0].target.endswith("source.md")


@requires_poppler
def test_audit_pdf_quality_detects_stale_pdf_from_manuscript_dir(tmp_path: Path) -> None:
    manuscript_dir = tmp_path / "manuscript"
    chapter = manuscript_dir / "chapter"
    chapter.mkdir(parents=True)
    source = chapter / "introduction.md"
    source.write_text("# Introduction\n\nFresh manuscript prose.\n", encoding="utf-8")
    source_mtime = FIXTURE_MTIME + 60
    os.utime(source, (source_mtime, source_mtime))
    support = chapter / "README.md"
    support.touch()
    os.utime(support, (source_mtime + 60, source_mtime + 60))

    pdf_path = tmp_path / "stale.pdf"
    _write_pdf(pdf_path, ["Rendered before the manuscript edit."])
    os.utime(pdf_path, (FIXTURE_MTIME, FIXTURE_MTIME))

    report = audit_pdf_quality(pdf_path, manuscript_dir=manuscript_dir)

    assert report.newest_manuscript_mtime == source_mtime
    assert report.stale_pdf is True
    assert report.ok is False


@requires_poppler
def test_audit_pdf_quality_uses_combined_manuscript_mtime(tmp_path: Path) -> None:
    pdf_dir = tmp_path / "pdf"
    pdf_dir.mkdir()
    combined = pdf_dir / "_combined_manuscript.md"
    combined.write_text("# Combined\n\nNewer source.\n", encoding="utf-8")
    source_mtime = FIXTURE_MTIME + 60
    os.utime(combined, (source_mtime, source_mtime))

    pdf_path = pdf_dir / "combined.pdf"
    _write_pdf(pdf_path, ["Older render output."])
    os.utime(pdf_path, (FIXTURE_MTIME, FIXTURE_MTIME))

    report = audit_pdf_quality(pdf_path)

    assert report.stale_pdf is True
    assert report.newest_manuscript_mtime == source_mtime


def test_render_pdf_quality_markdown_includes_hits(tmp_path: Path) -> None:
    report = PdfQualityReport(
        pdf_path=str(tmp_path / "sample.pdf"),
        exists=True,
        page_count=2,
        text_character_count=120,
        creation_date="D:20260101000000",
        pdf_mtime=1.0,
        newest_manuscript_mtime=0.5,
        stale_pdf=False,
        banned_phrase_hits=(PdfPhraseHit(phrase="TODO", page=2, count=1),),
        flagged_pages=(2,),
    )

    markdown = render_pdf_quality_markdown(report)

    assert "Banned Phrase Hits" in markdown
    assert "TODO" in markdown
    assert "| Bad link targets | 0 |" in markdown
    assert "| OK | false |" in markdown


def test_render_pdf_quality_markdown_without_hits() -> None:
    report = PdfQualityReport(
        pdf_path="sample.pdf",
        exists=True,
        page_count=1,
        text_character_count=50,
        creation_date="",
        pdf_mtime=1.0,
        newest_manuscript_mtime=0.0,
        stale_pdf=False,
        banned_phrase_hits=(),
        flagged_pages=(),
    )

    markdown = render_pdf_quality_markdown(report)

    assert "Banned Phrase Hits" not in markdown
    assert "| OK | true |" in markdown


def test_report_json_round_trip() -> None:
    report = PdfQualityReport(
        pdf_path="sample.pdf",
        exists=True,
        page_count=3,
        text_character_count=90,
        creation_date="D:20260101000000",
        pdf_mtime=10.0,
        newest_manuscript_mtime=5.0,
        stale_pdf=False,
        banned_phrase_hits=(),
        flagged_pages=(),
    )

    payload = json.loads(report_json(report))

    assert payload["ok"] is True
    assert payload["page_count"] == 3
    assert payload["banned_phrase_hits"] == []
    assert payload["link_audit"]["bad_target_count"] == 0


@requires_poppler
def test_extract_pdf_text_and_metadata(tmp_path: Path) -> None:
    pdf_path = tmp_path / "meta.pdf"
    _write_pdf(pdf_path, ["Metadata extraction check."])

    text = extract_pdf_text(pdf_path)
    metadata = pdf_metadata(pdf_path)

    assert "Metadata extraction check" in text
    assert metadata.get("Pages", "1") == "1" or metadata.get("Pages")
