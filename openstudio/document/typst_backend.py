"""Native ``typst-py`` + vendored offline ``mitex`` PDF and vector SVG math backend.

Zero host MiKTeX / TeX Live dependencies and 100% cross-OS byte-determinism via
``ignore_system_fonts=True``, bundled ``font_paths``, local ``package_path``, and a
pinned UTC epoch timestamp.
"""

from __future__ import annotations

import datetime
import io
import re
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import typst
from PIL import Image

if TYPE_CHECKING:
    from openstudio.document.doc import Document

_ASSETS_DIR: Path = Path(__file__).resolve().parent.parent / "assets"
BUNDLED_FONTS_DIR: Path = (_ASSETS_DIR / "fonts").resolve()
TYPST_PACKAGES_DIR: Path = (_ASSETS_DIR / "typst_packages").resolve()
MITEX_VERSION: str = "0.2.8"
DETERMINISTIC_TIMESTAMP: datetime.datetime = datetime.datetime(
    1970, 1, 1, 0, 0, 0, tzinfo=datetime.UTC
)


def _typst_escape(text: str) -> str:
    """Escape plain text for safe inclusion inside Typst markup."""
    out = text.replace("\\", "\\\\")
    for ch in ("#", "$", "*", "_", "`", "<", ">", "@", "[", "]", "~"):
        out = out.replace(ch, f"\\{ch}")
    return out


def _typst_raw_literal(tex: str) -> str:
    """Wrap raw LaTeX text safely inside a Typst backtick raw string."""
    clean = tex.strip()
    if "`" not in clean:
        return f"`{clean}`"
    return f"```{clean}```"


def compile_typst_bytes(
    source: str,
    *,
    fmt: str = "pdf",
    ppi: float = 144.0,
    root: Path | None = None,
) -> bytes:
    """Compile Typst source bytes deterministically offline with bundled fonts and ``mitex``.

    Parameters
    ----------
    source : str
        Complete Typst document markup.
    fmt : str, default="pdf"
        Output format: ``"pdf"``, ``"svg"``, or ``"png"``.
    ppi : float, default=144.0
        Pixels per inch when ``fmt="png"``.
    root : Path or None, default=None
        Optional root directory for resolving embedded images.

    Returns
    -------
    bytes
        Byte-identical compiled PDF, SVG, or first-page PNG payload.
    """
    raw_input = source.encode("utf-8")
    kwargs: dict[str, Any] = {
        "font_paths": [str(BUNDLED_FONTS_DIR)],
        "ignore_system_fonts": True,
        "format": fmt,
        "package_path": str(TYPST_PACKAGES_DIR),
        "timestamp": DETERMINISTIC_TIMESTAMP,
    }
    if fmt == "png":
        kwargs["ppi"] = float(ppi)
    if root is not None:
        kwargs["root"] = str(root.resolve())
        main_path = root / "main.typ"
        main_path.write_bytes(raw_input)
        result = typst.compile(str(main_path), **kwargs)
    else:
        result = typst.compile(raw_input, **kwargs)

    if isinstance(result, list):
        return bytes(result[0]) if result else b""
    return bytes(result)


def compile_math_svg(
    tex: str,
    *,
    font_size_pt: float = 20.0,
    color: str = "#0F172A",
    display: bool = True,
) -> str:
    """Compile LaTeX math into a crisp, transparent-background inline ``<svg>`` via ``mitex``.

    Parameters
    ----------
    tex : str
        LaTeX math expression (without outer ``$`` delimiters).
    font_size_pt : float, default=20.0
        Target font size in typographic points.
    color : str, default="#0F172A"
        Foreground ink hex color.
    display : bool, default=True
        ``True`` for display-mode ``#mitex(...)``; ``False`` for inline ``#mi(...)``.

    Returns
    -------
    str
        Self-contained inline ``<svg ...>...</svg>`` markup.
    """
    clean_tex = tex.strip().strip("$").strip()
    macro = "mitex" if display else "mi"
    hex_col = color.strip()
    if not hex_col.startswith("#"):
        hex_col = f"#{hex_col}"
    src = (
        f'#import "@preview/mitex:{MITEX_VERSION}": mi, mitex\n'
        "#set page(width: auto, height: auto, margin: 2pt, fill: none)\n"
        f'#set text(size: {font_size_pt:.1f}pt, fill: rgb("{hex_col}"))\n'
        f"#{macro}({_typst_raw_literal(clean_tex)})\n"
    )
    svg_bytes = compile_typst_bytes(src, fmt="svg")
    return svg_bytes.decode("utf-8")


def compile_math_png(
    tex: str,
    *,
    font_size_pt: float = 24.0,
    color: str = "#0F172A",
    display: bool = True,
    ppi: float = 240.0,
) -> Image.Image:
    """Compile LaTeX math into a high-DPI transparent RGBA Pillow image via ``mitex``."""
    clean_tex = tex.strip().strip("$").strip()
    macro = "mitex" if display else "mi"
    hex_col = color.strip()
    if not hex_col.startswith("#"):
        hex_col = f"#{hex_col}"
    src = (
        f'#import "@preview/mitex:{MITEX_VERSION}": mi, mitex\n'
        "#set page(width: auto, height: auto, margin: 3pt, fill: none)\n"
        f'#set text(size: {font_size_pt:.1f}pt, fill: rgb("{hex_col}"))\n'
        f"#{macro}({_typst_raw_literal(clean_tex)})\n"
    )
    png_bytes = compile_typst_bytes(src, fmt="png", ppi=ppi)
    with Image.open(io.BytesIO(png_bytes)) as im:
        return im.convert("RGBA")


def _inline_md_to_typst(text: str, *, wrap_code: bool = False) -> str:
    """Translate inline ``$math$``, ``**bold**``, and `` `code` `` into native Typst/mitex."""
    parts: list[str] = []
    pos = 0
    token_re = re.compile(r"(\$([^$\n]+)\$|\*\*([^*]+)\*\*|`([^`]+)`)")
    for m in token_re.finditer(text):
        if m.start() > pos:
            parts.append(_typst_escape(text[pos : m.start()]))
        if m.group(2) is not None:
            parts.append(f"#mi({_typst_raw_literal(m.group(2))})")
        elif m.group(3) is not None:
            parts.append(f"*{_typst_escape(m.group(3))}*")
        elif m.group(4) is not None:
            raw_code = m.group(4)
            if wrap_code:
                # Insert zero-width break points after punctuation and glue closing ')' with WJ.
                raw_code = re.sub(r"([._(,/])(?!\)|$)", "\\1\u200b", raw_code)
                raw_code = re.sub(r"(?=\))", "\u2060", raw_code)
            escaped_code = raw_code.replace("\\", "\\\\").replace('"', '\\"')
            parts.append(f'#raw("{escaped_code}")')
        pos = m.end()
    if pos < len(text):
        parts.append(_typst_escape(text[pos:]))
    return "".join(parts)


def compile_markdown_pdf(
    md_text: str,
    *,
    title: str = "Untitled Document",
    size: str = "A4",
    margins_pt: float = 48.0,
    header: str | None = None,
    footer: str | None = "Page {page} of {total}",
    embeds: Mapping[str, Any] | None = None,
) -> bytes:
    """Compile Markdown with ``$math$``, ``$$math$$``, GFM tables, and charts via ``typst-py``.

    Supports ``![caption](embed:key)`` syntax to inline live ``Canvas`` or Pillow images
    from ``embeds`` with zero persistent temporary files.
    """
    page_dims = {
        "A4": ("595.28pt", "841.89pt"),
        "LETTER": ("612pt", "792pt"),
        "16:9": ("960pt", "540pt"),
    }
    pw, ph = page_dims.get(size.upper(), ("595.28pt", "841.89pt"))

    header_stmt = (
        f'header: align(right, text(size: 8.5pt, fill: rgb("#64748B"))[{_typst_escape(header)}]),'
        if header
        else ""
    )
    footer_stmt = (
        'footer: align(center, text(size: 8.5pt, fill: rgb("#64748B"))'
        '[Page #context counter(page).display("1 of 1", both: true)]),'
        if footer
        else ""
    )

    lines_out: list[str] = [
        f'#import "@preview/mitex:{MITEX_VERSION}": mi, mitex',
        f'#set document(title: "{title.replace(chr(34), "")}")',
        f"#set page(width: {pw}, height: {ph}, margin: {margins_pt:.1f}pt, "
        f"{header_stmt} {footer_stmt})",
        '#set text(font: ("Inter", "DejaVu Sans"), size: 10.5pt, fill: rgb("#1E293B"))',
        "#set par(leading: 0.72em, spacing: 1.05em)",
        '#show raw: set text(font: ("JetBrains Mono", "DejaVu Sans"), size: 9pt)',
        "",
    ]

    with tempfile.TemporaryDirectory(prefix="os_typst_") as tmpdir:
        root_dir = Path(tmpdir)
        embed_files: dict[str, str] = {}
        if embeds:
            for key, obj in embeds.items():
                safe_key = re.sub(r"[^a-zA-Z0-9_-]", "_", key)
                if hasattr(obj, "to_svg") and callable(obj.to_svg):
                    fname = f"embed_{safe_key}.svg"
                    (root_dir / fname).write_text(str(obj.to_svg()), encoding="utf-8")
                else:
                    fname = f"embed_{safe_key}.png"
                    fpath = root_dir / fname
                    if isinstance(obj, Image.Image):
                        obj.convert("RGBA").save(fpath, format="PNG")
                    elif hasattr(obj, "render_image"):
                        obj.render_image().convert("RGBA").save(fpath, format="PNG")
                embed_files[key] = fname

        raw_lines = md_text.splitlines()
        idx = 0
        while idx < len(raw_lines):
            stripped = raw_lines[idx].strip()
            if not stripped:
                idx += 1
                continue

            # Explicit pagebreak marker
            if stripped == "<!-- pagebreak -->":
                lines_out.append("#pagebreak()")
                idx += 1
                continue

            # Fenced code block
            if stripped.startswith("```"):
                lang = stripped[3:].strip()
                idx += 1
                code_lines: list[str] = []
                while idx < len(raw_lines) and not raw_lines[idx].strip().startswith("```"):
                    code_lines.append(raw_lines[idx])
                    idx += 1
                if idx < len(raw_lines):
                    idx += 1
                code_body = "\n".join(code_lines)
                code_lbl = _typst_escape(lang or "text")
                lines_out.append(
                    '#block(width: 100%, fill: rgb("#F1F5F9"), '
                    'stroke: (left: 3pt + rgb("#6366F1")), '
                    "inset: 10pt, radius: 4pt)[\n"
                    '#text(size: 8.5pt, weight: "bold", fill: rgb("#4338CA"))'
                    f"[Code ({code_lbl})]\n"
                    f"```{lang}\n{code_body}\n```\n]"
                )
                continue

            # Display math $$ ... $$
            if stripped.startswith("$$"):
                if stripped.endswith("$$") and len(stripped) > 4:
                    tex = stripped[2:-2].strip()
                    idx += 1
                else:
                    idx += 1
                    mlines: list[str] = []
                    while idx < len(raw_lines) and not raw_lines[idx].strip().endswith("$$"):
                        mlines.append(raw_lines[idx].strip())
                        idx += 1
                    if idx < len(raw_lines):
                        tail = raw_lines[idx].strip()
                        if tail != "$$":
                            mlines.append(tail[:-2].strip())
                        idx += 1
                    tex = " ".join(mlines)
                lines_out.append(
                    f"#align(center, block(inset: (y: 6pt))[#mitex({_typst_raw_literal(tex)})])"
                )
                continue

            # Embedded image/chart: ![caption](embed:key)
            emb_m = re.match(r"^!\[([^\]]*)\]\(embed:([^)]+)\)$", stripped)
            if emb_m and emb_m.group(2).strip() in embed_files:
                raw_cap = emb_m.group(1).strip()
                # Strip redundant leading 'Figure N:' since Typst auto-numbers #figure captions.
                clean_cap = re.sub(
                    r"^(?:Figure|Fig\.?)\s*\d+\s*[:.\-]\s*", "", raw_cap, flags=re.IGNORECASE
                )
                fname = embed_files[emb_m.group(2).strip()]
                lines_out.append(
                    f'#figure(image("{fname}", width: 92%), '
                    f"caption: [{_inline_md_to_typst(clean_cap)}])"
                )
                idx += 1
                continue

            # Horizontal rule
            if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
                lines_out.append('#line(length: 100%, stroke: 0.75pt + rgb("#CBD5E1"))')
                idx += 1
                continue

            # Headings
            hm = re.match(r"^(#{1,4})\s+(.*)$", stripped)
            if hm:
                lvl = len(hm.group(1))
                sizes = {1: "20pt", 2: "15pt", 3: "12.5pt", 4: "11pt"}
                lines_out.append(
                    f"#block(above: 14pt, below: 6pt, breakable: false)["
                    f'#text(size: {sizes[lvl]}, weight: "bold", fill: rgb("#0F172A"))'
                    f"[{_inline_md_to_typst(hm.group(2).strip())}]]"
                )
                idx += 1
                continue

            # Callout (> ... or GitHub Alert > [!NOTE] / [!TIP] / [!WARNING] / [!IMPORTANT])
            if stripped.startswith(">"):
                qlines: list[str] = []
                while idx < len(raw_lines) and raw_lines[idx].strip().startswith(">"):
                    qlines.append(raw_lines[idx].strip().lstrip(">").strip())
                    idx += 1
                alert_title = ""
                fill_hex = "#EFF6FF"
                accent_hex = "#2563EB"
                if qlines:
                    am = re.match(
                        r"^\[!(NOTE|TIP|WARNING|IMPORTANT|CAUTION)\]\s*(.*)$",
                        qlines[0],
                        flags=re.IGNORECASE,
                    )
                    if am:
                        kind_u = am.group(1).upper()
                        alert_title = kind_u.title()
                        palette_map = {
                            "NOTE": ("#EFF6FF", "#2563EB"),
                            "TIP": ("#F0FDF4", "#16A34A"),
                            "WARNING": ("#FFFBEB", "#D97706"),
                            "IMPORTANT": ("#F5F3FF", "#7C3AED"),
                            "CAUTION": ("#FEF2F2", "#DC2626"),
                        }
                        fill_hex, accent_hex = palette_map.get(kind_u, ("#EFF6FF", "#2563EB"))
                        rest = am.group(2).strip()
                        qlines = ([rest] if rest else []) + qlines[1:]
                body_q = " ".join(ln for ln in qlines if ln)
                title_part = (
                    f'#text(weight: "bold", fill: rgb("{accent_hex}"))'
                    f"[{_typst_escape(alert_title)}]\\ "
                    if alert_title
                    else ""
                )
                lines_out.append(
                    f'#block(width: 100%, fill: rgb("{fill_hex}"), '
                    f'stroke: (left: 3pt + rgb("{accent_hex}")), '
                    f"inset: 10pt, radius: 4pt)[{title_part}{_inline_md_to_typst(body_q)}]"
                )
                continue

            # GFM Table
            if (
                "|" in stripped
                and idx + 1 < len(raw_lines)
                and re.fullmatch(r"[\s|:-]+", raw_lines[idx + 1].strip())
                and "-" in raw_lines[idx + 1]
            ):
                headers = [c.strip() for c in stripped.strip("|").split("|")]
                idx += 2
                rows: list[list[str]] = []
                while idx < len(raw_lines) and "|" in raw_lines[idx] and raw_lines[idx].strip():
                    rows.append([c.strip() for c in raw_lines[idx].strip().strip("|").split("|")])
                    idx += 1
                ncols = max(1, len(headers))
                cells: list[str] = [
                    'table.cell(fill: rgb("#1E293B"))'
                    '[#text(size: 9pt, fill: white, weight: "bold")'
                    f"[{_inline_md_to_typst(h, wrap_code=True)}]]"
                    for h in headers
                ]
                for r_idx, row in enumerate(rows):
                    bg_c = 'rgb("#F8FAFC")' if r_idx % 2 == 1 else "white"
                    padded = row + [""] * max(0, ncols - len(row))
                    for cell in padded[:ncols]:
                        cells.append(
                            f"table.cell(fill: {bg_c})[#text(size: 9pt)"
                            f"[{_inline_md_to_typst(cell, wrap_code=True)}]]"
                        )
                lines_out.append(
                    f"#table(columns: ({', '.join(['1fr'] * ncols)}), "
                    'inset: 7pt, stroke: 0.5pt + rgb("#CBD5E1"), '
                    f"{', '.join(cells)})"
                )
                continue

            # Ordered list
            if re.match(r"^\d+\.\s+", stripped):
                while idx < len(raw_lines) and re.match(r"^\d+\.\s+", raw_lines[idx].strip()):
                    item_txt = re.sub(r"^\d+\.\s+", "", raw_lines[idx].strip())
                    lines_out.append(f"+ {_inline_md_to_typst(item_txt)}")
                    idx += 1
                continue

            # Unordered list
            if re.match(r"^[-*]\s+", stripped):
                while idx < len(raw_lines) and re.match(r"^[-*]\s+", raw_lines[idx].strip()):
                    item_txt = re.sub(r"^[-*]\s+", "", raw_lines[idx].strip())
                    lines_out.append(f"- {_inline_md_to_typst(item_txt)}")
                    idx += 1
                continue

            # Paragraph
            plines: list[str] = []
            while idx < len(raw_lines):
                cur = raw_lines[idx].strip()
                if (
                    not cur
                    or cur.startswith(("#", ">", "```", "$$", "<!--"))
                    or re.match(r"^[-*]\s+", cur)
                    or re.match(r"^\d+\.\s+", cur)
                    or re.match(r"^!\[", cur)
                ):
                    break
                plines.append(cur)
                idx += 1
            if plines:
                lines_out.append(_inline_md_to_typst(" ".join(plines)))
                lines_out.append("")

        return compile_typst_bytes("\n".join(lines_out), fmt="pdf", root=root_dir)


def compile_document_pdf(doc: Document) -> bytes:
    """Compile a structured OpenStudio ``Document`` into a byte-identical Typst vector PDF."""
    from openstudio.document.blocks import (
        BulletList,
        Callout,
        CanvasEmbed,
        Divider,
        Heading,
        MetricStrip,
        PageBreak,
        Paragraph,
        Spacer,
        Table,
    )

    pw = f"{doc.size.width:.2f}pt"
    ph = f"{doc.size.height:.2f}pt"
    m = doc.margins
    lines_out: list[str] = [
        f'#import "@preview/mitex:{MITEX_VERSION}": mi, mitex',
        f'#set document(title: "{doc.title.replace(chr(34), "")}")',
        f"#set page(width: {pw}, height: {ph}, "
        f"margin: (top: {m.top:.1f}pt, right: {m.right:.1f}pt, "
        f"bottom: {m.bottom:.1f}pt, left: {m.left:.1f}pt))",
        '#set text(font: ("Inter", "DejaVu Sans"), size: 10.5pt, fill: rgb("#1E293B"))',
        '#show raw: set text(font: ("JetBrains Mono", "DejaVu Sans"), size: 9pt)',
        "",
    ]

    with tempfile.TemporaryDirectory(prefix="os_typst_doc_") as tmpdir:
        root_dir = Path(tmpdir)
        embed_counter = 0
        for p_idx, page in enumerate(doc.pages):
            if p_idx > 0:
                lines_out.append("#pagebreak()")
            for blk in page.blocks:
                if isinstance(blk, Heading):
                    sizes = {1: "20pt", 2: "15pt", 3: "12.5pt", 4: "11pt"}
                    sz = sizes.get(blk.level, "11pt")
                    lines_out.append(
                        f"#block(above: 12pt, below: 6pt, breakable: false)["
                        f'#text(size: {sz}, weight: "bold", fill: rgb("{blk.color}"))'
                        f"[{_typst_escape(blk.text)}]]"
                    )
                elif isinstance(blk, Paragraph):
                    lines_out.append(
                        f'#text(size: {blk.font_size:.1f}pt, fill: rgb("{blk.color}"))'
                        f"[{_typst_escape(blk.text)}]\n"
                    )
                elif isinstance(blk, BulletList):
                    prefix = "+" if blk.ordered else "-"
                    for item in blk.items:
                        lines_out.append(f"{prefix} {_typst_escape(item)}")
                elif isinstance(blk, Divider):
                    lines_out.append(
                        f'#line(length: 100%, stroke: {blk.thickness:.1f}pt + rgb("{blk.color}"))'
                    )
                elif isinstance(blk, Spacer):
                    lines_out.append(f"#v({blk.height:.1f}pt)")
                elif isinstance(blk, PageBreak):
                    lines_out.append("#pagebreak()")
                elif isinstance(blk, Callout):
                    font_expr = (
                        'font: ("JetBrains Mono", "DejaVu Sans"), '
                        if blk.font_family == "mono"
                        else ""
                    )
                    lines_out.append(
                        '#block(width: 100%, fill: rgb("#F1F5F9"), '
                        'stroke: (left: 3pt + rgb("#2563EB")), inset: 10pt, radius: 4pt)['
                        f'#text(weight: "bold")[{_typst_escape(blk.title)}]\\ '
                        f"#text({font_expr}size: {blk.font_size:.1f}pt)[{_typst_escape(blk.body)}]]"
                    )
                elif isinstance(blk, Table):
                    ncols = max(1, len(blk.headers))
                    cells: list[str] = [
                        f'table.cell(fill: rgb("{blk.header_bg}"))'
                        f'[#text(fill: rgb("{blk.header_fg}"), weight: "bold")'
                        f"[{_typst_escape(h)}]]"
                        for h in blk.headers
                    ]
                    for r_idx, row in enumerate(blk.rows):
                        bg_c = f'rgb("{blk.zebra_bg}")' if r_idx % 2 == 1 else "white"
                        for cell in list(row)[:ncols]:
                            cell_txt = str(cell)
                            if "`" not in cell_txt and len(cell_txt) > 18:
                                cell_txt = re.sub(r"([._(,/])(?!\)|$)", "\\1\u200b", cell_txt)
                                cell_txt = re.sub(r"(?=\))", "\u2060", cell_txt)
                            cells.append(
                                f"table.cell(fill: {bg_c})"
                                f"[{_inline_md_to_typst(cell_txt, wrap_code=True)}]"
                            )
                    lines_out.append(
                        f"#table(columns: ({', '.join(['1fr'] * ncols)}), "
                        f"inset: {blk.cell_padding:.1f}pt, "
                        'stroke: 0.5pt + rgb("#CBD5E1"), '
                        f"{', '.join(cells)})"
                    )
                elif isinstance(blk, MetricStrip):
                    cols = max(1, len(blk.metrics))
                    cards = [
                        '#block(fill: rgb("#F8FAFC"), stroke: 0.75pt + rgb("#CBD5E1"), '
                        f'inset: 8pt, radius: 4pt)[#text(size: 8.5pt, fill: rgb("#64748B"))'
                        f"[{_typst_escape(lbl)}]\\ "
                        f'#text(size: 15pt, weight: "bold")[{_typst_escape(val)}]\\ '
                        f'#text(size: 8.5pt, fill: rgb("#16A34A"))[{_typst_escape(delta)}]]'
                        for lbl, val, delta in blk.metrics
                    ]
                    lines_out.append(
                        f"#grid(columns: ({', '.join(['1fr'] * cols)}), gutter: 10pt, "
                        f"{', '.join(cards)})"
                    )
                elif isinstance(blk, CanvasEmbed) and blk.canvas is not None:
                    embed_counter += 1
                    if hasattr(blk.canvas, "to_svg") and callable(blk.canvas.to_svg):
                        fname = f"canvas_{embed_counter}.svg"
                        (root_dir / fname).write_text(str(blk.canvas.to_svg()), encoding="utf-8")
                    else:
                        fname = f"canvas_{embed_counter}.png"
                        blk.canvas.render_image().convert("RGBA").save(
                            root_dir / fname, format="PNG"
                        )
                    w_expr = f"{blk.width:.1f}pt" if blk.width else "92%"
                    if blk.caption:
                        clean_cap = re.sub(
                            r"^(?:Figure|Fig\.?)\s*\d+\s*[:.\-\u2014]\s*",
                            "",
                            blk.caption.strip(),
                            flags=re.IGNORECASE,
                        )
                        lines_out.append(
                            f'#figure(image("{fname}", width: {w_expr}), '
                            f"caption: [{_typst_escape(clean_cap)}])"
                        )
                    else:
                        lines_out.append(f'#align(center, image("{fname}", width: {w_expr}))')

        return compile_typst_bytes("\n".join(lines_out), fmt="pdf", root=root_dir)


__all__ = [
    "BUNDLED_FONTS_DIR",
    "DETERMINISTIC_TIMESTAMP",
    "MITEX_VERSION",
    "TYPST_PACKAGES_DIR",
    "compile_document_pdf",
    "compile_markdown_pdf",
    "compile_math_png",
    "compile_math_svg",
    "compile_typst_bytes",
]
