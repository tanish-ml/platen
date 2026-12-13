"""Tests for Phase 12 single-source multi-aspect export (``reformat()``)."""

from __future__ import annotations

from openstudio import Canvas, Document, HtmlBlock, LaunchPoster, reformat


def test_reformat_canvas_and_html_block_across_all_aspects_and_a4() -> None:
    """Verify reformat() compiles a single Canvas or HtmlBlock into 1:1, 16:9, 9:16, and A4 PDF."""
    poster = LaunchPoster.build(title="Multi-Aspect Launch", style="MidnightPro")
    bundle = reformat(poster, targets=("1:1", "16:9", "9:16", "A4"), title="Multi-Aspect Brief")

    assert isinstance(bundle["1:1"], Canvas)
    assert (bundle["1:1"].width, bundle["1:1"].height) == (1080, 1080)
    assert isinstance(bundle["16:9"], Canvas)
    assert (bundle["16:9"].width, bundle["16:9"].height) == (1920, 1080)
    assert isinstance(bundle["9:16"], Canvas)
    assert (bundle["9:16"].width, bundle["9:16"].height) == (1080, 1920)
    assert isinstance(bundle["A4"], Document)
    assert bundle["A4"].render_pdf_bytes().startswith(b"%PDF-")

    html_src = HtmlBlock(
        markup=(
            '<div class="p-6 rounded-2xl bg-surface text-primary"><h2>Responsive Card</h2></div>'
        ),
        width=800,
        height=400,
        style="MidnightPro",
        use_cache=False,
    )
    html_bundle = reformat(html_src, targets=("1:1", "16:9"))
    assert isinstance(html_bundle["1:1"], Canvas)
    assert html_bundle["1:1"].render_image().size == (1080, 1080)
    assert isinstance(html_bundle["16:9"], Canvas)
    assert html_bundle["16:9"].render_image().size == (1920, 1080)
