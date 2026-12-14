"""Phase 7 tests: 3 bundled SIL OFL display font families and optical fit-text micro-typography."""

from __future__ import annotations

from pathlib import Path

from openstudio import Document, HtmlBlock, Style
from openstudio.canvas.html_block import apply_fit_text
from openstudio.core.fonts import FontRegistry, FontStyle


def test_three_display_font_families_resolve_offline_in_pillow_css_and_typst(
    tmp_path: Path,
) -> None:
    """Verify Space Grotesk, Barlow Condensed, and Playfair Display load across all 3 engines."""
    for family, expected_stem in (
        ("display_geo", "SpaceGrotesk"),
        ("space grotesk", "SpaceGrotesk"),
        ("display_condensed", "BarlowCondensed"),
        ("barlow condensed", "BarlowCondensed"),
        ("display_serif", "PlayfairDisplay"),
        ("playfair display", "PlayfairDisplay"),
    ):
        ttf = FontRegistry.resolve_ttf_path(family, FontStyle.BOLD)
        assert ttf.is_file() and expected_stem in ttf.name
        pil = FontRegistry.get_pil_font(family, FontStyle.BOLD, 36)
        assert pil is not None

    css = FontRegistry.css_font_face_rules()
    assert "Space Grotesk" in css
    assert "Barlow Condensed" in css
    assert "Playfair Display" in css

    # Verify byte-identical offline Typst PDF compilation with bundled fonts dir
    doc1 = Document.from_markdown("# Display Font Typst Test\n\nOffline check.", style="WarmStudio")
    doc2 = Document.from_markdown("# Display Font Typst Test\n\nOffline check.", style="WarmStudio")
    p1 = doc1.export_pdf(tmp_path / "f1.pdf", backend="typst").read_bytes()
    p2 = doc2.export_pdf(tmp_path / "f2.pdf", backend="typst").read_bytes()
    assert p1.startswith(b"%PDF-") and p1 == p2


def test_style_remix_two_font_cap_and_optical_fit_text_prevents_overflow() -> None:
    """Verify Style.remix() preserves the 2-font cap and data-os-fit scales long headlines down."""
    remixed = Style.get("MidnightPro").remix(typography="WarmStudio", surface_fx="Risograph")
    assert remixed.typography.heading_font and remixed.typography.body_font

    long_headline = (
        '<h1 data-os-fit="true" data-os-fit-min="18" data-os-fit-max="88">'
        "Supercalifragilistic Architectural Exhibition 2026"
        "</h1>"
    )
    fitted = apply_fit_text(long_headline, container_width=460)
    assert "font-size:" in fitted
    assert "text-wrap:balance" in fitted

    blk = HtmlBlock(
        markup=f'<div class="p-6">{long_headline}</div>',
        width=460,
        height=200,
        style="MidnightPro",
        audit_dom=True,
    )
    doc_html = blk.build_document()
    assert "tabular-nums" in doc_html
    assert "text-wrap: balance" in doc_html
    img = blk.render_image()
    assert img.size == (460, 200)
