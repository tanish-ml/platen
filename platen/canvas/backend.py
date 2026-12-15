"""Backend abstraction decoupling HTML layout/raster/vector rendering from Chromium."""

from __future__ import annotations

import importlib
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from PIL import Image

from platen.canvas.browser_pool import (
    GLOBAL_BROWSER_POOL,
    BrowserPool,
    is_browser_disabled,
)
from platen.core.probe import probe_browser

BackendKind = Literal["auto", "takumi", "chromium"]

_DATA_PL_ID_RE = re.compile(
    r"""(<[a-z][a-z0-9-]*\b[^>]*?\bdata-(?:pl|os)-id\s*=\s*["']([^"']+)["'][^>]*)(>)""",
    flags=re.IGNORECASE | re.DOTALL,
)


def _sync_html_ids(html: str) -> str:
    """Mirror ``data-pl-id``/``data-os-id`` onto ``id`` when missing so Takumi preserves IDs."""

    def _add_id(match: re.Match[str]) -> str:
        prefix, val, close = match.group(1), match.group(2), match.group(3)
        if re.search(r"(?<![a-z0-9_-])id\s*=", prefix, flags=re.IGNORECASE):
            return match.group(0)
        if prefix.endswith("/"):
            return f'{prefix[:-1].rstrip()} id="{val}" /{close}'
        return f'{prefix} id="{val}"{close}'

    return _DATA_PL_ID_RE.sub(_add_id, html)


@dataclass(frozen=True, slots=True)
class BackendCapabilities:
    """Capabilities supported by a :class:`RenderBackend` implementation."""

    name: str
    supports_measure: bool = True
    supports_svg: bool = True
    supports_pdf: bool = True
    supports_animation: bool = True
    supports_backdrop_filter: bool = False
    supports_svg_filter_chains: bool = False
    browserless: bool = True


@dataclass(frozen=True, slots=True)
class MeasureResult:
    """Normalized layout measurement tree and CSS diagnostics returned by ``measure()``."""

    tree: dict[str, Any]
    diagnostics: tuple[str, ...] = ()
    backend: str = "takumi"
    unsupported_css: tuple[str, ...] = ()


@runtime_checkable
class RenderBackend(Protocol):
    """Unified rendering backend interface implemented by Takumi and Chromium."""

    name: str

    def measure(self, html: str, width: int, height: int) -> MeasureResult:
        """Lay out ``html`` inside ``(width, height)`` and return box/run geometry."""
        ...

    def render_rgba(
        self,
        html: str,
        width: int,
        height: int,
        *,
        bg_hex: str = "#0B1120",
        fg_hex: str = "#F8FAFC",
        accent_hex: str = "#38BDF8",
    ) -> tuple[Image.Image, list[dict[str, Any]]]:
        """Render ``html`` into an RGBA ``PIL.Image.Image`` and DOM node list."""
        ...

    def render_svg(self, html: str, width: int, height: int) -> str:
        """Render ``html`` into a native vector SVG document string."""
        ...

    def render_pdf(self, html: str, width: int, height: int) -> bytes:
        """Render ``html`` into selectable vector PDF bytes."""
        ...

    def inspect_needs(self, html: str, width: int = 800, height: int = 600) -> dict[str, Any]:
        """Inspect external image/font resource dependencies before rendering."""
        ...

    def uncovered_characters(self, html: str, width: int = 800, height: int = 600) -> list[str]:
        """Return characters lacking glyph coverage in bundled fonts."""
        ...

    def capabilities(self) -> BackendCapabilities:
        """Return static capability flags for this backend."""
        ...


_TAKUMI_LOCK = threading.Lock()
_TAKUMI_ENGINE: Any = None


def takumi_available() -> bool:
    """Return ``True`` when the compiled ``platen._takumi`` Rust extension is importable."""
    try:
        mod: Any = importlib.import_module("platen._takumi")
        return hasattr(mod, "TakumiEngine")
    except ImportError:
        return False


def get_takumi_engine() -> Any:
    """Return the process-wide ``TakumiEngine`` loaded strictly with bundled OFL fonts."""
    global _TAKUMI_ENGINE
    if _TAKUMI_ENGINE is not None:
        return _TAKUMI_ENGINE
    with _TAKUMI_LOCK:
        if _TAKUMI_ENGINE is None:
            mod: Any = importlib.import_module("platen._takumi")
            font_dir = Path(__file__).resolve().parent.parent / "assets" / "fonts"
            font_bytes = [p.read_bytes() for p in sorted(font_dir.glob("*.ttf"))]
            _TAKUMI_ENGINE = mod.TakumiEngine(font_bytes)
    return _TAKUMI_ENGINE


def detect_unsupported_takumi_css(html: str) -> list[str]:
    """Detect CSS/SVG filter features that Takumi ignores or does not execute natively."""
    low = html.lower()
    found: list[str] = []
    if "backdrop-filter" in low or "-webkit-backdrop-filter" in low:
        found.append("backdrop-filter")
    for fn in (
        "fediffuselighting",
        "fespecularlighting",
        "fedisplacementmap",
        "feturbulence",
        "femorphology",
    ):
        if fn in low:
            found.append(f"svg:{fn}")
    if re.search(r"filter\s*:\s*[^;]*(?:blur|drop-shadow)\s*\(", low):
        found.append("css:filter-blur-or-shadow")
    return found


def _flatten_measured_tree(
    node: dict[str, Any],
    *,
    out: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Flatten a recursive Takumi ``MeasuredNode`` tree into absolute-coordinate dicts."""
    acc = out if out is not None else []
    # Takumi's MeasuredNode.transform[4..5] already stores accumulated absolute (x, y).
    ax = float(node.get("x", 0.0))
    ay = float(node.get("y", 0.0))
    w = float(node.get("width", 0.0))
    h = float(node.get("height", 0.0))
    runs = node.get("runs", [])
    text_joined = " ".join(str(r.get("text", "")).strip() for r in runs if r.get("text")).strip()
    nid = str(node.get("id", "") or "").strip()
    tag = str(node.get("tag", "") or "").strip()
    if nid or text_joined or tag in {"svg", "img", "h1", "h2", "h3", "p", "div", "section"}:
        acc.append(
            {
                "id": nid,
                "tag": tag,
                "class_name": str(node.get("class_name", "") or ""),
                "x": ax,
                "y": ay,
                "width": w,
                "height": h,
                "text": text_joined,
                "runs": runs,
            }
        )
    for child in node.get("children", []):
        _flatten_measured_tree(child, out=acc)
    return acc


class TakumiBackend:
    """Browserless in-process Rust Takumi layout, raster, SVG, and PDF backend."""

    name: str = "takumi"

    def capabilities(self) -> BackendCapabilities:
        """Return static capability flags for Takumi."""
        return BackendCapabilities(
            name="takumi",
            supports_measure=True,
            supports_svg=True,
            supports_pdf=True,
            supports_animation=True,
            supports_backdrop_filter=False,
            supports_svg_filter_chains=False,
            browserless=True,
        )

    def measure(self, html: str, width: int, height: int) -> MeasureResult:
        """Lay out ``html`` inside ``(width, height)`` and return box/run geometry."""
        eng = get_takumi_engine()
        synced = _sync_html_ids(html)
        res = eng.measure_html(synced, max(1, int(width)), max(1, int(height)))
        unsupported = detect_unsupported_takumi_css(synced)
        return MeasureResult(
            tree=dict(res["tree"]),
            diagnostics=tuple(str(d) for d in res.get("diagnostics", ())),
            backend="takumi",
            unsupported_css=tuple(unsupported),
        )

    def render_rgba(
        self,
        html: str,
        width: int,
        height: int,
        *,
        bg_hex: str = "#0B1120",
        fg_hex: str = "#F8FAFC",
        accent_hex: str = "#38BDF8",
    ) -> tuple[Image.Image, list[dict[str, Any]]]:
        """Render ``html`` into an RGBA ``PIL.Image.Image`` and DOM node list."""
        del bg_hex, fg_hex, accent_hex
        eng = get_takumi_engine()
        synced = _sync_html_ids(html)
        w = max(1, int(width))
        h = max(1, int(height))
        raw, rw, rh = eng.render_rgba(synced, w, h)
        img = Image.frombytes("RGBA", (int(rw), int(rh)), raw)
        measured = eng.measure_html(synced, w, h)
        dom_nodes = _flatten_measured_tree(measured["tree"])
        return img, dom_nodes

    def render_svg(self, html: str, width: int, height: int) -> str:
        """Render ``html`` into a native vector SVG document string."""
        eng = get_takumi_engine()
        return str(eng.render_svg(_sync_html_ids(html), max(1, int(width)), max(1, int(height))))

    def render_pdf(self, html: str, width: int, height: int) -> bytes:
        """Render ``html`` into selectable vector PDF bytes."""
        eng = get_takumi_engine()
        return bytes(eng.render_pdf(_sync_html_ids(html), max(1, int(width)), max(1, int(height))))

    def inspect_needs(self, html: str, width: int = 800, height: int = 600) -> dict[str, Any]:
        """Inspect external image/font resource dependencies before rendering."""
        eng = get_takumi_engine()
        return dict(
            eng.inspect_resources(_sync_html_ids(html), max(1, int(width)), max(1, int(height)))
        )

    def uncovered_characters(self, html: str, width: int = 800, height: int = 600) -> list[str]:
        """Return characters lacking glyph coverage in bundled fonts."""
        info = self.inspect_needs(html, width=width, height=height)
        return [str(c) for c in info.get("missing_characters", [])]


@dataclass(slots=True)
class ChromiumBackend:
    """Optional Playwright/Chromium backend used when explicitly requested or routed."""

    pool: BrowserPool = field(default_factory=lambda: GLOBAL_BROWSER_POOL)
    name: str = "chromium"

    def capabilities(self) -> BackendCapabilities:
        """Return static capability flags for Chromium."""
        return BackendCapabilities(
            name="chromium",
            supports_measure=False,
            supports_svg=False,
            supports_pdf=False,
            supports_animation=False,
            supports_backdrop_filter=True,
            supports_svg_filter_chains=True,
            browserless=False,
        )

    def measure(self, html: str, width: int, height: int) -> MeasureResult:
        """Return viewport-level stub measurement when Chromium is active."""
        del html
        return MeasureResult(
            tree={
                "x": 0.0,
                "y": 0.0,
                "width": float(width),
                "height": float(height),
                "children": [],
                "runs": [],
            },
            backend="chromium",
        )

    def render_rgba(
        self,
        html: str,
        width: int,
        height: int,
        *,
        bg_hex: str = "#0B1120",
        fg_hex: str = "#F8FAFC",
        accent_hex: str = "#38BDF8",
    ) -> tuple[Image.Image, list[dict[str, Any]]]:
        """Render ``html`` through ``BrowserPool`` into an RGBA image and DOM list."""
        return self.pool.render_html(
            html,
            width=width,
            height=height,
            bg_hex=bg_hex,
            fg_hex=fg_hex,
            accent_hex=accent_hex,
        )

    def render_svg(self, html: str, width: int, height: int) -> str:
        """Delegate vector SVG export to Takumi when available."""
        if takumi_available():
            return TakumiBackend().render_svg(html, width, height)
        raise RuntimeError("Vector SVG export from HtmlBlock requires the Takumi Rust backend.")

    def render_pdf(self, html: str, width: int, height: int) -> bytes:
        """Delegate vector PDF export to Takumi when available."""
        if takumi_available():
            return TakumiBackend().render_pdf(html, width, height)
        raise RuntimeError("Vector PDF export from HtmlBlock requires the Takumi Rust backend.")

    def inspect_needs(self, html: str, width: int = 800, height: int = 600) -> dict[str, Any]:
        """Delegate resource inspection to Takumi when available."""
        if takumi_available():
            return TakumiBackend().inspect_needs(html, width=width, height=height)
        return {"images": [], "font_files": [], "missing_characters": [], "diagnostics": []}

    def uncovered_characters(self, html: str, width: int = 800, height: int = 600) -> list[str]:
        """Delegate uncovered-glyph detection to Takumi when available."""
        if takumi_available():
            return TakumiBackend().uncovered_characters(html, width=width, height=height)
        return []


def chromium_runtime_available() -> bool:
    """Return ``True`` when ``PLATEN_DISABLE_BROWSER != 1`` and Chromium/Playwright is usable."""
    if is_browser_disabled():
        return False
    return bool(probe_browser().available)


def resolve_backend(
    backend: BackendKind | None = "auto",
    *,
    html: str = "",
    pool: BrowserPool | None = None,
) -> RenderBackend:
    """Resolve ``backend`` (``auto`` | ``takumi`` | ``chromium``) into a ``RenderBackend``."""
    raw = backend if backend is not None else os.environ.get("PLATEN_BACKEND", "auto")
    mode = raw.strip().lower()
    if mode == "chromium":
        if is_browser_disabled():
            if takumi_available():
                return TakumiBackend()
            raise RuntimeError(
                "backend='chromium' requested with PLATEN_DISABLE_BROWSER=1 and no Takumi."
            )
        return ChromiumBackend(pool=pool if pool is not None else GLOBAL_BROWSER_POOL)

    if mode == "takumi":
        if not takumi_available():
            raise RuntimeError("Takumi native extension platen._takumi is not compiled/installed.")
        return TakumiBackend()

    if takumi_available():
        unsupported = detect_unsupported_takumi_css(html) if html else []
        if unsupported and chromium_runtime_available():
            return ChromiumBackend(pool=pool if pool is not None else GLOBAL_BROWSER_POOL)
        return TakumiBackend()

    return ChromiumBackend(pool=pool if pool is not None else GLOBAL_BROWSER_POOL)


__all__ = [
    "BackendCapabilities",
    "BackendKind",
    "ChromiumBackend",
    "MeasureResult",
    "RenderBackend",
    "TakumiBackend",
    "chromium_runtime_available",
    "detect_unsupported_takumi_css",
    "get_takumi_engine",
    "resolve_backend",
    "takumi_available",
]
