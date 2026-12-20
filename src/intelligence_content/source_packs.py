"""Deterministic expansion for named AGEINT source packs."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

import yaml

from ._01_part import IntelligenceProfile


@dataclass(frozen=True)
class SourcePackContract:
    """One source-pack YAML surface and its validation contract."""

    source_class: str
    path: Path
    purpose: str
    supports_profile_routes: bool = False

    @property
    def label(self) -> str:
        return f"{self.source_class} source packs"

    def as_dict(self, project_root: Path | None = None) -> dict[str, Any]:
        path = self.path
        if project_root is not None:
            try:
                path = path.relative_to(project_root)
            except ValueError:
                pass
        return {"source_class": self.source_class, "path": path.as_posix(), "purpose": self.purpose, "supports_profile_routes": self.supports_profile_routes}


@dataclass(frozen=True)
class SourcePackRegistry:
    """Loaded source-pack payload plus profile routes for one source class."""

    contract: SourcePackContract
    packs: dict[str, tuple[str, ...]]
    profile_routes: dict[str, tuple[str, ...]]

    def as_dict(self, project_root: Path | None = None) -> dict[str, Any]:
        return {
            **self.contract.as_dict(project_root),
            "pack_count": len(self.packs),
            "profile_route_count": len(self.profile_routes),
            "packs": {pack_id: list(keys) for pack_id, keys in self.packs.items()},
            "profile_routes": {profile_id: list(pack_ids) for profile_id, pack_ids in self.profile_routes.items()},
        }

    def validate_known_keys(self, known_keys: set[str]) -> list[dict[str, str]]:
        issues: list[dict[str, str]] = []
        for pack_id, keys in self.packs.items():
            missing = [key for key in keys if key not in known_keys]
            for key in missing:
                issues.append({"source_class": self.contract.source_class, "pack_id": pack_id, "issue": "unknown_source_key", "key": key})
        return issues


def _contract(project_root: Path | None, source_class: str) -> SourcePackContract:
    root = Path(project_root) if project_root is not None else Path(__file__).resolve().parents[2]
    if source_class == "agency":
        return SourcePackContract(source_class="agency", path=root / "data" / "agency_source_packs.yaml", purpose="Official US IC source packs routed through profile source_pack_ids.")
    if source_class == "research":
        return SourcePackContract(
            source_class="research",
            path=root / "data" / "research_source_packs.yaml",
            purpose="Non-agency scholarly, public, standards, and professional packs routed by profile id.",
            supports_profile_routes=True,
        )
    raise ValueError(f"Unknown AGEINT source-pack class: {source_class}")


def agency_source_pack_payload(project_root: Path | None = None) -> dict[str, tuple[str, ...]]:
    """Return named agency source packs from ``data/agency_source_packs.yaml``."""

    return source_pack_registry("agency", project_root).packs


def research_source_pack_payload(project_root: Path | None = None) -> dict[str, tuple[str, ...]]:
    """Return named non-agency research packs from ``data/research_source_packs.yaml``."""

    return source_pack_registry("research", project_root).packs


def research_source_profile_routes(project_root: Path | None = None) -> dict[str, tuple[str, ...]]:
    """Return profile-to-research-pack routes from ``data/research_source_packs.yaml``."""

    return source_pack_registry("research", project_root).profile_routes


@dataclass(frozen=True)
class _SourcePackSnapshot:
    root: Path
    registries: dict[str, SourcePackRegistry]
    digests: tuple[tuple[Path, bytes], ...]


_SOURCE_PACK_CLASSES = ("agency", "research")
_SOURCE_PACK_SNAPSHOT: ContextVar[_SourcePackSnapshot | None] = ContextVar("source_pack_snapshot", default=None)


@contextmanager
def source_pack_snapshot(project_root: Path) -> Iterator[None]:
    """Pin both validated registries for one build, including implicit profile routes."""
    root = Path(project_root).resolve()
    registries: dict[str, SourcePackRegistry] = {}
    digests: list[tuple[Path, bytes]] = []
    for source_class in _SOURCE_PACK_CLASSES:
        contract = _contract(root, source_class)
        raw = contract.path.read_bytes()
        registries[source_class] = _parse_source_pack_registry(contract, raw)
        digests.append((contract.path.relative_to(root), sha256(raw).digest()))
    token = _SOURCE_PACK_SNAPSHOT.set(_SourcePackSnapshot(root, registries, tuple(digests)))
    try:
        yield
    finally:
        _SOURCE_PACK_SNAPSHOT.reset(token)


def _matching_snapshot(project_root: Path | None) -> _SourcePackSnapshot | None:
    snapshot = _SOURCE_PACK_SNAPSHOT.get()
    if snapshot is not None and (project_root is None or Path(project_root).resolve() == snapshot.root):
        return snapshot
    return None


def _source_pack_snapshot_digests(project_root: Path) -> tuple[tuple[Path, bytes], ...]:
    """Return checkout-relative paths and hashes of the bytes actually parsed."""
    snapshot = _matching_snapshot(project_root)
    return snapshot.digests if snapshot is not None else ()


def source_pack_registry(source_class: str, project_root: Path | None = None) -> SourcePackRegistry:
    """Return a build-scoped registry for matching inputs, or validate it afresh."""
    snapshot = _matching_snapshot(project_root)
    if snapshot is not None:
        registry = snapshot.registries.get(source_class)
        if registry is not None:
            return registry
    contract = _contract(project_root, source_class)
    return _parse_source_pack_registry(contract, contract.path.read_bytes())


def source_pack_contract_report(project_root: Path | None = None, *, known_source_keys: set[str] | None = None) -> dict[str, Any]:
    """Return machine-readable source-pack contract metadata and validation issues."""
    root = Path(project_root).resolve() if project_root is not None else None
    registries = [source_pack_registry(source_class, root) for source_class in _SOURCE_PACK_CLASSES]
    issues: list[dict[str, str]] = []
    if known_source_keys is not None:
        for registry in registries:
            issues.extend(registry.validate_known_keys(known_source_keys))
    return {"schema_version": "1.0", "registry_count": len(registries), "registries": [registry.as_dict(root) for registry in registries], "issue_count": len(issues), "issues": issues}


def _parse_source_pack_registry(contract: SourcePackContract, raw: bytes) -> SourcePackRegistry:
    payload = yaml.safe_load(raw.decode("utf-8"))
    raw_packs = payload.get("packs") if isinstance(payload, dict) else None
    if not isinstance(raw_packs, dict) or not raw_packs:
        raise ValueError(f"{contract.label} must define a non-empty 'packs' mapping: {contract.path}")
    packs = _parse_packs(contract, raw_packs)
    routes = _parse_profile_routes(contract, payload.get("profile_routes", {}), packs) if contract.supports_profile_routes else {}
    return SourcePackRegistry(contract=contract, packs=packs, profile_routes=routes)


def _identifier(value: object, label: str, path: Path) -> str:
    if not isinstance(value, str) or not value or any(char.isspace() for char in value):
        raise ValueError(f"{label} must be a non-empty string without whitespace: {value!r} ({path})")
    return value


def _parse_packs(contract: SourcePackContract, raw_packs: dict[Any, Any]) -> dict[str, tuple[str, ...]]:
    path = contract.path
    label = contract.label
    packs: dict[str, tuple[str, ...]] = {}
    for raw_pack_id, raw_keys in raw_packs.items():
        pack_id = _identifier(raw_pack_id, f"{label} id", path)
        if not isinstance(raw_keys, list) or not raw_keys:
            raise ValueError(f"{label} entry must contain at least one key: {pack_id} ({path})")
        key_label = f"{label} entry {pack_id} source key"
        keys = tuple(_identifier(key, key_label, path) for key in raw_keys)
        duplicates = _duplicates(keys)
        if duplicates:
            raise ValueError(f"{label} entry {pack_id} has duplicate source keys: {', '.join(duplicates)} ({path})")
        packs[pack_id] = keys
    return packs


def _parse_profile_routes(contract: SourcePackContract, raw_routes: object, packs: dict[str, tuple[str, ...]]) -> dict[str, tuple[str, ...]]:
    path = contract.path
    label = f"{contract.label} profile route"
    if not isinstance(raw_routes, dict):
        raise ValueError(f"{contract.label} profile_routes must be a mapping: {path}")
    routes: dict[str, tuple[str, ...]] = {}
    for raw_profile_id, raw_pack_ids in raw_routes.items():
        profile_id = _identifier(raw_profile_id, f"{label} id", path)
        if not isinstance(raw_pack_ids, list) or not raw_pack_ids:
            raise ValueError(f"{label} must contain at least one pack id: {profile_id} ({path})")
        pack_label = f"{label} {profile_id} pack id"
        pack_ids = tuple(_identifier(pack_id, pack_label, path) for pack_id in raw_pack_ids)
        duplicates = _duplicates(pack_ids)
        if duplicates:
            raise ValueError(f"{label} {profile_id} has duplicate pack ids: {', '.join(duplicates)} ({path})")
        missing = [pack_id for pack_id in pack_ids if pack_id not in packs]
        if missing:
            raise KeyError(f"Unknown {contract.source_class} source packs for {profile_id}: {', '.join(missing)} ({path})")
        routes[profile_id] = pack_ids
    return routes


def _pack_keys(registry: SourcePackRegistry, pack_id: str) -> tuple[str, ...]:
    try:
        return registry.packs[pack_id]
    except KeyError as exc:
        raise KeyError(f"Unknown AGEINT {registry.contract.source_class} source pack: {pack_id}") from exc


def agency_source_pack_keys(pack_id: str, project_root: Path | None = None) -> tuple[str, ...]:
    """Return source keys for one named pack."""

    return _pack_keys(source_pack_registry("agency", project_root), pack_id)


def research_source_pack_keys(pack_id: str, project_root: Path | None = None) -> tuple[str, ...]:
    """Return source keys for one named non-agency research pack."""

    return _pack_keys(source_pack_registry("research", project_root), pack_id)


def expanded_profile_anchor_keys(profile: IntelligenceProfile, project_root: Path | None = None) -> tuple[str, ...]:
    """Return profile anchors plus deterministic source-pack expansion."""

    research = source_pack_registry("research", project_root)
    agency = source_pack_registry("agency", project_root)
    keys = list(profile.anchor_keys)
    for pack_id in research.profile_routes.get(profile.identifier, ()):
        keys.extend(research.packs[pack_id])
    for pack_id in profile.source_pack_ids:
        keys.extend(_pack_keys(agency, pack_id))
    return tuple(dict.fromkeys(keys))


def _duplicates(keys: tuple[str, ...]) -> list[str]:
    seen: set[str] = set()
    duplicated: list[str] = []
    for key in keys:
        if key in seen and key not in duplicated:
            duplicated.append(key)
        seen.add(key)
    return duplicated


__all__ = [
    "SourcePackContract",
    "SourcePackRegistry",
    "agency_source_pack_keys",
    "agency_source_pack_payload",
    "expanded_profile_anchor_keys",
    "research_source_pack_keys",
    "research_source_pack_payload",
    "research_source_profile_routes",
    "source_pack_contract_report",
    "source_pack_registry",
    "source_pack_snapshot",
]
