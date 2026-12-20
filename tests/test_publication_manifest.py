"""Publication binds the current release files to the external renderer's manifest."""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Any

import pytest

from publication_fixtures import MANIFEST, prepare_bound_render
from publication_readiness import artifact_manifest_status


@pytest.fixture
def manifest(tmp_path: Path) -> dict[str, Any]:
    return prepare_bound_render(tmp_path)


def _write_manifest(root: Path, payload: dict[str, Any]) -> None:
    (root / MANIFEST).write_text(json.dumps(payload), encoding="utf-8")


def _assert_unverified(root: Path) -> None:
    status = artifact_manifest_status(root)
    assert status["ok"] is False
    assert status["external_render_binding"] == "unverified"
    assert status["issue_count"] == len(status["issues"]) > 0
    assert "private-case" not in json.dumps(status)


def test_artifact_manifest_status_fails_on_missing_declared_output_issue(tmp_path: Path, manifest: dict[str, Any]) -> None:
    manifest["issues"] = ["missing declared output: projects/working/private-case/output"]
    _write_manifest(tmp_path, manifest)

    _assert_unverified(tmp_path)
    assert artifact_manifest_status(tmp_path)["issue_count"] == 1


@pytest.mark.parametrize("raw", [b"{", b"\xff", b"{}", b'{"issues": null}', b'{"issues": ""}', b'{"issues": []}', b'{"issues": [], "entries": []}', b'{"issues": [], "entries": {}}'])
def test_artifact_manifest_status_does_not_accept_missing_results(tmp_path: Path, raw: bytes) -> None:
    (tmp_path / MANIFEST).parent.mkdir(parents=True)
    (tmp_path / MANIFEST).write_bytes(raw)

    _assert_unverified(tmp_path)


def test_earlier_stage_entry_does_not_override_final_release_bytes(tmp_path: Path, manifest: dict[str, Any]) -> None:
    entries = manifest["entries"]
    earlier = entries[0] | {"stage_num": 2, "stage_name": "Environment Setup", "timestamp": "2026-06-14T00:02:00+00:00", "sha256": "a" * 64}
    entries.insert(0, earlier)
    _write_manifest(tmp_path, manifest)

    assert artifact_manifest_status(tmp_path)["ok"] is True
    entries.append(entries[1] | {"sha256": "b" * 64})
    _write_manifest(tmp_path, manifest)
    _assert_unverified(tmp_path)


@pytest.mark.parametrize(
    "update",
    [
        {"contract_match": 1},
        {"contract_match": False},
        {"size_bytes": -1},
        {"size_bytes": True},
        {"size_bytes": 999},
        {"sha256": "abc"},
        {"stage_num": "6"},
        {"stage_name": ""},
        {"timestamp": "private-case"},
        {"path": ["private-case"]},
    ],
)
def test_invalid_manifest_entry_cannot_certify_a_render(tmp_path: Path, manifest: dict[str, Any], update: dict[str, Any]) -> None:
    manifest["entries"][0].update(update)
    _write_manifest(tmp_path, manifest)

    _assert_unverified(tmp_path)


def test_external_render_must_match_the_distributed_copy(tmp_path: Path, manifest: dict[str, Any]) -> None:
    (tmp_path / "AGEINT.pdf").write_bytes(b"unrelated release")
    _assert_unverified(tmp_path)


def test_obsolete_render_config_invalidates_external_manifest(tmp_path: Path, manifest: dict[str, Any]) -> None:
    manifest["entries"].append(manifest["entries"][0] | {"path": "output/figures/mermaid/puppeteer-config.json"})
    _write_manifest(tmp_path, manifest)
    _assert_unverified(tmp_path)


@pytest.mark.parametrize(("label", "time"), [("PDF Rendering", "00:06:01"), ("Project Tests", "00:06:00")])
def test_inconsistent_input_in_pdf_stage_is_unverified(tmp_path: Path, manifest: dict[str, Any], label: str, time: str) -> None:
    manifest["entries"][0].update(stage_num=6, stage_name=label, timestamp=f"2026-06-14T{time}+00:00")
    _write_manifest(tmp_path, manifest)
    _assert_unverified(tmp_path)


@pytest.mark.parametrize("relative", ["web/archive/page.html", "pdf/archive/chapter.pdf"])
def test_nested_render_files_need_matching_entries(tmp_path: Path, manifest: dict[str, Any], relative: str) -> None:
    path = tmp_path / "output" / relative
    path.parent.mkdir()
    original = next(row for row in manifest["entries"] if row["path"] == "output/pdf/AGEINT_combined.pdf")
    path.write_bytes((tmp_path / original["path"]).read_bytes())
    _assert_unverified(tmp_path)
    manifest["entries"].append(original | {"path": f"output/{relative}"})
    _write_manifest(tmp_path, manifest)
    assert artifact_manifest_status(tmp_path)["ok"] is True

    moved = path.parent.rename(tmp_path / "private-case")
    path.parent.symlink_to(moved, target_is_directory=True)
    _assert_unverified(tmp_path)


def test_later_source_stage_cannot_certify_an_earlier_pdf(tmp_path: Path, manifest: dict[str, Any]) -> None:
    manifest["entries"].append(manifest["entries"][0] | {"stage_num": 8, "stage_name": "Copy Outputs", "timestamp": "2026-06-14T00:08:00+00:00"})
    _write_manifest(tmp_path, manifest)

    _assert_unverified(tmp_path)


@pytest.mark.parametrize("relative", ["manuscript/fixture.md", "manuscript/config.yaml", "manuscript/references.bib", "figures/figure_registry.json", "figures/fixture.png", "pdf/_combined_manuscript.md", "pdf/_combined_manuscript.tex", "web/_combined_manuscript.md", "pdf/AGEINT_combined.pdf"])
@pytest.mark.parametrize("change", ["same-size-edit", "delete-file", "drop-record"])
def test_release_inventory_and_manifest_must_agree_both_ways(tmp_path: Path, manifest: dict[str, Any], relative: str, change: str) -> None:
    path = tmp_path / "output" / relative
    if change == "same-size-edit":
        original = path.stat()
        content = path.read_bytes()
        path.write_bytes(bytes([content[0] ^ 1]) + content[1:])
        os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
    elif change == "delete-file":
        path.unlink()
    else:
        manifest["entries"] = [entry for entry in manifest["entries"] if entry["path"] != f"output/{relative}"]
        _write_manifest(tmp_path, manifest)

    _assert_unverified(tmp_path)


@pytest.mark.parametrize("missing", ["pdf/_combined_manuscript.md", "pdf/_combined_manuscript.tex", "pdf/AGEINT_combined.pdf", "manuscript/fixture.md", "figures/fixture.png"])
def test_empty_release_surface_is_not_evidence(tmp_path: Path, manifest: dict[str, Any], missing: str) -> None:
    (tmp_path / "output" / missing).unlink()
    manifest["entries"] = [entry for entry in manifest["entries"] if entry["path"] != f"output/{missing}"]
    _write_manifest(tmp_path, manifest)

    _assert_unverified(tmp_path)


@pytest.mark.parametrize("unsafe", ["/Users/private-case/file", "output/../private-case", "output/figures/../../private-case.png", r"output\figures\private-case.png", "output/pdf//private-case", "output/./private-case", "output/private-case\x00"])
def test_extra_unsafe_entries_block_even_an_otherwise_complete_manifest(tmp_path: Path, manifest: dict[str, Any], unsafe: str) -> None:
    manifest["entries"].append(manifest["entries"][0] | {"path": unsafe})
    _write_manifest(tmp_path, manifest)

    _assert_unverified(tmp_path)


@pytest.mark.parametrize("relative", ["output", "output/reports", MANIFEST, "output/figures", "output/manuscript/fixture.md", "output/pdf", "output/pdf/AGEINT_combined.pdf", "output/web/_combined_manuscript.md"])
def test_equal_bytes_through_a_symlink_cannot_bind_a_release(tmp_path: Path, manifest: dict[str, Any], relative: str | Path) -> None:
    path = tmp_path / relative
    moved = path.rename(tmp_path / "private-case")
    path.symlink_to(moved, target_is_directory=moved.is_dir())

    _assert_unverified(tmp_path)


def _add_page(root: Path, manifest: dict[str, Any], name: str) -> Path:
    page = root / "output" / name
    page.parent.mkdir(exist_ok=True)
    page.write_bytes(b"<p>Introduction</p>")
    original = next(row for row in manifest["entries"] if row["path"] == "output/web/_combined_manuscript.md")
    manifest["entries"].append(original | {
        "path": page.relative_to(root).as_posix(),
        "sha256": sha256(page.read_bytes()).hexdigest(),
        "size_bytes": page.stat().st_size,
    })
    _write_manifest(root, manifest)
    return page


def test_template_nested_html_is_bound_to_its_rendered_bytes(tmp_path: Path, manifest: dict[str, Any]) -> None:
    digest = sha256(b"orientation/introduction.md").hexdigest()
    page = _add_page(tmp_path, manifest, f"web/orientation__introduction~{digest}.html")
    assert artifact_manifest_status(tmp_path)["ok"] is True
    page.write_bytes(b"<p>Other text!!</p>")
    _assert_unverified(tmp_path)


@pytest.mark.parametrize(
    "bad",
    [
        "web/nested/page~" + "a" * 64 + ".html",
        "web/page~" + "a" * 63 + ".html",
        "web/page~" + "A" * 64 + ".html",
        "web/page~" + "a" * 64 + ".md",
        "web/" + "x" * 161 + "~" + "a" * 64 + ".html",
        "pdf/page~" + "a" * 64 + ".html",
    ],
)
def test_renderer_suffix_only_allowed_on_template_section_names(tmp_path: Path, manifest: dict[str, Any], bad: str) -> None:
    _add_page(tmp_path, manifest, bad)
    _assert_unverified(tmp_path)
