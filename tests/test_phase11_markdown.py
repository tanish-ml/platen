"""Tests for Phase 11 unified Markdown-to-Document compiler (add_markdown & from_markdown)."""

from __future__ import annotations

from openstudio import Callout, CanvasEmbed, Document, Heading, Paragraph, Table


def test_unified_markdown_compiler_headings_tables_code_callouts_and_math() -> None:
    """Verify add_markdown() and Document.from_markdown() share one full-featured codepath."""
    md = """
# OpenStudio v2.0 Unified Markdown

Inline equation $E = mc^2$ renders cleanly inside prose without raw backslashes.

> [!WARNING] Always verify contrast over composited MeshGradient backgrounds.

```python
from openstudio import Canvas
c = Canvas(1080, 1350)
```

$$I(x,y) = \\frac{\\sum_i w_i C_i}{\\sum_i w_i}$$

| Engine | Output | Status |
| --- | --- | --- |
| Canvas | PNG/SVG | PASS |
| Document | PDF/DOCX | PASS |

- Bullet one with $\\alpha + \\beta$
- Bullet two

---
"""
    doc = Document.from_markdown(md, title="Unified MD Test")
    blocks = [b for p in doc.pages for b in p.blocks]
    types = {type(b) for b in blocks}
    assert {Heading, Paragraph, Callout, CanvasEmbed, Table} <= types
    assert doc.render_pdf_bytes().startswith(b"%PDF-")

    # Verify doc.add_markdown() works incrementally inside an existing document transaction.
    doc2 = Document(size="A4", title="Incremental MD")
    with doc2.transaction("append_md"):
        added = doc2.add_markdown("## Section Two\n\n> Quick callout note\n")
    assert len(added) == 2
    assert isinstance(added[0], Heading)
    assert isinstance(added[1], Callout)
