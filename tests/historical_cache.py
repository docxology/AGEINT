"""Seed scratch builds with the historical assets that must render offline."""

from __future__ import annotations

from pathlib import Path
import shutil

from PIL import Image

from figures._01j_historical_spec import HISTORICAL_ASSETS
from figures._02_part import _historical_cache_matches, _historical_render_input, _render_marker
from figures._04_part import _validate_png_asset

HISTORICAL_CACHE_DIR = Path("output/figures/historical")
_RECOVERY = "Restore the matching PNG and proof from a prepared AGEINT checkout, or follow README.md#strict-manuscript-rebuild."


def _copy_cache_file(source: Path, destination: Path) -> None:
    try:
        shutil.copyfile(source, destination)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Missing historical cache file: {source}. {_RECOVERY}") from exc
    except OSError as exc:
        raise OSError(f"Cannot copy historical cache file {source}: {exc}. {_RECOVERY}") from exc


def seed_historical_cache(source_project: Path, project: Path) -> None:
    """Require authentic, renderer-ready PNG/proof pairs before any scratch build."""
    source_dir = source_project / HISTORICAL_CACHE_DIR
    destination = project / HISTORICAL_CACHE_DIR
    destination.mkdir(parents=True, exist_ok=True)
    for spec in HISTORICAL_ASSETS:
        source_png = source_dir / f"{spec['slug']}.png"
        source_proof = _render_marker(source_png)
        png = destination / source_png.name
        proof = _render_marker(png)
        _copy_cache_file(source_png, png)
        _copy_cache_file(source_proof, proof)

        try:
            matches = _historical_cache_matches(png, proof, _historical_render_input(spec), title=spec["title"])
            if matches:
                # Cache reuse also decodes the PNG when embedding fresh metadata.
                with Image.open(png) as image:
                    image.load()
            else:
                _validate_png_asset(png)  # Distinguish a corrupt PNG from a stale proof.
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
            raise ValueError(f"Corrupt historical cache PNG {source_png}: {exc}. {_RECOVERY}") from exc
        if not matches:
            raise ValueError(f"Historical cache proof mismatch: {source_proof} does not attest {source_png} for the current asset URL, pinned source SHA-256, title and canvas. {_RECOVERY}")
