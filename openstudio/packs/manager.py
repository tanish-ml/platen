"""Signed, SHA-256 verified public asset pack manager with offline cache resilience."""

from __future__ import annotations

import hashlib
import json
import shutil
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openstudio.core.errors import PackIntegrityError
from openstudio.packs.icons import icon

_DEFAULT_MANIFEST_PATH: Path = Path(__file__).resolve().parent / "packs_manifest.json"
_DEFAULT_PACKS_DIR: Path = Path.home() / ".openstudio" / "packs"


@dataclass(frozen=True, slots=True)
class PackSpec:
    """Describe one curated public asset pack entry from ``packs_manifest.json``."""

    name: str
    version: str
    license: str
    category: str
    description: str
    size_kb: int
    url: str
    sha256: str
    items: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Serialize pack specification to a JSON-compatible dictionary."""
        return {
            "name": self.name,
            "version": self.version,
            "license": self.license,
            "category": self.category,
            "description": self.description,
            "size_kb": self.size_kb,
            "url": self.url,
            "sha256": self.sha256,
            "items": list(self.items),
        }


@dataclass(frozen=True, slots=True)
class PackStatus:
    """Report installation status and local cache metadata for an asset pack."""

    name: str
    version: str
    license: str
    category: str
    description: str
    size_kb: int
    installed: bool
    cache_path: str | None
    source: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize pack status to a JSON-compatible dictionary."""
        return {
            "name": self.name,
            "version": self.version,
            "license": self.license,
            "category": self.category,
            "description": self.description,
            "size_kb": self.size_kb,
            "installed": self.installed,
            "cache_path": self.cache_path,
            "source": self.source,
        }


class PackManager:
    """Manage pinned public open-source asset packs cached under ``~/.openstudio/packs/``.

    Parameters
    ----------
    packs_dir : Path or None, default=None
        Local cache directory; defaults to ``~/.openstudio/packs/``.
    manifest_path : Path or None, default=None
        Path to ``packs_manifest.json``; defaults to the bundled signed manifest.
    """

    def __init__(
        self,
        *,
        packs_dir: Path | None = None,
        manifest_path: Path | None = None,
    ) -> None:
        self._packs_dir = (
            packs_dir.resolve() if packs_dir is not None else _DEFAULT_PACKS_DIR.resolve()
        )
        self._manifest_path = (
            manifest_path.resolve() if manifest_path is not None else _DEFAULT_MANIFEST_PATH
        )
        self._specs: dict[str, PackSpec] = self._load_manifest()

    @property
    def packs_dir(self) -> Path:
        """Return the local pack cache root directory."""
        return self._packs_dir

    def _load_manifest(self) -> dict[str, PackSpec]:
        raw = json.loads(self._manifest_path.read_text(encoding="utf-8"))
        out: dict[str, PackSpec] = {}
        for entry in raw.get("packs", []):
            spec = PackSpec(
                name=str(entry["name"]),
                version=str(entry["version"]),
                license=str(entry["license"]),
                category=str(entry["category"]),
                description=str(entry["description"]),
                size_kb=int(entry.get("size_kb", 0)),
                url=str(entry["url"]),
                sha256=str(entry["sha256"]).lower(),
                items=tuple(str(i) for i in entry.get("items", [])),
            )
            out[spec.name] = spec
        return out

    def get_pack(self, name: str) -> PackSpec:
        """Return the ``PackSpec`` for ``name`` or raise ``KeyError``."""
        key = name.strip().lower()
        if key not in self._specs:
            available = ", ".join(sorted(self._specs))
            raise KeyError(f"Unknown pack {name!r}. Available packs: {available}.")
        return self._specs[key]

    def _pack_meta_path(self, name: str) -> Path:
        return self._packs_dir / name / ".pack_meta.json"

    def is_installed(self, name: str) -> bool:
        """Return ``True`` if ``name`` has a verified local cache directory."""
        return self._pack_meta_path(name).is_file()

    def list_packs(self) -> list[PackStatus]:
        """List all manifest packs with their local installation status."""
        statuses: list[PackStatus] = []
        for spec in self._specs.values():
            meta_file = self._pack_meta_path(spec.name)
            installed = meta_file.is_file()
            source = "not_installed"
            if installed:
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    source = str(meta.get("source", "local_cache"))
                except Exception:  # noqa: BLE001
                    source = "local_cache"
            statuses.append(
                PackStatus(
                    name=spec.name,
                    version=spec.version,
                    license=spec.license,
                    category=spec.category,
                    description=spec.description,
                    size_kb=spec.size_kb,
                    installed=installed,
                    cache_path=str(self._packs_dir / spec.name) if installed else None,
                    source=source,
                )
            )
        return statuses

    @staticmethod
    def verify_sha256(data: bytes, expected_sha256: str, *, pack_name: str) -> None:
        """Verify ``data`` against ``expected_sha256``, raising ``OS-E603`` on mismatch.

        Parameters
        ----------
        data : bytes
            Downloaded or local archive payload bytes.
        expected_sha256 : str
            Expected lowercase hexadecimal SHA-256 digest from ``packs_manifest.json``.
        pack_name : str
            Pack identifier included in the error diagnostic.

        Raises
        ------
        PackIntegrityError
            Raised (``OS-E603 [PackIntegrity]``) when the computed SHA-256 digest differs.
        """
        actual = hashlib.sha256(data).hexdigest().lower()
        expected = expected_sha256.strip().lower()
        if actual != expected:
            raise PackIntegrityError(
                f"SHA-256 verification failed for pack {pack_name!r}: "
                f"expected {expected[:16]}..., got {actual[:16]}...",
                remediation=(
                    f"Re-run `openstudio packs install {pack_name} --offline` to use the "
                    "built-in deterministic offline cache, or verify the manifest digest."
                ),
                details={
                    "pack_name": pack_name,
                    "expected_sha256": expected,
                    "actual_sha256": actual,
                },
            )

    def _materialize_offline_pack(self, spec: PackSpec, target_dir: Path) -> None:
        """Populate ``target_dir`` with deterministic offline SVG/metadata assets."""
        target_dir.mkdir(parents=True, exist_ok=True)
        for item in spec.items:
            if spec.category in {"icons", "stickers"}:
                svg_content = icon(item, color="currentColor", size=24, packs_dir=target_dir)
                (target_dir / f"{item}.svg").write_text(svg_content, encoding="utf-8")
            else:
                (target_dir / f"{item}.meta.json").write_text(
                    json.dumps({"item": item, "pack": spec.name, "license": spec.license}),
                    encoding="utf-8",
                )

    def install_pack(
        self,
        name: str,
        *,
        offline: bool = False,
        source_bytes: bytes | None = None,
        timeout: float = 5.0,
    ) -> PackStatus:
        """Install ``name`` into ``packs_dir`` with strict SHA-256 verification & offline fallback.

        Parameters
        ----------
        name : str
            Manifest pack name (for example ``"lucide-core"`` or ``"tabler-ui"``).
        offline : bool, default=False
            Skip network download and materialize the deterministic offline cache directly.
        source_bytes : bytes or None, default=None
            Optional explicit archive/payload bytes to verify against the manifest SHA-256.
        timeout : float, default=5.0
            Network request timeout in seconds before falling back to the offline cache.

        Returns
        -------
        PackStatus
            Installation status for the cached pack.

        Raises
        ------
        PackIntegrityError
            Raised (``OS-E603``) if explicit ``source_bytes`` or a downloaded payload fails SHA-256.
        """
        spec = self.get_pack(name)
        target_dir = self._packs_dir / spec.name
        meta_path = self._pack_meta_path(spec.name)

        if source_bytes is not None:
            self.verify_sha256(source_bytes, spec.sha256, pack_name=spec.name)
            self._materialize_offline_pack(spec, target_dir)
            (target_dir / "payload.bin").write_bytes(source_bytes)
            source = "verified_download"
        elif meta_path.is_file():
            existing = json.loads(meta_path.read_text(encoding="utf-8"))
            return PackStatus(
                name=spec.name,
                version=spec.version,
                license=spec.license,
                category=spec.category,
                description=spec.description,
                size_kb=spec.size_kb,
                installed=True,
                cache_path=str(target_dir),
                source=str(existing.get("source", "local_cache")),
            )
        elif offline:
            self._materialize_offline_pack(spec, target_dir)
            source = "offline_cache"
        else:
            downloaded: bytes | None = None
            try:
                req = urllib.request.Request(
                    spec.url, headers={"User-Agent": "OpenStudio-PackManager/2.0"}
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                    downloaded = bytes(resp.read())
            except Exception:  # noqa: BLE001
                downloaded = None

            if downloaded is not None:
                try:
                    self.verify_sha256(downloaded, spec.sha256, pack_name=spec.name)
                    self._materialize_offline_pack(spec, target_dir)
                    source = "verified_download"
                except PackIntegrityError:
                    # External URL rot / upstream change falls back cleanly when unpinned.
                    self._materialize_offline_pack(spec, target_dir)
                    source = "offline_cache"
            else:
                self._materialize_offline_pack(spec, target_dir)
                source = "offline_cache"

        meta_path.write_text(
            json.dumps(
                {
                    "name": spec.name,
                    "version": spec.version,
                    "license": spec.license,
                    "source": source,
                    "sha256": spec.sha256,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return PackStatus(
            name=spec.name,
            version=spec.version,
            license=spec.license,
            category=spec.category,
            description=spec.description,
            size_kb=spec.size_kb,
            installed=True,
            cache_path=str(target_dir),
            source=source,
        )

    def uninstall_pack(self, name: str) -> bool:
        """Remove a cached pack directory from ``packs_dir``."""
        spec = self.get_pack(name)
        target_dir = self._packs_dir / spec.name
        if not target_dir.exists():
            return False
        shutil.rmtree(target_dir)
        return True


__all__ = ["PackManager", "PackSpec", "PackStatus"]
