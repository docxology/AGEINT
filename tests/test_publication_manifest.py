"""Publication binds the current release files to the external renderer's manifest."""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Any

import pytest

from publication_fixtures import COMPOSITION, INTRO_PAGE, MANIFEST, RECEIPT, prepare_bound_render, write_receipt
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
    earlier = entries[0] | {"stage_num": 1, "stage_name": "Environment Setup", "timestamp": "2026-06-14T00:00:00+00:00", "sha256": "a" * 64}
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
    manifest["entries"][0].update(stage_num=3, stage_name=label, timestamp=f"2026-06-14T{time}+00:00")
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
    _assert_unverified(tmp_path)
    receipt = json.loads((tmp_path / RECEIPT).read_text())
    receipt["entries"].append(manifest["entries"][-1] | {"timestamp": ""})
    write_receipt(tmp_path, manifest, receipt)
    assert artifact_manifest_status(tmp_path)["ok"] is True

    moved = path.parent.rename(tmp_path / "private-case")
    path.parent.symlink_to(moved, target_is_directory=True)
    _assert_unverified(tmp_path)


def test_later_source_stage_cannot_certify_an_earlier_pdf(tmp_path: Path, manifest: dict[str, Any]) -> None:
    manifest["entries"].append(manifest["entries"][0] | {"stage_num": 8, "stage_name": "Copy Outputs", "timestamp": "2026-06-14T00:08:00+00:00"})
    _write_manifest(tmp_path, manifest)

    _assert_unverified(tmp_path)


@pytest.mark.parametrize(
    "relative",
    [
        "manuscript/fixture.md",
        "manuscript/config.yaml",
        "manuscript/references.bib",
        "figures/figure_registry.json",
        "figures/fixture.png",
        "pdf/_combined_manuscript.md",
        "pdf/_combined_manuscript.tex",
        "web/_combined_manuscript.md",
        "pdf/AGEINT_combined.pdf",
    ],
)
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


@pytest.mark.parametrize(
    "unsafe",
    [
        "/Users/private-case/file",
        "output/../private-case",
        "output/figures/../../private-case.png",
        r"output\figures\private-case.png",
        "output/pdf//private-case",
        "output/./private-case",
        "output/private-case\x00",
    ],
)
def test_extra_unsafe_entries_block_even_an_otherwise_complete_manifest(tmp_path: Path, manifest: dict[str, Any], unsafe: str) -> None:
    manifest["entries"].append(manifest["entries"][0] | {"path": unsafe})
    _write_manifest(tmp_path, manifest)

    _assert_unverified(tmp_path)


@pytest.mark.parametrize(
    "relative",
    [
        "output",
        "output/reports",
        MANIFEST,
        "output/figures",
        "output/manuscript/fixture.md",
        "output/pdf",
        "output/pdf/AGEINT_combined.pdf",
        "output/web/_combined_manuscript.md",
        RECEIPT,
        RECEIPT.parent,
        COMPOSITION,
        "output/web/favicon.ico",
        "output/web/assets",
        "output/data/build_stamp.json",
    ],
)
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
    manifest["entries"].append(original | {"path": page.relative_to(root).as_posix(), "sha256": sha256(page.read_bytes()).hexdigest(), "size_bytes": page.stat().st_size})
    _write_manifest(root, manifest)
    return page


def test_template_nested_html_is_bound_to_its_rendered_bytes(tmp_path: Path, manifest: dict[str, Any]) -> None:
    page = tmp_path / INTRO_PAGE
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


@pytest.mark.parametrize(
    "change",
    [
        {"exit_code": 1},
        {"exit_code": False},
        {"render_command": ["private-case"]},
        {"template_commit": "dev"},
        {"ageint_base": "a" * 39},
        {"template_stage_sha256": "0" * 64},
        {"template_stable_count": 1},
        {"template_stable_issues": ["private-case"]},
        {"started_utc": "2026-06-14T00:00:00+00:00"},
        {"started_utc": "2026-06-14T00:05:01+00:00"},
        {"finished_utc": "2026-06-14T00:06:01+00:00"},
        {"finished_utc": "2026-06-14T00:05:00"},
        {"stamp": None},
    ],
)
def test_invalid_producer_cannot_certify_a_render(tmp_path: Path, manifest: dict[str, Any], change: dict[str, Any]) -> None:
    manifest["producer"].update(change)
    _write_manifest(tmp_path, manifest)
    _assert_unverified(tmp_path)


def test_missing_producer_has_no_legacy_bypass(tmp_path: Path, manifest: dict[str, Any]) -> None:
    del manifest["producer"]
    _write_manifest(tmp_path, manifest)
    _assert_unverified(tmp_path)


@pytest.mark.parametrize("path", [RECEIPT, COMPOSITION, "output/web/favicon.ico", "output/web/assets/source-web-fonts.js", "output/data/build_stamp.json"])
@pytest.mark.parametrize("change", ["alter", "remove"])
def test_missing_or_changed_native_evidence_is_unverified(tmp_path: Path, manifest: dict[str, Any], path: str | Path, change: str) -> None:
    target = tmp_path / path
    if change == "alter":
        target.write_bytes(b"private-case")
    else:
        target.unlink()
    _assert_unverified(tmp_path)


@pytest.mark.parametrize("change", ["duplicate", "unknown_mode", "issue", "missing_row", "changed_row", "wrong_stage", "unsafe_path", "extra_page", "invalid_type"])
def test_rehashed_but_inconsistent_template_stage_is_rejected(tmp_path: Path, manifest: dict[str, Any], change: str) -> None:
    receipt = json.loads((tmp_path / RECEIPT).read_text())
    rows = receipt["entries"]
    if change == "duplicate":
        rows.append(rows[0])
    elif change == "unknown_mode":
        receipt["inventory_mode"] = "current"
    elif change == "issue":
        receipt["issues"] = ["private-case"]
    elif change == "missing_row":
        rows.pop(0)
    elif change == "changed_row":
        rows[0]["sha256"] = "f" * 64
    elif change == "wrong_stage":
        rows[0]["stage_num"] = 2
    elif change == "unsafe_path":
        rows.append(rows[0] | {"path": "output/../private-case"})
    elif change == "extra_page":
        rows.append(rows[0] | {"path": "output/web/extra.html"})
    else:
        rows[0]["size_bytes"] = True
    write_receipt(tmp_path, manifest, receipt)
    _assert_unverified(tmp_path)


@pytest.mark.parametrize("name", ["output/web/index.html", INTRO_PAGE, "output/web/_combined_manuscript.md", "output/pdf/references.bib", "output/pdf/_combined_manuscript.bbl"])
def test_deleting_a_deliverable_from_both_records_cannot_hide_a_gap(tmp_path: Path, manifest: dict[str, Any], name: str) -> None:
    receipt = json.loads((tmp_path / RECEIPT).read_text())
    (tmp_path / name).unlink()
    for record in (receipt, manifest):
        record["entries"] = [row for row in record["entries"] if row["path"] != name]
    write_receipt(tmp_path, manifest, receipt)
    _assert_unverified(tmp_path)


def test_exact_source_filename_matters_even_when_page_counts_match(tmp_path: Path, manifest: dict[str, Any]) -> None:
    receipt = json.loads((tmp_path / RECEIPT).read_text())
    other = "output/web/orientation__introduction~" + "f" * 64 + ".html"
    (tmp_path / INTRO_PAGE).rename(tmp_path / other)
    for record in (receipt, manifest):
        next(row for row in record["entries"] if row["path"] == INTRO_PAGE)["path"] = other
    write_receipt(tmp_path, manifest, receipt)
    _assert_unverified(tmp_path)


@pytest.mark.parametrize(("version", "accepted"), [("v2", True), ("v3", True), ("v30", False), ("", False)])
def test_composition_requires_a_supported_web_context(tmp_path: Path, manifest: dict[str, Any], version: str, accepted: bool) -> None:
    receipt = json.loads((tmp_path / RECEIPT).read_text())
    path = tmp_path / COMPOSITION
    composition = json.loads(path.read_text())
    composition["algorithm"] = f"web-renderer-source-context-{version}"
    content = json.dumps(composition).encode()
    path.write_bytes(content)
    row = next(row for row in receipt["entries"] if row["path"] == COMPOSITION.as_posix())
    row.update(sha256=sha256(content).hexdigest(), size_bytes=len(content))
    write_receipt(tmp_path, manifest, receipt)
    assert artifact_manifest_status(tmp_path)["ok"] is accepted


@pytest.mark.parametrize("change", ["input_order", "input_digest", "combined_digest", "binding", "ordinal", "project", "v3_stale_digest"])
def test_composition_must_describe_the_current_ordered_reader(tmp_path: Path, manifest: dict[str, Any], change: str) -> None:
    receipt = json.loads((tmp_path / RECEIPT).read_text())
    path = tmp_path / COMPOSITION
    composition = json.loads(path.read_text())
    if change == "input_order":
        composition["ordered_inputs"].reverse()
    elif change == "v3_stale_digest":
        composition["algorithm"] = "web-renderer-source-context-v3"
        composition["combined_sha256"] = "0" * 64
    elif change == "input_digest":
        composition["ordered_inputs"][0]["sha256"] = "0" * 64
    elif change == "combined_digest":
        composition["combined_sha256"] = "0" * 64
    elif change == "binding":
        composition["binding_sha256"] = "0" * 64
    elif change == "ordinal":
        composition["ordered_inputs"][0]["ordinal"] = True
    else:
        composition["project"] = "private-case"
    content = json.dumps(composition).encode()
    path.write_bytes(content)
    row = next(row for row in receipt["entries"] if row["path"] == COMPOSITION.as_posix())
    row.update(sha256=sha256(content).hexdigest(), size_bytes=len(content))
    write_receipt(tmp_path, manifest, receipt)
    _assert_unverified(tmp_path)


def test_render_stamp_is_historical_but_managed_input_bytes_must_still_match(tmp_path: Path, manifest: dict[str, Any]) -> None:
    path = tmp_path / "output/data/build_stamp.json"
    stamp = json.loads(path.read_text())
    stamp["source_digest"] = "a" * 64
    path.write_text(json.dumps(stamp))
    assert artifact_manifest_status(tmp_path)["ok"] is True

    stamp["output_digest"] = "b" * 64
    path.write_text(json.dumps(stamp))
    _assert_unverified(tmp_path)


def test_do_not_replace_historical_stamp_in_producer(tmp_path: Path, manifest: dict[str, Any]) -> None:
    manifest["producer"]["stamp"]["source_digest"] = "a" * 64
    _write_manifest(tmp_path, manifest)
    _assert_unverified(tmp_path)


@pytest.mark.parametrize("where", ["disk", "receipt", "manifest"])
def test_unknown_web_scripts_cannot_bypass_the_inventory(tmp_path: Path, manifest: dict[str, Any], where: str) -> None:
    receipt = json.loads((tmp_path / RECEIPT).read_text())
    name = "output/web/assets/private-case.js"
    if where == "disk":
        (tmp_path / name).write_bytes(b"unexpected()")
    else:
        record = receipt if where == "receipt" else manifest
        record["entries"].append(record["entries"][-1] | {"path": name})
        write_receipt(tmp_path, manifest, receipt)
    _assert_unverified(tmp_path)


def test_edited_references_need_to_match_the_manuscript_shard(tmp_path: Path, manifest: dict[str, Any]) -> None:
    name = "output/pdf/references.bib"
    new = b"@book{fixture, title={Changed bibliography}}\n"
    (tmp_path / name).write_bytes(new)
    row = next(row for row in manifest["entries"] if row["path"] == name)
    row.update(sha256=sha256(new).hexdigest(), size_bytes=len(new))
    _write_manifest(tmp_path, manifest)
    _assert_unverified(tmp_path)


def test_rehashing_a_changed_input_in_both_records_does_not_recreate_the_render(tmp_path: Path, manifest: dict[str, Any]) -> None:
    name = "output/figures/fixture.png"
    receipt = json.loads((tmp_path / RECEIPT).read_text())
    new = (tmp_path / name).read_bytes() + b"extra bytes"
    (tmp_path / name).write_bytes(new)
    for record in (manifest, receipt):
        row = next(row for row in record["entries"] if row["path"] == name)
        row.update(sha256=sha256(new).hexdigest(), size_bytes=len(new))
    write_receipt(tmp_path, manifest, receipt)
    _assert_unverified(tmp_path)


def test_live_report_refresh_does_not_rewrite_immutable_render_evidence(tmp_path: Path, manifest: dict[str, Any]) -> None:
    name = "output/reports/source_metadata.json"
    receipt = json.loads((tmp_path / RECEIPT).read_text())
    receipt["entries"].append(receipt["entries"][0] | {"path": name})
    write_receipt(tmp_path, manifest, receipt)
    (tmp_path / name).write_text('{"refreshed": true}\n')
    assert artifact_manifest_status(tmp_path)["ok"] is True


def test_receipt_rejects_duplicate_fields_even_after_rehash(tmp_path: Path, manifest: dict[str, Any]) -> None:
    path = tmp_path / RECEIPT
    raw = path.read_bytes().replace(b'"issues": []', b'"issues": ["private-case"], "issues": []')
    path.write_bytes(raw)
    manifest["producer"]["template_stage_sha256"] = sha256(raw).hexdigest()
    _write_manifest(tmp_path, manifest)
    _assert_unverified(tmp_path)
