"""Tests for AGEINT PDF typography settings."""

from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_pdf_preamble_uses_compact_pdf_typography() -> None:
    preamble = (PROJECT_ROOT / "docs" / "manuscript" / "preamble.md").read_text(encoding="utf-8")
    for snippet in (
        r"\changefontsizes[8.9pt]{7.8pt}",
        r"\setlength{\parskip}{0.15em}",
        r"\renewcommand{\arraystretch}{0.88}",
        r"\setlength{\LTpre}{2pt}",
        r"\setlength{\LTpost}{2pt}",
        r"\setcounter{tocdepth}{2}",
        r"\renewcommand*\l@subsection{\@dottedtocline{2}{3.8em}{5.2em}}",
    ):
        assert snippet in preamble


@pytest.mark.skipif(not shutil.which("xelatex") or not shutil.which("pdftotext"), reason="XeLaTeX and pdftotext are required")
@pytest.mark.parametrize(
    "identifier",
    [
        "project_reader_verification_documentation_example_stable_identifier",
        "HUMINT/SIGINT/GEOINT",
        "LangChain/LangGraph",
        "memory/planning/multi-agent",
        "(OECD/LEGAL/0438)",
        "Capstone/Rubric/Red-Team",
        "model/data/software",
    ],
)
def test_pdf_table_identifier_wraps_inside_page(tmp_path: Path, identifier: str) -> None:
    preamble_path = PROJECT_ROOT / "docs" / "manuscript" / "preamble.md"
    preamble = "\n".join(preamble_path.read_text(encoding="utf-8").splitlines()[1:-1])
    latex_identifier = identifier.replace("_", r"\_")
    fixture = r"""
\documentclass[letterpaper]{article}
\usepackage[margin=0.5in]{geometry}
\usepackage{hyperref}
PREAMBLE
\begin{document}
\begin{longtable}{@{}p{156pt}p{156pt}p{156pt}p{38pt}@{}}
Guide & Input & Evidence & Note \\
Source & Curated record & Exact review & IDENTIFIER \\
\end{longtable}
\end{document}
"""
    (tmp_path / "table.tex").write_text(fixture.replace("PREAMBLE", preamble).replace("IDENTIFIER", latex_identifier), encoding="utf-8")
    render = subprocess.run(["xelatex", "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode", "table.tex"], cwd=tmp_path, capture_output=True, text=True, timeout=30, check=False)
    assert render.returncode == 0, render.stdout + render.stderr
    boxes = subprocess.run(["pdftotext", "-bbox", str(tmp_path / "table.pdf"), "-"], capture_output=True, text=True, check=True, timeout=10)
    page = ET.fromstring(boxes.stdout).find(".//{*}page")
    assert page is not None
    words = page.findall(".//{*}word")
    assert identifier in "".join(word.text or "" for word in words)
    assert max(float(word.attrib["xMax"]) for word in words) <= float(page.attrib["width"])
