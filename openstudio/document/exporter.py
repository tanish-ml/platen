"""Vector PDF generator (ReportLab) and high-DPI page rasterizer (pypdfium2)."""

from __future__ import annotations

import io
import math
from collections.abc import Sequence

import numpy as np
import pypdfium2 as pdfium
from numpy.typing import NDArray
from PIL import Image
from reportlab.lib.colors import Color
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas

from openstudio.canvas.effects import parse_hex_color
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.core.geometry import Padding
from openstudio.document.blocks import (
    BulletList,
    Callout,
    CanvasEmbed,
    Chart,
    Divider,
    Footnote,
    Grid,
    Heading,
    MetricStrip,
    PageBreak,
    PageSize,
    Paragraph,
    Spacer,
    Table,
    TableOfContents,
)
from openstudio.document.layout import (
    CAPTION_FONT_SIZE,
    CAPTION_GAP,
    CAPTION_LINE_HEIGHT,
    LayoutBox,
    heading_font_size,
    resolve_embed_dimensions,
    resolve_table_col_widths,
)

_DEFAULT_CHART_COLORS: tuple[str, ...] = (
    "#0284C7",
    "#16A34A",
    "#9333EA",
    "#EA580C",
    "#DC2626",
    "#0D9488",
)

_CALLOUT_PALETTES: dict[str, tuple[str, str, str]] = {
    "info": ("#EFF6FF", "#2563EB", "#1E3A8A"),
    "success": ("#F0FDF4", "#16A34A", "#14532D"),
    "warning": ("#FFFBEB", "#D97706", "#78350F"),
    "accent": ("#F5F3FF", "#7C3AED", "#4C1D95"),
}


def _rl_color(hex_color: str) -> Color:
    """Convert an OpenStudio hex color string to a ReportLab ``Color``."""
    r, g, b, a = parse_hex_color(hex_color)
    return Color(r / 255.0, g / 255.0, b / 255.0, alpha=a / 255.0)


def _draw_text_lines(
    pdf: rl_canvas.Canvas,
    lines: list[str],
    *,
    x: float,
    top_y: float,
    width: float,
    page_height: float,
    font_name: str,
    font_size: float,
    line_height: float,
    color_hex: str,
    align: str = "left",
    family: str = "sans",
    style: FontStyle = FontStyle.REGULAR,
) -> None:
    """Draw pre-wrapped text lines onto a ReportLab canvas using top-left page coordinates."""
    pdf.setFillColor(_rl_color(color_hex))
    pdf.setFont(font_name, font_size)
    step = font_size * line_height
    ascent_offset = font_size * 0.82

    cursor_y = top_y
    symbol_fallback_path = FontRegistry.resolve_symbol_fallback_path()
    primary_cps = FontRegistry._load_font_codepoints(FontRegistry.resolve_ttf_path(family, style))
    for line in lines:
        if line:
            active_font = font_name
            active_family = family
            if symbol_fallback_path is not None and any(
                not ch.isspace() and ord(ch) not in primary_cps for ch in line
            ):
                active_font = FontRegistry.resolve_reportlab_name(str(symbol_fallback_path), style)
                active_family = str(symbol_fallback_path)
            pdf.setFont(active_font, font_size)
            baseline_rl = page_height - (cursor_y + ascent_offset)
            if align == "center":
                line_w = FontRegistry.measure_text(
                    line, family=active_family, style=style, font_size=font_size
                )[0]
                draw_x = x + max(0.0, (width - line_w) / 2.0)
            elif align == "right":
                line_w = FontRegistry.measure_text(
                    line, family=active_family, style=style, font_size=font_size
                )[0]
                draw_x = x + max(0.0, width - line_w)
            else:
                draw_x = x
            pdf.drawString(draw_x, baseline_rl, line)
        cursor_y += step


def _draw_chart(pdf: rl_canvas.Canvas, box: LayoutBox, page_height: float) -> None:
    """Render a native vector ``Chart`` (bar, line, or donut) directly onto ReportLab."""
    block = box.block
    assert isinstance(block, Chart)
    rect = box.rect
    palette = list(block.colors) if block.colors else list(_DEFAULT_CHART_COLORS)
    bold_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.BOLD)
    reg_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.REGULAR)

    # Subtle chart frame background
    y_bot_card = page_height - rect.bottom
    pdf.setFillColor(_rl_color("#F8FAFC"))
    pdf.setStrokeColor(_rl_color("#E2E8F0"))
    pdf.setLineWidth(0.75)
    pdf.roundRect(rect.left, y_bot_card, rect.width, rect.height, 6.0, stroke=1, fill=1)

    top_pad = 12.0
    if block.title:
        _draw_text_lines(
            pdf,
            [block.title],
            x=rect.left + 12.0,
            top_y=rect.top + 8.0,
            width=rect.width - 24.0,
            page_height=page_height,
            font_name=bold_font,
            font_size=11.0,
            line_height=1.2,
            color_hex="#0F172A",
            align="left",
            style=FontStyle.BOLD,
        )
        top_pad = 28.0

    plot_left = rect.left + 36.0
    plot_right = rect.right - 16.0
    plot_top = rect.top + top_pad
    plot_bottom = rect.bottom - 26.0
    plot_w = max(20.0, plot_right - plot_left)
    plot_h = max(20.0, plot_bottom - plot_top)

    series_items = list(block.series.items())
    if not series_items:
        return

    if block.kind == "donut":
        values = [max(0.0, float(v)) for v in series_items[0][1]]
        total = sum(values)
        if total <= 0.0:
            return
        cx = rect.left + rect.width * 0.36
        cy = page_height - (plot_top + plot_h / 2.0)
        outer_r = min(plot_h * 0.44, rect.width * 0.22)
        inner_r = outer_r * 0.55
        angle = 90.0
        for idx, val in enumerate(values):
            sweep = (val / total) * 360.0
            color = _rl_color(palette[idx % len(palette)])
            pdf.setFillColor(color)
            pdf.setStrokeColor(_rl_color("#FFFFFF"))
            pdf.setLineWidth(1.0)
            pdf.wedge(cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r, angle, -sweep, 1, 1)
            angle -= sweep
        pdf.setFillColor(_rl_color("#F8FAFC"))
        pdf.circle(cx, cy, inner_r, stroke=0, fill=1)

        # Legend on right
        leg_x = cx + outer_r + 24.0
        leg_y = plot_top + 8.0
        for idx, val in enumerate(values):
            lbl = block.labels[idx] if idx < len(block.labels) else f"Item {idx + 1}"
            pct = (val / total) * 100.0
            pdf.setFillColor(_rl_color(palette[idx % len(palette)]))
            pdf.rect(leg_x, page_height - (leg_y + 8.0), 8.0, 8.0, stroke=0, fill=1)
            _draw_text_lines(
                pdf,
                [f"{lbl}: {pct:.1f}%"],
                x=leg_x + 12.0,
                top_y=leg_y - 1.0,
                width=max(40.0, rect.right - leg_x - 16.0),
                page_height=page_height,
                font_name=reg_font,
                font_size=8.5,
                line_height=1.2,
                color_hex="#334155",
            )
            leg_y += 14.0
        return

    all_vals = [float(v) for _, vals in series_items for v in vals]
    max_val = max(all_vals, default=1.0)
    if max_val <= 0.0:
        max_val = 1.0

    # Gridlines & axes
    pdf.setStrokeColor(_rl_color("#CBD5E1"))
    pdf.setLineWidth(0.5)
    for step_idx in range(4):
        frac = step_idx / 3.0
        gy_top = plot_bottom - frac * plot_h
        gy_rl = page_height - gy_top
        pdf.line(plot_left, gy_rl, plot_right, gy_rl)
        tick_val = max_val * frac
        _draw_text_lines(
            pdf,
            [f"{tick_val:.0f}"],
            x=rect.left + 4.0,
            top_y=gy_top - 5.0,
            width=28.0,
            page_height=page_height,
            font_name=reg_font,
            font_size=7.5,
            line_height=1.0,
            color_hex="#64748B",
            align="right",
        )

    n_cats = max(len(block.labels), max((len(v) for _, v in series_items), default=1))
    group_w = plot_w / float(max(1, n_cats))

    if block.kind == "bar":
        n_series = len(series_items)
        bar_w = max(4.0, (group_w * 0.72) / float(max(1, n_series)))
        for s_idx, (_, vals) in enumerate(series_items):
            pdf.setFillColor(_rl_color(palette[s_idx % len(palette)]))
            for c_idx, val in enumerate(vals):
                bh = max(1.0, (max(0.0, float(val)) / max_val) * plot_h)
                bx = plot_left + c_idx * group_w + group_w * 0.14 + s_idx * bar_w
                by_rl = page_height - plot_bottom
                pdf.rect(bx, by_rl, bar_w - 1.5, bh, stroke=0, fill=1)
    elif block.kind == "line":
        for s_idx, (_, vals) in enumerate(series_items):
            color = _rl_color(palette[s_idx % len(palette)])
            pdf.setStrokeColor(color)
            pdf.setFillColor(color)
            pdf.setLineWidth(2.0)
            pts: list[tuple[float, float]] = []
            for c_idx, val in enumerate(vals):
                px = plot_left + (c_idx + 0.5) * group_w
                py_rl = page_height - (plot_bottom - (max(0.0, float(val)) / max_val) * plot_h)
                pts.append((px, py_rl))
            for i in range(len(pts) - 1):
                pdf.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
            for px, py_rl in pts:
                pdf.circle(px, py_rl, 2.5, stroke=0, fill=1)

    # Category labels
    for c_idx in range(n_cats):
        lbl = block.labels[c_idx] if c_idx < len(block.labels) else str(c_idx + 1)
        _draw_text_lines(
            pdf,
            [lbl],
            x=plot_left + c_idx * group_w,
            top_y=plot_bottom + 6.0,
            width=group_w,
            page_height=page_height,
            font_name=reg_font,
            font_size=8.0,
            line_height=1.1,
            color_hex="#475569",
            align="center",
        )


def _draw_callout(pdf: rl_canvas.Canvas, box: LayoutBox, page_height: float) -> None:
    """Render a semantic ``Callout`` card with tinted background and left accent bar."""
    block = box.block
    assert isinstance(block, Callout)
    rect = box.rect
    bg_hex, accent_hex, title_hex = _CALLOUT_PALETTES[block.variant]

    y_bot = page_height - rect.bottom
    pdf.setFillColor(_rl_color(bg_hex))
    pdf.roundRect(rect.left, y_bot, rect.width, rect.height, 4.0, stroke=0, fill=1)
    pdf.setFillColor(_rl_color(accent_hex))
    pdf.rect(rect.left, y_bot, 4.0, rect.height, stroke=0, fill=1)

    inner_x = rect.left + block.padding + 4.0
    inner_w = max(24.0, rect.width - 2.0 * block.padding - 6.0)
    cursor_y = rect.top + block.padding

    if block.title:
        bold_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.BOLD)
        t_lines, _, th = FontRegistry.wrap_and_measure_text(
            block.title,
            family="sans",
            style=FontStyle.BOLD,
            font_size=block.font_size + 1.0,
            max_width=inner_w,
            line_height=1.3,
        )
        _draw_text_lines(
            pdf,
            t_lines,
            x=inner_x,
            top_y=cursor_y,
            width=inner_w,
            page_height=page_height,
            font_name=bold_font,
            font_size=block.font_size + 1.0,
            line_height=1.3,
            color_hex=title_hex,
            style=FontStyle.BOLD,
        )
        cursor_y += th + 4.0

    if block.body:
        reg_font = FontRegistry.resolve_reportlab_name(block.font_family, FontStyle.REGULAR)
        b_lines, _, _ = FontRegistry.wrap_and_measure_text(
            block.body,
            family=block.font_family,
            style=FontStyle.REGULAR,
            font_size=block.font_size,
            max_width=inner_w,
            line_height=1.4,
        )
        _draw_text_lines(
            pdf,
            b_lines,
            x=inner_x,
            top_y=cursor_y,
            width=inner_w,
            page_height=page_height,
            font_name=reg_font,
            font_size=block.font_size,
            line_height=1.4,
            color_hex="#334155",
        )


def _draw_layout_box(pdf: rl_canvas.Canvas, box: LayoutBox, page_height: float) -> None:
    """Render a solved ``LayoutBox`` (and any nested ``Grid`` children) to ``pdf``."""
    block = box.block
    rect = box.rect

    if isinstance(block, (Spacer, PageBreak)):
        return

    if isinstance(block, TableOfContents):
        cursor_y = rect.top
        if block.title:
            bold_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.BOLD)
            t_lines, _, th = FontRegistry.wrap_and_measure_text(
                block.title,
                family="sans",
                style=FontStyle.BOLD,
                font_size=14.0,
                max_width=rect.width,
                line_height=1.25,
            )
            _draw_text_lines(
                pdf,
                t_lines,
                x=rect.left,
                top_y=cursor_y,
                width=rect.width,
                page_height=page_height,
                font_name=bold_font,
                font_size=14.0,
                line_height=1.25,
                color_hex="#0F172A",
                style=FontStyle.BOLD,
            )
            cursor_y += th + 8.0

        reg_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.REGULAR)
        row_step = block.font_size * 1.45
        for level, text, page_num in block.entries:
            indent = max(0, level - 1) * 14.0
            _draw_text_lines(
                pdf,
                [text],
                x=rect.left + indent,
                top_y=cursor_y,
                width=max(20.0, rect.width - indent - 36.0),
                page_height=page_height,
                font_name=reg_font,
                font_size=block.font_size,
                line_height=1.3,
                color_hex="#334155",
                align="left",
            )
            _draw_text_lines(
                pdf,
                [str(page_num)],
                x=rect.left,
                top_y=cursor_y,
                width=rect.width,
                page_height=page_height,
                font_name=reg_font,
                font_size=block.font_size,
                line_height=1.3,
                color_hex="#64748B",
                align="right",
            )
            cursor_y += row_step
        return

    if isinstance(block, Divider):
        pdf.setStrokeColor(_rl_color(block.color))
        pdf.setLineWidth(block.thickness)
        y_rl = page_height - (rect.top + rect.height / 2.0)
        pdf.line(rect.left, y_rl, rect.right, y_rl)
        return

    if isinstance(block, Chart):
        _draw_chart(pdf, box, page_height)
        return

    if isinstance(block, Callout):
        _draw_callout(pdf, box, page_height)
        if block.link_url:
            pdf.linkURL(
                block.link_url,
                (rect.left, page_height - rect.bottom, rect.right, page_height - rect.top),
                relative=0,
            )
        return

    if isinstance(block, MetricStrip):
        if not block.metrics:
            return
        n_cards = len(block.metrics)
        gap = 10.0
        card_w = max(40.0, (rect.width - gap * max(0, n_cards - 1)) / float(n_cards))
        bold_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.BOLD)
        reg_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.REGULAR)
        y_bot = page_height - rect.bottom
        for idx, (label, value, delta) in enumerate(block.metrics):
            cx = rect.left + idx * (card_w + gap)
            pdf.setFillColor(_rl_color(block.bg_color))
            pdf.setStrokeColor(_rl_color("#CBD5E1"))
            pdf.setLineWidth(0.75)
            pdf.roundRect(cx, y_bot, card_w, rect.height, 6.0, stroke=1, fill=1)
            pdf.setFillColor(_rl_color(block.accent_color))
            pdf.rect(cx, page_height - (rect.top + 3.0), card_w, 3.0, stroke=0, fill=1)
            _draw_text_lines(
                pdf,
                [label.upper()],
                x=cx + 10.0,
                top_y=rect.top + 8.0,
                width=card_w - 20.0,
                page_height=page_height,
                font_name=reg_font,
                font_size=7.5,
                line_height=1.2,
                color_hex="#64748B",
            )
            _draw_text_lines(
                pdf,
                [value],
                x=cx + 10.0,
                top_y=rect.top + 22.0,
                width=card_w - 20.0,
                page_height=page_height,
                font_name=bold_font,
                font_size=16.0,
                line_height=1.2,
                color_hex="#0F172A",
                style=FontStyle.BOLD,
            )
            if delta:
                delta_col = "#16A34A" if delta.strip().startswith("+") else block.accent_color
                _draw_text_lines(
                    pdf,
                    [delta],
                    x=cx + 10.0,
                    top_y=rect.top + 46.0,
                    width=card_w - 20.0,
                    page_height=page_height,
                    font_name=bold_font,
                    font_size=8.5,
                    line_height=1.2,
                    color_hex=delta_col,
                    style=FontStyle.BOLD,
                )
        return

    if isinstance(block, Footnote):
        pdf.setStrokeColor(_rl_color("#CBD5E1"))
        pdf.setLineWidth(0.5)
        rule_y = page_height - (rect.top - 3.0)
        pdf.line(rect.left, rule_y, rect.left + min(140.0, rect.width * 0.35), rule_y)
        reg_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.REGULAR)
        fn_lines, _, _ = FontRegistry.wrap_and_measure_text(
            f"[{block.ref_id}] {block.text}",
            family="sans",
            style=FontStyle.REGULAR,
            font_size=block.font_size,
            max_width=rect.width,
            line_height=1.35,
        )
        _draw_text_lines(
            pdf,
            fn_lines,
            x=rect.left,
            top_y=rect.top,
            width=rect.width,
            page_height=page_height,
            font_name=reg_font,
            font_size=block.font_size,
            line_height=1.35,
            color_hex="#64748B",
        )
        return

    if isinstance(block, Heading):
        size = heading_font_size(block.level)
        font_name = FontRegistry.resolve_reportlab_name("sans", FontStyle.BOLD)
        lines, _, _ = FontRegistry.wrap_and_measure_text(
            block.text,
            family="sans",
            style=FontStyle.BOLD,
            font_size=size,
            max_width=rect.width,
            line_height=1.25,
        )
        _draw_text_lines(
            pdf,
            lines,
            x=rect.left,
            top_y=rect.top,
            width=rect.width,
            page_height=page_height,
            font_name=font_name,
            font_size=size,
            line_height=1.25,
            color_hex=block.color,
            align=block.align,
            family="sans",
            style=FontStyle.BOLD,
        )
        return

    if isinstance(block, Paragraph):
        font_name = FontRegistry.resolve_reportlab_name("sans", FontStyle.REGULAR)
        lines, _, _ = FontRegistry.wrap_and_measure_text(
            block.text,
            family="sans",
            style=FontStyle.REGULAR,
            font_size=block.font_size,
            max_width=rect.width,
            line_height=block.line_height,
        )
        _draw_text_lines(
            pdf,
            lines,
            x=rect.left,
            top_y=rect.top,
            width=rect.width,
            page_height=page_height,
            font_name=font_name,
            font_size=block.font_size,
            line_height=block.line_height,
            color_hex="#2563EB" if block.link_url else block.color,
            align=block.align,
            family="sans",
            style=FontStyle.REGULAR,
        )
        if block.link_url:
            pdf.linkURL(
                block.link_url,
                (rect.left, page_height - rect.bottom, rect.right, page_height - rect.top),
                relative=0,
            )
        return

    if isinstance(block, BulletList):
        font_name = FontRegistry.resolve_reportlab_name("sans", FontStyle.REGULAR)
        text_width = max(20.0, rect.width - block.indent)
        cursor_y = rect.top
        for item_idx, item in enumerate(block.items):
            lines, _, item_h = FontRegistry.wrap_and_measure_text(
                item,
                family="sans",
                style=FontStyle.REGULAR,
                font_size=block.font_size,
                max_width=text_width,
                line_height=1.4,
            )
            pdf.setFillColor(_rl_color(block.color))
            pdf.setFont(font_name, block.font_size)
            bullet_baseline = page_height - (cursor_y + block.font_size * 0.82)
            marker = f"{block.start_index + item_idx}." if block.ordered else "\u2022"
            marker_x = rect.left + (1.0 if block.ordered else 4.0)
            pdf.drawString(marker_x, bullet_baseline, marker)
            _draw_text_lines(
                pdf,
                lines,
                x=rect.left + block.indent,
                top_y=cursor_y,
                width=text_width,
                page_height=page_height,
                font_name=font_name,
                font_size=block.font_size,
                line_height=1.4,
                color_hex=block.color,
                align="left",
                family="sans",
                style=FontStyle.REGULAR,
            )
            cursor_y += item_h + block.item_gap
        return

    if isinstance(block, Grid):
        for child_box in box.children:
            _draw_layout_box(pdf, child_box, page_height)
        return

    if isinstance(block, Table):
        col_widths = resolve_table_col_widths(block, rect.width, box.page_index)
        if not col_widths:
            return
        total_w = sum(col_widths)
        bold_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.BOLD)
        reg_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.REGULAR)
        cursor_y = rect.top

        def _draw_row(
            cells: Sequence[str],
            *,
            bg_hex: str | None,
            fg_hex: str,
            font_name: str,
            style: FontStyle,
        ) -> None:
            nonlocal cursor_y
            wrapped_cells: list[list[str]] = []
            row_h = 0.0
            for idx, col_w in enumerate(col_widths):
                txt = cells[idx] if idx < len(cells) else ""
                inner_w = max(12.0, col_w - 2.0 * block.cell_padding)
                lines, _, ch = FontRegistry.wrap_and_measure_text(
                    txt,
                    family="sans",
                    style=style,
                    font_size=block.font_size,
                    max_width=inner_w,
                    line_height=1.35,
                )
                wrapped_cells.append(lines)
                row_h = max(row_h, ch + 2.0 * block.cell_padding)

            y_bottom_rl = page_height - (cursor_y + row_h)
            if bg_hex is not None:
                pdf.setFillColor(_rl_color(bg_hex))
                pdf.rect(rect.left, y_bottom_rl, total_w, row_h, stroke=0, fill=1)

            pdf.setStrokeColor(_rl_color("#E2E8F0"))
            pdf.setLineWidth(0.5)
            pdf.rect(rect.left, y_bottom_rl, total_w, row_h, stroke=1, fill=0)

            cell_x = rect.left
            for idx, col_w in enumerate(col_widths):
                if idx > 0:
                    pdf.line(cell_x, y_bottom_rl, cell_x, y_bottom_rl + row_h)
                _draw_text_lines(
                    pdf,
                    wrapped_cells[idx],
                    x=cell_x + block.cell_padding,
                    top_y=cursor_y + block.cell_padding,
                    width=max(12.0, col_w - 2.0 * block.cell_padding),
                    page_height=page_height,
                    font_name=font_name,
                    font_size=block.font_size,
                    line_height=1.35,
                    color_hex=fg_hex,
                    align="left",
                    family="sans",
                    style=style,
                )
                cell_x += col_w
            cursor_y += row_h

        if block.headers:
            _draw_row(
                block.headers,
                bg_hex=block.header_bg,
                fg_hex=block.header_fg,
                font_name=bold_font,
                style=FontStyle.BOLD,
            )
        for row_idx, row in enumerate(block.rows):
            _draw_row(
                row,
                bg_hex=block.zebra_bg if row_idx % 2 == 1 else "#FFFFFF",
                fg_hex="#1E293B",
                font_name=reg_font,
                style=FontStyle.REGULAR,
            )
        return

    if isinstance(block, CanvasEmbed) and block.canvas is not None:
        disp_w, disp_h = resolve_embed_dimensions(block, rect.width, box.page_index)
        if block.align == "center":
            draw_x = rect.left + max(0.0, (rect.width - disp_w) / 2.0)
        elif block.align == "right":
            draw_x = rect.left + max(0.0, rect.width - disp_w)
        else:
            draw_x = rect.left

        pil_img = block.canvas.render_image()
        y_bottom_rl = page_height - (rect.top + disp_h)
        pdf.drawImage(
            ImageReader(pil_img),
            draw_x,
            y_bottom_rl,
            width=disp_w,
            height=disp_h,
            mask="auto",
        )

        if block.caption:
            cap_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.ITALIC)
            cap_lines, _, _ = FontRegistry.wrap_and_measure_text(
                block.caption,
                family="sans",
                style=FontStyle.ITALIC,
                font_size=CAPTION_FONT_SIZE,
                max_width=rect.width,
                line_height=CAPTION_LINE_HEIGHT,
            )
            _draw_text_lines(
                pdf,
                cap_lines,
                x=rect.left,
                top_y=rect.top + disp_h + CAPTION_GAP,
                width=rect.width,
                page_height=page_height,
                font_name=cap_font,
                font_size=CAPTION_FONT_SIZE,
                line_height=CAPTION_LINE_HEIGHT,
                color_hex="#64748B",
                align=block.align,
                family="sans",
                style=FontStyle.ITALIC,
            )


class DocumentExporter:
    """Export solved ``LayoutBox`` trees to vector PDF bytes and rasterized PNG/NumPy frames."""

    @classmethod
    def render_pdf_bytes(
        cls,
        solved_pages: Sequence[Sequence[LayoutBox]],
        page_backgrounds: Sequence[str],
        size: PageSize,
        *,
        title: str = "Untitled Document",
        margins: Padding | None = None,
        header: tuple[str, str] | None = None,
        footer: tuple[str, str] | None = None,
    ) -> bytes:
        """Render solved document pages into an in-memory vector PDF byte buffer."""
        buf = io.BytesIO()
        pdf = rl_canvas.Canvas(buf, pagesize=(size.width, size.height))
        pdf.setTitle(title)
        pdf.setAuthor("OpenStudio")
        total_pages = len(solved_pages)
        m = margins if margins is not None else Padding.uniform(48.0)
        chrome_font = FontRegistry.resolve_reportlab_name("sans", FontStyle.REGULAR)

        for page_idx, boxes in enumerate(solved_pages):
            bg_hex = page_backgrounds[page_idx] if page_idx < len(page_backgrounds) else "#FFFFFF"
            pdf.setFillColor(_rl_color(bg_hex))
            pdf.rect(0.0, 0.0, size.width, size.height, stroke=0, fill=1)

            if header is not None:
                h_text = header[0].format(page=page_idx + 1, total=total_pages)
                _draw_text_lines(
                    pdf,
                    [h_text],
                    x=m.left,
                    top_y=max(10.0, m.top - 4.0),
                    width=max(20.0, size.width - m.left - m.right),
                    page_height=size.height,
                    font_name=chrome_font,
                    font_size=9.0,
                    line_height=1.2,
                    color_hex="#64748B",
                    align=header[1],
                )

            for box in boxes:
                _draw_layout_box(pdf, box, size.height)

            if footer is not None:
                f_text = footer[0].format(page=page_idx + 1, total=total_pages)
                _draw_text_lines(
                    pdf,
                    [f_text],
                    x=m.left,
                    top_y=size.height - max(18.0, m.bottom),
                    width=max(20.0, size.width - m.left - m.right),
                    page_height=size.height,
                    font_name=chrome_font,
                    font_size=9.0,
                    line_height=1.2,
                    color_hex="#64748B",
                    align=footer[1],
                )

            pdf.showPage()

        pdf.save()
        return buf.getvalue()

    @classmethod
    def render_pages_images(cls, pdf_bytes: bytes, *, dpi: int = 144) -> list[Image.Image]:
        """Rasterize in-memory PDF bytes into per-page RGBA ``PIL.Image.Image`` frames."""
        scale = float(dpi) / 72.0
        images: list[Image.Image] = []
        pdf_doc = pdfium.PdfDocument(pdf_bytes)
        try:
            for page_idx in range(len(pdf_doc)):
                page = pdf_doc[page_idx]
                try:
                    bitmap = page.render(scale=scale)
                    images.append(bitmap.to_pil().convert("RGBA"))
                finally:
                    page.close()
        finally:
            pdf_doc.close()
        return images

    @classmethod
    def render_pages_arrays(cls, pdf_bytes: bytes, *, dpi: int = 144) -> list[NDArray[np.uint8]]:
        """Rasterize in-memory PDF bytes into per-page ``(H, W, 4)`` RGBA NumPy arrays."""
        return [
            np.array(img, dtype=np.uint8) for img in cls.render_pages_images(pdf_bytes, dpi=dpi)
        ]


_ = math.pi  # keep math imported for geometry calculations
__all__ = ["DocumentExporter"]
