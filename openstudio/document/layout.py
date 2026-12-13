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
    Callout,
    CanvasEmbed,
    Chart,
    Divider,
    Footnote,
    Grid,
    Heading,
    MetricStrip,
    Page,
    PageBreak,
    PageSize,
    Paragraph,
    Spacer,
    Table,
    TableOfContents,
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
HEADER_RESERVE_PT: float = 24.0
FOOTER_RESERVE_PT: float = 24.0


@dataclass(frozen=True, slots=True)
class LayoutBox:
    """Represent a solved geometric box placement for a ``Block`` on a specific page."""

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

    if isinstance(block, PageBreak):
        return 0.0

    if isinstance(block, TableOfContents):
        total_h = 0.0
        if block.title:
            _, _, th = FontRegistry.wrap_and_measure_text(
                block.title,
                family="sans",
                style=FontStyle.BOLD,
                font_size=14.0,
                max_width=avail_width,
                line_height=1.25,
            )
            total_h += th + 8.0
        row_step = block.font_size * 1.45
        total_h += max(1, len(block.entries)) * row_step
        return total_h

    if isinstance(block, Chart):
        return float(block.height)

    if isinstance(block, MetricStrip):
        return float(block.height) if block.metrics else 0.0

    if isinstance(block, Footnote):
        _, _, fh = FontRegistry.wrap_and_measure_text(
            f"[{block.ref_id}] {block.text}",
            family="sans",
            style=FontStyle.REGULAR,
            font_size=block.font_size,
            max_width=avail_width,
            line_height=1.35,
        )
        return fh

    if isinstance(block, Callout):
        inner_w = max(24.0, avail_width - 2.0 * block.padding - 6.0)
        total_h = 2.0 * block.padding
        if block.title:
            _, _, th = FontRegistry.wrap_and_measure_text(
                block.title,
                family="sans",
                style=FontStyle.BOLD,
                font_size=block.font_size + 1.0,
                max_width=inner_w,
                line_height=1.3,
            )
            total_h += th + (4.0 if block.body else 0.0)
        if block.body:
            _, _, bh = FontRegistry.wrap_and_measure_text(
                block.body,
                family=block.font_family,
                style=FontStyle.REGULAR,
                font_size=block.font_size,
                max_width=inner_w,
                line_height=1.4,
            )
            total_h += bh
        return total_h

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


def _measure_table_parts(
    block: Table,
    avail_width: float,
    page_index: int,
) -> tuple[float, list[float]]:
    """Measure header height and per-row heights in points for a ``Table`` block."""
    col_widths = resolve_table_col_widths(block, avail_width, page_index)
    if not col_widths:
        return (0.0, [])
    header_h = 0.0
    if block.headers:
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

    row_heights: list[float] = []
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
        row_heights.append(row_h)
    return (header_h, row_heights)


def _min_keep_with_next_height(
    next_block: Block,
    avail_width: float,
    content_height: float,
    page_index: int,
) -> float:
    """Return the minimum vertical height required to avoid orphaning a preceding heading."""
    if isinstance(next_block, PageBreak):
        return 0.0
    if isinstance(next_block, Table):
        header_h, row_heights = _measure_table_parts(next_block, avail_width, page_index)
        first_row = row_heights[0] if row_heights else 0.0
        return min(content_height, header_h + first_row)
    return min(content_height, _measure_block_height(next_block, avail_width, page_index))


class DocumentLayoutSolver:
    """Solve deterministic block measurements, multi-column grids, and page breaks."""

    @classmethod
    def _solve_single_pass(
        cls,
        pages: Sequence[Page],
        *,
        auto_paginate: bool,
        has_header: bool,
        has_footer: bool,
    ) -> tuple[list[list[LayoutBox]], list[str]]:
        """Execute a single pagination pass over logical pages."""
        solved_pages: list[list[LayoutBox]] = []
        backgrounds: list[str] = []

        for logical_page in pages:
            page_size = logical_page.size
            pm = logical_page.margins
            eff_margins = Padding(
                top=pm.top + (HEADER_RESERVE_PT if has_header else 0.0),
                right=pm.right,
                bottom=pm.bottom + (FOOTER_RESERVE_PT if has_footer else 0.0),
                left=pm.left,
            )
            content = Rect(0.0, 0.0, page_size.width, page_size.height).inset(eff_margins)
            current_boxes: list[LayoutBox] = []
            solved_pages.append(current_boxes)
            backgrounds.append(logical_page.background)
            phys_idx = len(solved_pages) - 1
            cursor_y = content.top

            def _start_new_page(
                bg: str = logical_page.background, top: float = content.top
            ) -> None:
                nonlocal current_boxes, phys_idx, cursor_y
                current_boxes = []
                solved_pages.append(current_boxes)
                backgrounds.append(bg)
                phys_idx = len(solved_pages) - 1
                cursor_y = top

            blocks = [b for b in logical_page.blocks if not isinstance(b, Footnote)]
            page_footnotes = [b for b in logical_page.blocks if isinstance(b, Footnote)]
            footnote_reserve = 0.0
            if page_footnotes:
                footnote_reserve = 10.0 + sum(
                    _measure_block_height(fn, content.width, phys_idx) + max(0.0, fn.space_after)
                    for fn in page_footnotes
                )
                content = Rect(
                    content.x,
                    content.y,
                    content.width,
                    max(40.0, content.height - footnote_reserve),
                )
            for b_idx, block in enumerate(blocks):
                if isinstance(block, PageBreak):
                    _start_new_page()
                    continue

                # Cross-page Paragraph splitting when auto_paginate is active
                if isinstance(block, Paragraph) and auto_paginate:
                    lines, _, para_h = FontRegistry.wrap_and_measure_text(
                        block.text,
                        family="sans",
                        style=FontStyle.REGULAR,
                        font_size=block.font_size,
                        max_width=content.width,
                        line_height=block.line_height,
                    )
                    if cursor_y + para_h > content.bottom + 1e-3 and len(lines) > 1:
                        line_step = max(1.0, block.font_size * block.line_height)
                        line_cursor = 0
                        part_idx = 0
                        while line_cursor < len(lines):
                            avail_h = content.bottom - cursor_y
                            fit_lines = int(avail_h // line_step)
                            if fit_lines <= 0:
                                if current_boxes:
                                    _start_new_page()
                                    avail_h = content.bottom - cursor_y
                                    fit_lines = max(1, int(avail_h // line_step))
                                else:
                                    fit_lines = 1
                            chunk_lines = lines[line_cursor : line_cursor + fit_lines]
                            line_cursor += len(chunk_lines)
                            is_last = line_cursor >= len(lines)
                            chunk_h = float(len(chunk_lines)) * line_step
                            chunk_para = Paragraph(
                                text="\n".join(chunk_lines),
                                font_size=block.font_size,
                                line_height=block.line_height,
                                color=block.color,
                                align=block.align,
                                link_url=block.link_url,
                                id=block.id if part_idx == 0 else f"{block.id}_p{part_idx + 1}",
                                space_after=block.space_after if is_last else 0.0,
                            )
                            box = _build_layout_box(
                                chunk_para,
                                content.left,
                                cursor_y,
                                content.width,
                                chunk_h,
                                phys_idx,
                            )
                            if part_idx == 0:
                                block.bounds = box.rect
                            current_boxes.append(box)
                            cursor_y += chunk_h + (max(0.0, block.space_after) if is_last else 0.0)
                            part_idx += 1
                            if not is_last:
                                _start_new_page()
                        continue

                # Cross-page BulletList splitting at item boundaries when auto_paginate is active
                if isinstance(block, BulletList) and auto_paginate and len(block.items) > 1:
                    list_h = _measure_block_height(block, content.width, phys_idx)
                    if cursor_y + list_h > content.bottom + 1e-3:
                        text_w = max(20.0, content.width - block.indent)
                        item_heights = [
                            FontRegistry.wrap_and_measure_text(
                                item,
                                family="sans",
                                style=FontStyle.REGULAR,
                                font_size=block.font_size,
                                max_width=text_w,
                                line_height=1.4,
                            )[2]
                            for item in block.items
                        ]
                        item_cursor = 0
                        part_idx = 0
                        while item_cursor < len(block.items):
                            avail_h = content.bottom - cursor_y
                            if item_heights[item_cursor] > avail_h + 1e-3 and current_boxes:
                                _start_new_page()
                                avail_h = content.bottom - cursor_y
                            chunk_items: list[str] = []
                            chunk_h = 0.0
                            while item_cursor < len(block.items):
                                ih = item_heights[item_cursor]
                                gap_add = block.item_gap if chunk_items else 0.0
                                if chunk_items and chunk_h + gap_add + ih > avail_h + 1e-3:
                                    break
                                chunk_items.append(block.items[item_cursor])
                                chunk_h += gap_add + ih
                                item_cursor += 1
                            is_last = item_cursor >= len(block.items)
                            chunk_list = BulletList(
                                items=chunk_items,
                                font_size=block.font_size,
                                color=block.color,
                                indent=block.indent,
                                item_gap=block.item_gap,
                                id=block.id if part_idx == 0 else f"{block.id}_p{part_idx + 1}",
                                space_after=block.space_after if is_last else 0.0,
                            )
                            box = _build_layout_box(
                                chunk_list,
                                content.left,
                                cursor_y,
                                content.width,
                                chunk_h,
                                phys_idx,
                            )
                            if part_idx == 0:
                                block.bounds = box.rect
                            current_boxes.append(box)
                            cursor_y += chunk_h + (max(0.0, block.space_after) if is_last else 0.0)
                            part_idx += 1
                            if not is_last:
                                _start_new_page()
                        continue

                # Multi-page split table support when auto_paginate is active
                if isinstance(block, Table) and auto_paginate:
                    header_h, row_heights = _measure_table_parts(block, content.width, phys_idx)
                    total_table_h = header_h + sum(row_heights)
                    if cursor_y + total_table_h > content.bottom + 1e-3 and row_heights:
                        min_chunk_h = header_h + row_heights[0]
                        if min_chunk_h > content.height + 1e-3:
                            overflow = min_chunk_h - content.height
                            raise LayoutOverflowError(
                                f"Table {block.id!r} header + first row ({min_chunk_h:.1f}pt) "
                                f"exceeds printable height {content.height:.1f}pt.",
                                remediation="Reduce table font_size or cell_padding.",
                                details={
                                    "page_index": phys_idx,
                                    "block_id": block.id,
                                    "block_type": "Table",
                                    "axis": "vertical",
                                    "overflow_pt": round(overflow, 2),
                                    "available_height": round(content.height, 2),
                                    "required_height": round(min_chunk_h, 2),
                                },
                            )
                        row_cursor = 0
                        part_idx = 0
                        while row_cursor < len(block.rows):
                            include_hdr = bool(block.headers) and (
                                part_idx == 0 or block.repeat_header
                            )
                            hdr_h = header_h if include_hdr else 0.0
                            avail_h = content.bottom - cursor_y
                            if hdr_h + row_heights[row_cursor] > avail_h + 1e-3:
                                if current_boxes:
                                    _start_new_page()
                                    avail_h = content.bottom - cursor_y
                                else:
                                    overflow = (hdr_h + row_heights[row_cursor]) - avail_h
                                    raise LayoutOverflowError(
                                        f"Table {block.id!r} row {row_cursor} exceeds page height.",
                                        remediation="Reduce table font_size or cell_padding.",
                                        details={
                                            "page_index": phys_idx,
                                            "block_id": block.id,
                                            "block_type": "Table",
                                            "axis": "vertical",
                                            "overflow_pt": round(overflow, 2),
                                            "available_height": round(avail_h, 2),
                                            "required_height": round(
                                                hdr_h + row_heights[row_cursor], 2
                                            ),
                                        },
                                    )
                            chunk_rows: list[Sequence[str]] = []
                            chunk_h = hdr_h
                            while row_cursor < len(block.rows):
                                next_rh = row_heights[row_cursor]
                                if chunk_rows and chunk_h + next_rh > avail_h + 1e-3:
                                    break
                                chunk_rows.append(block.rows[row_cursor])
                                chunk_h += next_rh
                                row_cursor += 1
                            chunk_block = Table(
                                headers=list(block.headers) if include_hdr else [],
                                rows=[list(r) for r in chunk_rows],
                                col_widths=(
                                    list(block.col_widths) if block.col_widths is not None else None
                                ),
                                header_bg=block.header_bg,
                                header_fg=block.header_fg,
                                zebra_bg=block.zebra_bg,
                                font_size=block.font_size,
                                cell_padding=block.cell_padding,
                                repeat_header=block.repeat_header,
                                id=block.id if part_idx == 0 else f"{block.id}_p{part_idx + 1}",
                                space_after=(
                                    block.space_after if row_cursor >= len(block.rows) else 0.0
                                ),
                            )
                            box = _build_layout_box(
                                chunk_block,
                                content.left,
                                cursor_y,
                                content.width,
                                chunk_h,
                                phys_idx,
                            )
                            if part_idx == 0:
                                block.bounds = box.rect
                            current_boxes.append(box)
                            cursor_y += chunk_h + (
                                max(0.0, block.space_after)
                                if row_cursor >= len(block.rows)
                                else 0.0
                            )
                            part_idx += 1
                            if row_cursor < len(block.rows):
                                _start_new_page()
                        continue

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

                # Heading orphan prevention (keep_with_next)
                if (
                    auto_paginate
                    and isinstance(block, Heading)
                    and block.keep_with_next
                    and current_boxes
                    and b_idx + 1 < len(blocks)
                ):
                    next_blk = blocks[b_idx + 1]
                    next_min_h = _min_keep_with_next_height(
                        next_blk, content.width, content.height, phys_idx
                    )
                    needed = block_h + max(0.0, block.space_after) + next_min_h
                    if (
                        cursor_y + needed > content.bottom + 1e-3
                        and needed <= content.height + 1e-3
                    ):
                        _start_new_page()

                if cursor_y + block_h > content.bottom + 1e-3:
                    if auto_paginate and current_boxes:
                        _start_new_page()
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

            if page_footnotes:
                fn_y = content.bottom + 8.0
                for fn in page_footnotes:
                    fn_h = _measure_block_height(fn, content.width, phys_idx)
                    fn_box = _build_layout_box(
                        fn, content.left, fn_y, content.width, fn_h, phys_idx
                    )
                    current_boxes.append(fn_box)
                    fn_y += fn_h + max(0.0, fn.space_after)

        return solved_pages, backgrounds

    @classmethod
    def solve_with_backgrounds(
        cls,
        pages: Sequence[Page],
        size: PageSize,
        margins: Padding,
        *,
        auto_paginate: bool,
        has_header: bool = False,
        has_footer: bool = False,
    ) -> tuple[list[list[LayoutBox]], list[str]]:
        """Execute two-pass layout solving and return solved pages with page backgrounds."""
        if not pages:
            return ([[]], ["#FFFFFF"])

        toc_blocks = [
            blk for page in pages for blk in page.blocks if isinstance(blk, TableOfContents)
        ]
        if toc_blocks:
            all_headings = [
                blk for page in pages for blk in page.blocks if isinstance(blk, Heading)
            ]
            for toc in toc_blocks:
                toc.entries = [
                    (h.level, h.text, 1) for h in all_headings if h.level <= toc.max_level
                ]

            pass1_pages, _ = cls._solve_single_pass(
                pages,
                auto_paginate=auto_paginate,
                has_header=has_header,
                has_footer=has_footer,
            )
            heading_pages: list[tuple[int, str, int]] = []
            for p_idx, boxes in enumerate(pass1_pages):
                for box in boxes:
                    if isinstance(box.block, Heading):
                        heading_pages.append((box.block.level, box.block.text, p_idx + 1))
            for toc in toc_blocks:
                toc.entries = [entry for entry in heading_pages if entry[0] <= toc.max_level]

        return cls._solve_single_pass(
            pages,
            auto_paginate=auto_paginate,
            has_header=has_header,
            has_footer=has_footer,
        )

    @classmethod
    def solve(
        cls,
        pages: Sequence[Page],
        size: PageSize,
        margins: Padding,
        *,
        auto_paginate: bool,
        has_header: bool = False,
        has_footer: bool = False,
    ) -> list[list[LayoutBox]]:
        """Execute two-pass intrinsic measurement and vertical/grid placement across pages."""
        solved_pages, _ = cls.solve_with_backgrounds(
            pages,
            size,
            margins,
            auto_paginate=auto_paginate,
            has_header=has_header,
            has_footer=has_footer,
        )
        return solved_pages


__all__ = ["DocumentLayoutSolver", "LayoutBox"]
