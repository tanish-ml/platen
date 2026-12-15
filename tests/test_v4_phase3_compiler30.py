"""Phase 3 tests: measure-native SpatialAST 3.0, PL-E009, PL-E010, and PL-W208..PL-W216."""

from __future__ import annotations

import time
from pathlib import Path

from PIL import Image

from platen import Canvas, HtmlBlock, Style
from platen.compiler.ast import SpatialAST
from platen.compiler.diagnostics import analyze_spatial_ast, check_blank_frame
from platen.compiler.lint import lint_spatial_ast


def test_measure_native_spatial_ast_speed_and_accuracy() -> None:
    """SpatialAST.from_html_block() extracts Takumi-measured bounds in < 25ms without raster."""
    st = Style.get("MidnightPro")
    blk = HtmlBlock(
        markup=(
            '<div class="w-full h-full p-10 bg-primary flex flex-col gap-4">'
            '<h1 data-pl-id="title" style="font-size:44px;">Takumi Measure AST</h1>'
            '<p data-pl-id="body" style="font-size:18px;">Fast zero-raster box extraction.</p>'
            "</div>"
        ),
        width=800,
        height=500,
        style=st,
    )
    # Warm engine once
    SpatialAST.from_html_block(blk)
    t0 = time.perf_counter()
    ast = SpatialAST.from_html_block(blk)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 25.0, f"Measure AST took {elapsed_ms:.2f}ms"

    title_node = next(n for n in ast.nodes if n.node_id == "title")
    body_node = next(n for n in ast.nodes if n.node_id == "body")
    assert title_node.bounds.y < body_node.bounds.y
    assert len(title_node.metadata.get("runs", [])) >= 1


def test_pl_e009_blank_frame_and_pl_e010_raw_markup_leak() -> None:
    """Verify PL-E009 [BlankFrame] and PL-E010 [RawMarkupLeak] (including <code>/<pre> skip)."""
    st = Style.get("MidnightPro")
    # PL-E009 positive: opacity:0 foreground shape -> blank frame
    cv_blank = Canvas(300, 200, background="#0F172A", id="blank_cv")
    cv_blank.add_shape(
        "rect", x=40, y=40, width=120, height=60, fill="#FFFFFF", opacity=0.0, id="s0"
    )
    ast_blank = SpatialAST.from_canvas(cv_blank)
    assert any(d.code == "PL-E009" for d in analyze_spatial_ast(ast_blank))
    blank_img = Image.new("RGB", (300, 200), (15, 23, 42))
    assert check_blank_frame(blank_img, ast_blank) is not None

    # PL-E009 negative: visible foreground text
    cv_ok = Canvas(300, 200, background="#0F172A", id="ok_cv")
    cv_ok.add_text("Visible", x=40, y=40, font_size=28, color="#FFFFFF", id="t1")
    ast_ok = SpatialAST.from_canvas(cv_ok)
    assert not any(d.code == "PL-E009" for d in analyze_spatial_ast(ast_ok))

    # PL-E010 positive: unexpanded tag + raw LaTeX in <p>
    blk_leak = HtmlBlock(
        markup=(
            '<div class="p-8 bg-primary text-primary">'
            "<p>Broken math: \\frac{a}{b} and <pl-bogus /></p>"
            "</div>"
        ),
        width=600,
        height=300,
        style=st,
    )
    diags_leak = analyze_spatial_ast(SpatialAST.from_html_block(blk_leak))
    assert any(d.code == "PL-E010" for d in diags_leak)

    # PL-E010 negative: <code> and <pre> documentation examples are exempted
    blk_docs = HtmlBlock(
        markup=(
            '<div class="p-8 bg-primary text-primary">'
            "<pre><code>&lt;pl-icon name='zap' /&gt; and \\frac{1}{2}</code></pre>"
            "<code>\\mathbb{R}^n</code>"
            "</div>"
        ),
        width=600,
        height=300,
        style=st,
    )
    diags_docs = analyze_spatial_ast(SpatialAST.from_html_block(blk_docs))
    assert not any(d.code == "PL-E010" for d in diags_docs)


def test_pl_w208_to_pl_w211_and_pl_w216_designer_warnings(tmp_path: Path) -> None:
    """Verify positive and negative cases for PL-W208, PL-W209, PL-W210, PL-W211, and PL-W216."""
    st = Style.get("MidnightPro")

    # 1. PL-W208 [TextClipped] + PL-W209 [HierarchyCollapse] + PL-W210 [FontOverload] + PL-W216
    bad_blk = HtmlBlock(
        markup=(
            '<div class="w-full h-full p-8 bg-primary flex flex-col gap-3">'
            '<h1 data-pl-id="orphan_h1" style="width:260px;font-size:28px;text-wrap:wrap;'
            "font-family:'Space Grotesk',sans-serif;\">Deterministic Design Systems Scale</h1>"
            '<div data-pl-id="clipped_box" style="width:110px;height:24px;overflow:hidden;'
            'white-space:nowrap;font-size:18px;font-family:Inter,sans-serif;">'
            "This text is definitely too wide for 110px</div>"
            "<p style=\"font-size:21px;font-family:'Playfair Display',serif;\">Body A</p>"
            "<p style=\"font-size:21px;font-family:'JetBrains Mono',monospace;\">Body B</p>"
            "</div>"
        ),
        width=700,
        height=500,
        style=st,
    )
    warns = lint_spatial_ast(SpatialAST.from_html_block(bad_blk), style_name=st.name)
    codes = {w.code for w in warns}
    assert "PL-W208" in codes
    assert "PL-W209" in codes
    assert "PL-W210" in codes
    assert "PL-W216" in codes

    # 2. PL-W211 [AspectDistortion] positive vs negative
    sq_path = tmp_path / "sq.png"
    Image.new("RGBA", (100, 100), (56, 189, 248, 255)).save(sq_path)

    cv_stretch = Canvas(600, 400, background="#0F172A", id="stretch_cv")
    cv_stretch.add_image(sq_path, x=40, y=40, width=400, height=100, fit="fill", id="hero_img")
    w_stretch = lint_spatial_ast(SpatialAST.from_canvas(cv_stretch))
    assert any(w.code == "PL-W211" for w in w_stretch)

    cv_cover = Canvas(600, 400, background="#0F172A", id="cover_cv")
    cv_cover.add_image(sq_path, x=40, y=40, width=400, height=100, fit="cover", id="hero_img")
    w_cover = lint_spatial_ast(SpatialAST.from_canvas(cv_cover))
    assert not any(w.code == "PL-W211" for w in w_cover)
