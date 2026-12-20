"""Tests for AGEINT publication-readiness preflight."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from artifact_evidence import ArtifactEvidence
from audit_contracts import audit_contracts
from audit_fixtures import COMBINED_PDF, prepare_audit_pdf
from pdf_quality import audit_pdf_quality
from publication_fixtures import prepare_bound_render
import publication_readiness as publication_readiness_module
from publication_readiness import (
    collect_publication_readiness,
    collect_source_license_posture,
    collect_task_status,
    render_publication_readiness_markdown,
    scan_release_surfaces,
)
from source_refresh_due import collect_source_refresh_due

FIXTURE_INSTANT = datetime(2026, 6, 14, tzinfo=UTC)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _init_git_repo(path: Path) -> None:
    subprocess.run(["git", "init", "--quiet", str(path)], check=True, capture_output=True, timeout=10)


def _green_artifact_checks() -> dict[str, bool]:
    return {contract.check_id: True for contract in audit_contracts()}


def _declared_readiness_check_ids() -> set[str]:
    return {contract.check_id for contract in audit_contracts() if contract.publication_readiness_gate}


def _task(task_id: str, *deps: str, status: str = "done") -> dict[str, Any]:
    return {"id": task_id, "status": status, "deps": list(deps)}


def _milestone(*deps: str, status: str = "todo") -> dict[str, Any]:
    return _task("ageint-m1", *deps, status=status)


def _write_tasks(root: Path, *tasks: dict[str, Any]) -> None:
    _write(root / "tasks.yaml", yaml.safe_dump({"tasks": list(tasks)}))


def _refresh_evidence(root: Path, *, as_of: date) -> dict[str, Any]:
    refresh = collect_source_refresh_due(root, as_of=as_of).payload
    return {"report_paths": ["output/reports/source_refresh_due.json", "output/reports/source_refresh_due.md"], **{key: refresh[key] for key in ("summary", "issue_row_count", "issue_rows")}}


@pytest.fixture
def green_artifact_payload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setenv("SOURCE_DATE_EPOCH", str(int(FIXTURE_INSTANT.timestamp())))
    _write_tasks(tmp_path, _task("ageint-25"), _task("ageint-27", "ageint-25"), _milestone("ageint-27"))
    _write(tmp_path / "docs" / "manuscript" / "config.yaml", yaml.safe_dump({"book": {"license": "CC BY 4.0", "code_license": "Apache-2.0"}}))
    _write(tmp_path / "output" / "reports" / "source_metadata.json", json.dumps({"schema_version": "1.0", "summary": {"blank_source_lane_count": 0, "blank_source_tier_count": 0}}))
    prepare_bound_render(tmp_path)
    _write(
        tmp_path / "data" / "research_anchors" / "intelligence-anchors-001-050.jsonl",
        json.dumps(
            {"key": "official_fixture", "source_lane": "analytic_tradecraft", "source_tier": "official_primary", "checked_as_of": FIXTURE_INSTANT.date().isoformat(), "refresh_cadence": "annual"}
        )
        + "\n",
    )

    payload = {
        "ok": True,
        "citations": {"generated_markdown_files": 3, "generated_markdown_citation_occurrences": 12},
        "figures": {"figure_count": 1},
        "pdf": {"page_count": 1, "stale_pdf": False, "link_audit": {"bad_target_count": 0}},
        "claim_calibration": {"summary": {"hard_fail_rows": 0}},
        "scholarship_quality": {"hard_fail_rows": []},
        "checks": _green_artifact_checks(),
        "source_refresh_due": _refresh_evidence(tmp_path, as_of=FIXTURE_INSTANT.date()),
        "agency_source_coverage": {"summary": {"new_official_us_ic_anchor_count": 56, "unrouted_new_anchor_count": 0, "missing_required_metadata_count": 0}},
        "reference_quality": {"summary": {"issue_count": 0, "generic_heading_issues": 0, "citation_context_issues": 0}},
    }
    monkeypatch.setattr(publication_readiness_module, "collect_artifact_evidence", lambda _root: ArtifactEvidence(payload))
    return payload


def _assert_snapshot_checks(payload: dict[str, Any], project_root: Path, *, stale_pdf: bool) -> None:
    checks = payload["checks"]
    assert set(checks) >= {
        *_declared_readiness_check_ids(),
        "artifact_evidence_ok",
        "generated_output_fresh",
        "rendered_references_resolve",
        "pdf_quality_ok",
        "agency_source_coverage_ok",
        "reference_quality_ok",
        "source_refresh_due_ok",
        "artifact_manifest_ok",
        "release_surface_scan_ok",
        "source_license_posture_ok",
        "task_prerequisites_done",
        "release_milestone_still_todo",
        "parent_confidentiality_guard_ok",
    }

    summary = payload["artifact_evidence"]["summary"]
    assert summary["pdf_pages"] == 1
    assert summary["bad_pdf_link_targets"] == 0
    assert summary["pdf_stale"] is stale_pdf
    # The fixture replaces the external PDF without replacing its manifest.
    # Clock freshness and PDF quality cannot verify that render binding.
    assert payload["artifact_manifest"]["external_render_binding"] == "unverified"
    expected_failures = {"artifact_manifest_ok"}
    if stale_pdf:
        expected_failures.update({"artifact_evidence_ok", "pdf_quality_ok"})
    for check_id, passed in checks.items():
        assert passed is (check_id not in expected_failures), check_id
    assert payload["ok"] is False

    if stale_pdf:
        # Readiness only summarizes PDF quality: verify that the fixture's
        # age isn't masking a simultaneous text or annotation failure.
        pdf = audit_pdf_quality(project_root / COMBINED_PDF, manuscript_dir=project_root / "output" / "manuscript")
        assert pdf.stale_pdf is True
        assert pdf.exists and pdf.page_count > 0 and pdf.text_character_count > 0
        assert not pdf.banned_phrase_hits
        assert pdf.link_audit.ok


def test_publication_readiness_rejects_unbound_pdf_even_when_quality_passes(audit_project: Path, verification_instant: datetime, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOURCE_DATE_EPOCH", str(int(verification_instant.timestamp())))
    prepare_audit_pdf(audit_project, stale_pdf=False)
    report = collect_publication_readiness(audit_project, run_parent_guard=False)
    payload = report.payload

    assert payload["project"] == "AGEINT"
    _assert_snapshot_checks(payload, audit_project, stale_pdf=False)
    assert payload["source_refresh_due"]["summary"]["due_or_stale_count"] == 0
    assert payload["artifact_evidence"]["summary"]["reference_quality_issues"] == 0
    assert payload["release_surface_scan"]["issue_count"] == 0
    assert payload["source_license_posture"]["ok"] is True
    assert payload["task_status"]["ageint_m1_status"] == "todo"
    assert "does not publish" in payload["release_decision"]

    markdown = render_publication_readiness_markdown(report)
    assert "Publication Readiness" in markdown
    assert "| External render binding | unverified |" in markdown
    assert "Release Decision" in markdown


def test_release_surface_scan_flags_private_paths_and_markdown_links(tmp_path: Path) -> None:
    _write(tmp_path / "output" / "manuscript" / "chapter.md", "# Chapter\n\nSee [local](notes.md) and /Users/4d/private-note.\n")
    _write(tmp_path / "output" / "reports" / "current_artifact_evidence.json", '{"pdf": {"pdf_path": "/Users/4d/private/AGEINT_combined.pdf"}}\n')
    _write(tmp_path / "output" / "reports" / "output_statistics.txt", "Output Directory: projects/working/AGEINT/output\n")

    issues = scan_release_surfaces(tmp_path)
    issue_names = {issue.issue for issue in issues}

    assert "markdown_file_link" in issue_names
    assert "absolute_user_path" in issue_names
    assert "working_lifecycle_path" in issue_names


def test_source_license_posture_flags_private_figure_provenance(tmp_path: Path) -> None:
    _write(tmp_path / "docs" / "manuscript" / "config.yaml", yaml.safe_dump({"book": {"license": "CC BY 4.0", "code_license": "Apache-2.0"}, "metadata": {"license": "CC-BY-4.0"}}))
    _write(
        tmp_path / "output" / "figures" / "figure_registry.json",
        json.dumps({"schema_version": "1.5", "figures": [{"label": "fig:fixture", "kind": "mermaid", "provenance": {"source": "/Users/4d/Downloads/private.md"}}]}),
    )
    _write(tmp_path / "output" / "reports" / "source_metadata.json", json.dumps({"schema_version": "1.0", "summary": {"blank_source_lane_count": 0, "blank_source_tier_count": 0}}))

    posture = collect_source_license_posture(tmp_path)

    assert posture["ok"] is False
    assert posture["issues"][0]["issue"] == "private_path_in_figure_provenance"


@pytest.mark.parametrize("unfinished", [None, "ageint-33", "ageint-25"])
def test_task_status_requires_direct_and_transitive_release_prerequisites(tmp_path: Path, unfinished: str | None) -> None:
    _write_tasks(
        tmp_path,
        _task("ageint-25", status="todo" if unfinished == "ageint-25" else "done"),
        _task("ageint-32", "ageint-25"),
        _task("ageint-33", "ageint-25", status="todo" if unfinished == "ageint-33" else "done"),
        _task("ageint-unrelated", status="todo"),
        _milestone("ageint-33", "ageint-32"),
    )

    status = collect_task_status(tmp_path)

    assert status["prerequisites_done"] is (unfinished is None)
    assert status["required_done_tasks"] == {"ageint-33": "todo" if unfinished == "ageint-33" else "done", "ageint-32": "done"}
    assert status["release_milestone_still_todo"] is True


@pytest.mark.parametrize(
    "tasks",
    [
        pytest.param([_task("ageint-33")], id="missing-milestone"),
        pytest.param([{"id": "ageint-m1", "status": "todo"}], id="missing-deps"),
        pytest.param([_milestone()], id="empty-deps"),
        pytest.param([_milestone() | {"deps": "ageint-33"}, _task("ageint-33")], id="scalar-deps"),
        pytest.param([_milestone("ageint-33") | {"deps": ["ageint-33", 1]}, _task("ageint-33")], id="invalid-dep-id"),
        pytest.param([_milestone("ageint-33", "ageint-33"), _task("ageint-33")], id="duplicate-dep-id"),
        pytest.param([_milestone("ageint-33")], id="missing-dep"),
        pytest.param([_milestone("ageint-33"), _task("ageint-33"), _task("ageint-33")], id="duplicate-task"),
        pytest.param([_milestone("ageint-33"), _milestone("ageint-33"), _task("ageint-33")], id="duplicate-milestone"),
        pytest.param([_milestone("ageint-33"), _task("ageint-33", status="closed")], id="invalid-status"),
        pytest.param([_milestone("ageint-33"), {"id": "ageint-33", "status": "done"}], id="missing-nested-deps"),
        pytest.param([_milestone("ageint-33"), _task("ageint-33", "ageint-25")], id="missing-transitive-task"),
        pytest.param([_milestone("ageint-33"), _task("ageint-33", "ageint-33")], id="self-cycle"),
        pytest.param([_milestone("ageint-33"), _task("ageint-33", "ageint-32"), _task("ageint-32", "ageint-33")], id="transitive-cycle"),
        pytest.param([_milestone("ageint-33"), _task("ageint-33", "ageint-m1")], id="cycle-through-milestone"),
    ],
)
def test_task_status_rejects_invalid_release_dependency_graph(tmp_path: Path, tasks: list[dict[str, Any]]) -> None:
    _write_tasks(tmp_path, *tasks)

    assert collect_task_status(tmp_path)["prerequisites_done"] is False


def test_publication_readiness_requires_an_open_milestone(tmp_path: Path, green_artifact_payload: dict[str, Any]) -> None:
    _write_tasks(tmp_path, _task("ageint-33"), _milestone("ageint-33", status="done"))

    report = collect_publication_readiness(tmp_path, run_parent_guard=False)

    assert report.payload["checks"]["task_prerequisites_done"] is True
    assert report.payload["checks"]["release_milestone_still_todo"] is False
    assert report.ok is False


@pytest.mark.parametrize("unsafe", ["/Users/private-case/note", "projects/working/private-case", r"C:\private-case\notes", "../private-case", ".codex/private-case", "TEMPLATE_PRIVATE_PROJECTS_ROOT"])
@pytest.mark.parametrize("transitive", [False, True])
def test_publication_never_discloses_unsafe_prerequisite_ids(tmp_path: Path, green_artifact_payload: dict[str, Any], unsafe: str, transitive: bool) -> None:
    # A matching row must not make the unsafe dependency valid or leak its ID
    # through the direct-task map, a missing-task error, or a cycle diagnostic.
    if transitive:
        _write_tasks(tmp_path, _milestone("ageint-33"), _task("ageint-33", unsafe), _task(unsafe, "ageint-33"))
    else:
        _write_tasks(tmp_path, _milestone(unsafe), _task(unsafe))

    json_path, md_path, report = publication_readiness_module.write_publication_readiness(tmp_path, run_parent_guard=False)

    assert not report.ok
    assert report.payload["checks"]["task_prerequisites_done"] is False
    assert report.payload["task_status"]["prerequisite_issues"]
    assert report.payload["task_status"]["required_done_tasks"] == ({"ageint-33": "done"} if transitive else {})
    for text in (json.dumps(report.payload), json_path.read_text(encoding="utf-8"), md_path.read_text(encoding="utf-8")):
        assert "private-case" not in text
        assert "TEMPLATE_PRIVATE_PROJECTS_ROOT" not in text


def test_publication_readiness_collects_bound_render(tmp_path: Path, green_artifact_payload: dict[str, Any]) -> None:
    report = collect_publication_readiness(tmp_path, run_parent_guard=False)
    payload = report.payload

    assert report.ok is True
    assert set(payload["checks"]) >= {*_declared_readiness_check_ids(), "generated_output_fresh", "stale_output_scans_clean", "citation_source_sections_covered"}
    assert payload["checks"]["artifact_manifest_ok"] is True
    assert payload["artifact_manifest"]["external_render_binding"] == "verified"
    assert "| External render binding | verified |" in render_publication_readiness_markdown(report)
    assert payload["checks"]["task_prerequisites_done"] is True
    assert payload["release_surface_scan"]["issue_count"] == 0

    json_path, md_path, written = publication_readiness_module.write_publication_readiness(tmp_path, run_parent_guard=False)
    assert written.ok is True
    assert json_path.is_file()
    assert md_path.read_text(encoding="utf-8").startswith("# AGEINT Publication Readiness")


@pytest.mark.parametrize(
    ("check_id", "result"),
    [("source_refresh_due_ok", False), ("source_refresh_due_ok", None), ("agency_source_coverage_ok", None), ("agency_source_coverage_ok", "false"), ("generated_output_fresh", 1)],
)
def test_publication_readiness_requires_explicit_artifact_gate_passes(tmp_path: Path, green_artifact_payload: dict[str, Any], check_id: str, result: object) -> None:
    if result is None:
        del green_artifact_payload["checks"][check_id]
    else:
        green_artifact_payload["checks"][check_id] = result

    report = collect_publication_readiness(tmp_path, run_parent_guard=False)

    assert report.payload["checks"][check_id] is False
    assert report.payload["checks"]["artifact_evidence_ok"] is False
    assert report.ok is False
    if check_id == "agency_source_coverage_ok":
        assert report.payload["artifact_evidence"]["summary"][check_id] is False


@pytest.mark.parametrize("missing", ["ok", "checks"])
def test_publication_readiness_rejects_incomplete_artifact_result(tmp_path: Path, green_artifact_payload: dict[str, Any], missing: str) -> None:
    del green_artifact_payload[missing]

    report = collect_publication_readiness(tmp_path, run_parent_guard=False)

    assert report.payload["checks"]["artifact_evidence_ok"] is False
    assert report.ok is False


@pytest.mark.parametrize("declared_ok", [False, True])
def test_publication_readiness_reports_the_artifact_snapshot_refresh_blocker(tmp_path: Path, green_artifact_payload: dict[str, Any], declared_ok: bool) -> None:
    anchor_file = tmp_path / "data" / "research_anchors" / "intelligence-anchors-001-050.jsonl"
    fixture_row = json.loads(anchor_file.read_text(encoding="utf-8"))
    due_row = fixture_row | {"key": "private-refresh-anchor", "source_lane": "/Users/fixture/private-refresh-lane"}
    invalid_row = fixture_row | {"key": "private-invalid-anchor", "refresh_cadence": "private-refresh-cadence", "checked_as_of": "private-refresh-date"}
    _write(anchor_file, f"{json.dumps(due_row)}\n{json.dumps(invalid_row)}\n")
    evidence = _refresh_evidence(tmp_path, as_of=FIXTURE_INSTANT.date() + timedelta(days=365))
    _write(tmp_path / "output" / "reports" / "source_refresh_due.json", json.dumps(evidence, indent=2))
    green_artifact_payload["source_refresh_due"] = evidence
    green_artifact_payload["checks"]["source_refresh_due_ok"] = declared_ok

    json_path, md_path, report = publication_readiness_module.write_publication_readiness(tmp_path, run_parent_guard=False)

    refresh = report.payload["source_refresh_due"]
    assert set(refresh) == {"summary", "issue_row_count"}
    assert refresh["summary"]["due_or_stale_count"] == 1
    assert refresh["summary"]["unknown_cadence_count"] == refresh["summary"]["missing_checked_as_of_count"] == 1
    assert refresh["issue_row_count"] == 2
    assert "private-" not in json_path.read_text(encoding="utf-8")
    markdown = md_path.read_text(encoding="utf-8")
    assert "private-" not in markdown
    assert "| Source refresh due/stale rows | 1 |" in markdown
    assert "| Source refresh | 2 |" in markdown
    assert report.payload["checks"]["release_surface_scan_ok"] is False
    assert report.payload["checks"]["source_refresh_due_ok"] is False
    assert report.payload["checks"]["artifact_evidence_ok"] is False
    assert report.ok is False


@pytest.mark.parametrize("missing", ["source_refresh_due", "summary", "issue_row_count", "issue_rows"])
def test_publication_readiness_rejects_missing_refresh_evidence(tmp_path: Path, green_artifact_payload: dict[str, Any], missing: str) -> None:
    if missing == "source_refresh_due":
        del green_artifact_payload[missing]
    else:
        del green_artifact_payload["source_refresh_due"][missing]

    report = collect_publication_readiness(tmp_path, run_parent_guard=False)

    assert report.payload["checks"]["source_refresh_due_ok"] is False
    assert report.ok is False
    if missing in {"source_refresh_due", "summary"}:
        assert "| Source refresh due/stale rows | unavailable |" in render_publication_readiness_markdown(report)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("bucket_counts", {"current": 2}),
        ("bucket_counts", {"due": 1}),
        ("bucket_counts", {"stale": 1}),
        ("bucket_counts", {"due_soon": 1}),
        ("bucket_counts", {"unknown": 1}),
        ("bucket_counts", {"current": True}),
        ("bucket_counts", {"private-counter": 1}),
        ("due_or_stale_count", "/Users/fixture/private-counter"),
        ("issue_row_count", 1),
    ],
)
def test_publication_readiness_rejects_contradictory_refresh_counters(tmp_path: Path, green_artifact_payload: dict[str, Any], field: str, value: object) -> None:
    evidence = green_artifact_payload["source_refresh_due"]
    (evidence if field == "issue_row_count" else evidence["summary"])[field] = value

    report = collect_publication_readiness(tmp_path, run_parent_guard=False)

    assert report.payload["checks"]["source_refresh_due_ok"] is False
    assert report.ok is False
    assert "private-counter" not in json.dumps(report.payload)
    assert "| Source refresh due/stale rows | unavailable |" in render_publication_readiness_markdown(report)


def test_publication_readiness_writer_removes_stale_self_report_before_scan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, green_artifact_payload: dict[str, Any]) -> None:
    template = tmp_path / "configured-template"
    _init_git_repo(template)
    (template / "infrastructure" / "rendering").mkdir(parents=True)
    _write(template / "infrastructure" / "validation" / "cli.py", "")
    _write(template / "scripts" / "audit" / "check_tracked_projects.py", "import sys\nprint('ok')\nprint('warning: VIRTUAL_ENV=/Users/4d/private/env', file=sys.stderr)\n")
    monkeypatch.setenv("AGEINT_TEMPLATE_REPO", str(template))
    _write(tmp_path / "output" / "reports" / "publication_readiness.json", '{"stale": "/Users/4d/private/previous-run"}\n')

    json_path, _md_path, report = publication_readiness_module.write_publication_readiness(tmp_path)

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert report.ok is True
    assert payload["release_surface_scan"]["issue_count"] == 0
    assert "/Users/" not in json_path.read_text(encoding="utf-8")
    assert payload["parent_confidentiality_guard"]["checked"] is True
    assert "<local-path>" in payload["parent_confidentiality_guard"]["stderr"]


def test_failed_guard_blocks_release_without_disclosing_private_paths(tmp_path: Path, green_artifact_payload: dict[str, Any]) -> None:
    template = tmp_path / "override-template"
    _init_git_repo(template)
    _write(
        template / "scripts" / "audit" / "check_tracked_projects.py",
        "import sys\nprint('projects/working/private-case/file.txt')\nprint('/Users/4d/private/log', file=sys.stderr)\nraise SystemExit(7)\n",
    )

    report = collect_publication_readiness(tmp_path, template_root=template)

    guard = report.payload["parent_confidentiality_guard"]
    assert report.ok is False
    assert guard["checked"] is True
    assert guard["returncode"] == 7
    for path in ("private-case", "/Users/4d"):
        assert path not in json.dumps(report.payload)
    skipped = collect_publication_readiness(tmp_path, template_root=template, run_parent_guard=False)
    assert skipped.ok is True
    assert skipped.payload["parent_confidentiality_guard"]["checked"] is False


@pytest.mark.parametrize("directory_exists", [False, True])
def test_parent_confidentiality_guard_reports_unavailable_script(tmp_path: Path, directory_exists: bool) -> None:
    template = tmp_path / "missing-guard"
    if directory_exists:
        template.mkdir()

    result = publication_readiness_module.run_parent_confidentiality_guard(tmp_path, template_root=template)

    assert result["checked"] is False
    assert result["ok"] is False
    assert result["returncode"] == 1


def test_audit_publication_readiness_script_writes_json_contract(audit_project: Path, verification_instant: datetime, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOURCE_DATE_EPOCH", str(int(verification_instant.timestamp())))
    prepare_audit_pdf(audit_project, stale_pdf=True)
    reports_dir = audit_project / "output" / "reports"
    json_report = reports_dir / "publication_readiness.json"
    markdown_report = reports_dir / "publication_readiness.md"

    result = subprocess.run(
        [
            sys.executable,
            str(audit_project / "scripts" / "audit_publication_readiness.py"),
            "--format",
            "json",
            "--write",
            # The isolated copy has no parent template. Its missing-guard
            # failure path is exercised separately.
            "--skip-parent-guard",
        ],
        cwd=audit_project,
        check=False,
        capture_output=True,
        text=True,
        timeout=900,
    )
    assert result.stdout, result.stderr
    payload = json.loads(result.stdout)
    assert result.returncode == 1, result.stderr
    assert payload["generated_at"] == verification_instant.isoformat(timespec="seconds")
    _assert_snapshot_checks(payload, audit_project, stale_pdf=True)
    assert json.loads(json_report.read_text(encoding="utf-8")) == payload
    assert markdown_report.is_file()
