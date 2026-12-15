"""Thread-safe, bounded, content-addressed LRU raster and frame render cache."""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from typing import Any

from PIL import Image


def compute_content_key(payload: Any) -> str:
    """Compute a deterministic SHA-256 hex digest for a JSON-serializable state payload.

    Parameters
    ----------
    payload : Any
        JSON-serializable dictionary, list, or primitive representing render inputs.

    Returns
    -------
    str
        64-character lowercase SHA-256 hexadecimal digest.
    """
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def estimate_image_bytes(image: Image.Image) -> int:
    """Estimate memory footprint in bytes of a Pillow image."""
    bands = len(image.getbands())
    return max(1, image.width * image.height * bands)


class RenderCache:
    """Thread-safe LRU cache bounded by both entry count and memory byte budget.

    Parameters
    ----------
    max_entries : int, default=256
        Maximum number of cached entries retained before evicting least-recently-used items.
    max_bytes : int, default=256_000_000
        Maximum total estimated memory footprint in bytes (default 256 MB).
    """

    def __init__(self, *, max_entries: int = 256, max_bytes: int = 256_000_000) -> None:
        if max_entries <= 0:
            raise ValueError(f"max_entries must be >= 1, got {max_entries}.")
        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be >= 1, got {max_bytes}.")
        self._max_entries = int(max_entries)
        self._max_bytes = int(max_bytes)
        self._lock = threading.RLock()
        self._entries: OrderedDict[str, tuple[Any, int]] = OrderedDict()
        self._current_bytes: int = 0
        self._hits: int = 0
        self._misses: int = 0
        self._evictions: int = 0

    def get(self, key: str) -> Any | None:
        """Look up ``key`` in the cache and promote it to most-recently-used on hit."""
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                self._misses += 1
                return None
            self._entries.move_to_end(key)
            self._hits += 1
            return item[0]

    def put(self, key: str, value: Any, *, nbytes: int | None = None) -> None:
        """Store ``value`` under ``key`` and evict LRU items if limits are exceeded."""
        size = int(nbytes) if nbytes is not None else self._estimate_size(value)
        if size > self._max_bytes:
            return
        with self._lock:
            existing = self._entries.pop(key, None)
            if existing is not None:
                self._current_bytes -= existing[1]
            self._entries[key] = (value, size)
            self._current_bytes += size
            while len(self._entries) > self._max_entries or self._current_bytes > self._max_bytes:
                _, (_, ev_bytes) = self._entries.popitem(last=False)
                self._current_bytes -= ev_bytes
                self._evictions += 1

    def clear(self) -> None:
        """Evict all cached entries and reset byte usage (preserving cumulative stats)."""
        with self._lock:
            self._entries.clear()
            self._current_bytes = 0

    def reset_stats(self) -> None:
        """Reset hit, miss, and eviction counters to zero."""
        with self._lock:
            self._hits = 0
            self._misses = 0
            self._evictions = 0

    def stats(self) -> dict[str, int]:
        """Return thread-safe cache telemetry counters."""
        with self._lock:
            return {
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "entries": len(self._entries),
                "bytes": self._current_bytes,
            }

    @staticmethod
    def _estimate_size(value: Any) -> int:
        if isinstance(value, Image.Image):
            return estimate_image_bytes(value)
        if isinstance(value, tuple) and value and isinstance(value[0], Image.Image):
            return estimate_image_bytes(value[0])
        return 1024


GLOBAL_RENDER_CACHE: RenderCache = RenderCache()

__all__ = ["GLOBAL_RENDER_CACHE", "RenderCache", "compute_content_key", "estimate_image_bytes"]
