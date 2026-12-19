"""Tests for content-addressed build freshness.

The point of the stamp is that freshness survives a git checkout, which does not
preserve mtimes. These tests therefore assert the digest ignores mtimes and that
staleness follows content, with the mtime heuristic kept only as the fallback for
un-stamped trees.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from PIL import Image

from build_pipeline import BUILD_STAMP_PATH, generated_output_is_stale, read_build_stamp, source_content_digest, write_build_stamp
from curriculum import write_compact_curriculum_payload, write_curriculum_shards
from manuscript_manifest.types import ordering_config_yaml
from orchestration_contracts import output_build_sentinels, source_freshness_roots
from test_validate_declarative_yaml import seed_render_tables

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("manuscript/config.yaml")
FRONT_MATTER = Path("manuscript/abstract.md")
UNIT_INTRO = Path("manuscript/parts/sample/unit_intro.md")
CHAPTER = Path("manuscript/parts/sample/module/overview.md")
APPENDIX = Path("manuscript/appendices/exercises.md")
REFERENCES = Path("manuscript/references.md")
SHARD = Path("data/curriculum/parts/01-sample/chapters/01-module/chapter.json")
SECTION_SHARD = SHARD.with_name("sections.jsonl")
FIGURE = Path("figures/mermaid/sample-map.png")
MERMAID_SOURCE = FIGURE.with_suffix(".mmd")
HISTORICAL_FIGURE = Path("figures/historical/sample.png")
FIGURE_REGISTRY = Path("figures/figure_registry.json")
COVER_SIDECAR = Path("figures/cover/ageint-cover-synthesis.json")
TRANSIT_SIDECAR = Path("figures/frontmatter/ageint-evidence-transit-map.json")


def seed_stampable_build(root: Path) -> Path:
    """Seed a tiny build inventory without running the curriculum renderer."""
    output = root / "output"
    payload = {
        "project": "AGEINT",
        "title": "Sample curriculum",
        "stats": {"parts": 1, "chapters": 1, "appendices": 1, "patterns": 0, "references": 1},
        "parts": [{"number": 1, "title": "Sample", "chapters": [{"number": 1, "title": "Module", "sections": [{"number": "1.1", "title": "Lesson"}]}]}],
        "appendices": [{"letter": "A", "title": "Exercises"}],
        "patterns": [],
        "references": [{"number": 1, "key": "ageint001", "title": "Example source"}],
    }
    for tree in (root, output):
        write_curriculum_shards(payload, tree / "data/curriculum")
    write_compact_curriculum_payload(payload, output / "data/curriculum_outline.json")
    seed_render_tables(root)

    for relative in (*output_build_sentinels(), FIGURE, HISTORICAL_FIGURE):
        path = output / relative
        if relative == FIGURE_REGISTRY or path.is_file():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if relative.suffix == ".png":
            Image.new("RGB", (16, 16), "white").save(path)
        elif relative.suffix == ".bib":
            path.write_text("@misc{ageint001, title={Example source}}\n", encoding="utf-8")
        elif relative.suffix == ".md":
            path.write_text("# Manuscript inventory\n", encoding="utf-8")
        else:
            path.write_text("{}\n", encoding="utf-8")

    ordering = ordering_config_yaml(
        [FRONT_MATTER.name],
        [{"id": "sample", "directory": "parts/sample", "chapters": [CHAPTER.relative_to("manuscript/parts/sample").as_posix()]}],
        [APPENDIX.relative_to("manuscript/appendices").as_posix(), REFERENCES.name],
    )
    registry = {
        "figures": [
            {"kind": "mermaid", "output_path": f"output/{FIGURE.as_posix()}", "source_artifact_path": f"output/{MERMAID_SOURCE.as_posix()}"},
            {"kind": "historical", "output_path": f"output/{HISTORICAL_FIGURE.as_posix()}", "source_artifact_path": ""},
        ]
    }
    for relative, content in (
        (CONFIG, "paper: {title: Sample curriculum}\n" + ordering),
        (FRONT_MATTER, "# Abstract\n"),
        (UNIT_INTRO, "# Sample unit\n"),
        (CHAPTER, "# Generated lesson\n"),
        (APPENDIX, "# Exercises\n"),
        (REFERENCES, "# References\n"),
        (MERMAID_SOURCE, "flowchart LR\n    Lesson --> Exercise\n"),
        (FIGURE_REGISTRY, json.dumps(registry) + "\n"),
        (Path("manuscript/preamble.md"), "Generated render preamble\n"),
    ):
        path = output / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return output


def _fake_tree(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "repo"
    config_path = root / "docs/manuscript/config.yaml"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("paper: {title: Sample curriculum}\n", encoding="utf-8")
    (root / "src").mkdir()
    return root, seed_stampable_build(root)


def test_digest_ignores_mtime(tmp_path: Path) -> None:
    root, _ = _fake_tree(tmp_path)
    before = source_content_digest(root)

    future = time.time() + 10_000
    for relative in source_freshness_roots():
        path = root / relative
        if path.is_file():
            os.utime(path, (future, future))

    assert source_content_digest(root) == before


def test_digest_changes_when_content_changes(tmp_path: Path) -> None:
    root, _ = _fake_tree(tmp_path)
    before = source_content_digest(root)

    target = next(root / r for r in source_freshness_roots() if (root / r).is_file())
    target.write_text("edited\n", encoding="utf-8")

    assert source_content_digest(root) != before


def test_stamp_is_independent_of_checkout_and_output_location(tmp_path: Path) -> None:
    root_a, output_a = _fake_tree(tmp_path / "a")
    root_b, output_b = _fake_tree(tmp_path / "b")
    relocated_output = output_b.rename(tmp_path / "relocated-output")
    (relocated_output / BUILD_STAMP_PATH).write_bytes(write_build_stamp(root_a, output_a).read_bytes())

    assert not generated_output_is_stale(root_b, relocated_output)


def test_stamp_works_through_symlinked_checkout(tmp_path: Path) -> None:
    root, _ = _fake_tree(tmp_path)
    checkout = tmp_path / "linked-checkout"
    checkout.symlink_to(root, target_is_directory=True)

    write_build_stamp(checkout, checkout / "output")

    assert read_build_stamp(root / "output") is not None
    assert not generated_output_is_stale(checkout, checkout / "output")


def test_generated_egg_info_does_not_invalidate_outputs(tmp_path: Path) -> None:
    root, output = _fake_tree(tmp_path)
    before = source_content_digest(root)

    metadata = root / "src" / "ageint_curriculum.egg-info" / "SOURCES.txt"
    metadata.parent.mkdir()
    metadata.write_text("generated by package installation\n", encoding="utf-8")
    future = time.time() + 10_000
    os.utime(metadata, (future, future))

    assert source_content_digest(root) == before
    assert not generated_output_is_stale(root, output)


def test_stamped_tree_is_fresh_even_when_source_mtimes_are_newer(tmp_path: Path) -> None:
    # This is the checkout case the mtime heuristic gets wrong.
    root, output = _fake_tree(tmp_path)
    write_build_stamp(root, output)

    future = time.time() + 10_000
    for relative in source_freshness_roots():
        path = root / relative
        if path.is_file():
            os.utime(path, (future, future))

    for relative in (*output_build_sentinels(), CHAPTER, SHARD, FIGURE, MERMAID_SOURCE):
        os.utime(output / relative, (future - 20_000, future - 20_000))

    assert generated_output_is_stale(root, output) is False


def test_stamped_tree_is_stale_when_source_content_changes(tmp_path: Path) -> None:
    root, output = _fake_tree(tmp_path)
    write_build_stamp(root, output)

    target = next(root / r for r in source_freshness_roots() if (root / r).is_file())
    target.write_text("edited after the build\n", encoding="utf-8")

    assert generated_output_is_stale(root, output) is True


def test_citation_workflow_edit_invalidates_manuscript_build_stamp(tmp_path: Path) -> None:
    root, output = _fake_tree(tmp_path)
    recipe = root / "docs/citation_workflow.md"
    original = "## Choose the source type\n\nUse current references.\n\n## Count and verify citations\n"
    recipe.write_text(original, encoding="utf-8")
    write_build_stamp(root, output)

    (recipe.parent / "unrelated_notes.md").write_text("# Unrelated notes\n", encoding="utf-8")
    assert not generated_output_is_stale(root, output)

    timestamps = recipe.stat()
    recipe.write_text(original.replace("current", "verified"), encoding="utf-8")
    os.utime(recipe, ns=(timestamps.st_atime_ns, timestamps.st_mtime_ns))

    assert generated_output_is_stale(root, output)


def test_symlinked_curriculum_shard_participates_in_digest_and_mtime_freshness(tmp_path: Path) -> None:
    root, output = _fake_tree(tmp_path)
    curriculum = root / "data" / "curriculum"
    shard = root / SECTION_SHARD
    original_digest = source_content_digest(root)

    external_curriculum = tmp_path / "external-curriculum"
    curriculum.rename(external_curriculum)
    curriculum.symlink_to(external_curriculum, target_is_directory=True)

    # A second registered path to the same lexical files must not hash them twice.
    assert source_content_digest(root) == original_digest
    assert not generated_output_is_stale(root, output)

    future = max((output / path).stat().st_mtime for path in output_build_sentinels()) + 3600
    os.utime(shard, (future, future))
    assert generated_output_is_stale(root, output)

    write_build_stamp(root, output)
    assert not generated_output_is_stale(root, output)
    shard.write_text('{"number":"1.1","title":"Edited lesson"}\n', encoding="utf-8")
    assert generated_output_is_stale(root, output)


@pytest.mark.parametrize("relative", [CHAPTER, SHARD, FIGURE, MERMAID_SOURCE], ids=["chapter", "curriculum-shard", "registered-png", "mermaid-source"])
@pytest.mark.parametrize("operation", ["edit", "remove", "add"])
def test_stamped_tree_rejects_output_inventory_or_content_changes(tmp_path: Path, relative: Path, operation: str) -> None:
    root, output = _fake_tree(tmp_path)
    write_build_stamp(root, output)
    assert not generated_output_is_stale(root, output)
    artifact = output / relative

    if operation == "edit":
        original_stat = artifact.stat()
        artifact.write_bytes(artifact.read_bytes() + b"\n")
        os.utime(artifact, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
    elif operation == "remove":
        artifact.unlink()
    else:
        artifact.with_name("additional-" + artifact.name).write_bytes(artifact.read_bytes())

    assert generated_output_is_stale(root, output)


@pytest.mark.parametrize(
    "relative",
    [Path("."), Path("data"), Path("figures"), Path("manuscript"), SHARD.parent, FIGURE.parent, CHAPTER.parent, SHARD, FIGURE, CHAPTER],
    ids=["output-root", "data-root", "figures-root", "manuscript-root", "data-dir", "figure-dir", "chapter-dir", "shard", "figure", "chapter"],
)
@pytest.mark.parametrize("stamped", [True, False], ids=["stamped", "unstamped"])
def test_output_rejects_equal_content_symlink_substitutions(tmp_path: Path, relative: Path, stamped: bool) -> None:
    root, output = _fake_tree(tmp_path)
    if stamped:
        write_build_stamp(root, output)
    assert not generated_output_is_stale(root, output)
    artifact = output / relative
    target = artifact.rename(tmp_path / "moved-artifact")
    artifact.symlink_to(target, target_is_directory=target.is_dir())

    assert generated_output_is_stale(root, output)
    with pytest.raises(OSError):
        write_build_stamp(root, output)


@pytest.mark.parametrize("relative", [FIGURE_REGISTRY, CONFIG, Path("manuscript/preamble.md"), COVER_SIDECAR.with_suffix(".png"), TRANSIT_SIDECAR])
def test_stamped_tree_also_binds_render_metadata_and_non_numbered_figures(tmp_path: Path, relative: Path) -> None:
    root, output = _fake_tree(tmp_path)
    write_build_stamp(root, output)

    artifact = output / relative
    artifact.write_bytes(artifact.read_bytes() + b"\n")

    assert generated_output_is_stale(root, output)


def test_stamped_tree_ignores_output_docs_scratch_and_separate_reports(tmp_path: Path) -> None:
    root, output = _fake_tree(tmp_path)
    write_build_stamp(root, output)

    (output / "manuscript" / "README.md").unlink()
    for relative in (
        "manuscript/parts/sample/AGENTS.md",
        "data/tmp/curriculum.json",
        f"{HISTORICAL_FIGURE.as_posix()}.rendered",
        "figures/mermaid/.sample-map.123.abcd.tmp.png",
        "figures/mermaid/puppeteer-config.json",
        "reports/current_artifact_evidence.json",
        "pdf/AGEINT_combined.pdf",
    ):
        path = output / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"Independent of the stamped build\n")

    (output / f"{MERMAID_SOURCE.as_posix()}.rendered").symlink_to(tmp_path / "discarded-proof")
    (output / "figures/scratch").symlink_to(tmp_path / "discarded-scratch", target_is_directory=True)
    assert not generated_output_is_stale(root, output)


@pytest.mark.parametrize(
    "relative",
    [output_build_sentinels()[0], FIGURE, MERMAID_SOURCE, CONFIG, FRONT_MATTER, UNIT_INTRO, CHAPTER, APPENDIX, REFERENCES, SHARD, SECTION_SHARD, COVER_SIDECAR, TRANSIT_SIDECAR],
    ids=[
        "build-sentinel",
        "registered-png",
        "registered-mermaid-source",
        "manuscript-config",
        "front-matter",
        "unit-intro",
        "ordered-chapter",
        "appendix",
        "references",
        "chapter-shard",
        "section-shard",
        "cover-sidecar",
        "transit-sidecar",
    ],
)
def test_incomplete_tree_cannot_be_stamped(tmp_path: Path, relative: Path) -> None:
    root, output = _fake_tree(tmp_path)
    (output / relative).unlink()

    with pytest.raises(FileNotFoundError, match=(output / relative).name):
        write_build_stamp(root, output)

    assert read_build_stamp(output) is None


def test_registry_cannot_substitute_an_unrelated_mermaid_source(tmp_path: Path) -> None:
    root, output = _fake_tree(tmp_path)
    path = output / FIGURE_REGISTRY
    registry = json.loads(path.read_text(encoding="utf-8"))
    registry["figures"][0]["source_artifact_path"] = "output/figures/mermaid/registered-source.mmd"
    path.write_text(json.dumps(registry), encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="registered-source.mmd"):
        write_build_stamp(root, output)

    assert read_build_stamp(output) is None


def test_config_must_order_at_least_one_chapter(tmp_path: Path) -> None:
    root, output = _fake_tree(tmp_path)
    config = output / CONFIG
    config.write_text("front_matter: {files: [{file: abstract.md}]}\nunits: []\nappendices: {reference: []}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="No ordered chapters"):
        write_build_stamp(root, output)

    assert read_build_stamp(output) is None


@pytest.mark.parametrize("stamped", [True, False], ids=["stamped", "unstamped"])
def test_missing_sentinel_is_stale_regardless_of_stamp(tmp_path: Path, stamped: bool) -> None:
    root, output = _fake_tree(tmp_path)
    if stamped:
        write_build_stamp(root, output)
    (output / output_build_sentinels()[0]).unlink()

    assert generated_output_is_stale(root, output) is True


def test_unstamped_tree_falls_back_to_mtimes(tmp_path: Path) -> None:
    root, output = _fake_tree(tmp_path)
    assert read_build_stamp(output) is None
    assert generated_output_is_stale(root, output) is False

    future = time.time() + 10_000
    for relative in source_freshness_roots():
        path = root / relative
        if path.is_file():
            os.utime(path, (future, future))

    # Legacy behaviour preserved: no stamp, source newer than output -> stale.
    assert generated_output_is_stale(root, output) is True


def test_write_build_stamp_records_both_digests(tmp_path: Path) -> None:
    root, output = _fake_tree(tmp_path)
    stamp_path = write_build_stamp(root, output)

    assert stamp_path == output / BUILD_STAMP_PATH
    stamp_bytes = stamp_path.read_bytes()
    payload = json.loads(stamp_bytes)
    assert payload["schema_version"] == 2
    assert payload["source_digest"] == source_content_digest(root)
    assert read_build_stamp(output) == payload
    assert write_build_stamp(root, output).read_bytes() == stamp_bytes


@pytest.mark.parametrize("contents", [b"{not json", b"\xff", b"[1, 2, 3]"], ids=["invalid-json", "invalid-encoding", "array"])
def test_invalid_present_stamp_does_not_fall_back_to_mtimes(tmp_path: Path, contents: bytes) -> None:
    root, output = _fake_tree(tmp_path)
    assert not generated_output_is_stale(root, output)
    (output / BUILD_STAMP_PATH).write_bytes(contents)

    assert read_build_stamp(output) is None
    assert generated_output_is_stale(root, output)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", None),
        ("schema_version", 1),
        ("schema_version", True),
        ("schema_version", 2.0),
        ("source_digest", None),
        ("source_digest", "bad"),
        ("output_digest", None),
        ("output_digest", "bad"),
    ],
    ids=["missing-version", "unsupported-version", "boolean-version", "float-version", "missing-source", "invalid-source", "missing-output", "invalid-output"],
)
def test_otherwise_matching_stamp_rejects_an_invalid_field(tmp_path: Path, field: str, value: object) -> None:
    root, output = _fake_tree(tmp_path)
    path = write_build_stamp(root, output)
    stamp = json.loads(path.read_text(encoding="utf-8"))
    if value is None:
        stamp.pop(field)
    else:
        stamp[field] = value
    path.write_text(json.dumps(stamp), encoding="utf-8")

    assert read_build_stamp(output) is None
    assert generated_output_is_stale(root, output)


@pytest.mark.parametrize("key", ["schema_version", "source_digest", "output_digest"])
def test_duplicate_stamp_keys_are_rejected_even_with_matching_values(tmp_path: Path, key: str) -> None:
    root, output = _fake_tree(tmp_path)
    path = write_build_stamp(root, output)
    original = path.read_text(encoding="utf-8")
    value = json.loads(original)[key]
    path.write_text(f"{{{json.dumps(key)}: {json.dumps(value)},{original[1:]}", encoding="utf-8")

    assert read_build_stamp(output) is None
    assert generated_output_is_stale(root, output)


def test_stamp_cannot_be_replaced_by_a_link_to_identical_json(tmp_path: Path) -> None:
    root, output = _fake_tree(tmp_path)
    path = write_build_stamp(root, output)
    target = path.rename(tmp_path / "external-stamp.json")
    path.symlink_to(target)

    assert read_build_stamp(output) is None
    assert generated_output_is_stale(root, output)
    with pytest.raises(OSError):
        write_build_stamp(root, output)


@pytest.mark.parametrize("target_exists", [True, False], ids=["sentinel", "dangling"])
def test_writing_a_linked_stamp_does_not_touch_its_target(tmp_path: Path, target_exists: bool) -> None:
    root, output = _fake_tree(tmp_path)
    target = output / output_build_sentinels()[0] if target_exists else tmp_path / "missing.json"
    original = target.read_bytes() if target_exists else None
    (output / BUILD_STAMP_PATH).symlink_to(target)

    assert read_build_stamp(output) is None
    assert generated_output_is_stale(root, output)
    with pytest.raises(OSError):
        write_build_stamp(root, output)

    if original is None:
        assert not target.exists()
    else:
        assert target.read_bytes() == original


def test_directory_at_stamp_path_is_stale(tmp_path: Path) -> None:
    root, output = _fake_tree(tmp_path)
    (output / BUILD_STAMP_PATH).mkdir()

    assert generated_output_is_stale(root, output)


def test_committed_stamp_matches_committed_build() -> None:
    """The committed stamp must certify the checked-in source and output contents."""
    output = PROJECT_ROOT / "output"
    stamp_path = output / BUILD_STAMP_PATH
    assert read_build_stamp(output) is not None, f"Missing or invalid build stamp; run a strict rebuild: {stamp_path}"
    assert not generated_output_is_stale(PROJECT_ROOT, output)
