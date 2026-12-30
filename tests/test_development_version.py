"""Distinguish the planned source snapshot from the published book."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from datetime import date
from pathlib import Path

import yaml

import intelligence_content

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "docs/releases/v0.1.0"
CONCEPT = "10.5281/zenodo.20732274"
VERSION_DOI = "10.5281/zenodo.20732275"


def _yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_bytes())


def _toml(name: str) -> dict:
    return tomllib.loads((ROOT / name).read_text(encoding="utf-8"))


def test_development_version_matches_package_and_book() -> None:
    version = _toml("pyproject.toml")["project"]["version"]
    assert re.fullmatch(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}(?:\.[1-9][0-9]*)?", version)
    snapshot = date(*map(int, version.split(".")[:3]))
    assert intelligence_content.__version__ == version
    package, = [item for item in _toml("uv.lock")["package"] if item["name"] == "ageint-curriculum"]
    assert package["version"] == ".".join(str(int(field)) for field in version.split("."))
    headings = re.findall(r"^## \[\d.*$", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.MULTILINE)
    assert headings[0] == f"## [{version}] (planned)"

    config = _yaml(ROOT / "docs/manuscript/config.yaml")
    assert config["paper"]["version"] == version
    assert config["paper"]["date"] == snapshot.isoformat()
    assert config["book"]["edition"] == f"{version} (development)"
    publication = config["publication"]
    assert publication["release_status"] == "unreleased"
    assert publication["intended_version"] == version
    assert publication["last_published_version"] == "0.1.0"
    assert not {"doi", "version_doi", "version_record", "date_released", "doi_status", "journal"} & publication.keys()
    assert version in publication["suggested_citation"]
    assert "commit" in publication["suggested_citation"]
    assert all(doi not in str(publication) for doi in (CONCEPT, VERSION_DOI))


def test_development_records_reference_the_book_without_claiming_its_doi() -> None:
    version = _toml("pyproject.toml")["project"]["version"]
    citation = _yaml(ROOT / "CITATION.cff")
    codemeta = json.loads((ROOT / "codemeta.json").read_bytes())
    assert citation["version"] == codemeta["version"] == version
    assert citation["repository-code"] == codemeta["codeRepository"]
    assert not {"date-released", "doi", "identifiers"} & citation.keys()
    assert not {"identifier", "doi", "datePublished"} & codemeta.keys()
    assert citation["license"] == ["CC-BY-4.0", "Apache-2.0"]
    assert codemeta["license"] == [f"https://spdx.org/licenses/{name}" for name in citation["license"]]
    reference, = citation["references"]
    assert reference["doi"] == codemeta["referencePublication"]["identifier"] == VERSION_DOI
    assert reference["version"] == "0.1.0"
    assert reference["date-released"] == "2026-06-17"


def test_june_edition_and_later_citation_records_remain_intact() -> None:
    # The tag carried manuscript/config.yaml. The other three records came later.
    files = {
        "tagged-config.yaml": "b732d4ca8871a02ac8d29ed04ca496e0502bc5590354bd8c816d7a4d6c660e54",
        "CITATION.cff": "762c2e66d86f2b6842f5fa94069ce38bbbe132d8b1238531ea66d76c2ba78bb3",
        "codemeta.json": "f45ac85820a735c5c117cdea5bc07d26440dc22a293cad58988ec4cee2cd6141",
        "pre-calver-config.yaml": "31725edf8349dd6acc49c696a027943c6aad287387b28f809b47bd19aef56613",
    }
    for name, digest in files.items():
        assert hashlib.sha256((RELEASE / name).read_bytes()).hexdigest() == digest
    citation = _yaml(RELEASE / "CITATION.cff")
    codemeta = json.loads((RELEASE / "codemeta.json").read_bytes())
    assert citation["version"] == codemeta["version"] == "0.1.0"
    assert citation["date-released"] == codemeta["datePublished"] == "2026-06-17"
    assert citation["doi"] == codemeta["identifier"] == CONCEPT
    assert [item["value"] for item in citation["identifiers"]] == [CONCEPT, VERSION_DOI]
    for name, version in [("tagged-config.yaml", "0.1"), ("pre-calver-config.yaml", "0.1.0")]:
        config = _yaml(RELEASE / name)
        assert config["paper"]["version"] == version
        assert config["paper"]["date"] == "2026-06-17"
        assert config["book"]["edition"] == "0.1"
        assert config["publication"]["doi"] == CONCEPT
        assert config["publication"]["version_doi"] == VERSION_DOI
