"""Unit tests for multi-page ``Document`` layout solving, blocks, PDF, and PNG export."""

from __future__ import annotations

from openstudio import (
    Block,
    BulletList,
    Divider,
    Document,
    Grid,
    Heading,
    Padding,
    Page,
    PageSize,
    Paragraph,
    Spacer,
    Table,
)


def test_document_scaffold_instantiation() -> None:
    """Verify Phase 0 ``Document``, ``Page``, ``PageSize``, and positional/kw flow blocks."""
    doc = Document(size="A4", title="Phase 0 Check", id="doc_check")
    page = Page(
        index=0,
        size=PageSize.A4,
        margins=Padding(top=48.0, right=48.0, bottom=48.0, left=48.0),
    )
    heading = Heading("Title", level=1, id="h1")
    paragraph = Paragraph("Body copy", font_size=10.5)
    bullets = BulletList(["One", "Two"])
    grid = Grid([paragraph, bullets], columns=[1.0, 2.0])
    table = Table(headers=["Col"], rows=[["Val"]], col_widths=[120.0])
    spacer = Spacer(12.0)
    divider = Divider()
    assert doc.id == "doc_check"
    assert page.size.name == "A4"
    assert heading.id == "h1"
    assert heading.text == "Title"
    assert paragraph.text == "Body copy"
    assert paragraph.id.startswith("block_")
    for block in (heading, paragraph, bullets, grid, table, spacer, divider):
        assert isinstance(block, Block)
