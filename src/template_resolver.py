"""Resolve the sibling docxology/template checkout for standalone AGEINT runs."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

_TEMPLATE_ENV_VARS = ("AGEINT_TEMPLATE_REPO", "DOCXOLOGY_TEMPLATE_REPO", "DOCXOLOGY_TEMPLATE_ROOT", "TEMPLATE_REPO_ROOT")
_GIT_CHECKOUT_ENV_VARS = {"GIT_DIR", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"}


def _looks_like_template_repo(path: Path) -> bool:
    validation_cli = path / "infrastructure" / "validation" / "cli.py"
    validation_cli_package = path / "infrastructure" / "validation" / "cli" / "__init__.py"
    return (path / "infrastructure" / "rendering").is_dir() and (validation_cli.is_file() or validation_cli_package.is_file())


def _candidate_paths(start: Path) -> list[Path]:
    candidates: list[Path] = []
    for name in _TEMPLATE_ENV_VARS:
        configured = os.environ.get(name)
        if configured:
            candidates.append(Path(configured).expanduser())

    anchor = start if start.is_dir() else start.parent
    for ancestor in (anchor, *anchor.parents):
        candidates.extend([ancestor, ancestor / "template", ancestor.parent / "template"])
    return candidates


def resolve_template_repo(start: Path | None = None) -> Path | None:
    """Return the public template checkout if it can be found from ``start``."""
    search_start = (start or Path.cwd()).resolve()
    seen: set[Path] = set()
    for candidate in _candidate_paths(search_start):
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if _looks_like_template_repo(resolved):
            return resolved
    return None


def run_template_python_check(template: Path, script: Path, *, timeout: int) -> subprocess.CompletedProcess[str] | None:
    """Run a check only if the resolved template is its own Git checkout root."""
    # Running from another Git operation must not redirect discovery or the guard's index.
    env = None
    if not _GIT_CHECKOUT_ENV_VARS.isdisjoint(os.environ):
        env = {key: value for key, value in os.environ.items() if key not in _GIT_CHECKOUT_ENV_VARS}
    checkout = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=template, env=env, check=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="surrogateescape", timeout=5
    )
    if checkout.returncode != 0:
        return None
    top_level = Path(checkout.stdout.removesuffix("\n"))
    if not top_level.is_absolute() or top_level.resolve() != template:
        return None
    return subprocess.run([sys.executable, str(script)], cwd=template, env=env, check=False, capture_output=True, text=True, errors="replace", timeout=timeout)


def ensure_template_repo_on_path(start: Path | None = None) -> Path | None:
    """Add the resolved template checkout to ``sys.path`` and return it."""
    template_repo = resolve_template_repo(start)
    if template_repo is None:
        return None
    template_path = str(template_repo)
    if template_path not in sys.path:
        sys.path.insert(0, template_path)
    return template_repo
