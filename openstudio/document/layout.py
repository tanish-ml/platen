"""Two-pass deterministic box-model layout and pagination solver for documents."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from openstudio.core.errors import LayoutOverflowError
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.core.geometry import Padding, Rect
from openstudio.document.blocks import (
    Block,
    BulletList,
    CanvasEmbed,
    Divider,
    Grid,
    Heading,
    Page,
    PageSize,
    Paragraph,
    Spacer,
    Table,
)

HEADING_FONT_SIZES: dict[int, float] = {
    1: 24.0,
    2: 18.0,
    3: 14.0,
    4: 12.0,
    5: 11.0,
    6: 10.5,
}
CAPTION_FONT_SIZE: float = 9.5
CAPTION_LINE_HEIGHT: float = 1.35
CAPTION_GAP: float = 6.0


@dataclass(frozen=True, slots=True)
class LayoutBox:
    """Represent a solved geometric box placement for a ``Block`` on a specific page.

    Parameters
    ----------
    block : Block
        Source document block measured and positioned by the solver.
    page_index : int
        Zero-based page index where this box is placed.
    rect : Rect
        Solved top-left origin ``(x, y)`` and ``(width, height)`` in page points.
    children : tuple[LayoutBox, ...], default=()
        Nested child layout boxes (for example ``Grid`` cells).
    """

    block: Block
    page_index: int
    rect: Rect
    children: tuple[LayoutBox, ...] = ()


def heading_font_size(level: int) -> float:
    """Return the typographic point size for a semantic heading level ``1..6``."""
    clamped = max(1, min(6, int(level)))
    return HEADING_FONT_SIZES[clamped]


def resolve_embed_dimensions(
    block: CanvasEmbed,
    avail_width: float,
    page_index: int,
) -> tuple[float, float]:
    """Compute display ``(width, height)`` in points for a ``CanvasEmbed`` block."""
    if block.canvas is None:
        w = min(avail_width, block.width) if block.width is not None else avail_width
        h = block.height if block.height is not None else 0.0
        return (max(0.0, w), max(0.0, h))

    src_w = float(block.canvas.width)
    src_h = float(block.canvas.height)
    aspect = src_h / src_w if src_w > 0.0 else 1.0

    if block.width is not None and block.height is not None:
        disp_w, disp_h = float(block.width), float(block.height)
    elif block.width is not None:
        disp_w = float(block.width)
        disp_h = disp_w * aspect
    elif block.height is not None:
        disp_h = float(block.height)
        disp_w = disp_h / aspect if aspect > 0.0 else avail_width
    else:
        disp_w = avail_width
        disp_h = disp_w * aspect

    if disp_w > avail_width + 1e-3:
        overflow = disp_w - avail_width
        raise LayoutOverflowError(
            f"CanvasEmbed {block.id!r} width {disp_w:.1f}pt exceeds printable width "
            f"{avail_width:.1f}pt by {overflow:.1f}pt on page {page_index + 1}.",
            remediation=(
                f"Reduce CanvasEmbed width to <= {avail_width:.1f}pt or omit width to auto-fit."
            ),
            details={
                "page_index": page_index,
                "block_id": block.id,
                "block_type": "CanvasEmbed",
                "axis": "horizontal",
                "overflow_pt": round(overflow, 2),
                "available_width": round(avail_width, 2),
                "required_width": round(disp_w, 2),
            },
        )
    return (disp_w, disp_h)


def resolve_table_col_widths(
    block: Table,
    avail_width: float,
    page_index: int,
) -> list[float]:
    """Compute column widths in points for a ``Table`` and validate horizontal fit."""
    num_cols = max(len(block.headers), max((len(r) for r in block.rows), default=0))
    if num_cols == 0:
        return []
    if block.col_widths is None:
        col_w = avail_width / float(num_cols)
        return [col_w] * num_cols
    if len(block.col_widths) != num_cols:
        raise ValueError(
            f"Table {block.id!r} col_widths length ({len(block.col_widths)}) "
            f"must match column count ({num_cols})."
        )
    widths = [float(w) for w in block.col_widths]
    total = sum(widths)
    if total > avail_width + 1e-3:
        overflow = total - avail_width
        raise LayoutOverflowError(
            f"Table {block.id!r} total column width {total:.1f}pt exceeds printable width "
            f"{avail_width:.1f}pt by {overflow:.1f}pt on page {page_index + 1}.",
            remediation=(
                f"Reduce col_widths so their sum is <= {avail_width:.1f}pt or set col_widths=None."
            ),
            details={
                "page_index": page_index,
                "block_id": block.id,
                "block_type": "Table",
                "axis": "horizontal",
                "overflow_pt": round(overflow, 2),
                "available_width": round(avail_width, 2),
                "required_width": round(total, 2),
            },
        )
    return widths


def resolve_grid_col_widths(block: Grid, avail_width: float) -> list[float]:
    """Resolve column widths in points for a ``Grid`` container."""
    if isinstance(block.columns, int):
        if block.columns <= 0:
            raise ValueError(f"Grid {block.id!r} columns must be >= 1, got {block.columns}.")
        weights = [1.0] * block.columns
    else:
        weights = [float(w) for w in block.columns]
        if not weights or any(w <= 0.0 for w in weights):
            raise ValueError(f"Grid {block.id!r} column weights must be positive floats.")
    total_gap = block.gap * max(0, len(weights) - 1)
    usable = max(1.0, avail_width - total_gap)
    weight_sum = sum(weights)
    return [usable * (w / weight_sum) for w in weights]


def _measure_block_height(block: Block, avail_width: float, page_index: int) -> float:
    """Measure intrinsic vertical height in points of a single ``Block`` at ``avail_width``."""
    if isinstance(block, Heading):
        size = heading_font_size(block.level)
        _, _, h = FontRegistry.wrap_and_measure_text(
            block.text,
            family="sans",
            style=FontStyle.BOLD,
            font_size=size,
            max_width=avail_width,
            line_height=1.25,
        )
        return h

    if isinstance(block, Paragraph):
        _, _, h = FontRegistry.wrap_and_measure_text(
            block.text,
            family="sans",
            style=FontStyle.REGULAR,
            font_size=block.font_size,
            max_width=avail_width,
            line_height=block.line_height,
        )
        return h

    if isinstance(block, BulletList):
        if not block.items:
            return 0.0
        text_width = max(20.0, avail_width - block.indent)
        total_h = 0.0
        for idx, item in enumerate(block.items):
            _, _, item_h = FontRegistry.wrap_and_measure_text(
                item,
                family="sans",
                style=FontStyle.REGULAR,
                font_size=block.font_size,
                max_width=text_width,
                line_height=1.4,
            )
            total_h += item_h
            if idx < len(block.items) - 1:
                total_h += block.item_gap
        return total_h

    if isinstance(block, Spacer):
        return max(0.0, float(block.height))

    if isinstance(block, Divider):
        return max(1.0, float(block.thickness))

    if isinstance(block, CanvasEmbed):
        _, disp_h = resolve_embed_dimensions(block, avail_width, page_index)
        if block.caption:
            _, _, cap_h = FontRegistry.wrap_and_measure_text(
                block.caption,
                family="sans",
                style=FontStyle.ITALIC,
                font_size=CAPTION_FONT_SIZE,
                max_width=avail_width,
                line_height=CAPTION_LINE_HEIGHT,
            )
            return disp_h + CAPTION_GAP + cap_h
        return disp_h

    if isinstance(block, Table):
        col_widths = resolve_table_col_widths(block, avail_width, page_index)
        if not col_widths:
            return 0.0
        total_h = 0.0
        if block.headers:
            header_h = 0.0
            for idx, col_w in enumerate(col_widths):
                text = block.headers[idx] if idx < len(block.headers) else ""
                inner_w = max(12.0, col_w - 2.0 * block.cell_padding)
                _, _, cell_h = FontRegistry.wrap_and_measure_text(
                    text,
                    family="sans",
                    style=FontStyle.BOLD,
                    font_size=block.font_size,
                    max_width=inner_w,
                    line_height=1.35,
                )
                header_h = max(header_h, cell_h + 2.0 * block.cell_padding)
            total_h += header_h

        for row in block.rows:
            row_h = 0.0
            for idx, col_w in enumerate(col_widths):
                text = row[idx] if idx < len(row) else ""
                inner_w = max(12.0, col_w - 2.0 * block.cell_padding)
                _, _, cell_h = FontRegistry.wrap_and_measure_text(
                    text,
                    family="sans",
                    style=FontStyle.REGULAR,
                    font_size=block.font_size,
                    max_width=inner_w,
                    line_height=1.35,
                )
                row_h = max(row_h, cell_h + 2.0 * block.cell_padding)
            total_h += row_h
        return total_h

    if isinstance(block, Grid):
        if not block.blocks:
            return 0.0
        col_widths = resolve_grid_col_widths(block, avail_width)
        n_cols = len(col_widths)
        total_h = 0.0
        for row_start in range(0, len(block.blocks), n_cols):
            row_blocks = block.blocks[row_start : row_start + n_cols]
            row_h = 0.0
            for col_idx, child in enumerate(row_blocks):
                child_h = _measure_block_height(child, col_widths[col_idx], page_index)
                row_h = max(row_h, child_h)
            total_h += row_h
            if row_start + n_cols < len(block.blocks):
                total_h += block.gap
        return total_h

    return 0.0


def _build_layout_box(
    block: Block,
    x: float,
    y: float,
    avail_width: float,
    height: float,
    page_index: int,
) -> LayoutBox:
    """Create a ``LayoutBox`` (and recursive child boxes for ``Grid``) and update ``bounds``."""
    rect = Rect(x=x, y=y, width=avail_width, height=height)
    block.bounds = rect

    if isinstance(block, Grid) and block.blocks:
        col_widths = resolve_grid_col_widths(block, avail_width)
        n_cols = len(col_widths)
        children: list[LayoutBox] = []
        cursor_y = y
        for row_start in range(0, len(block.blocks), n_cols):
            row_blocks = block.blocks[row_start : row_start + n_cols]
            row_h = 0.0
            child_heights: list[float] = []
            for col_idx, child in enumerate(row_blocks):
                ch = _measure_block_height(child, col_widths[col_idx], page_index)
                child_heights.append(ch)
                row_h = max(row_h, ch)

            cursor_x = x
            for col_idx, child in enumerate(row_blocks):
                cw = col_widths[col_idx]
                child_box = _build_layout_box(
                    child, cursor_x, cursor_y, cw, child_heights[col_idx], page_index
                )
                children.append(child_box)
                cursor_x += cw + block.gap
            cursor_y += row_h + block.gap
        return LayoutBox(block=block, page_index=page_index, rect=rect, children=tuple(children))

    return LayoutBox(block=block, page_index=page_index, rect=rect)


class DocumentLayoutSolver:
    """Solve deterministic block measurements, multi-column grids, and page breaks."""

    @classmethod
    def solve_with_backgrounds(
        cls,
        pages: Sequence[Page],
        size: PageSize,
        margins: Padding,
        *,
        auto_paginate: bool,
    ) -> tuple[list[list[LayoutBox]], list[str]]:
        """Execute two-pass layout solving and return solved pages with page backgrounds.

        Parameters
        ----------
        pages : Sequence[Page]
            Logical pages and their ordered ``Block`` sequences.
        size : PageSize
            Default page size in points.
        margins : Padding
            Four-edge printable area inset margins in points.
        auto_paginate : bool
            Automatically spill overflowing blocks onto continuation pages when ``True``;
            raise ``LayoutOverflowError`` when ``False``.

        Returns
        -------
        tuple[list[list[LayoutBox]], list[str]]
            ``(solved_pages, page_backgrounds)`` aligned by physical page index.

        Raises
        ------
        LayoutOverflowError
            Raised when a block exceeds printable vertical or horizontal bounds and
            ``auto_paginate`` cannot resolve the overflow.
        """
        if not pages:
            return ([[]], ["#FFFFFF"])

        solved_pages: list[list[LayoutBox]] = []
        backgrounds: list[str] = []

        for logical_page in pages:
            page_size = logical_page.size
            page_margins = logical_page.margins
            content = Rect(0.0, 0.0, page_size.width, page_size.height).inset(page_margins)
            current_boxes: list[LayoutBox] = []
            solved_pages.append(current_boxes)
            backgrounds.append(logical_page.background)
            phys_idx = len(solved_pages) - 1
            cursor_y = content.top

            for block in logical_page.blocks:
                block_h = _measure_block_height(block, content.width, phys_idx)
                if block_h > content.height + 1e-3:
                    overflow = block_h - content.height
                    raise LayoutOverflowError(
                        f"Block {block.id!r} ({type(block).__name__}) height {block_h:.1f}pt "
                        f"exceeds full printable page height {content.height:.1f}pt by "
                        f"{overflow:.1f}pt on page {phys_idx + 1}.",
                        remediation=(
                            "Reduce block content, font_size, or CanvasEmbed height so it fits "
                            f"within {content.height:.1f}pt."
                        ),
                        details={
                            "page_index": phys_idx,
                            "block_id": block.id,
                            "block_type": type(block).__name__,
                            "axis": "vertical",
                            "overflow_pt": round(overflow, 2),
                            "available_height": round(content.height, 2),
                            "required_height": round(block_h, 2),
                        },
                    )

                if cursor_y + block_h > content.bottom + 1e-3:
                    if auto_paginate and current_boxes:
                        current_boxes = []
                        solved_pages.append(current_boxes)
                        backgrounds.append(logical_page.background)
                        phys_idx = len(solved_pages) - 1
                        cursor_y = content.top
                    else:
                        available_h = max(0.0, content.bottom - cursor_y)
                        overflow = (cursor_y + block_h) - content.bottom
                        raise LayoutOverflowError(
                            f"Block {block.id!r} ({type(block).__name__}) overflows page "
                            f"{phys_idx + 1} bottom margin by {overflow:.1f}pt "
                            f"(required={block_h:.1f}pt, available={available_h:.1f}pt).",
                            remediation=(
                                "Call doc.add_page() to place overflowing blocks on a new page, "
                                "reduce font_size/space_after/CanvasEmbed height, or enable "
                                "auto_paginate=True."
                            ),
                            details={
                                "page_index": phys_idx,
                                "block_id": block.id,
                                "block_type": type(block).__name__,
                                "axis": "vertical",
                                "overflow_pt": round(overflow, 2),
                                "available_height": round(available_h, 2),
                                "required_height": round(block_h, 2),
                            },
                        )

                box = _build_layout_box(
                    block, content.left, cursor_y, content.width, block_h, phys_idx
                )
                current_boxes.append(box)
                trailing = 0.0 if isinstance(block, Spacer) else max(0.0, block.space_after)
                cursor_y += block_h + trailing

        return solved_pages, backgrounds

    @classmethod
    def solve(
        cls,
        pages: Sequence[Page],
        size: PageSize,
        margins: Padding,
        *,
        auto_paginate: bool,
    ) -> list[list[LayoutBox]]:
        """Execute two-pass intrinsic measurement and vertical/grid placement across pages.

        Parameters
        ----------
        pages : Sequence[Page]
            Logical pages and their ordered ``Block`` sequences.
        size : PageSize
            Default page size in points.
        margins : Padding
            Four-edge printable area inset margins in points.
        auto_paginate : bool
            Automatically spill overflowing blocks onto continuation pages when ``True``;
            raise ``LayoutOverflowError`` when ``False``.

        Returns
        -------
        list[list[LayoutBox]]
            Per-page lists of solved ``LayoutBox`` placements.

        Raises
        ------
        LayoutOverflowError
            Raised when a block exceeds printable vertical or horizontal bounds and
            ``auto_paginate`` cannot resolve the overflow.
        """
        solved_pages, _ = cls.solve_with_backgrounds(
            pages, size, margins, auto_paginate=auto_paginate
        )
        return solved_pages


__all__ = ["DocumentLayoutSolver", "LayoutBox"]
