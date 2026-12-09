"""Native Microsoft Word (``.docx``) exporter for OpenStudio ``Document`` objects."""

from __future__ import annotations

import io
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from docx import Document as WordDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt, RGBColor

from openstudio.canvas.effects import parse_hex_color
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
    PageBreak,
    PageSize,
    Paragraph,
    Spacer,
    Table,
    TableOfContents,
)
from openstudio.document.exporter import DocumentExporter
from openstudio.document.layout import LayoutBox, resolve_embed_dimensions, resolve_grid_col_widths

_ALIGN_MAP: dict[str, Any] = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
}

_CALLOUT_BG_HEX: dict[str, tuple[str, str]] = {
    "info": ("EFF6FF", "2563EB"),
    "success": ("F0FDF4", "16A34A"),
    "warning": ("FFFBEB", "D97706"),
    "accent": ("F5F3FF", "7C3AED"),
}


def _rgb(hex_color: str) -> RGBColor:
    """Convert an OpenStudio hex color string to a ``python-docx`` ``RGBColor``."""
    r, g, b, _ = parse_hex_color(hex_color)
    return RGBColor(r, g, b)


def _hex6(hex_color: str) -> str:
    """Return an uppercase 6-character RGB hex string without leading ``#``."""
    r, g, b, _ = parse_hex_color(hex_color)
    return f"{r:02X}{g:02X}{b:02X}"


def _set_cell_shading(cell: Any, hex6: str) -> None:
    """Apply background fill shading to a ``python-docx`` table cell."""
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex6}"/>')
    cell._tc.get_or_add_tcPr().append(shd)


def _set_cell_margins(cell: Any, pad_pt: float) -> None:
    """Set uniform cell padding in twips (1 pt = 20 twips) on a Word table cell."""
    twips = max(40, int(round(pad_pt * 20.0)))
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for side in ("top", "bottom", "left", "right"):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(twips))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _render_chart_png_bytes(chart: Chart, avail_width: float) -> bytes:
    """Rasterize a native vector ``Chart`` into crisp PNG bytes via ReportLab + pypdfium2."""
    chart_size = PageSize(width=max(120.0, avail_width), height=max(80.0, chart.height), name="c")
    box = LayoutBox(
        block=chart,
        page_index=0,
        rect=Rect(0.0, 0.0, chart_size.width, chart_size.height),
    )
    pdf_bytes = DocumentExporter.render_pdf_bytes(
        [[box]],
        ["#FFFFFF"],
        chart_size,
        title="chart",
        margins=Padding.uniform(0.0),
    )
    images = DocumentExporter.render_pages_images(pdf_bytes, dpi=180)
    buf = io.BytesIO()
    if images:
        images[0].save(buf, format="PNG")
    return buf.getvalue()


def _add_hyperlink(paragraph: Any, url: str, text: str, font_size: float) -> None:
    """Append a real clickable OOXML ``<w:hyperlink>`` element to ``paragraph``."""
    part = paragraph.part
    r_id = part.relate_to(url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    new_run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "2563EB")
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(int(round(font_size * 2.0))))
    r_pr.append(color)
    r_pr.append(u)
    r_pr.append(sz)
    new_run.append(r_pr)
    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def _emit_block(container: Any, block: Block, avail_width: float) -> None:
    """Emit a single OpenStudio ``Block`` into a ``python-docx`` document or table cell."""
    if isinstance(block, PageBreak):
        if hasattr(container, "add_page_break"):
            container.add_page_break()
        return

    if isinstance(block, Spacer):
        p = container.add_paragraph()
        p.paragraph_format.space_after = Pt(max(0.0, block.height))
        return

    if isinstance(block, Divider):
        p = container.add_paragraph()
        p.paragraph_format.space_after = Pt(max(0.0, block.space_after))
        p_pr = p._p.get_or_add_pPr()
        p_bdr = parse_xml(
            f"<w:pBdr {nsdecls('w')}>"
            f'<w:bottom w:val="single" w:sz="{max(4, int(block.thickness * 6))}" '
            f'w:space="1" w:color="{_hex6(block.color)}"/>'
            f"</w:pBdr>"
        )
        p_pr.append(p_bdr)
        return

    if isinstance(block, Heading):
        lvl = max(1, min(3, int(block.level)))
        if hasattr(container, "add_heading"):
            p = container.add_heading(block.text, level=lvl)
        else:
            p = container.add_paragraph()
            run = p.add_run(block.text)
            run.bold = True
            run.font.size = Pt(max(12.0, 22.0 - lvl * 3.0))
        p.alignment = _ALIGN_MAP.get(block.align, WD_ALIGN_PARAGRAPH.LEFT)
        p.paragraph_format.keep_with_next = bool(block.keep_with_next)
        p.paragraph_format.space_after = Pt(max(0.0, block.space_after))
        for run in p.runs:
            run.font.color.rgb = _rgb(block.color)
        return

    if isinstance(block, Paragraph):
        p = container.add_paragraph()
        p.alignment = _ALIGN_MAP.get(block.align, WD_ALIGN_PARAGRAPH.LEFT)
        p.paragraph_format.space_after = Pt(max(0.0, block.space_after))
        if block.link_url:
            _add_hyperlink(p, block.link_url, block.text, block.font_size)
        else:
            run = p.add_run(block.text)
            run.font.size = Pt(block.font_size)
            run.font.color.rgb = _rgb(block.color)
        return

    if isinstance(block, MetricStrip):
        if not block.metrics:
            return
        tbl = container.add_table(rows=1, cols=len(block.metrics))
        for idx, (label, value, delta) in enumerate(block.metrics):
            cell = tbl.cell(0, idx)
            _set_cell_shading(cell, _hex6(block.bg_color))
            _set_cell_margins(cell, 8.0)
            p_lbl = cell.paragraphs[0]
            r_lbl = p_lbl.add_run(label.upper())
            r_lbl.font.size = Pt(8.0)
            r_lbl.font.color.rgb = _rgb("#64748B")
            p_val = cell.add_paragraph()
            r_val = p_val.add_run(value)
            r_val.bold = True
            r_val.font.size = Pt(15.0)
            r_val.font.color.rgb = _rgb("#0F172A")
            if delta:
                p_del = cell.add_paragraph()
                r_del = p_del.add_run(delta)
                r_del.bold = True
                r_del.font.size = Pt(8.5)
                r_del.font.color.rgb = _rgb(
                    "#16A34A" if delta.strip().startswith("+") else block.accent_color
                )
        return

    if isinstance(block, Footnote):
        p = container.add_paragraph()
        p.paragraph_format.space_after = Pt(max(0.0, block.space_after))
        r_ref = p.add_run(f"[{block.ref_id}] ")
        r_ref.bold = True
        r_ref.font.size = Pt(block.font_size)
        r_ref.font.color.rgb = _rgb("#64748B")
        r_txt = p.add_run(block.text)
        r_txt.font.size = Pt(block.font_size)
        r_txt.font.color.rgb = _rgb("#64748B")
        return

    if isinstance(block, BulletList):
        for idx, item in enumerate(block.items):
            p = container.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(
                block.space_after if idx == len(block.items) - 1 else block.item_gap
            )
            run = p.add_run(item)
            run.font.size = Pt(block.font_size)
            run.font.color.rgb = _rgb(block.color)
        return

    if isinstance(block, TableOfContents):
        if block.title:
            if hasattr(container, "add_heading"):
                p_title = container.add_heading(block.title, level=2)
            else:
                p_title = container.add_paragraph()
                r_t = p_title.add_run(block.title)
                r_t.bold = True
            p_title.paragraph_format.space_after = Pt(6.0)
        for level, text, page_num in block.entries:
            p = container.add_paragraph()
            p.paragraph_format.left_indent = Pt(max(0, level - 1) * 14.0)
            p.paragraph_format.space_after = Pt(3.0)
            r_txt = p.add_run(f"{text}  ....  {page_num}")
            r_txt.font.size = Pt(block.font_size)
            r_txt.font.color.rgb = _rgb("#334155")
        return

    if isinstance(block, Callout):
        bg_hex, accent_hex = _CALLOUT_BG_HEX.get(block.variant, ("EFF6FF", "2563EB"))
        tbl = container.add_table(rows=1, cols=1)
        cell = tbl.cell(0, 0)
        _set_cell_shading(cell, bg_hex)
        _set_cell_margins(cell, block.padding)
        tc_borders = parse_xml(
            f"<w:tcBorders {nsdecls('w')}>"
            f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{accent_hex}"/>'
            f'<w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
            f"</w:tcBorders>"
        )
        cell._tc.get_or_add_tcPr().append(tc_borders)
        p = cell.paragraphs[0]
        if block.title:
            r_title = p.add_run(block.title)
            r_title.bold = True
            r_title.font.size = Pt(block.font_size + 1.0)
            r_title.font.color.rgb = _rgb(f"#{accent_hex}")
        if block.body:
            p_body = cell.add_paragraph() if block.title else p
            if block.link_url:
                _add_hyperlink(p_body, block.link_url, block.body, block.font_size)
            else:
                r_body = p_body.add_run(block.body)
                r_body.font.size = Pt(block.font_size)
                r_body.font.color.rgb = _rgb("#334155")
        return

    if isinstance(block, Table):
        num_cols = max(len(block.headers), max((len(r) for r in block.rows), default=0))
        if num_cols == 0:
            return
        total_rows = (1 if block.headers else 0) + len(block.rows)
        tbl = container.add_table(rows=total_rows, cols=num_cols)
        row_offset = 0
        if block.headers:
            hdr_row = tbl.rows[0]
            if block.repeat_header:
                tr_pr = hdr_row._tr.get_or_add_trPr()
                tr_pr.append(OxmlElement("w:tblHeader"))
            for c_idx in range(num_cols):
                cell = hdr_row.cells[c_idx]
                _set_cell_shading(cell, _hex6(block.header_bg))
                _set_cell_margins(cell, block.cell_padding)
                p = cell.paragraphs[0]
                text = block.headers[c_idx] if c_idx < len(block.headers) else ""
                run = p.add_run(text)
                run.bold = True
                run.font.size = Pt(block.font_size)
                run.font.color.rgb = _rgb(block.header_fg)
            row_offset = 1
        for r_idx, row_vals in enumerate(block.rows):
            row = tbl.rows[row_offset + r_idx]
            is_zebra = r_idx % 2 == 1
            for c_idx in range(num_cols):
                cell = row.cells[c_idx]
                if is_zebra:
                    _set_cell_shading(cell, _hex6(block.zebra_bg))
                _set_cell_margins(cell, block.cell_padding)
                p = cell.paragraphs[0]
                text = row_vals[c_idx] if c_idx < len(row_vals) else ""
                run = p.add_run(text)
                run.font.size = Pt(block.font_size)
                run.font.color.rgb = _rgb("#0F172A")
        return

    if isinstance(block, Grid):
        if not block.blocks:
            return
        col_widths = resolve_grid_col_widths(block, avail_width)
        n_cols = max(1, len(col_widths))
        n_rows = (len(block.blocks) + n_cols - 1) // n_cols
        tbl = container.add_table(rows=n_rows, cols=n_cols)
        for idx, child in enumerate(block.blocks):
            r_i, c_i = divmod(idx, n_cols)
            cell = tbl.cell(r_i, c_i)
            _set_cell_margins(cell, 4.0)
            _emit_block(cell, child, col_widths[c_i])
        return

    if isinstance(block, CanvasEmbed) and block.canvas is not None:
        disp_w, _ = resolve_embed_dimensions(block, avail_width, 0)
        pil_img = block.canvas.render_image()
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        buf.seek(0)
        p = container.add_paragraph()
        p.alignment = _ALIGN_MAP.get(block.align, WD_ALIGN_PARAGRAPH.CENTER)
        p.add_run().add_picture(buf, width=Pt(disp_w))
        if block.caption:
            p_cap = container.add_paragraph()
            p_cap.alignment = _ALIGN_MAP.get(block.align, WD_ALIGN_PARAGRAPH.CENTER)
            p_cap.paragraph_format.space_after = Pt(max(0.0, block.space_after))
            r_cap = p_cap.add_run(block.caption)
            r_cap.italic = True
            r_cap.font.size = Pt(9.5)
            r_cap.font.color.rgb = _rgb("#64748B")
        return

    if isinstance(block, Chart):
        png_bytes = _render_chart_png_bytes(block, avail_width)
        if png_bytes:
            p = container.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(max(0.0, block.space_after))
            p.add_run().add_picture(io.BytesIO(png_bytes), width=Pt(avail_width))


class DocxExporter:
    """Export an OpenStudio ``Document`` into a native editable Microsoft Word ``.docx`` file."""

    @classmethod
    def export_docx(
        cls,
        pages_blocks: Sequence[Sequence[Block]],
        size: PageSize,
        margins: Padding,
        path: str | Path,
        *,
        title: str = "Untitled Document",
        header: tuple[str, str] | None = None,
        footer: tuple[str, str] | None = None,
    ) -> Path:
        """Write an OpenStudio document block tree to ``path`` as a ``.docx`` file.

        Parameters
        ----------
        pages_blocks : Sequence[Sequence[Block]]
            Ordered sequence of logical pages containing OpenStudio ``Block`` instances.
        size : PageSize
            Target page dimensions in typographic points.
        margins : Padding
            Four-edge page margins in points.
        path : str or Path
            Destination ``.docx`` file path.
        title : str, default="Untitled Document"
            Word document core title property.
        header : tuple[str, str] or None, default=None
            Optional ``(text, align)`` running header configuration.
        footer : tuple[str, str] or None, default=None
            Optional ``(text, align)`` running footer configuration.

        Returns
        -------
        Path
            Resolved filesystem path of the written ``.docx`` file.
        """
        word_doc: Any = WordDocument()
        word_doc.core_properties.title = title
        word_doc.core_properties.author = "OpenStudio"

        section = word_doc.sections[0]
        section.page_width = Pt(size.width)
        section.page_height = Pt(size.height)
        section.top_margin = Pt(margins.top)
        section.bottom_margin = Pt(margins.bottom)
        section.left_margin = Pt(margins.left)
        section.right_margin = Pt(margins.right)

        total_pages = max(1, len(pages_blocks))
        if header is not None:
            hdr_p = section.header.paragraphs[0]
            hdr_p.alignment = _ALIGN_MAP.get(header[1], WD_ALIGN_PARAGRAPH.RIGHT)
            hdr_run = hdr_p.add_run(header[0].format(page=1, total=total_pages))
            hdr_run.font.size = Pt(9.0)
            hdr_run.font.color.rgb = _rgb("#64748B")

        if footer is not None:
            ftr_p = section.footer.paragraphs[0]
            ftr_p.alignment = _ALIGN_MAP.get(footer[1], WD_ALIGN_PARAGRAPH.CENTER)
            ftr_run = ftr_p.add_run(footer[0].format(page=1, total=total_pages))
            ftr_run.font.size = Pt(9.0)
            ftr_run.font.color.rgb = _rgb("#64748B")

        avail_width = max(72.0, size.width - margins.left - margins.right)
        for p_idx, blocks in enumerate(pages_blocks):
            if p_idx > 0:
                word_doc.add_page_break()
            for block in blocks:
                _emit_block(word_doc, block, avail_width)

        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        word_doc.save(str(out_path))
        return out_path.resolve()


__all__ = ["DocxExporter"]
