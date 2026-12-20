"""Validate an external reader before publishing its deterministic offline catalog."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import yaml

from _publication_manifest import MANIFEST_PATH, release_manifest_issues
from build_pipeline import read_build_stamp, source_content_digest
from .reader import READER, project_reader


def catalog_script(catalog: dict) -> str:
    """Emit a classic script usable over file:// without fetch or an HTTP server."""
    payload = json.dumps(catalog, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))
    escaped = payload.translate(str.maketrans({"<": r"\u003c", ">": r"\u003e", "&": r"\u0026"}))
    return f"window.AGEINT_ATLAS = {escaped};\n"


def publish_catalog(root: Path, script: str, *, check: bool) -> None:
    path = root / "atlas" / "catalog.js"
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError("refusing to read or write a linked atlas path")
    data = script.encode("utf-8")
    if check:
        if not path.is_file():
            raise ValueError("missing atlas/catalog.js")
        if path.read_bytes() != data:
            raise ValueError("stale atlas/catalog.js, run python scripts/build_atlas.py")
        return
    path.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=path.parent, prefix=".atlas-") as scratch:
        temporary = Path(scratch) / path.name
        temporary.write_bytes(data)
        temporary.replace(path)


def verified_source_digest(root: Path) -> str:
    """The reader manifest alone does not bind the authored research metadata."""
    stamp = read_build_stamp(root / "output")
    digest = source_content_digest(root)
    if not stamp or stamp["source_digest"] != digest:
        raise ValueError("source inputs differ from the local build stamp, rebuild the manuscript before indexing")
    return digest


def build_atlas(project_root: Path, *, check: bool = False) -> dict[str, Any]:
    """Bind study links to the verified external reader, without updating its evidence."""
    root = Path(project_root)
    issues = release_manifest_issues(root)
    if issues:
        raise ValueError("reader manifest verification failed: " + ", ".join(issues))
    sources = verified_source_digest(root)
    digest = hashlib.sha256((root / MANIFEST_PATH).read_bytes()).hexdigest()
    try:
        catalog = project_reader(root / "output")
    except (KeyError, TypeError, AttributeError, yaml.YAMLError) as exc:
        raise ValueError("unexpected reader metadata") from exc
    catalog["version"] = 1
    catalog["provenance"] = {"manifest": "../" + MANIFEST_PATH.as_posix(), "manifestSha256": digest, "verified": True, "pages": len(catalog["pages"]), "reader": READER, "pdf": "../AGEINT.pdf"}
    # A concurrent render must not leave an index assembled from two releases.
    if release_manifest_issues(root) or verified_source_digest(root) != sources or hashlib.sha256((root / MANIFEST_PATH).read_bytes()).hexdigest() != digest:
        raise ValueError("reader changed during indexing")
    publish_catalog(root, catalog_script(catalog), check=check)
    return catalog
