"""OpenStudio headless AI-native creative and document productivity SDK.

The top-level namespace exposes the curated **Golden Surface** (``GOLDEN_API``) of
first-class primitives for Turn-1 design generation, while all power-user and low-level
modules remain cleanly organized under :mod:`platen.advanced` (with 100% backward-compatible
lazy top-level resolution via ``__getattr__``).
"""

from __future__ import annotations

import inspect
from typing import Any

from platen import advanced as _advanced
from platen.blocks import Scene
from platen.canvas import (
    Canvas,
    HtmlBlock,
    LatexBlock,
    MeshGradient,
    SurfaceShader,
    reformat,
)
from platen.canvas.html_tags import tag_schema_summary
from platen.charts import (
    AreaChart,
    BarChart,
    ConfusionMatrix,
    DonutChart,
    LineChart,
)
from platen.cookbook import plan_design
from platen.core.perf import GLOBAL_TELEMETRY, render_batch, telemetry_summary
from platen.document import Document
from platen.packs import icon
from platen.qa import diff_visual, render_contact_sheet
from platen.styles import Style
from platen.timeline import AnimatedHtmlClip, Timeline

GOLDEN_API: tuple[str, ...] = (
    "Canvas",
    "Document",
    "Timeline",
    "Style",
    "HtmlBlock",
    "AnimatedHtmlClip",
    "LatexBlock",
    "LineChart",
    "BarChart",
    "AreaChart",
    "DonutChart",
    "ConfusionMatrix",
    "MeshGradient",
    "SurfaceShader",
    "reformat",
    "render_contact_sheet",
    "diff_visual",
    "plan_design",
    "icon",
    "Scene",
)


def golden_surface_manifest() -> dict[str, Any]:
    """Return a compact JSON-serializable manifest of the curated Golden Surface API.

    Returns
    -------
    dict[str, Any]
        Dictionary containing ``version``, ``symbol_count``, ``symbols`` (signature + summary),
        and ``advanced_module`` guidance for progressive MCP discovery.
    """
    entries: list[dict[str, str]] = []
    g = globals()
    for name in GOLDEN_API:
        obj = g.get(name)
        if obj is None:
            continue
        try:
            sig = str(inspect.signature(obj))
        except (TypeError, ValueError):
            sig = "(...)"
        doc = (inspect.getdoc(obj) or "").splitlines()[0] if inspect.getdoc(obj) else ""
        entries.append({"name": name, "signature": f"{name}{sig}", "summary": doc})
    return {
        "version": "3.0.0-alpha",
        "symbol_count": len(entries),
        "symbols": entries,
        "advanced_module": "platen.advanced",
    }


def __getattr__(name: str) -> Any:
    """Resolve backward-compatible V1/V2 symbols lazily from :mod:`platen.advanced`."""
    if hasattr(_advanced, name):
        return getattr(_advanced, name)
    raise AttributeError(f"module 'platen' has no attribute {name!r}")


def __dir__() -> list[str]:
    """Advertise only the curated Golden Surface + manifest helper during introspection."""
    return sorted([*GOLDEN_API, "GOLDEN_API", "advanced", "golden_surface_manifest"])


__all__ = [
    "GLOBAL_TELEMETRY",
    "GOLDEN_API",
    "AnimatedHtmlClip",
    "AreaChart",
    "BarChart",
    "Canvas",
    "ConfusionMatrix",
    "Document",
    "DonutChart",
    "HtmlBlock",
    "LatexBlock",
    "LineChart",
    "MeshGradient",
    "Scene",
    "Style",
    "SurfaceShader",
    "Timeline",
    "diff_visual",
    "golden_surface_manifest",
    "icon",
    "plan_design",
    "reformat",
    "render_batch",
    "render_contact_sheet",
    "tag_schema_summary",
    "telemetry_summary",
]
