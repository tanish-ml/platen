"""Bidirectional Microsoft Word (``.docx``) importer compiling Word files into ``Document``."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from docx import Document as WordDocument
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table as WordTable
from docx.text.paragraph import Paragraph as WordParagraph

from openstudio.core.geometry import Padding
from openstudio.core.session import Session
from openstudio.document.blocks import PageSize

if TYPE_CHECKING:
    from openstudio.document.doc import Document


def _heading_level_from_style(style_name: str) -> int | None:
    """Return heading level ``1..6`` if ``style_name`` denotes a Word heading style."""
    norm = style_name.strip().lower()
    if norm.startswith("heading"):
        suffix = norm.replace("heading", "").strip()
        if suffix.isdigit():
            return max(1, min(6, int(suffix)))
        return 1
    if norm == "title":
        return 1
    return None


def _is_bullet_paragraph(para: Any) -> bool:
    """Return ``True`` when a ``python-docx`` paragraph is formatted as a list/bullet item."""
    style_name = (para.style.name if para.style is not None else "").lower()
    if "list" in style_name or "bullet" in style_name:
        return True
    p_pr = para._p.pPr
    return p_pr is not None and p_pr.numPr is not None


def import_docx_to_document(
    doc_cls: type[Document],
    path: str | Path,
    *,
    size: str | PageSize = "A4",
    margins: Padding | float = 48.0,
    session: Session | None = None,
) -> Document:
    """Parse an existing Microsoft Word ``.docx`` file into an editable OpenStudio ``Document``.

    Preserves document order across headings, paragraphs, bullet lists, and tables so the
    resulting ``Document`` can be edited, slot-filled via ``fill_slots()``, and re-exported
    to both vector PDF and ``.docx``.

    Parameters
    ----------
    doc_cls : type[Document]
        ``Document`` class constructor.
    path : str or Path
        Filesystem path to an existing ``.docx`` file.
    size : str or PageSize, default="A4"
        Target OpenStudio page size preset.
    margins : Padding or float, default=48.0
        Page margins in typographic points.
    session : Session or None, default=None
        Optional ``Session`` coordinator.

    Returns
    -------
    Document
        Populated and layout-verified OpenStudio ``Document``.
    """
    src_path = Path(path)
    word_doc: Any = WordDocument(str(src_path))
    title = word_doc.core_properties.title or src_path.stem or "Imported Document"
    doc = doc_cls(size=size, margins=margins, title=title, session=session)

    pending_bullets: list[str] = []

    def _flush_bullets() -> None:
        if pending_bullets:
            doc.add_bullet_list(list(pending_bullets))
            pending_bullets.clear()

    with doc.transaction("from_docx", validate_layout=True):
        body = word_doc.element.body
        for child in body.iterchildren():
            if isinstance(child, CT_P):
                para = WordParagraph(child, word_doc)
                text = para.text.strip()
                if not text:
                    continue
                style_name = para.style.name if para.style is not None else ""
                h_level = _heading_level_from_style(style_name)
                if h_level is not None:
                    _flush_bullets()
                    doc.add_heading(text, level=h_level)
                elif _is_bullet_paragraph(para):
                    pending_bullets.append(text)
                else:
                    _flush_bullets()
                    doc.add_paragraph(text)
            elif isinstance(child, CT_Tbl):
                _flush_bullets()
                tbl = WordTable(child, word_doc)
                all_rows = [[cell.text.strip() for cell in row.cells] for row in tbl.rows]
                if not all_rows:
                    continue
                if len(all_rows) == 1 and len(all_rows[0]) == 1:
                    # Single-cell shaded callout box roundtrip.
                    parts = [p.strip() for p in all_rows[0][0].splitlines() if p.strip()]
                    if len(parts) >= 2:
                        doc.add_callout(parts[0], " ".join(parts[1:]), variant="info")
                    elif parts:
                        doc.add_paragraph(parts[0])
                else:
                    headers = all_rows[0]
                    rows = all_rows[1:]
                    doc.add_table(headers=headers, rows=rows)
        _flush_bullets()

    return doc


__all__ = ["import_docx_to_document"]
