"""Headless multi-page document and presentation engine (``openstudio.document``)."""

from __future__ import annotations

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
from openstudio.document.doc import Document
from openstudio.document.docx_exporter import DocxExporter
from openstudio.document.docx_importer import import_docx_to_document
from openstudio.document.exporter import DocumentExporter
from openstudio.document.layout import DocumentLayoutSolver, LayoutBox

__all__ = [
    "Block",
    "BulletList",
    "Callout",
    "CanvasEmbed",
    "Chart",
    "Divider",
    "Document",
    "DocumentExporter",
    "DocumentLayoutSolver",
    "DocxExporter",
    "Footnote",
    "Grid",
    "Heading",
    "LayoutBox",
    "MetricStrip",
    "Page",
    "PageBreak",
    "PageSize",
    "Paragraph",
    "Spacer",
    "Table",
    "TableOfContents",
    "import_docx_to_document",
]
