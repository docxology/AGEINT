"""Scratch controls for taskboard and template checkout integrity."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from publication_readiness import collect_task_status, run_parent_confidentiality_guard

_READY_TASK = "- {id: ready, status: done, deps: []}\n"
_MILESTONE = "- {id: ageint-m1, status: todo, deps: [ready]}\n"


@pytest.mark.parametrize(
    "task_file",
    [
        pytest.param(None, id="missing"),
        pytest.param("tasks: [", id="invalid-yaml"),
        pytest.param("tasks: 1", id="not-a-list"),
        pytest.param("tasks: []\ntasks:\n" + _MILESTONE + _READY_TASK, id="duplicate-root-tasks"),
        pytest.param("tasks:\n- {id: ageint-m1, status: todo, deps: [missing], 'deps': [ready]}\n" + _READY_TASK, id="duplicate-deps"),
        pytest.param("tasks:\n" + _MILESTONE + "- {id: ready, status: blocked, status: done, deps: []}\n", id="duplicate-prerequisite-status"),
        pytest.param("project: {label: first, label: second}\ntasks:\n" + _MILESTONE + _READY_TASK, id="duplicate-unvisited-mapping"),
        pytest.param("tasks:\n- {id: ageint-m1, <<: {status: todo}, <<: {deps: [ready]}}\n" + _READY_TASK, id="duplicate-merge-key"),
        pytest.param("tasks:\n- {id: ageint-m1, <<: {status: todo, deps: [missing]}, deps: [ready]}\n" + _READY_TASK, id="duplicate-merged-deps"),
    ],
)
def test_task_status_cannot_certify_an_unreadable_or_ambiguous_taskboard(tmp_path: Path, task_file: str | None) -> None:
    if task_file is not None:
        (tmp_path / "tasks.yaml").write_text(task_file, encoding="utf-8")

    status = collect_task_status(tmp_path)

    assert status["prerequisites_done"] is False
    assert status["release_milestone_still_todo"] is False
    assert status["required_done_tasks"] == {}


def test_task_status_accepts_unambiguous_merged_yaml(tmp_path: Path) -> None:
    task_file = "tasks:\n- {id: ageint-m1, <<: {status: todo, deps: [ready]}}\n" + _READY_TASK
    (tmp_path / "tasks.yaml").write_text(task_file, encoding="utf-8")

    status = collect_task_status(tmp_path)

    assert status["prerequisites_done"] is True
    assert status["release_milestone_still_todo"] is True


@pytest.mark.parametrize("redirect_worktree", [False, True])
def test_parent_guard_does_not_run_in_an_archive_nested_in_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, redirect_worktree: bool) -> None:
    enclosing_repo = tmp_path / "parent"
    subprocess.run(["git", "init", "--quiet", str(enclosing_repo)], check=True, capture_output=True, timeout=10)
    archive = enclosing_repo / "template-archive"
    guard = archive / "scripts" / "audit" / "check_tracked_projects.py"
    guard.parent.mkdir(parents=True)
    guard.write_text("from pathlib import Path\nPath('guard-ran').touch()\n", encoding="utf-8")
    if redirect_worktree:
        monkeypatch.setenv("GIT_DIR", str(enclosing_repo / ".git"))
        monkeypatch.setenv("GIT_WORK_TREE", str(archive))

    result = run_parent_confidentiality_guard(tmp_path, template_root=archive)

    assert result["checked"] is False
    assert result["ok"] is False
    assert not (archive / "guard-ran").exists()
