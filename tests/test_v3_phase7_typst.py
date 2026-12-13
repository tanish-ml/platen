"""Tests for Phase 7: Native typst-py PDF & Vector Math Engine + Vendored Offline mitex."""

from __future__ import annotations

import hashlib

import pypdfium2 as pdfium

from openstudio import Document, Style
from openstudio.canvas.html_tags import expand_os_tags
from openstudio.document.typst_backend import (
    MITEX_VERSION,
    TYPST_PACKAGES_DIR,
    compile_markdown_pdf,
    compile_math_svg,
)


def test_vendored_mitex_package_exists_and_os_math_emits_inline_svg() -> None:
    """Verify vendored mitex exists locally and <os-math> returns clean inline <svg>."""
    mitex_dir = TYPST_PACKAGES_DIR / "preview" / "mitex" / MITEX_VERSION
    assert (mitex_dir / "mitex.wasm").is_file()
    assert (mitex_dir / "LICENSE").is_file()

    svg = compile_math_svg(
        r"\int_0^\infty e^{-x^2}\,dx = \frac{\sqrt{\pi}}{2}, \quad x \in \mathbb{R}^n",
        font_size_pt=22.0,
        color="#0F172A",
    )
    assert "<svg" in svg
    assert "</svg>" in svg

    expanded = expand_os_tags(
        r'<os-math display="block">\begin{bmatrix} 1 & 0 \\ 0 & 1 \end{bmatrix}</os-math>',
        style=Style.get("MidnightPro"),
        cache=None,
    )
    assert 'data-math-backend="typst-mitex"' in expanded
    assert "<svg" in expanded


def test_typst_markdown_pdf_byte_identical_and_selectable_text() -> None:
    """Verify typst-py + mitex produces byte-identical PDFs with selectable text and zero TeX."""
    md = (
        "# Deterministic Typst Whitepaper\n\n"
        "Consider $x \\in \\mathbb{R}^n$ with **bold** and `JetBrains Mono` inline code.\n\n"
        "$$A = \\begin{bmatrix} \\alpha & \\beta \\\\ \\gamma & \\delta \\end{bmatrix}, "
        "\\quad \\int_a^b f(x)\\,dx$$\n\n"
        "| **Subsystem** | **Backend** |\n"
        "| --- | --- |\n"
        "| **Math** | `typst-py + mitex` |\n"
    )
    pdf1 = compile_markdown_pdf(md, title="Determinism Check")
    pdf2 = compile_markdown_pdf(md, title="Determinism Check")
    assert pdf1.startswith(b"%PDF-")
    assert pdf1 == pdf2, "Expected byte-identical Typst PDF across consecutive runs!"
    assert hashlib.sha256(pdf1).hexdigest() == hashlib.sha256(pdf2).hexdigest()

    # Verify selectable PDF text extraction via pypdfium2
    pdf_doc = pdfium.PdfDocument(pdf1)
    try:
        assert len(pdf_doc) >= 1
        text_page = pdf_doc[0].get_textpage()
        extracted = text_page.get_text_range()
        assert "Deterministic Typst Whitepaper" in extracted
        assert "typst-py + mitex" in extracted
    finally:
        pdf_doc.close()


def test_document_render_pdf_bytes_with_typst_backend() -> None:
    """Verify Document.render_pdf_bytes(backend='typst') compiles byte-identically."""
    doc = Document(size="A4", title="Typst Doc Test")
    with doc.transaction("populate"):
        doc.add_heading("Typst Native Engine", level=1)
        doc.add_paragraph("Zero host TeX dependency with deterministic bundled fonts.")
        doc.add_table(headers=["Engine", "Determinism"], rows=[["typst-py", "Byte-Identical"]])
    b1 = doc.render_pdf_bytes(backend="typst")
    b2 = doc.render_pdf_bytes(backend="typst")
    assert b1.startswith(b"%PDF-")
    assert b1 == b2
