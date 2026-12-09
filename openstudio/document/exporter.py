"""Vector PDF generator (ReportLab) and high-DPI page rasterizer (pypdfium2)."""

from __future__ import annotations

import io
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
from openstudio.document.blocks import (
    BulletList,
    CanvasEmbed,
    Divider,
    Grid,
    Heading,
    PageSize,
    Paragraph,
    Spacer,
    Table,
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
    for line in lines:
        if line:
            baseline_rl = page_height - (cursor_y + ascent_offset)
            if align == "center":
                line_w = FontRegistry.measure_text(
                    line, family=family, style=style, font_size=font_size
                )[0]
                draw_x = x + max(0.0, (width - line_w) / 2.0)
            elif align == "right":
                line_w = FontRegistry.measure_text(
                    line, family=family, style=style, font_size=font_size
                )[0]
                draw_x = x + max(0.0, width - line_w)
            else:
                draw_x = x
            pdf.drawString(draw_x, baseline_rl, line)
        cursor_y += step


def _draw_layout_box(pdf: rl_canvas.Canvas, box: LayoutBox, page_height: float) -> None:
    """Render a solved ``LayoutBox`` (and any nested ``Grid`` children) to ``pdf``."""
    block = box.block
    rect = box.rect

    if isinstance(block, Spacer):
        return

    if isinstance(block, Divider):
        pdf.setStrokeColor(_rl_color(block.color))
        pdf.setLineWidth(block.thickness)
        y_rl = page_height - (rect.top + rect.height / 2.0)
        pdf.line(rect.left, y_rl, rect.right, y_rl)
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
            color_hex=block.color,
            align=block.align,
            family="sans",
            style=FontStyle.REGULAR,
        )
        return

    if isinstance(block, BulletList):
        font_name = FontRegistry.resolve_reportlab_name("sans", FontStyle.REGULAR)
        text_width = max(20.0, rect.width - block.indent)
        cursor_y = rect.top
        for item in block.items:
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
            pdf.drawString(rect.left + 4.0, bullet_baseline, "\u2022")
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

        # Zero-copy in-memory handoff: Pillow RGBA buffer -> ReportLab ImageReader (zero disk I/O).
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
    ) -> bytes:
        """Render solved document pages into an in-memory vector PDF byte buffer.

        Parameters
        ----------
        solved_pages : Sequence[Sequence[LayoutBox]]
            Solved layout boxes grouped by zero-based page index.
        page_backgrounds : Sequence[str]
            Hex background fill color per rendered page.
        size : PageSize
            Page dimensions in typographic points.
        title : str, default="Untitled Document"
            PDF metadata document title.

        Returns
        -------
        bytes
            Complete ``%PDF-...`` binary payload generated in memory without temp files.
        """
        buf = io.BytesIO()
        pdf = rl_canvas.Canvas(buf, pagesize=(size.width, size.height))
        pdf.setTitle(title)
        pdf.setAuthor("OpenStudio")

        for page_idx, boxes in enumerate(solved_pages):
            bg_hex = page_backgrounds[page_idx] if page_idx < len(page_backgrounds) else "#FFFFFF"
            pdf.setFillColor(_rl_color(bg_hex))
            pdf.rect(0.0, 0.0, size.width, size.height, stroke=0, fill=1)
            for box in boxes:
                _draw_layout_box(pdf, box, size.height)
            pdf.showPage()

        pdf.save()
        return buf.getvalue()

    @classmethod
    def render_pages_images(
        cls,
        pdf_bytes: bytes,
        *,
        dpi: int = 144,
    ) -> list[Image.Image]:
        """Rasterize in-memory PDF bytes into per-page RGBA ``PIL.Image.Image`` frames.

        Parameters
        ----------
        pdf_bytes : bytes
            In-memory PDF byte buffer produced by ``render_pdf_bytes``.
        dpi : int, default=144
            Target rasterization resolution in dots per inch.

        Returns
        -------
        list[Image.Image]
            Ordered list of RGBA Pillow images, one per page.
        """
        scale = float(dpi) / 72.0
        images: list[Image.Image] = []
        pdf_doc = pdfium.PdfDocument(pdf_bytes)
        try:
            for page_idx in range(len(pdf_doc)):
                page = pdf_doc[page_idx]
                try:
                    bitmap = page.render(scale=scale)
                    pil_img = bitmap.to_pil().convert("RGBA")
                    images.append(pil_img)
                finally:
                    page.close()
        finally:
            pdf_doc.close()
        return images

    @classmethod
    def render_pages_arrays(
        cls,
        pdf_bytes: bytes,
        *,
        dpi: int = 144,
    ) -> list[NDArray[np.uint8]]:
        """Rasterize in-memory PDF bytes into per-page ``(H, W, 4)`` RGBA NumPy arrays.

        Parameters
        ----------
        pdf_bytes : bytes
            In-memory PDF byte buffer produced by ``render_pdf_bytes``.
        dpi : int, default=144
            Target rasterization resolution in dots per inch.

        Returns
        -------
        list[NDArray[np.uint8]]
            Ordered list of ``uint8`` RGBA NumPy arrays, one per page.
        """
        return [
            np.array(img, dtype=np.uint8) for img in cls.render_pages_images(pdf_bytes, dpi=dpi)
        ]


__all__ = ["DocumentExporter"]
