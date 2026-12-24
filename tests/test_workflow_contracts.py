"""Contracts for the strict manuscript job and supported CI runtimes."""

from __future__ import annotations

import os
from pathlib import Path
import re
import shlex
import subprocess

import pytest
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = PROJECT_ROOT / ".github" / "workflows"


def _workflow(name: str) -> dict:
    # PyYAML's default YAML 1.1 resolver reads the GitHub Actions key `on` as True.
    return yaml.load((WORKFLOWS / name).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def _manuscript_job() -> dict:
    return _workflow("manuscript.yml")["jobs"]["build-and-validate"]


def _run_shell_step(step: dict, commands: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    # Run the workflow's actual shell body with controlled tool exit codes, not a real rebuild or audit.
    return subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", f"{commands}\n{step['run']}"],
        cwd=cwd,
        env={**os.environ, "BASH_ENV": "", **step.get("env", {})},
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )


def test_puppeteer_install_is_pinned_and_consistent() -> None:
    pattern = re.compile(r"npx --yes puppeteer@(\S+) browsers install chrome-headless-shell@(\S+)")
    pins: set[tuple[str, str]] = set()

    for path in (
        WORKFLOWS / "manuscript.yml",
        PROJECT_ROOT / "README.md",
        PROJECT_ROOT / "src" / "figures" / "AGENTS.md",
    ):
        text = path.read_text(encoding="utf-8")
        assert "npx --yes puppeteer browsers" not in text, path
        match = pattern.search(text)
        assert match, path
        pins.add(match.groups())

    assert pins == {("23.11.1", "131.0.6778.204")}


def test_manuscript_requires_rebuild_success_before_using_generated_output() -> None:
    job = _manuscript_job()
    steps = job["steps"]
    rebuild_index = next(i for i, step in enumerate(steps) if step.get("id") == "rebuild")
    rebuild = steps[rebuild_index]
    assert job.get("continue-on-error", "false") == "false"
    assert rebuild.get("continue-on-error", "false") == "false"
    assert rebuild.get("if", "success()") in {"success()", "${{ success() }}"}
    assert rebuild["env"]["AGEINT_REQUIRE_RENDERED_FIGURES"] == "1"
    assert "scripts/build_curriculum.py" in rebuild["run"]

    # These steps must exist after the rebuild and inherit Actions' default success guard.
    for token in ("pytest", "scripts/audit_", "git status", "actions/upload-artifact@"):
        positions = [i for i, step in enumerate(steps) if token in step.get("run", "") or token in step.get("uses", "")]
        assert positions and min(positions) > rebuild_index, token
    for step in steps[rebuild_index + 1 :]:
        assert step.get("if", "success()") in {"success()", "${{ success() }}"}, step
    for step in steps:
        assert not re.search(r"\bgit\s+(?:checkout|restore|reset)\b", step.get("run", "")), step


def test_strict_rebuild_shell_propagates_the_builder_failure(tmp_path: Path) -> None:
    rebuild = next(step for step in _manuscript_job()["steps"] if step.get("id") == "rebuild")
    assert rebuild["shell"] == "bash"
    result = _run_shell_step(
        rebuild,
        """
        git() { printf '%s\\n' 1788754689; }
        uv() {
          [ "$AGEINT_REQUIRE_RENDERED_FIGURES" = 1 ] || return 97
          [ "$SOURCE_DATE_EPOCH" = 1788754689 ] || return 98
          return 42
        }
        """,
        tmp_path,
    )
    assert result.returncode == 42, result.stdout + result.stderr


@pytest.mark.parametrize(("due_exit", "new_audit_exit", "expected_exit"), [(0, 0, 0), (1, 0, 1), (0, 42, 42)], ids=["pdf-only", "due-sources", "new-standalone-audit"])
def test_manuscript_audit_shell_keeps_non_pdf_failures_blocking(tmp_path: Path, due_exit: int, new_audit_exit: int, expected_exit: int) -> None:
    audit = next(step for step in _manuscript_job()["steps"] if "scripts/audit_*.py" in step.get("run", ""))
    assert audit.get("continue-on-error", "false") == "false"
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in (
        "audit_artifact_evidence.py",
        "audit_pdf_quality.py",
        "audit_publication_readiness.py",
        "audit_zz_future_gate.py",
        # The aggregate owns these six reports. A second write could overwrite
        # the collected snapshot and observe a different live refresh date.
        "audit_agency_source_coverage.py",
        "audit_claim_calibration.py",
        "audit_reference_quality.py",
        "audit_scholarship_quality.py",
        "audit_source_metadata.py",
        "audit_source_refresh_due.py",
    ):
        (scripts / name).touch()
    result = _run_shell_step(
        audit,
        f"""
        uv() {{
          case " $* " in
            *' scripts/audit_artifact_evidence.py '*)
              case " $* " in *' --write '*) ;; *) return 97 ;; esac
              case " $* " in *' --allow-pdf-findings '*) return {due_exit} ;; *) return 97 ;; esac
              ;;
            *' scripts/audit_pdf_quality.py '*) echo "PDF findings"; return 1 ;;
            *' scripts/audit_publication_readiness.py '*) echo "Publication findings"; return 1 ;;
            *' scripts/audit_zz_future_gate.py '*) return {new_audit_exit} ;;
            *) echo "Unexpected audit: $*" >&2; return 97 ;;
          esac
        }}
        """,
        tmp_path,
    )
    assert result.returncode == expected_exit, result.stdout + result.stderr
    if due_exit == 0:
        assert "PDF findings" in result.stdout
        assert "Publication findings" in result.stdout


@pytest.mark.parametrize("due_exit", [0, 1], ids=["pdf-only", "due-sources"])
def test_ci_artifact_evidence_shell_allows_only_pdf_findings(tmp_path: Path, due_exit: int) -> None:
    steps = _workflow("ci.yml")["jobs"]["content-gates"]["steps"]
    audit = next(step for step in steps if "scripts/audit_artifact_evidence.py" in step.get("run", ""))
    assert audit.get("continue-on-error", "false") == "false"
    result = _run_shell_step(
        audit,
        f"""
        uv() {{
          case " $* " in *' --allow-pdf-findings '*) return {due_exit} ;; *) return 97 ;; esac
        }}
        """,
        tmp_path,
    )
    assert result.returncode == due_exit, result.stdout + result.stderr


@pytest.mark.parametrize(("workflow", "job"), [("ci.yml", "content-gates"), ("manuscript.yml", "build-and-validate")])
@pytest.mark.parametrize(
    ("content", "expected_exit"),
    [
        (None, 2),
        ("Clean manuscript fragment.", 0),
        ("A defensible claim whose meaning varies.", 1),
        ("The lesson treats each source topic through a template.", 1),
        ("This is the parsed AGEINT source spine.", 1),
    ],
    ids=["missing-input", "clean", "banned-claim", "banned-topic", "banned-spine"],
)
def test_banned_phrase_shell_passes_only_clean_manuscript(tmp_path: Path, workflow: str, job: str, content: str | None, expected_exit: int) -> None:
    steps = _workflow(workflow)["jobs"][job]["steps"]
    scan = next(step for step in steps if step.get("name") == "Banned generic fallback phrases absent")
    assert scan.get("continue-on-error", "false") == "false"
    if content is not None:
        fragment = tmp_path / "output" / "manuscript" / "appendices" / "fragment.md"
        fragment.parent.mkdir(parents=True)
        fragment.write_text(f"{content}\n", encoding="utf-8")
    result = _run_shell_step(scan, "", tmp_path)
    assert result.returncode == expected_exit, result.stdout + result.stderr


def test_manuscript_drift_reports_new_artifacts_only_in_scope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent.resolve()))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    step = next(step for step in _manuscript_job()["steps"] if step.get("name", "").startswith("Report drift"))
    assert _run_shell_step(step, "", tmp_path).returncode != 0
    subprocess.run(["git", "init", "--quiet"], cwd=tmp_path, check=True, timeout=10)
    (tmp_path / ".gitignore").write_bytes((PROJECT_ROOT / ".gitignore").read_bytes())
    (tmp_path / "unrelated.txt").touch()
    clean = _run_shell_step(step, "", tmp_path)
    assert clean.returncode == 0 and "No drift" in clean.stdout

    paths = ["output/figures/new.png", "docs/manuscript/references-new.bib"]
    for relative in paths:
        path = tmp_path / relative
        path.parent.mkdir(parents=True)
        path.touch()
    drift = _run_shell_step(step, "", tmp_path)
    assert drift.returncode == 0 and "No drift" not in drift.stdout
    assert all(relative in drift.stdout for relative in paths)
    assert "unrelated.txt" not in drift.stdout


def test_manuscript_push_covers_build_and_validation_inputs() -> None:
    paths = _workflow("manuscript.yml")["on"]["push"]["paths"]
    required = {
        "data/**",
        "docs/manuscript/**",
        "docs/citation_workflow.md",
        "src/**",
        "scripts/**",
        "tests/**",
        "domain_profile.yaml",
        "SIST-Guide-TOC-and-Bibliography-v2.md",
        "tasks.yaml",
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        ".node-version",
        ".github/workflows/manuscript.yml",
    }
    assert required.issubset(paths)
    assert not any(path.startswith("!") for path in paths)


@pytest.mark.parametrize(("workflow", "job_name"), [("ci.yml", "test"), ("manuscript.yml", "build-and-validate")])
def test_workflow_keeps_controlled_pdf_tests_in_the_blocking_coverage_suite(workflow: str, job_name: str) -> None:
    job = _workflow(workflow)["jobs"][job_name]
    assert job.get("continue-on-error", "false") == "false"
    invocations = []
    for step in job["steps"]:
        # These pytest steps are direct commands, not shell scripts.
        command = step.get("run", "")
        if command.startswith("uv run ") and " pytest " in command:
            args = shlex.split(command)
            invocations.append((step, args[args.index("pytest") + 1 :]))

    (suite, suite_args), (diagnostics, diagnostic_args) = invocations
    assert suite_args[0] == "tests/"
    assert suite_args[suite_args.index("-m") + 1] == "not external_pdf"
    assert {"--cov=src", "--cov-report=term-missing", "--cov-fail-under=84"}.issubset(suite_args)
    assert suite.get("continue-on-error", "false") == "false"

    assert diagnostic_args == ["tests/test_pdf_quality.py", "-m", "external_pdf"]
    assert diagnostics["continue-on-error"] == "true"


def test_manuscript_sync_uses_the_lockfile() -> None:
    command = next(step["run"] for step in _manuscript_job()["steps"] if step.get("run", "").startswith("uv sync "))
    assert "--locked" in shlex.split(command)


def test_ci_runs_pinned_primary_and_supported_compatibility_legs() -> None:
    pinned = (PROJECT_ROOT / ".python-version").read_text(encoding="utf-8").strip()
    assert pinned == "3.15.2"
    test_job = _workflow("ci.yml")["jobs"]["test"]
    assert {"3.11", "3.12", pinned}.issubset(test_job["strategy"]["matrix"]["python-version"])
    setup = next(step for step in test_job["steps"] if step.get("uses", "").startswith("astral-sh/setup-uv@"))
    assert setup["with"]["python-version"] == "${{ matrix.python-version }}"
