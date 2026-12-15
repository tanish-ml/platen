"""Headless multi-page document and presentation engine (``platen.document``)."""

from __future__ import annotations

from platen.document.blocks import (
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
from platen.document.doc import Document
from platen.document.docx_exporter import DocxExporter
from platen.document.docx_importer import import_docx_to_document
from platen.document.exporter import DocumentExporter
from platen.document.layout import DocumentLayoutSolver, LayoutBox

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
