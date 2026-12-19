"""Offline behavior of figure cache reuse and strict rendering."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from textwrap import dedent
from types import SimpleNamespace

import pytest
from PIL import Image

from curriculum import Curriculum, parse_curriculum_guide
from figures import FigureKind, FigureSpec, _02_part, _02b_mermaid, load_figure_registry, render_figures
from figures._02c_reader_text import _with_informative_reader_text


@pytest.fixture
def small_curriculum() -> Curriculum:
    return Curriculum.from_payload(parse_curriculum_guide("### PART I: Local fixture\n**Chapter 1 — Source review**\n- 1.1 Compare records\n"))


@pytest.fixture
def verified_mermaid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, small_curriculum: Curriculum) -> tuple[Path, Path, Path, Path]:
    project = tmp_path / "project"
    tools = tmp_path / "tools"
    tools.mkdir()
    # Exercise the real subprocess boundary with a local runner and a readable PNG.
    Image.new("RGB", (40, 40), "green").save(tools / "diagram.png")
    chrome = tools / "chrome-headless-shell"
    chrome.touch()
    monkeypatch.setenv("CHROME_EXECUTABLE_PATH", str(chrome))
    mmdc = tools / "mmdc"
    mmdc.write_text(
        dedent("""\
        import json
        import shutil
        import sys
        from pathlib import Path

        tools = Path(__file__).parent
        config = Path(sys.argv[sys.argv.index('-p') + 1])
        (tools / 'last-config').write_text(str(config), encoding='utf-8')
        settings = json.loads(config.read_text(encoding='utf-8'))
        if settings['executablePath'] != str(tools / 'chrome-headless-shell'):
            sys.exit('Fixture Chrome executable was not passed')
        if (tools / 'fail').is_file():
            sys.exit('Fixture Mermaid render failed')
        shutil.copyfile(tools / 'diagram.png', sys.argv[sys.argv.index('-o') + 1])
        """),
        encoding="utf-8",
    )
    monkeypatch.setattr(_02b_mermaid, "shutil", SimpleNamespace(which=lambda name: str(mmdc) if name == "mmdc" and mmdc.is_file() else None))
    monkeypatch.setattr(_02b_mermaid, "subprocess", SimpleNamespace(run=lambda args, **kwargs: subprocess.run([sys.executable, *args], **kwargs)))
    spec = FigureSpec(
        label="fig:ageint-curriculum-map",
        title="Fixture curriculum map",
        caption="Map of the local fixture curriculum showing how the source review chapter fits into its part.",
        alt_text="Fixture learning sequence.",
        kind=FigureKind.MERMAID,
        output_path="output/figures/mermaid/ageint-curriculum-map.png",
        source_artifact_path="output/figures/mermaid/ageint-curriculum-map.mmd",
        source_section="orientation.md",
        section_label="sec:curriculum_orientation",
        provenance={"renderer": "mmdc", "diagram_type": "flowchart", "canvas_size": "220"},
    )
    spec = _with_informative_reader_text(spec, small_curriculum)
    # Limit the inventory only; rendering, source generation and registry I/O are real.
    monkeypatch.setattr(_02_part, "build_figure_specs", lambda _curriculum, _manifest: [spec])
    registry = render_figures(project, small_curriculum, manifest=object())
    return project, tools, project / spec.output_path, registry


def _assert_temp_config_removed(project: Path, tools: Path) -> None:
    config = Path((tools / "last-config").read_text(encoding="utf-8"))
    assert not config.is_relative_to(project / "output")
    assert not config.exists()


def test_mermaid_reuses_verified_asset_without_renderer(verified_mermaid: tuple[Path, Path, Path, Path], small_curriculum: Curriculum) -> None:
    project, tools, png, registry = verified_mermaid
    expected_hash = load_figure_registry(registry)["figures"][0]["sha256"]
    _assert_temp_config_removed(project, tools)
    legacy_config = png.with_name("puppeteer-config.json")
    legacy_config.write_text('{"executablePath":"/legacy/browser"}', encoding="utf-8")
    (tools / "mmdc").unlink()

    render_figures(project, small_curriculum, manifest=object())

    assert hashlib.sha256(png.read_bytes()).hexdigest() == expected_hash
    assert not legacy_config.exists()


def _install_proof_control(marker: Path, sentinel: Path, control: str, original: bytes) -> None:
    marker.unlink(missing_ok=True)
    sentinel.write_bytes(original)
    if control == "symlink":
        marker.symlink_to(sentinel)
    else:
        sentinel.chmod(0o444)
        # Keep another name for the old inode so writes are observable even as root.
        marker.hardlink_to(sentinel)


@pytest.mark.parametrize("control", ("symlink", "read-only"))
@pytest.mark.parametrize("cached", (False, True), ids=("fresh", "cached"))
def test_mermaid_proof_replaces_marker_without_writing_through(verified_mermaid: tuple[Path, Path, Path, Path], small_curriculum: Curriculum, control: str, cached: bool) -> None:
    project, tools, png, _ = verified_mermaid
    source = png.with_suffix(".mmd")
    marker = source.with_suffix(".mmd.rendered")
    original = marker.read_bytes() if cached else b"unrelated sentinel"
    sentinel = tools / "proof-sentinel"
    _install_proof_control(marker, sentinel, control, original)
    if cached:
        (tools / "mmdc").unlink()
    else:
        (tools / "last-config").unlink()

    render_figures(project, small_curriculum, manifest=object())

    assert not marker.is_symlink()
    assert not marker.samefile(sentinel)
    assert sentinel.read_bytes() == original
    expected = f"{hashlib.sha256(png.read_bytes()).hexdigest()}\n{hashlib.sha256(source.read_bytes()).hexdigest()}\n"
    assert marker.read_bytes() == expected.encode("ascii")
    if not cached:
        _assert_temp_config_removed(project, tools)


def test_replaced_but_readable_png_is_rerendered(verified_mermaid: tuple[Path, Path, Path, Path], small_curriculum: Curriculum) -> None:
    project, _, png, registry = verified_mermaid
    expected_hash = load_figure_registry(registry)["figures"][0]["sha256"]
    Image.new("RGB", (220, 220), "red").save(png)

    render_figures(project, small_curriculum, manifest=object())

    assert hashlib.sha256(png.read_bytes()).hexdigest() == expected_hash
    assert load_figure_registry(registry)["figures"][0]["sha256"] == expected_hash


@pytest.mark.parametrize("damage", ("missing-source", "stale-source", "missing-registry", "invalid-json", "invalid-rows", "missing-hash", "ambiguous-path", "source-only-marker", "invalid-marker"))
def test_incomplete_mermaid_cache_requires_a_renderer(verified_mermaid: tuple[Path, Path, Path, Path], small_curriculum: Curriculum, damage: str) -> None:
    project, tools, png, registry = verified_mermaid
    source = png.with_suffix(".mmd")
    current_source = source.read_bytes()
    expected_png = png.read_bytes()
    (tools / "mmdc").unlink()
    if damage == "missing-source":
        source.unlink()
    elif damage == "stale-source":
        source.write_bytes(current_source.replace(b"\n", b"\r\n"))
    elif damage == "missing-registry":
        registry.unlink()
    elif damage == "invalid-json":
        registry.write_bytes(b"\xff")
    elif damage == "invalid-rows":
        registry.write_text('{"figures":null}', encoding="utf-8")
    elif damage in {"missing-hash", "ambiguous-path"}:
        payload = load_figure_registry(registry)
        row = payload["figures"][0]
        if damage == "missing-hash":
            del row["sha256"]
        else:
            payload["figures"].append({"output_path": row["output_path"], "sha256": "0" * 64})
        registry.write_text(json.dumps(payload), encoding="utf-8")
    elif damage == "source-only-marker":
        source.with_suffix(".mmd.rendered").write_bytes(hashlib.sha256(current_source).hexdigest().encode("ascii"))
    else:
        source.with_suffix(".mmd.rendered").write_bytes(b"\xff")

    with pytest.raises(FileNotFoundError, match="Mermaid CLI unavailable"):
        render_figures(project, small_curriculum, manifest=object())

    assert png.read_bytes() == expected_png
    assert source.read_bytes() == current_source


def test_mermaid_fallback_does_not_certify_placeholder(verified_mermaid: tuple[Path, Path, Path, Path], small_curriculum: Curriculum) -> None:
    project, tools, png, registry = verified_mermaid
    old_png = png.read_bytes()
    audit_path = project / load_figure_registry(registry)["quality_audit_path"]
    assert json.loads(audit_path.read_text(encoding="utf-8"))["pass"] is True
    marker = png.with_suffix(".mmd.rendered")
    old_marker = marker.read_bytes()
    sentinel = tools / "proof-sentinel"
    _install_proof_control(marker, sentinel, "symlink", old_marker)
    registry.unlink()  # Force a miss while retaining the old real render's marker.
    (tools / "fail").touch()

    with pytest.raises(FileNotFoundError, match="Fixture Mermaid render failed"):
        render_figures(project, small_curriculum, manifest=object())
    _assert_temp_config_removed(project, tools)
    assert png.read_bytes() == old_png

    render_figures(project, small_curriculum, manifest=object(), allow_placeholder_figures=True)
    _assert_temp_config_removed(project, tools)
    smoke_png = png.read_bytes()
    assert smoke_png != old_png
    smoke_registry = load_figure_registry(registry)
    row = smoke_registry["figures"][0]
    assert row["sha256"] == hashlib.sha256(smoke_png).hexdigest()
    assert row["placeholder"] is True
    with Image.open(png) as image:
        assert image.info["AGEINT.Placeholder"] == "true"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    assert audit["pass"] is False
    assert audit["summary"] == smoke_registry["quality_summary"]
    assert audit["summary"]["passing_figures"] == 0
    assert audit["figures"][0]["placeholder"] is True
    assert {key for key, passed in audit["figures"][0]["checks"].items() if not passed} == {"not_placeholder"}
    assert not marker.exists()
    assert not marker.is_symlink()
    assert sentinel.read_bytes() == old_marker

    marker.write_bytes(old_marker)
    with pytest.raises(FileNotFoundError, match="Fixture Mermaid render failed"):
        render_figures(project, small_curriculum, manifest=object())


@pytest.fixture
def pinned_historical(tmp_path: Path) -> tuple[Path, FigureSpec]:
    source = tmp_path / "download.png"
    Image.new("RGB", (40, 40), "green").save(source)
    spec = FigureSpec(
        label="fig:test-historical",
        title="Historical fixture",
        caption="A local fixture for historical image acquisition.",
        alt_text="Local fixture image.",
        kind=FigureKind.HISTORICAL,
        output_path="output/figures/historical/local.png",
        source_section="orientation.md",
        section_label="sec:curriculum_orientation",
        provenance={"asset_url": source.as_uri(), "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "canvas_size": "220"},
    )
    return source, spec


@pytest.mark.parametrize("control", ("symlink", "read-only"))
@pytest.mark.parametrize("cached", (False, True), ids=("fresh", "cached"))
def test_historical_proof_replaces_marker_without_writing_through(tmp_path: Path, small_curriculum: Curriculum, pinned_historical: tuple[Path, FigureSpec], control: str, cached: bool) -> None:
    source, spec = pinned_historical
    published = tmp_path / spec.output_path
    marker = published.with_suffix(".png.rendered")
    if cached:
        _02_part._render_figure_asset(tmp_path, small_curriculum, spec)
        original = marker.read_bytes()
        source.unlink()
    else:
        published.parent.mkdir(parents=True)
        original = b"unrelated sentinel"
    sentinel = tmp_path / "proof-sentinel"
    _install_proof_control(marker, sentinel, control, original)

    _02_part._render_figure_asset(tmp_path, small_curriculum, spec)

    assert not marker.is_symlink()
    assert not marker.samefile(sentinel)
    assert sentinel.read_bytes() == original
    expected = f"{hashlib.sha256(published.read_bytes()).hexdigest()}\n{spec.provenance['asset_url']}\n{spec.provenance['source_sha256']}\n"
    assert marker.read_bytes() == expected.encode("utf-8")


def test_failed_historical_proof_publication_cleans_up(tmp_path: Path, small_curriculum: Curriculum, pinned_historical: tuple[Path, FigureSpec]) -> None:
    _, spec = pinned_historical
    published = tmp_path / spec.output_path
    marker = published.with_suffix(".png.rendered")
    marker.mkdir(parents=True)

    with pytest.raises(OSError):
        _02_part._render_figure_asset(tmp_path, small_curriculum, spec)

    assert marker.is_dir()
    assert set(marker.parent.iterdir()) == {published, marker}


@pytest.mark.parametrize(("download", "failure"), (("missing", "could not be refreshed"), ("unreadable", "was unreadable"), ("wrong-image", "SHA-256 did not match")))
def test_historical_fallback_is_not_reused_in_strict_mode(tmp_path: Path, small_curriculum: Curriculum, pinned_historical: tuple[Path, FigureSpec], download: str, failure: str) -> None:
    source, pinned_spec = pinned_historical
    original = source.read_bytes()
    spec = pinned_spec
    if download == "missing":
        source.unlink()
    elif download == "unreadable":
        damaged = b"not a PNG"
        source.write_bytes(damaged)
        spec = replace(spec, provenance={**spec.provenance, "source_sha256": hashlib.sha256(damaged).hexdigest()})
    else:
        Image.new("RGB", (40, 40), "red").save(source)
    published = tmp_path / spec.output_path

    with pytest.raises(FileNotFoundError, match=failure):
        _02_part._render_figure_asset(tmp_path, small_curriculum, spec)
    assert not published.exists()

    _02_part._render_figure_asset(tmp_path, small_curriculum, spec, allow_placeholder_figures=True)
    assert spec.registry_entry(tmp_path)["placeholder"] is True
    with Image.open(published) as image:
        image.verify()
    assert not published.with_suffix(".png.rendered").exists()
    # Legacy smoke PNGs may have no sidecar at all.
    published.with_suffix(".png.placeholder").unlink(missing_ok=True)
    with pytest.raises(FileNotFoundError, match=failure):
        _02_part._render_figure_asset(tmp_path, small_curriculum, spec)

    source.write_bytes(original)
    _02_part._render_figure_asset(tmp_path, small_curriculum, pinned_spec)
    source.unlink()
    real_png = published.read_bytes()
    _02_part._render_figure_asset(tmp_path, small_curriculum, pinned_spec)
    assert published.read_bytes() == real_png
    assert not pinned_spec.registry_entry(tmp_path).get("placeholder")
    with Image.open(published) as image:
        assert image.getpixel((image.width // 2, image.height // 2)) == (0, 128, 0)


def test_historical_cache_allows_caption_only_update(tmp_path: Path, small_curriculum: Curriculum, pinned_historical: tuple[Path, FigureSpec]) -> None:
    source, spec = pinned_historical
    _02_part._render_figure_asset(tmp_path, small_curriculum, spec)
    source.unlink()
    revised = replace(spec, caption="A revised explanation for the same historical plate.")

    _02_part._render_figure_asset(tmp_path, small_curriculum, revised)

    with Image.open(tmp_path / spec.output_path) as image:
        assert image.info["AGEINT.Caption"] == revised.caption
        assert image.info["AGEINT.Title"] == spec.title


@pytest.mark.parametrize("damage", ("stale-url", "stale-source-digest", "stale-title", "stale-canvas", "replaced-png", "missing-marker", "url-only-marker"))
def test_historical_cache_requires_current_proof(tmp_path: Path, small_curriculum: Curriculum, pinned_historical: tuple[Path, FigureSpec], damage: str) -> None:
    source, spec = pinned_historical
    _02_part._render_figure_asset(tmp_path, small_curriculum, spec)
    source.unlink()
    published = tmp_path / spec.output_path
    marker = published.with_suffix(".png.rendered")

    if damage == "stale-url":
        spec = replace(spec, provenance={**spec.provenance, "asset_url": (tmp_path / "other.png").as_uri()})
    elif damage == "stale-source-digest":
        spec = replace(spec, provenance={**spec.provenance, "source_sha256": "0" * 64})
    elif damage == "stale-title":
        spec = replace(spec, title="Revised title painted on the historical plate")
    elif damage == "stale-canvas":
        spec = replace(spec, provenance={**spec.provenance, "canvas_size": "260"})
    elif damage == "replaced-png":
        Image.new("RGB", (220, 220), "red").save(published)
    elif damage == "missing-marker":
        marker.unlink()
    else:
        digest = hashlib.sha256(published.read_bytes()).hexdigest()
        marker.write_bytes(f"{digest}\n{spec.provenance['asset_url']}\n".encode("utf-8"))

    previous_png = published.read_bytes()
    with pytest.raises(FileNotFoundError, match="could not be refreshed"):
        _02_part._render_figure_asset(tmp_path, small_curriculum, spec)
    assert published.read_bytes() == previous_png
