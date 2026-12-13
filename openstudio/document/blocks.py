"""Typed document block models, page dimensions, and multi-page container structures."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar
from uuid import uuid4

from openstudio.core.geometry import Padding, Rect
from openstudio.core.protocols import RenderableCanvas


def _default_block_id() -> str:
    """Generate a unique fallback block identifier."""
    return f"block_{uuid4().hex[:8]}"


@dataclass(frozen=True, slots=True)
class PageSize:
    """Represent physical or presentation page dimensions in typographic points (1/72 in).

    Parameters
    ----------
    width : float
        Page width in points.
    height : float
        Page height in points.
    name : str, default="custom"
        Human-readable preset identifier (for example ``"A4"``, ``"LETTER"``, ``"16:9"``).
    """

    width: float
    height: float
    name: str = "custom"

    A4: ClassVar[PageSize]
    LETTER: ClassVar[PageSize]
    SLIDE_16_9: ClassVar[PageSize]

    def __post_init__(self) -> None:
        """Validate positive page dimensions."""
        if self.width <= 0.0 or self.height <= 0.0:
            raise ValueError(
                f"PageSize dimensions must be positive, got {self.width}x{self.height}"
            )

    @classmethod
    def resolve(cls, size: str | PageSize) -> PageSize:
        """Resolve a preset string (``"A4"``, ``"LETTER"``, ``"16:9"``) or ``PageSize``."""
        if isinstance(size, PageSize):
            return size
        key = size.strip().upper()
        presets: dict[str, PageSize] = {
            "A4": cls.A4,
            "LETTER": cls.LETTER,
            "16:9": cls.SLIDE_16_9,
            "SLIDE_16_9": cls.SLIDE_16_9,
        }
        if key not in presets:
            raise ValueError(
                f"Unknown page size preset {size!r}. Expected one of {sorted(presets.keys())}."
            )
        return presets[key]

    def to_dict(self) -> dict[str, Any]:
        """Serialize page dimensions and preset name into a JSON-compatible dictionary."""
        return {"name": self.name, "width": self.width, "height": self.height}


PageSize.A4 = PageSize(width=595.2756, height=841.8898, name="A4")
PageSize.LETTER = PageSize(width=612.0, height=792.0, name="LETTER")
PageSize.SLIDE_16_9 = PageSize(width=960.0, height=540.0, name="16:9")


@dataclass(slots=True, kw_only=True)
class Block:
    """Represent a base flowable layout block inside a ``Document`` page tree.

    Parameters
    ----------
    id : str, optional
        Unique block identifier within its parent ``Document``; auto-generated if omitted.
    space_after : float, default=12.0
        Vertical trailing spacing in points below the block.
    bounds : Rect or None, default=None
        Computed page-space bounding box populated by ``DocumentLayoutSolver``.
    """

    id: str = field(default_factory=_default_block_id)
    space_after: float = 12.0
    bounds: Rect | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize block properties and solved bounds into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "type": type(self).__name__,
            "space_after": self.space_after,
            "bounds": self.bounds.to_dict() if self.bounds is not None else None,
        }


@dataclass(slots=True)
class Heading(Block):
    """Represent a hierarchical section heading block (levels 1 through 6)."""

    text: str = ""
    level: int = 1
    color: str = "#0F172A"
    align: str = "left"
    keep_with_next: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize heading block attributes into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data.update(
            {
                "text": self.text,
                "level": self.level,
                "color": self.color,
                "align": self.align,
                "keep_with_next": self.keep_with_next,
            }
        )
        return data


@dataclass(slots=True)
class Paragraph(Block):
    """Represent a word-wrapped body paragraph block with optional hyperlink URI."""

    text: str = ""
    font_size: float = 11.0
    line_height: float = 1.45
    color: str = "#334155"
    align: str = "left"
    link_url: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize paragraph block attributes into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data.update(
            {
                "text": self.text,
                "font_size": self.font_size,
                "line_height": self.line_height,
                "color": self.color,
                "align": self.align,
                "link_url": self.link_url,
            }
        )
        return data


@dataclass(slots=True)
class BulletList(Block):
    """Represent an indented bulleted list of wrapped text items."""

    items: Sequence[str] = ()
    font_size: float = 11.0
    color: str = "#334155"
    indent: float = 18.0
    item_gap: float = 6.0
    ordered: bool = False
    start_index: int = 1

    def to_dict(self) -> dict[str, Any]:
        """Serialize bullet list attributes into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data.update(
            {
                "items": list(self.items),
                "font_size": self.font_size,
                "color": self.color,
                "indent": self.indent,
                "item_gap": self.item_gap,
                "ordered": self.ordered,
                "start_index": self.start_index,
            }
        )
        return data


@dataclass(slots=True)
class Grid(Block):
    """Represent an N-column horizontal grid container laying out child blocks side-by-side."""

    blocks: Sequence[Block] = ()
    columns: int | Sequence[float] = 2
    gap: float = 16.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize grid container and child blocks into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        cols: int | list[float] = (
            self.columns if isinstance(self.columns, int) else list(self.columns)
        )
        data.update(
            {
                "columns": cols,
                "gap": self.gap,
                "blocks": [child.to_dict() for child in self.blocks],
            }
        )
        return data


@dataclass(slots=True)
class Table(Block):
    """Represent a structured data table with styled headers and zebra striping."""

    headers: Sequence[str] = ()
    rows: Sequence[Sequence[str]] = ()
    col_widths: Sequence[float] | None = None
    header_bg: str = "#1E293B"
    header_fg: str = "#FFFFFF"
    zebra_bg: str = "#F8FAFC"
    font_size: float = 10.0
    cell_padding: float = 8.0
    repeat_header: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize table headers, rows, and styling into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data.update(
            {
                "headers": list(self.headers),
                "rows": [list(row) for row in self.rows],
                "col_widths": list(self.col_widths) if self.col_widths is not None else None,
                "header_bg": self.header_bg,
                "header_fg": self.header_fg,
                "zebra_bg": self.zebra_bg,
                "font_size": self.font_size,
                "cell_padding": self.cell_padding,
                "repeat_header": self.repeat_header,
            }
        )
        return data


@dataclass(slots=True)
class Chart(Block):
    """Represent a native vector bar, line, or donut chart rendered directly into PDF.

    Parameters
    ----------
    kind : str, default="bar"
        Chart visualization type (``"bar"``, ``"line"``, or ``"donut"``).
    labels : Sequence[str], default=()
        Category axis labels or donut slice names.
    series : Mapping[str, Sequence[float]], optional
        Named numeric series mapping series label to values aligned with ``labels``.
    title : str or None, default=None
        Optional chart title rendered above the plot area.
    colors : Sequence[str] or None, default=None
        Optional custom hex color palette for series or donut slices.
    height : float, default=180.0
        Total chart height in typographic points.
    """

    kind: str = "bar"
    labels: Sequence[str] = ()
    series: Mapping[str, Sequence[float]] = field(default_factory=dict)
    title: str | None = None
    colors: Sequence[str] | None = None
    height: float = 180.0
    keep_together: bool = True

    def __post_init__(self) -> None:
        """Validate chart kind and height."""
        if self.kind not in {"bar", "line", "donut"}:
            raise ValueError(f"Chart kind must be 'bar', 'line', or 'donut', got {self.kind!r}.")
        if self.height <= 0.0:
            raise ValueError(f"Chart height must be > 0.0, got {self.height}.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize chart specification into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data.update(
            {
                "kind": self.kind,
                "labels": list(self.labels),
                "series": {k: [float(v) for v in vals] for k, vals in self.series.items()},
                "title": self.title,
                "colors": list(self.colors) if self.colors is not None else None,
                "height": self.height,
            }
        )
        return data


@dataclass(slots=True)
class Callout(Block):
    """Represent a highlighted executive callout card with semantic variant styling.

    Parameters
    ----------
    title : str, default=""
        Callout card heading text.
    body : str, default=""
        Wrapped callout body text.
    variant : str, default="info"
        Semantic palette variant (``"info"``, ``"success"``, ``"warning"``, or ``"accent"``).
    font_size : float, default=10.5
        Body text font size in points.
    padding : float, default=12.0
        Interior card padding in points.
    """

    title: str = ""
    body: str = ""
    variant: str = "info"
    font_family: str = "sans"
    font_size: float = 10.5
    padding: float = 12.0
    link_url: str | None = None
    keep_together: bool = True

    def __post_init__(self) -> None:
        """Validate callout semantic variant."""
        if self.variant not in {"info", "success", "warning", "accent"}:
            raise ValueError(
                f"Callout variant must be 'info', 'success', 'warning', or 'accent', "
                f"got {self.variant!r}."
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize callout card attributes into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data.update(
            {
                "title": self.title,
                "body": self.body,
                "variant": self.variant,
                "font_size": self.font_size,
                "padding": self.padding,
                "link_url": self.link_url,
            }
        )
        return data


@dataclass(slots=True)
class CanvasEmbed(Block):
    """Represent a zero-copy in-memory ``RenderableCanvas`` figure embedded in a document."""

    canvas: RenderableCanvas | None = None
    width: float | None = None
    height: float | None = None
    caption: str | None = None
    align: str = "center"
    keep_together: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize embedded canvas metadata into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data.update(
            {
                "canvas_id": (
                    getattr(self.canvas, "id", type(self.canvas).__name__)
                    if self.canvas is not None
                    else None
                ),
                "canvas_size": (
                    [self.canvas.width, self.canvas.height] if self.canvas is not None else None
                ),
                "width": self.width,
                "height": self.height,
                "caption": self.caption,
                "align": self.align,
            }
        )
        return data


@dataclass(slots=True)
class Spacer(Block):
    """Represent explicit vertical whitespace separating flow blocks."""

    height: float = 16.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize spacer height into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data["height"] = self.height
        return data


@dataclass(slots=True)
class Divider(Block):
    """Represent a horizontal rule divider spanning available content width."""

    thickness: float = 1.0
    color: str = "#CBD5E1"

    def to_dict(self) -> dict[str, Any]:
        """Serialize divider rule attributes into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data.update({"thickness": self.thickness, "color": self.color})
        return data


@dataclass(slots=True)
class PageBreak(Block):
    """Represent an explicit page break forcing subsequent blocks onto a new page."""

    space_after: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize page break metadata into a JSON-compatible dictionary."""
        return Block.to_dict(self)


@dataclass(slots=True)
class TableOfContents(Block):
    """Represent an auto-numbered Table of Contents resolved during two-pass layout.

    Parameters
    ----------
    title : str, default="Table of Contents"
        Heading text rendered above the table of contents entries.
    font_size : float, default=10.5
        Font size in points for table of contents entries.
    max_level : int, default=3
        Maximum heading level (``1..6``) included in the generated entries.
    entries : list[tuple[int, str, int]], optional
        Resolved ``(level, heading_text, page_number)`` tuples populated by
        ``DocumentLayoutSolver``.
    """

    title: str = "Table of Contents"
    font_size: float = 10.5
    max_level: int = 3
    entries: list[tuple[int, str, int]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize Table of Contents configuration and resolved entries."""
        data = Block.to_dict(self)
        data.update(
            {
                "title": self.title,
                "font_size": self.font_size,
                "max_level": self.max_level,
                "entries": [
                    {"level": lvl, "text": txt, "page": pg} for lvl, txt, pg in self.entries
                ],
            }
        )
        return data


@dataclass(slots=True)
class MetricStrip(Block):
    """Represent a horizontal KPI metric card strip showing ``(label, value, delta)`` tuples.

    Parameters
    ----------
    metrics : Sequence[tuple[str, str, str]], optional
        Ordered KPI entries as ``(label, primary_value, delta_badge)``.
    accent_color : str, default="#0284C7"
        Accent hex color for KPI values and card accents.
    bg_color : str, default="#F8FAFC"
        Card background tint hex color.
    height : float, default=68.0
        Fixed KPI strip height in typographic points.
    """

    metrics: Sequence[tuple[str, str, str]] = ()
    accent_color: str = "#0284C7"
    bg_color: str = "#F8FAFC"
    height: float = 68.0
    keep_together: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize KPI metric strip entries and colors into a JSON-compatible dict."""
        data = Block.to_dict(self)
        data.update(
            {
                "metrics": [list(m) for m in self.metrics],
                "accent_color": self.accent_color,
                "bg_color": self.bg_color,
                "height": self.height,
            }
        )
        return data


@dataclass(slots=True)
class Footnote(Block):
    """Represent a page footnote rendered above the running footer on its referencing page.

    Parameters
    ----------
    ref_id : str, default="1"
        Footnote reference marker (for example ``"1"`` or ``"*"``).
    text : str, default=""
        Footnote explanatory text.
    font_size : float, default=8.5
        Footnote font size in typographic points.
    """

    ref_id: str = "1"
    text: str = ""
    font_size: float = 8.5
    space_after: float = 4.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize footnote reference ID and text into a JSON-compatible dict."""
        data = Block.to_dict(self)
        data.update({"ref_id": self.ref_id, "text": self.text, "font_size": self.font_size})
        return data


@dataclass(slots=True)
class Page:
    """Represent a single page container inside a multi-page ``Document``."""

    index: int
    size: PageSize
    margins: Padding
    background: str = "#FFFFFF"
    blocks: list[Block] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize page dimensions, background, and child blocks into a dict."""
        return {
            "index": self.index,
            "size": self.size.to_dict(),
            "margins": self.margins.to_dict(),
            "background": self.background,
            "block_count": len(self.blocks),
            "blocks": [block.to_dict() for block in self.blocks],
        }


__all__ = [
    "Block",
    "BulletList",
    "Callout",
    "CanvasEmbed",
    "Chart",
    "Divider",
    "Footnote",
    "Grid",
    "Heading",
    "MetricStrip",
    "Page",
    "PageBreak",
    "PageSize",
    "Paragraph",
    "Spacer",
    "Table",
    "TableOfContents",
]
