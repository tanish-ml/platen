"""MIT Lucide/Tabler offline core SVG icon registry and ``<os-icon>`` HtmlBlock expander."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from openstudio.styles.core import Style

if TYPE_CHECKING:
    from openstudio.packs.manager import PackManager

_BUILTIN_ICON_PATHS: dict[str, str] = {
    "zap": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    "bolt": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "star": (
        '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 '
        '12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>'
    ),
    "arrow-right": '<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    "sparkles": (
        '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z"/>'
        '<path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15z"/>'
    ),
    "layers": (
        '<polygon points="12 2 2 7 12 12 22 7 12 2"/>'
        '<polyline points="2 17 12 22 22 17"/>'
        '<polyline points="2 12 12 17 22 12"/>'
    ),
    "cpu": (
        '<rect x="4" y="4" width="16" height="16" rx="2"/>'
        '<rect x="9" y="9" width="6" height="6"/>'
        '<line x1="9" y1="1" x2="9" y2="4"/><line x1="15" y1="1" x2="15" y2="4"/>'
        '<line x1="9" y1="20" x2="9" y2="23"/><line x1="15" y1="20" x2="15" y2="23"/>'
    ),
    "globe": (
        '<circle cx="12" cy="12" r="10"/>'
        '<line x1="2" y1="12" x2="22" y2="12"/>'
        '<path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 '
        '15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>'
    ),
    "rocket": (
        '<path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 '
        '2.18 0 0 0-2.91-.09z"/>'
        '<path d="M12 15l-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 '
        '11a22.35 22.35 0 0 1-4 2z"/>'
    ),
    "heart": (
        '<path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 '
        '7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/>'
    ),
    "lock": (
        '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"/>'
        '<path d="M7 11V7a5 5 0 0 1 10 0v4"/>'
    ),
    "code": '<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>',
    "chart": (
        '<line x1="18" y1="20" x2="18" y2="10"/>'
        '<line x1="12" y1="20" x2="12" y2="4"/>'
        '<line x1="6" y1="20" x2="6" y2="14"/>'
    ),
    "chart-bar": (
        '<line x1="18" y1="20" x2="18" y2="10"/>'
        '<line x1="12" y1="20" x2="12" y2="4"/>'
        '<line x1="6" y1="20" x2="6" y2="14"/>'
    ),
    "play": '<polygon points="5 3 19 12 5 21 5 3"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "flame": (
        '<path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 '
        '2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3z"/>'
    ),
    "award": (
        '<circle cx="12" cy="8" r="7"/><polyline points="8.21 13.89 7 23 12 20 17 23 15.79 13.88"/>'
    ),
    "compass": (
        '<circle cx="12" cy="12" r="10"/>'
        '<polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/>'
    ),
    "terminal": '<polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/>',
}

_OS_ICON_TAG_RE = re.compile(
    r"""<os-icon\b([^>]*?)/?>(?:</os-icon>)?""",
    flags=re.IGNORECASE,
)
_ATTR_RE = re.compile(r"""([a-zA-Z_-]+)\s*=\s*['"]([^'"]+)['"]""")


def icon(
    name: str,
    *,
    color: str | None = None,
    size: int = 24,
    stroke_width: float = 2.0,
    style: Style | str | None = None,
    css_class: str = "",
    packs_dir: Path | None = None,
    manager: PackManager | None = None,
) -> str:
    """Resolve an offline-resilient SVG icon string harmonized to ``style`` tokens.

    Parameters
    ----------
    name : str
        Icon slug (for example ``"zap"``, ``"shield"``, ``"sparkles"``, ``"check"``).
    color : str or None, default=None
        Stroke hex color; inherits ``style.palette.accent_bright`` or ``"#F8FAFC"`` when ``None``.
    size : int, default=24
        Icon width and height in pixels.
    stroke_width : float, default=2.0
        SVG stroke width in pixels.
    style : Style or str or None, default=None
        Optional active ``Style`` supplying default accent stroke color.
    css_class : str, default=""
        Optional CSS class attribute added to the ``<svg>`` root element.
    packs_dir : Path or None, default=None
        Optional override directory for cached pack SVGs (defaults to ``~/.openstudio/packs``).
    manager : PackManager or None, default=None
        Optional ``PackManager`` whose ``packs_dir`` is searched first.

    Returns
    -------
    str
        Clean standalone inline ``<svg>`` markup ready for ``HtmlBlock`` or SVG export.
    """
    slug = name.strip().lower().replace("_", "-")
    resolved_color = color
    if resolved_color is None:
        if isinstance(style, Style):
            resolved_color = style.palette.accent_bright
        elif isinstance(style, str):
            resolved_color = Style.get(style).palette.accent_bright
        else:
            resolved_color = "#F8FAFC"

    search_root = (
        manager.packs_dir
        if manager is not None
        else (packs_dir if packs_dir is not None else Path.home() / ".openstudio" / "packs")
    )
    for pack_sub in ("lucide-core", "tabler-ui", "public-domain-stickers", "openmoji-stickers"):
        candidate = search_root / pack_sub / f"{slug}.svg"
        if candidate.is_file():
            raw_svg = candidate.read_text(encoding="utf-8")
            svg = re.sub(r'stroke="[^"]*"', f'stroke="{resolved_color}"', raw_svg)
            svg = re.sub(r'width="[^"]*"', f'width="{int(size)}"', svg, count=1)
            svg = re.sub(r'height="[^"]*"', f'height="{int(size)}"', svg, count=1)
            return svg

    inner = _BUILTIN_ICON_PATHS.get(slug, _BUILTIN_ICON_PATHS["sparkles"])
    cls_attr = f' class="{css_class}"' if css_class else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{int(size)}" height="{int(size)}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{resolved_color}" '
        f'stroke-width="{stroke_width:g}" stroke-linecap="round" stroke-linejoin="round"'
        f"{cls_attr}>{inner}</svg>"
    )


def expand_os_icons(
    markup: str,
    *,
    style: Style | str | None = None,
    manager: PackManager | None = None,
) -> str:
    """Replace ``<os-icon name="..." />`` custom tags in ``HtmlBlock`` markup with inline SVGs."""

    def _replace(match: re.Match[str]) -> str:
        attrs = dict(_ATTR_RE.findall(match.group(1)))
        icon_name = attrs.get("name", "sparkles")
        size_val = int(attrs.get("size", "24"))
        color_val = attrs.get("color")
        cls_val = attrs.get("class", "")
        sw_val = float(attrs.get("stroke-width", "2.0"))
        return icon(
            icon_name,
            color=color_val,
            size=size_val,
            stroke_width=sw_val,
            style=style,
            css_class=cls_val,
            manager=manager,
        )

    return _OS_ICON_TAG_RE.sub(_replace, markup)


def list_builtin_icons() -> tuple[str, ...]:
    """Return sorted names of all built-in offline core SVG icons."""
    return tuple(sorted(_BUILTIN_ICON_PATHS))


__all__ = ["expand_os_icons", "icon", "list_builtin_icons"]
