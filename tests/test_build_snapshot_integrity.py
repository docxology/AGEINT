"""Build stamps must certify the inputs consumed by the scoped build."""

from pathlib import Path

import pytest

from _data_loaders import validated_render_table_digests
from build_pipeline import _write_build_stamp, generated_output_is_stale, read_build_stamp, write_build_stamp
from intelligence_content.source_packs import source_pack_snapshot
from test_build_stamp import seed_stampable_build
from test_validate_declarative_yaml import RENDER_TABLES


@pytest.mark.parametrize("name", RENDER_TABLES)
@pytest.mark.parametrize("change", ["edited", "removed"])
def test_cannot_stamp_render_tables_changed_after_validation(tmp_path: Path, name: str, change: str) -> None:
    output = seed_stampable_build(tmp_path)
    table = tmp_path / "data" / name
    digests = validated_render_table_digests(tmp_path)
    if change == "removed":
        table.unlink()
        error = FileNotFoundError
    else:
        table.write_bytes(table.read_bytes() + b"\n")
        error = ValueError

    with pytest.raises(error, match=name):
        _write_build_stamp(tmp_path, output, table_digests=digests)

    assert read_build_stamp(output) is None
    assert generated_output_is_stale(tmp_path, output)


def test_direct_stamp_rejects_different_renderer_inputs(tmp_path: Path) -> None:
    output = seed_stampable_build(tmp_path)
    table = tmp_path / "data/topic_risk_routes.yaml"
    table.write_text("topic_rules: [{category: alternate, title_any: [sample]}]\nchapter_context_rules: []\n", encoding="utf-8")

    with pytest.raises(ValueError, match=table.name):
        write_build_stamp(tmp_path, output)

    assert read_build_stamp(output) is None


def _seed_build_with_source_packs(root: Path) -> Path:
    output = seed_stampable_build(root)
    for source_class in ("agency", "research"):
        (root / "data" / f"{source_class}_source_packs.yaml").write_text(f"packs:\n  {source_class}_pack: [{source_class}_key]\n", encoding="utf-8")
    return output


@pytest.mark.parametrize("source_class", ["agency", "research"])
@pytest.mark.parametrize("change", ["whitespace", "removed"])
def test_cannot_stamp_changed_or_missing_pinned_sources(tmp_path: Path, source_class: str, change: str) -> None:
    output = _seed_build_with_source_packs(tmp_path)
    pack_path = tmp_path / "data" / f"{source_class}_source_packs.yaml"

    with source_pack_snapshot(tmp_path):
        if change == "whitespace":
            pack_path.write_bytes(pack_path.read_bytes() + b"\n")
            error = ValueError
        else:
            pack_path.unlink()
            error = FileNotFoundError

        with pytest.raises(error, match=pack_path.name):
            write_build_stamp(tmp_path, output)

    assert read_build_stamp(output) is None
    assert generated_output_is_stale(tmp_path, output)


def test_nested_stamp_does_not_rebind_outer_snapshot(tmp_path: Path) -> None:
    root = tmp_path / "checkout"
    output = _seed_build_with_source_packs(root)
    alias = tmp_path / "alias"
    alias.symlink_to(root, target_is_directory=True)
    pack_path = root / "data/research_source_packs.yaml"

    with source_pack_snapshot(root):
        pack_path.write_bytes(pack_path.read_bytes() + b"\n")
        with source_pack_snapshot(alias):
            write_build_stamp(alias, alias / "output")
            assert not generated_output_is_stale(root, output)

        with pytest.raises(ValueError, match=pack_path.name):
            write_build_stamp(alias, alias / "output")

    assert read_build_stamp(output) is None
    assert generated_output_is_stale(root, output)


def test_stamp_does_not_require_mirroring_noncanonical_curriculum_files(tmp_path: Path) -> None:
    output = seed_stampable_build(tmp_path)
    for name in ("notes.json", "tmp/notes.json", "appendices/notes.json", "references/notes.jsonl", "parts/01-sample/notes.json"):
        scratch = tmp_path / "data/curriculum" / name
        scratch.parent.mkdir(parents=True, exist_ok=True)
        scratch.write_text("{}\n", encoding="utf-8")

    write_build_stamp(tmp_path, output)

    assert read_build_stamp(output) is not None


@pytest.mark.parametrize("name", ["stats.json", "patterns.json", "parts/01-sample/part.json", "appendices/a-exercises.json", "references/source-guide-001-001.jsonl"])
def test_stamp_still_requires_canonical_curriculum_shards(tmp_path: Path, name: str) -> None:
    output = seed_stampable_build(tmp_path)
    shard = output / "data/curriculum" / name
    shard.unlink()

    with pytest.raises(FileNotFoundError, match="Missing mirrored curriculum shard") as exc_info:
        write_build_stamp(tmp_path, output)

    assert str(shard) in str(exc_info.value)
