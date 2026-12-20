"""Exercise the scheduled freshness workflow's shell steps offline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
AUDIT = Path("scripts/audit_source_refresh_due.py")
ANCHORS = Path("data/research_anchors/intelligence-anchors-001-050.jsonl")
BASELINE = Path("output/reports/source_refresh_due.json")
UPLOAD = "Upload freshness snapshot"
DRIFT_ISSUE = "Open drift issue (skip if one is already open)"

# Use the pytest interpreter, without uv resolution, and keep GitHub calls local.
LOCAL_TOOLS = """
uv() {
    [[ "$1 $2 $3" == 'run --no-sync python' ]] || return 2
    shift 3
    "$TEST_PYTHON" "$@"
}
gh() {
    printf '%s %s\\n' "$1" "$2" >> "$TEST_GH_CALLS"
    case "$1 $2" in
        'issue list') if [[ -f "$TEST_OPEN_ISSUE" ]]; then echo 42; fi ;;
        'label create') return 1 ;;  # Evidence label already exists.
        'issue create') : > "$TEST_OPEN_ISSUE" ;;
        *) return 2 ;;
    esac
}
"""


@dataclass
class _Workflow:
    project: Path
    runner_temp: Path
    checked_as_of: date
    steps: dict[str, dict]
    outputs: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def latest(self) -> Path:
        return self.runner_temp / "source_refresh_due_latest.json"

    @property
    def baseline(self) -> Path:
        return self.project / BASELINE

    def epoch(self, age: int) -> str:
        instant = datetime.combine(self.checked_as_of + timedelta(days=age), time.min, tzinfo=timezone.utc)
        return str(int(instant.timestamp()))

    def env(self) -> dict[str, str]:
        return {"PATH": os.defpath, "RUNNER_TEMP": str(self.runner_temp), "TEST_PYTHON": sys.executable, "PYTHONDONTWRITEBYTECODE": "1"}

    def write_baseline(self, age: int = 0) -> None:
        result = subprocess.run(
            [sys.executable, str(AUDIT), "--format", "json"], cwd=self.project, env=self.env() | {"SOURCE_DATE_EPOCH": self.epoch(age)}, check=False, capture_output=True, text=True, timeout=15
        )
        assert result.returncode in {0, 1}, result.stderr
        self.baseline.parent.mkdir(parents=True)
        self.baseline.write_text(result.stdout, encoding="utf-8")

    def _resolve(self, expression: str) -> str:
        if output := re.fullmatch(r"steps\.([\w-]+)\.outputs\.([\w-]+)", expression):
            return self.outputs[output[1]][output[2]]
        if expression == "runner.temp":
            return str(self.runner_temp)
        if expression == "github.token":
            return "offline-token"
        raise AssertionError(f"Unsupported workflow expression: {expression}")

    def _expand(self, template: str) -> str:
        return re.sub(r"\$\{\{\s*(.*?)\s*\}\}", lambda match: self._resolve(match[1]), template)

    def should_run(self, step: str) -> bool:
        expression = self.steps[step].get("if")
        if expression is None:
            return True
        condition = re.fullmatch(r"(.+?)\s*==\s*'([^']*)'", expression.removeprefix("${{").removesuffix("}}").strip())
        assert condition is not None, expression
        return self._resolve(condition[1]) == condition[2]

    def snapshot_for_upload(self) -> Path:
        steps = list(self.steps)
        assert steps.index("audit") < steps.index("diff") < steps.index(UPLOAD) < steps.index(DRIFT_ISSUE)
        upload = self.steps[UPLOAD]
        assert upload["uses"].partition("@")[0] == "actions/upload-artifact"
        assert self.should_run(UPLOAD)
        snapshot = Path(self._expand(upload["with"]["path"]))
        assert snapshot == self.latest and snapshot.is_file()
        return snapshot

    def run(self, step: str, **env: str) -> tuple[subprocess.CompletedProcess[str], dict[str, str]]:
        definition = self.steps[step]
        assert self.should_run(step), f"Workflow would skip {step}"
        declared_env = {key: self._expand(value) for key, value in definition.get("env", {}).items()}
        output = self.runner_temp / "github output"
        output.write_text("", encoding="utf-8")
        result = subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", LOCAL_TOOLS + definition["run"]],
            cwd=self.project,
            env=self.env() | {"GITHUB_OUTPUT": str(output)} | declared_env | env,
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        outputs = dict(line.split("=", 1) for line in output.read_text(encoding="utf-8").splitlines())
        if "id" in definition:
            self.outputs[definition["id"]] = outputs
        return result, outputs

    def audit(self, age: int) -> str:
        result, outputs = self.run("audit", SOURCE_DATE_EPOCH=self.epoch(age))
        assert result.returncode == 0, result.stdout + result.stderr
        return outputs["status"]


@pytest.fixture(scope="module")
def freshness_steps() -> dict[str, dict]:
    workflow = yaml.safe_load((PROJECT_ROOT / ".github/workflows/source-freshness.yml").read_text(encoding="utf-8"))
    return {step.get("id") or step["name"]: step for step in workflow["jobs"]["freshness"]["steps"] if "id" in step or "name" in step}


@pytest.fixture
def workflow(tmp_path: Path, freshness_steps: dict[str, dict]) -> _Workflow:
    project = tmp_path / "project"
    script = project / AUDIT
    script.parent.mkdir(parents=True)
    shutil.copyfile(PROJECT_ROOT / AUDIT, script)
    (project / "src").symlink_to(PROJECT_ROOT / "src", target_is_directory=True)
    # One real annual anchor isolates cadence boundaries without editing its checked date.
    with (PROJECT_ROOT / ANCHORS).open(encoding="utf-8") as stream:
        anchor = next(row for row in (json.loads(line) for line in stream if line.strip()) if row["refresh_cadence"] == "annual")
    anchors = project / ANCHORS
    anchors.parent.mkdir(parents=True)
    anchors.write_text(json.dumps(anchor) + "\n", encoding="utf-8")
    runner_temp = tmp_path / "runner temp"
    runner_temp.mkdir()
    return _Workflow(project, runner_temp, date.fromisoformat(anchor["checked_as_of"]), freshness_steps)


@pytest.mark.parametrize(
    ("baseline_age", "age", "metadata_drift", "status", "bucket", "changed"),
    [
        pytest.param(0, 1, None, "0", "current", "false", id="clean-clock-only"),
        pytest.param(0, 1, "tier", "0", "current", "true", id="metadata-change"),
        pytest.param(0, 1, "not-a-date", "1", "unknown", "true", id="invalid-source-date"),
        pytest.param(0, 1, "20260614", "1", "unknown", "true", id="compact-source-date"),
        pytest.param(0, 1, "2026-W24-7", "1", "unknown", "true", id="week-source-date"),
        pytest.param(0, 1, "9999-12-31", "1", "unknown", "true", id="unrepresentable-due-date"),
        pytest.param(334, 335, None, "0", "due_soon", "true", id="due-soon-boundary"),
        pytest.param(364, 365, None, "1", "due", "true", id="due-boundary"),
        pytest.param(365, 366, None, "1", "due", "false", id="blocking-clock-only"),
    ],
)
def test_compare_real_freshness_snapshots(workflow: _Workflow, baseline_age: int, age: int, metadata_drift: str | None, status: str, bucket: str, changed: str) -> None:
    workflow.write_baseline(baseline_age)
    if metadata_drift:
        path = workflow.project / ANCHORS
        anchor = json.loads(path.read_text(encoding="utf-8"))
        if metadata_drift == "tier":
            anchor["source_tier"] = "scholarly_or_official" if anchor["source_tier"] != "scholarly_or_official" else "official_primary"
        else:
            anchor["checked_as_of"] = metadata_drift
        path.write_text(json.dumps(anchor) + "\n", encoding="utf-8")

    assert workflow.audit(age) == status
    raw = workflow.latest.read_bytes()
    result, outputs = workflow.run("diff")

    assert result.returncode == 0, result.stdout + result.stderr
    assert outputs == {"changed": changed}
    assert workflow.should_run(DRIFT_ISSUE) is (changed == "true")
    snapshot = workflow.snapshot_for_upload().read_bytes()
    assert snapshot == raw
    uploaded = json.loads(snapshot)
    assert uploaded["ok"] is (status == "0")
    assert uploaded["rows"][0]["bucket"] == bucket
    assert uploaded["rows"][0]["days_since_check"] == (None if bucket == "unknown" else age)
    if bucket == "unknown":
        [issue] = uploaded["issue_rows"]
        assert issue["flags"] == ["missing_or_invalid_checked_as_of"]


@pytest.mark.parametrize("target", ["baseline", "latest"])
@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "malformed",
        "inconsistent-summary",
        "as_of",
        "due_date",
        "days_since_check",
        "days_until_due",
        "issue-day-type",
        "compact-as_of",
        "as_of-type",
        "naive-generated_at",
        "invalid-generated_at",
        "timestamp-separator",
        "duplicate-report-key",
        "duplicate-row-key",
        "duplicate-row-identity",
    ],
)
def test_comparison_rejects_bad_reports(workflow: _Workflow, target: str, damage: str) -> None:
    if damage == "duplicate-row-identity":
        anchors = workflow.project / ANCHORS
        record = anchors.read_text(encoding="utf-8")
        anchors.write_text(record * 2, encoding="utf-8")
    workflow.write_baseline(365)
    workflow.audit(366)
    path = getattr(workflow, target)
    if damage == "missing":
        path.unlink()
    elif damage == "malformed":
        path.write_text('{"rows": [', encoding="utf-8")
    elif damage in {"duplicate-report-key", "duplicate-row-key"}:
        key = "generated_at" if damage == "duplicate-report-key" else "checked_as_of"
        member = f'"{key}": '
        raw = path.read_text(encoding="utf-8")
        path.write_text(raw.replace(member, f'{member}"shadowed", {member}', 1), encoding="utf-8")
    else:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if damage == "inconsistent-summary":
            payload["summary"]["row_count"] += 1
        elif damage == "as_of":
            payload["as_of"] = (date.fromisoformat(payload["as_of"]) + timedelta(days=1)).isoformat()
        elif damage == "compact-as_of":
            payload["as_of"] = payload["as_of"].replace("-", "")
        elif damage == "as_of-type":
            payload["as_of"] = None
        elif damage == "naive-generated_at":
            payload["generated_at"] = payload["generated_at"].removesuffix("+00:00")
        elif damage == "invalid-generated_at":
            payload["generated_at"] = "2026-02-30T00:00:00+00:00"
        elif damage == "timestamp-separator":
            payload["generated_at"] = payload["generated_at"].replace("T", "X", 1)
        elif damage == "duplicate-row-identity":
            for rows in (payload["rows"], payload["issue_rows"]):
                rows[1]["line"] = rows[0]["line"]
        elif damage == "issue-day-type":
            issue = payload["issue_rows"][0]
            issue["days_since_check"] = float(issue["days_since_check"])
        else:
            # Corrupt both copies so merely checking issue-row consistency cannot pass.
            for row in payload["rows"] + payload["issue_rows"]:
                if damage == "due_date":
                    row[damage] = (date.fromisoformat(row[damage]) + timedelta(days=1)).isoformat()
                else:
                    row[damage] += 1
        path.write_text(json.dumps(payload), encoding="utf-8")

    result, outputs = workflow.run("diff")

    assert result.returncode != 0
    reported_path = path.relative_to(workflow.project) if target == "baseline" else path
    assert f"Invalid source-refresh report {reported_path}:" in result.stderr
    assert "Traceback" not in result.stderr
    assert not outputs


@pytest.mark.parametrize(
    ("target", "row_changes"),
    [
        pytest.param("latest", {"path": ""}, id="empty-path"),
        pytest.param("latest", {"path": None}, id="non-string-path"),
        pytest.param("baseline", {"path": f"/{ANCHORS}"}, id="absolute-path"),
        pytest.param("latest", {"path": f"./{ANCHORS}"}, id="dot-component"),
        pytest.param("baseline", {"path": f"data/elsewhere/../research_anchors/{ANCHORS.name}"}, id="parent-component"),
        pytest.param("latest", {"path": f"data//research_anchors/{ANCHORS.name}"}, id="repeated-separator"),
        pytest.param("latest", {"path": str(ANCHORS).replace("/", "\\")}, id="windows-separator"),
        pytest.param("baseline", {"path": f"data/elsewhere/{ANCHORS.name}"}, id="wrong-directory"),
        pytest.param("latest", {"path": ANCHORS.with_name("unregistered.jsonl").as_posix()}, id="wrong-shard-name"),
        pytest.param("latest", {"path": ANCHORS.with_suffix(".json").as_posix()}, id="wrong-extension"),
        pytest.param("baseline", {"row_class": ""}, id="empty-class"),
        pytest.param("latest", {"row_class": 1}, id="non-string-class"),
        pytest.param("baseline", {"row_class": "unknown"}, id="unknown-class"),
        pytest.param("latest", {"row_class": "source_quality"}, id="intelligence-shard-with-support-class"),
        pytest.param("baseline", {"path": ANCHORS.with_name("source-quality-anchors.jsonl").as_posix()}, id="support-shard-with-intelligence-class"),
    ],
)
def test_comparison_rejects_invalid_shard_identity(workflow: _Workflow, target: str, row_changes: dict[str, object]) -> None:
    workflow.write_baseline(365)
    workflow.audit(366)
    path = getattr(workflow, target)
    payload = json.loads(path.read_text(encoding="utf-8"))
    # Keep the copies in sync so the snapshot fails on the identity itself.
    for row in payload["rows"] + payload["issue_rows"]:
        row.update(row_changes)
    path.write_text(json.dumps(payload), encoding="utf-8")

    result, outputs = workflow.run("diff")

    reported_path = path.relative_to(workflow.project) if target == "baseline" else path
    assert result.returncode != 0
    assert f"Invalid source-refresh report {reported_path}:" in result.stderr
    assert "Traceback" not in result.stderr
    assert not outputs


@pytest.mark.parametrize("empty", ["baseline", "latest", "both"])
def test_comparison_rejects_empty_source_inventories(workflow: _Workflow, empty: str) -> None:
    anchors = workflow.project / ANCHORS
    record = anchors.read_bytes()
    if empty in {"baseline", "both"}:
        anchors.write_bytes(b"")
    workflow.write_baseline()
    if empty == "baseline":
        anchors.write_bytes(record)
    else:
        anchors.unlink()
    assert workflow.audit(1) == ("0" if empty == "baseline" else "1")

    result, outputs = workflow.run("diff")

    assert result.returncode != 0
    assert "empty source inventory" in result.stderr
    assert not outputs


@pytest.mark.parametrize("age", [0, 365])
def test_comparison_rejects_audit_exit_mismatch(workflow: _Workflow, age: int) -> None:
    workflow.write_baseline()
    status = workflow.audit(age)
    workflow.outputs["audit"]["status"] = str(1 - int(status))
    result, outputs = workflow.run("diff")

    assert result.returncode != 0
    assert "exit status" in result.stderr
    assert not outputs


def test_audit_does_not_accept_an_operational_exit_one_as_a_report(workflow: _Workflow) -> None:
    workflow.write_baseline()
    audit, outputs = workflow.run("audit", SOURCE_DATE_EPOCH="not-an-epoch")
    assert audit.returncode == 0, audit.stdout + audit.stderr
    assert outputs == {"status": "1"}
    result, outputs = workflow.run("diff")

    assert result.returncode != 0
    assert str(workflow.latest) in result.stderr
    assert not outputs


def test_audit_step_preserves_unexpected_exit(workflow: _Workflow) -> None:
    (workflow.project / AUDIT).unlink()
    result, outputs = workflow.run("audit", SOURCE_DATE_EPOCH=workflow.epoch(0))

    assert result.returncode == 2
    assert not outputs


def test_drift_issue_step_does_not_duplicate_an_open_issue(workflow: _Workflow) -> None:
    workflow.write_baseline(364)
    calls = workflow.runner_temp / "gh calls"
    env = {"TEST_GH_CALLS": str(calls), "TEST_OPEN_ISSUE": str(workflow.runner_temp / "open issue")}
    for _ in range(2):
        assert workflow.audit(365) == "1"
        diff, outputs = workflow.run("diff")
        assert diff.returncode == 0, diff.stdout + diff.stderr
        assert outputs == {"changed": "true"}
        workflow.snapshot_for_upload()
        result, _ = workflow.run(DRIFT_ISSUE, **env)
        assert result.returncode == 0, result.stdout + result.stderr

    assert calls.read_text(encoding="utf-8").splitlines() == ["issue list", "label create", "issue create", "issue list"]
