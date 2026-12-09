"""Typed document block models, page dimensions, and multi-page container structures."""

from __future__ import annotations

from collections.abc import Sequence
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
        """Resolve a preset string (``"A4"``, ``"LETTER"``, ``"16:9"``) or ``PageSize``.

        Parameters
        ----------
        size : str or PageSize
            Preset name string or explicit ``PageSize`` instance.

        Returns
        -------
        PageSize
            Resolved ``PageSize`` definition.

        Raises
        ------
        ValueError
            Raised when ``size`` is an unrecognized preset string.
        """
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
        """Serialize page dimensions and preset name into a JSON-compatible dictionary.

        Returns
        -------
        dict[str, Any]
            Dictionary containing ``name``, ``width``, and ``height``.
        """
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
        """Serialize block properties and solved bounds into a JSON-compatible dictionary.

        Returns
        -------
        dict[str, Any]
            Structured block state dictionary.
        """
        return {
            "id": self.id,
            "type": type(self).__name__,
            "space_after": self.space_after,
            "bounds": self.bounds.to_dict() if self.bounds is not None else None,
        }


@dataclass(slots=True)
class Heading(Block):
    """Represent a hierarchical section heading block (levels 1 through 6).

    Parameters
    ----------
    text : str, default=""
        Heading text content.
    level : int, default=1
        Semantic heading level in ``[1, 6]``.
    color : str, default="#0F172A"
        Hex foreground color string.
    align : str, default="left"
        Horizontal text alignment (``"left"``, ``"center"``, or ``"right"``).
    """

    text: str = ""
    level: int = 1
    color: str = "#0F172A"
    align: str = "left"

    def to_dict(self) -> dict[str, Any]:
        """Serialize heading block attributes into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data.update(
            {
                "text": self.text,
                "level": self.level,
                "color": self.color,
                "align": self.align,
            }
        )
        return data


@dataclass(slots=True)
class Paragraph(Block):
    """Represent a word-wrapped body paragraph block.

    Parameters
    ----------
    text : str, default=""
        Body copy text content.
    font_size : float, default=11.0
        Font size in typographic points.
    line_height : float, default=1.45
        Line-spacing multiplier relative to ``font_size``.
    color : str, default="#334155"
        Hex foreground color string.
    align : str, default="left"
        Horizontal text alignment (``"left"``, ``"center"``, or ``"right"``).
    """

    text: str = ""
    font_size: float = 11.0
    line_height: float = 1.45
    color: str = "#334155"
    align: str = "left"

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
            }
        )
        return data


@dataclass(slots=True)
class BulletList(Block):
    """Represent an indented bulleted list of wrapped text items.

    Parameters
    ----------
    items : Sequence[str], default=()
        Ordered sequence of bullet item strings.
    font_size : float, default=11.0
        Font size in typographic points.
    color : str, default="#334155"
        Hex foreground color string.
    indent : float, default=18.0
        Left bullet hanging indent in points.
    item_gap : float, default=6.0
        Vertical spacing between consecutive list items in points.
    """

    items: Sequence[str] = ()
    font_size: float = 11.0
    color: str = "#334155"
    indent: float = 18.0
    item_gap: float = 6.0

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
            }
        )
        return data


@dataclass(slots=True)
class Grid(Block):
    """Represent an N-column horizontal grid container laying out child blocks side-by-side.

    Parameters
    ----------
    blocks : Sequence[Block], default=()
        Child ``Block`` instances distributed across grid columns in row-major order.
    columns : int or Sequence[float], default=2
        Equal column count or explicit proportional column weight ratios.
    gap : float, default=16.0
        Horizontal and row gutter spacing between grid cells in points.
    """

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
    """Represent a structured data table with styled headers and zebra striping.

    Parameters
    ----------
    headers : Sequence[str], default=()
        Column header labels.
    rows : Sequence[Sequence[str]], default=()
        Two-dimensional sequence of string cell values.
    col_widths : Sequence[float] or None, default=None
        Optional explicit column widths or weights; defaults to equal widths.
    header_bg : str, default="#1E293B"
        Header row background hex color.
    header_fg : str, default="#FFFFFF"
        Header row text hex color.
    zebra_bg : str, default="#F8FAFC"
        Alternating even data-row background hex color.
    font_size : float, default=10.0
        Cell text font size in points.
    cell_padding : float, default=8.0
        Internal cell padding on all four edges in points.
    """

    headers: Sequence[str] = ()
    rows: Sequence[Sequence[str]] = ()
    col_widths: Sequence[float] | None = None
    header_bg: str = "#1E293B"
    header_fg: str = "#FFFFFF"
    zebra_bg: str = "#F8FAFC"
    font_size: float = 10.0
    cell_padding: float = 8.0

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
            }
        )
        return data


@dataclass(slots=True)
class CanvasEmbed(Block):
    """Represent a zero-copy in-memory ``RenderableCanvas`` figure embedded in a document.

    Parameters
    ----------
    canvas : RenderableCanvas or None, default=None
        Live ``Canvas`` (or protocol-compliant renderer) composited directly in memory.
    width : float or None, default=None
        Target display width in points; preserves aspect ratio when ``height`` is omitted.
    height : float or None, default=None
        Target display height in points.
    caption : str or None, default=None
        Optional figure caption rendered beneath the embedded canvas.
    align : str, default="center"
        Horizontal alignment within available column width (``"left"``, ``"center"``, ``"right"``).
    """

    canvas: RenderableCanvas | None = None
    width: float | None = None
    height: float | None = None
    caption: str | None = None
    align: str = "center"

    def to_dict(self) -> dict[str, Any]:
        """Serialize embedded canvas metadata into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data.update(
            {
                "canvas_id": self.canvas.id if self.canvas is not None else None,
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
    """Represent explicit vertical whitespace separating flow blocks.

    Parameters
    ----------
    height : float, default=16.0
        Vertical blank height in points.
    """

    height: float = 16.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize spacer height into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data["height"] = self.height
        return data


@dataclass(slots=True)
class Divider(Block):
    """Represent a horizontal rule divider spanning available content width.

    Parameters
    ----------
    thickness : float, default=1.0
        Stroke thickness in typographic points.
    color : str, default="#CBD5E1"
        Stroke hex color string.
    """

    thickness: float = 1.0
    color: str = "#CBD5E1"

    def to_dict(self) -> dict[str, Any]:
        """Serialize divider rule attributes into a JSON-compatible dictionary."""
        data = Block.to_dict(self)
        data.update({"thickness": self.thickness, "color": self.color})
        return data


@dataclass(slots=True)
class Page:
    """Represent a single page container inside a multi-page ``Document``.

    Parameters
    ----------
    index : int
        Zero-based page index in the document.
    size : PageSize
        Physical page dimensions in points.
    margins : Padding
        Four-edge printable area margins in points.
    background : str, default="#FFFFFF"
        Page background fill hex color string.
    blocks : list[Block], optional
        Ordered flow blocks explicitly assigned to or paginated onto this page.
    """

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
    "CanvasEmbed",
    "Divider",
    "Grid",
    "Heading",
    "Page",
    "PageSize",
    "Paragraph",
    "Spacer",
    "Table",
]
