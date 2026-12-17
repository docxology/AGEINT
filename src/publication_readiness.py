"""Publication-readiness preflight for AGEINT local release decisions."""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from itertools import chain
import json
from pathlib import Path
import re
import subprocess
from typing import Any, TypeGuard

import yaml
from build_clock import build_timestamp
from schema_gate import load_json_with_schema

try:
    from .audit_contracts import publication_readiness_audit_check_ids
    from .artifact_evidence import collect_artifact_evidence
    from .template_resolver import resolve_template_repo, run_template_python_check
except ImportError:  # pragma: no cover - direct script imports
    from audit_contracts import publication_readiness_audit_check_ids  # type: ignore[no-redef]
    from artifact_evidence import collect_artifact_evidence  # type: ignore[no-redef]
    from template_resolver import resolve_template_repo, run_template_python_check  # type: ignore[no-redef]


PRIVATE_TOKEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("absolute_user_path", re.compile(r"/Users/")),
    ("codex_private_path", re.compile(r"\.codex")),
    ("agents_private_path", re.compile(r"\.agents")),
    ("claude_private_path", re.compile(r"\.claude")),
    ("private_projects_env", re.compile(r"TEMPLATE_PRIVATE_PROJECTS_ROOT|\.private_projects_root")),
    ("working_lifecycle_path", re.compile(r"projects/working")),
)
LOCAL_PATH_RE = re.compile(r"/Users/[^\s`'\"),;]+")
MARKDOWN_FILE_LINK_RE = re.compile(r"\]\([^)]*\.m(?:d|arkdown)(?:[#)\s]|$)", re.IGNORECASE)
FILE_URI_LINK_RE = re.compile(r"(\]\(\s*file:|href=[\"']file:)", re.IGNORECASE)
_RELEASE_MILESTONE_ID = "ageint-m1"
_TASK_STATUSES = {"todo", "in_progress", "blocked", "done"}
_REFRESH_COUNT_KEYS = ("row_count", "due_or_stale_count", "due_soon_count", "missing_checked_as_of_count", "unknown_cadence_count")
_REFRESH_ISSUE_BUCKETS = ("due", "stale", "unknown")
_REFRESH_BUCKETS = {"current", "due_soon", *_REFRESH_ISSUE_BUCKETS}


@dataclass(frozen=True)
class ReleaseSurfaceIssue:
    """One publication-surface leak or link issue."""

    path: str
    line: int
    issue: str
    snippet: str

    def as_dict(self) -> dict[str, Any]:
        # The scanned line can itself contain the values the preflight must not expose.
        return {"path": self.path, "line": self.line, "issue": self.issue}


@dataclass(frozen=True)
class PublicationReadinessReport:
    """Publication-readiness preflight report."""

    payload: dict[str, Any]

    @property
    def ok(self) -> bool:
        return bool(self.payload["ok"])


def collect_publication_readiness(project_root: Path, *, template_root: Path | None = None, run_parent_guard: bool = True) -> PublicationReadinessReport:
    """Collect local publication-readiness evidence without publishing anything."""

    root = Path(project_root)
    artifact_evidence = collect_artifact_evidence(root).payload
    artifact_checks = artifact_evidence.get("checks")
    source_refresh_due = _project_refresh_evidence(artifact_evidence.get("source_refresh_due"))
    artifact_audit_checks = {check_id: isinstance(artifact_checks, dict) and artifact_checks.get(check_id) is True for check_id in publication_readiness_audit_check_ids()}
    artifact_audit_checks["source_refresh_due_ok"] = (
        artifact_audit_checks["source_refresh_due_ok"] and source_refresh_due.get("issue_row_count") == 0 and source_refresh_due["summary"]["row_count"] > 0
    )
    manifest_status = artifact_manifest_status(root)
    release_surface = scan_release_surfaces(root)
    source_license = collect_source_license_posture(root)
    task_status = collect_task_status(root)
    parent_guard = (
        run_parent_confidentiality_guard(root, template_root=template_root)
        if run_parent_guard
        else {"checked": False, "ok": True, "stdout": "not run in this invocation", "stderr": "", "returncode": 0}
    )
    checks = {
        "artifact_evidence_ok": artifact_evidence.get("ok") is True and all(artifact_audit_checks.values()),
        **artifact_audit_checks,
        "artifact_manifest_ok": manifest_status["ok"],
        "release_surface_scan_ok": not release_surface,
        "source_license_posture_ok": source_license["ok"],
        "task_prerequisites_done": task_status["prerequisites_done"],
        "release_milestone_still_todo": task_status["release_milestone_still_todo"],
        "parent_confidentiality_guard_ok": bool(parent_guard["ok"]),
    }
    payload = {
        "project": "AGEINT",
        "schema_version": "1.0",
        "generated_at": build_timestamp(),
        "ok": all(checks.values()),
        "checks": checks,
        "artifact_evidence": {
            "report_paths": ["output/reports/current_artifact_evidence.json", "output/reports/current_artifact_evidence.md"],
            "summary": {
                "generated_markdown_files": artifact_evidence["citations"]["generated_markdown_files"],
                "generated_markdown_citation_occurrences": artifact_evidence["citations"]["generated_markdown_citation_occurrences"],
                "figures": artifact_evidence["figures"]["figure_count"],
                "pdf_pages": artifact_evidence["pdf"]["page_count"],
                "pdf_stale": artifact_evidence["pdf"]["stale_pdf"],
                "bad_pdf_link_targets": artifact_evidence["pdf"]["link_audit"]["bad_target_count"],
                "claim_hard_fail_rows": artifact_evidence["claim_calibration"]["summary"]["hard_fail_rows"],
                "scholarship_hard_fail_rows": len(artifact_evidence["scholarship_quality"]["hard_fail_rows"]),
                "agency_source_coverage_ok": artifact_audit_checks["agency_source_coverage_ok"],
                "new_official_us_ic_anchors": artifact_evidence.get("agency_source_coverage", {}).get("summary", {}).get("new_official_us_ic_anchor_count", 0),
                "agency_source_unrouted_rows": artifact_evidence.get("agency_source_coverage", {}).get("summary", {}).get("unrouted_new_anchor_count", 0),
                "agency_source_missing_metadata": artifact_evidence.get("agency_source_coverage", {}).get("summary", {}).get("missing_required_metadata_count", 0),
                "reference_quality_issues": artifact_evidence.get("reference_quality", {}).get("summary", {}).get("issue_count", 0),
                "generic_detail_heading_issues": artifact_evidence.get("reference_quality", {}).get("summary", {}).get("generic_heading_issues", 0),
                "citation_context_issues": artifact_evidence.get("reference_quality", {}).get("summary", {}).get("citation_context_issues", 0),
            },
        },
        "source_refresh_due": source_refresh_due,
        "artifact_manifest": manifest_status,
        "release_surface_scan": {"issue_count": len(release_surface), "issues": [issue.as_dict() for issue in release_surface]},
        "source_license_posture": source_license,
        "task_status": task_status,
        "parent_confidentiality_guard": parent_guard,
        "release_decision": ("Ready for an explicit local release decision only when this report is ok. This report does not publish, push, archive, promote, or create a public record."),
    }
    return PublicationReadinessReport(payload)


def _project_refresh_evidence(evidence: object) -> dict[str, Any]:
    """Validate refresh counts before projecting the public summary."""
    if not isinstance(evidence, dict):
        return {}
    summary, issue_count, issue_rows = evidence.get("summary"), evidence.get("issue_row_count"), evidence.get("issue_rows")
    if not isinstance(summary, dict) or not isinstance(issue_rows, list) or type(issue_count) is not int or issue_count != len(issue_rows):
        return {}
    buckets = summary.get("bucket_counts")
    if not isinstance(buckets, dict) or not buckets.keys() <= _REFRESH_BUCKETS:
        return {}
    counts = {key: summary.get(key) for key in _REFRESH_COUNT_KEYS}
    if any(type(value) is not int or value < 0 for value in chain(counts.values(), buckets.values())):
        return {}

    remaining = {bucket: buckets.get(bucket, 0) for bucket in _REFRESH_ISSUE_BUCKETS}
    if (
        sum(buckets.values()) != counts["row_count"]
        or remaining["due"] + remaining["stale"] != counts["due_or_stale_count"]
        or buckets.get("due_soon", 0) != counts["due_soon_count"]
        or sum(remaining.values()) != issue_count
    ):
        return {}
    missing_dates = unknown_cadences = 0
    for row in issue_rows:
        bucket = row.get("bucket") if isinstance(row, dict) else None
        if not isinstance(bucket, str) or not remaining.get(bucket):
            return {}
        remaining[bucket] -= 1
        if bucket == "unknown":
            flags = row.get("flags")
            if not isinstance(flags, list) or not flags:
                return {}
            missing_dates += "missing_or_invalid_checked_as_of" in flags
            unknown_cadences += "unknown_refresh_cadence" in flags
    if missing_dates != counts["missing_checked_as_of_count"] or unknown_cadences != counts["unknown_cadence_count"]:
        return {}
    counts["bucket_counts"] = buckets.copy()
    return {"summary": counts, "issue_row_count": issue_count}


def write_publication_readiness(project_root: Path, *, run_parent_guard: bool = True) -> tuple[Path, Path, PublicationReadinessReport]:
    """Write JSON and Markdown publication-readiness reports under ``output/reports``."""

    root = Path(project_root)
    reports_dir = root / "output" / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = reports_dir / "publication_readiness.json"
    md_path = reports_dir / "publication_readiness.md"
    for stale_path in (json_path, md_path):
        stale_path.unlink(missing_ok=True)
    report = collect_publication_readiness(root, run_parent_guard=run_parent_guard)
    json_path.write_text(json.dumps(report.payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(render_publication_readiness_markdown(report), encoding="utf-8")
    return json_path, md_path, report


def render_publication_readiness_markdown(report: PublicationReadinessReport) -> str:
    """Render a compact Markdown publication-readiness report."""

    payload = report.payload
    checks = payload["checks"]
    artifact = payload["artifact_evidence"]["summary"]
    due_or_stale_count = payload["source_refresh_due"].get("summary", {}).get("due_or_stale_count", "unavailable")
    lines = [
        "# AGEINT Publication Readiness",
        "",
        "| Measure | Value |",
        "|---|---:|",
        f"| OK | {str(payload['ok']).lower()} |",
        f"| Generated at | {payload['generated_at']} |",
        f"| Generated Markdown files | {artifact['generated_markdown_files']} |",
        f"| Generated citation occurrences | {artifact['generated_markdown_citation_occurrences']} |",
        f"| Registered figures | {artifact['figures']} |",
        f"| PDF pages | {artifact['pdf_pages']} |",
        f"| Bad PDF link targets | {artifact['bad_pdf_link_targets']} |",
        f"| Claim hard-fail rows | {artifact['claim_hard_fail_rows']} |",
        f"| Scholarship hard-fail rows | {artifact['scholarship_hard_fail_rows']} |",
        f"| New official US IC anchors | {artifact['new_official_us_ic_anchors']} |",
        f"| Agency-source unrouted rows | {artifact['agency_source_unrouted_rows']} |",
        f"| Agency-source missing metadata | {artifact['agency_source_missing_metadata']} |",
        f"| Reference-quality issues | {artifact['reference_quality_issues']} |",
        f"| Generic detail-heading issues | {artifact['generic_detail_heading_issues']} |",
        f"| Citation-context issues | {artifact['citation_context_issues']} |",
        f"| Source refresh due/stale rows | {due_or_stale_count} |",
        f"| Release-surface issues | {payload['release_surface_scan']['issue_count']} |",
        f"| Artifact-manifest issues | {payload['artifact_manifest']['issue_count']} |",
        "",
        "## Checks",
        "",
        "| Check | Pass |",
        "|---|---:|",
    ]
    for name, passed in checks.items():
        lines.append(f"| {name.replace('_', ' ')} | {str(passed).lower()} |")
    lines.extend(
        [
            "",
            "## Blocking Issues",
            "",
            "| Surface | Count |",
            "|---|---:|",
            f"| Release surface scan | {payload['release_surface_scan']['issue_count']} |",
            f"| Source/license posture | {payload['source_license_posture']['issue_count']} |",
            f"| Source refresh | {payload['source_refresh_due'].get('issue_row_count', 'unavailable')} |",
            f"| Artifact manifest | {payload['artifact_manifest']['issue_count']} |",
            "",
            "## Release Decision",
            "",
            payload["release_decision"],
        ]
    )
    return "\n".join(lines) + "\n"


def scan_release_surfaces(project_root: Path) -> tuple[ReleaseSurfaceIssue, ...]:
    """Scan public-release input surfaces for private paths and PDF-bound Markdown links."""

    root = Path(project_root)
    issues: list[ReleaseSurfaceIssue] = []
    for path in _release_text_paths(root):
        text = path.read_text(encoding="utf-8", errors="ignore")
        relative = path.relative_to(root).as_posix()
        pdf_bound = relative.startswith(("output/manuscript/", "output/pdf/"))
        for line_number, line in enumerate(text.splitlines(), 1):
            for issue_name, pattern in PRIVATE_TOKEN_PATTERNS:
                if pattern.search(line):
                    issues.append(_issue(relative, line_number, issue_name, line))
            if pdf_bound and MARKDOWN_FILE_LINK_RE.search(line):
                issues.append(_issue(relative, line_number, "markdown_file_link", line))
            if FILE_URI_LINK_RE.search(line):
                issues.append(_issue(relative, line_number, "file_uri_link", line))
    return tuple(issues)


def collect_source_license_posture(project_root: Path) -> dict[str, Any]:
    """Check source, license, and figure provenance posture for release inputs."""

    root = Path(project_root)
    issues: list[dict[str, str]] = []
    config = _load_yaml(root / "docs" / "manuscript" / "config.yaml")
    book = config.get("book", {}) if isinstance(config, dict) else {}
    metadata = config.get("metadata", {}) if isinstance(config, dict) else {}
    if not book.get("license") and not metadata.get("license"):
        issues.append({"surface": "docs/manuscript/config.yaml", "issue": "missing_publication_license"})
    if not book.get("code_license"):
        issues.append({"surface": "docs/manuscript/config.yaml", "issue": "missing_code_license"})

    registry = _load_json_with_schema(root / "output" / "figures" / "figure_registry.json", output_root=root / "output")
    figures = registry.get("figures", []) if isinstance(registry, dict) else []
    if not figures:
        issues.append({"surface": "output/figures/figure_registry.json", "issue": "missing_figure_registry"})
    for row in figures:
        if not isinstance(row, dict):
            continue
        label = str(row.get("label") or "<unknown>")
        raw_provenance = row.get("provenance")
        provenance = raw_provenance if isinstance(raw_provenance, dict) else {}
        provenance_text = json.dumps(provenance, sort_keys=True)
        if not provenance:
            issues.append({"surface": label, "issue": "missing_figure_provenance"})
        if "/Users/" in provenance_text or ".codex" in provenance_text or ".agents" in provenance_text:
            issues.append({"surface": label, "issue": "private_path_in_figure_provenance"})
        if row.get("kind") == "historical" and provenance.get("usage") != "Public Domain":
            issues.append({"surface": label, "issue": "historical_asset_not_public_domain"})
        if row.get("kind") == "ai_generated" and "synthetic" not in str(provenance.get("safety", "")).lower():
            issues.append({"surface": label, "issue": "synthetic_asset_missing_safety_provenance"})

    source_metadata = _load_json_with_schema(root / "output" / "reports" / "source_metadata.json", output_root=root / "output")
    metadata_summary = source_metadata.get("summary", {}) if isinstance(source_metadata, dict) else {}
    if metadata_summary.get("blank_source_lane_count") != 0 or metadata_summary.get("blank_source_tier_count") != 0:
        issues.append({"surface": "output/reports/source_metadata.json", "issue": "source_metadata_not_explicit"})
    return {
        "ok": not issues,
        "issue_count": len(issues),
        "issues": issues,
        "license": {"book": book.get("license", ""), "code": book.get("code_license", ""), "metadata": metadata.get("license", "")},
        "figure_count": len(figures),
    }


def artifact_manifest_status(project_root: Path) -> dict[str, Any]:
    path = Path(project_root) / "output" / "reports" / "artifact_manifest.json"
    if not path.is_file():
        return {"ok": False, "path": "output/reports/artifact_manifest.json", "issue_count": 1, "issues": ["missing artifact manifest"]}
    payload = _load_json(path)
    results = payload.get("issues") if isinstance(payload, dict) else None
    issues = [str(issue) for issue in results] if isinstance(results, list) else ["invalid artifact manifest: expected an issues list"]
    return {"ok": not issues, "path": "output/reports/artifact_manifest.json", "issue_count": len(issues), "issues": issues}


def collect_task_status(project_root: Path) -> dict[str, Any]:
    tasks = _load_yaml(Path(project_root) / "tasks.yaml", loader=_TaskboardLoader).get("tasks")
    if not isinstance(tasks, list):
        return {
            "required_done_tasks": {},
            "prerequisites_done": False,
            "prerequisite_issues": ["tasks.yaml is missing or invalid"],
            "ageint_27_status": "missing",
            "ageint_m1_status": "missing",
            "release_milestone_still_todo": False,
        }
    by_id: dict[str, dict[str, Any] | None] = {}
    for row in tasks:
        task_id = row.get("id") if isinstance(row, dict) else None
        if _valid_task_id(task_id):
            by_id[task_id] = None if task_id in by_id else row

    graph: dict[str, Sequence[str]] = {}
    issues: list[str] = []
    pending = [_RELEASE_MILESTONE_ID]
    while pending:
        task_id = pending.pop()
        if task_id in graph:
            continue

        graph[task_id] = ()
        row = by_id.get(task_id)
        status = _task_state(by_id, task_id)
        if row is None or status == "invalid":
            issues.append(f"{task_id}: {status} task record or status")
        elif task_id != _RELEASE_MILESTONE_ID and status != "done":
            issues.append(f"{task_id}: prerequisite is {status}, not done")

        if row is None:
            continue
        deps = row.get("deps")
        if not isinstance(deps, list) or any(not _valid_task_id(dep) for dep in deps):
            issues.append(f"{task_id}: missing or invalid deps")
            continue
        if len(set(deps)) != len(deps):
            issues.append(f"{task_id}: duplicate deps")
        if task_id == _RELEASE_MILESTONE_ID and not deps:
            issues.append(f"{task_id}: no prerequisites declared")
        graph[task_id] = deps
        pending.extend(reversed(deps))

    try:
        TopologicalSorter(graph).prepare()
    except CycleError as exc:
        issues.append("Cyclic release prerequisites: " + " -> ".join(exc.args[1]))

    milestone_status = _task_state(by_id, _RELEASE_MILESTONE_ID)
    return {
        "required_done_tasks": {task_id: _task_state(by_id, task_id) for task_id in graph[_RELEASE_MILESTONE_ID]},
        "prerequisites_done": not issues,
        "prerequisite_issues": issues,
        "ageint_27_status": _task_state(by_id, "ageint-27"),
        "ageint_m1_status": milestone_status,
        "release_milestone_still_todo": milestone_status == "todo",
    }


def _valid_task_id(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and bool(value) and not any(char.isspace() for char in value)


def _task_state(by_id: dict[str, dict[str, Any] | None], task_id: str) -> str:
    if task_id not in by_id:
        return "missing"
    row = by_id[task_id]
    if row is None:
        return "duplicate"
    status = row.get("status")
    return status if isinstance(status, str) and status in _TASK_STATUSES else "invalid"


def run_parent_confidentiality_guard(project_root: Path, *, template_root: Path | None = None) -> dict[str, Any]:
    template = template_root.resolve() if template_root is not None else resolve_template_repo(project_root)
    if template is None or not template.is_dir():
        return {"checked": False, "ok": False, "stdout": "", "stderr": "template repo not found", "returncode": 1}
    guard = template / "scripts" / "audit" / "check_tracked_projects.py"
    if not guard.is_file():
        return {"checked": False, "ok": False, "stdout": "", "stderr": "template confidentiality guard not found", "returncode": 1}
    try:
        result = run_template_python_check(template, guard, timeout=180)
    except (OSError, subprocess.TimeoutExpired):
        return {"checked": False, "ok": False, "stdout": "", "stderr": "template confidentiality guard could not complete", "returncode": 1}
    if result is None:
        return {"checked": False, "ok": False, "stdout": "", "stderr": "template directory is not its own Git checkout root", "returncode": 1}
    if result.returncode != 0:
        # Even relative paths printed by the guard can identify private projects.
        return {"checked": True, "ok": False, "stdout": "", "stderr": "template confidentiality guard failed; inspect its output locally", "returncode": result.returncode}
    return {"checked": True, "ok": True, "stdout": _clean_output(result.stdout), "stderr": _clean_output(result.stderr), "returncode": 0}


def _release_text_paths(root: Path) -> tuple[Path, ...]:
    paths: list[Path] = []
    roots = [root / "output" / "manuscript", root / "output" / "web", root / "output" / "pdf"]
    for base in roots:
        if base.is_dir():
            paths.extend(path for path in base.rglob("*") if path.is_file() and path.suffix.lower() in {".md", ".tex", ".html", ".yaml", ".yml", ".bib"})
    reports_dir = root / "output" / "reports"
    if reports_dir.is_dir():
        paths.extend(path for path in reports_dir.rglob("*") if path.is_file() and path.suffix.lower() in {".json", ".jsonl", ".md", ".txt", ".html"})
    explicit = [root / "output" / "figures" / "figure_registry.json", root / "output" / "figures" / "visual_quality_audit.json", root / "output" / "figures" / "cover" / "ageint-cover-synthesis.json"]
    paths.extend(path for path in explicit if path.is_file())
    return tuple(sorted(set(paths)))


def _issue(path: str, line: int, issue: str, text: str) -> ReleaseSurfaceIssue:
    return ReleaseSurfaceIssue(path=path, line=line, issue=issue, snippet=" ".join(text.split())[:220])


def _load_json_with_schema(path: Path, *, output_root: Path) -> dict[str, Any]:
    return load_json_with_schema(path, output_root=output_root) if path.is_file() else {}


def _load_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


class _TaskboardLoader(yaml.SafeLoader):
    def flatten_mapping(self, node: yaml.MappingNode) -> None:
        if sum(key.tag == "tag:yaml.org,2002:merge" for key, _ in node.value) > 1:
            raise yaml.YAMLError("duplicate taskboard merge key")
        super().flatten_mapping(node)

    def construct_mapping(self, node: yaml.Node, deep: bool = False) -> dict[Any, Any]:
        if not isinstance(node, yaml.MappingNode):
            raise yaml.YAMLError("expected a taskboard mapping")
        self.flatten_mapping(node)
        mapping: dict[Any, Any] = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, Hashable) or key in mapping:
                raise yaml.YAMLError("duplicate or invalid taskboard mapping key")
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


def _load_yaml(path: Path, *, loader: type[yaml.SafeLoader] = yaml.SafeLoader) -> dict[str, Any]:
    try:
        payload = yaml.load(path.read_text(encoding="utf-8"), Loader=loader)
    except (OSError, UnicodeError, yaml.YAMLError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _clean_output(value: str) -> str:
    return LOCAL_PATH_RE.sub("<local-path>", " ".join(value.split()))[:500]


__all__ = [
    "MARKDOWN_FILE_LINK_RE",
    "PRIVATE_TOKEN_PATTERNS",
    "PublicationReadinessReport",
    "ReleaseSurfaceIssue",
    "artifact_manifest_status",
    "collect_publication_readiness",
    "collect_source_license_posture",
    "collect_task_status",
    "render_publication_readiness_markdown",
    "run_parent_confidentiality_guard",
    "scan_release_surfaces",
    "write_publication_readiness",
]
