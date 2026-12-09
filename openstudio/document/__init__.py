"""Headless multi-page document and presentation engine (``openstudio.document``)."""

from __future__ import annotations

from openstudio.document.blocks import (
    Block,
    BulletList,
    Callout,
    CanvasEmbed,
    Chart,
    Divider,
    Grid,
    Heading,
    Page,
    PageSize,
    Paragraph,
    Spacer,
    Table,
)
from openstudio.document.doc import Document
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
    "Grid",
    "Heading",
    "LayoutBox",
    "Page",
    "PageSize",
    "Paragraph",
    "Spacer",
    "Table",
]
