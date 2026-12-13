"""Tests for Phase 5: Unified Spatial AST, Exact-Delta Diagnostics, and uncached_warm_ms."""

from __future__ import annotations

from openstudio import Canvas, Document, HtmlBlock
from openstudio.compiler import SpatialAST, analyze_spatial_ast, inject_data_os_ids
from openstudio.core.perf import benchmark_turn1_render


def test_spatial_ast_extracts_canvas_html_and_document_with_data_os_ids() -> None:
    """Verify SpatialAST normalizes Canvas, HtmlBlock (with data-os-id), and Document."""
    # 1. Native Canvas
    c = Canvas(640, 400, background="#0B1120", id="ast_canvas")
    with c.transaction("layers", validate_bounds=False):
        c.add_text("HEADLINE", x=40, y=40, font_size=48, color="#F8FAFC", id="headline")
        c.add_text("Subtitle copy", x=40, y=120, font_size=24, color="#CBD5E1", id="subtitle")
    ast_c = SpatialAST.from_canvas(c)
    assert ast_c.engine == "canvas"
    assert len(ast_c.nodes) == 2
    assert ast_c.nodes[0].role == "headline"
    assert ast_c.nodes[1].role == "subtitle"

    # 2. HtmlBlock with deterministic data-os-id auto-injection
    raw_html = (
        '<div style="background:#FACC15;padding:32px;">'
        '<div class="eyebrow text-xs" style="color:#F59E0B;">MICRO EYEBROW</div>'
        '<h1 style="color:#09090B;font-size:48px;">Brutalist Title</h1>'
        "</div>"
    )
    tagged = inject_data_os_ids(raw_html)
    assert 'data-os-id="eyebrow-1"' in tagged
    assert 'data-os-id="headline-1"' in tagged

    hb = HtmlBlock(markup=raw_html, width=640, height=400, style="Brutalist")
    ast_h = SpatialAST.from_html_block(hb)
    assert ast_h.engine == "html"
    ids = {n.node_id for n in ast_h.nodes}
    assert "eyebrow-1" in ids
    assert "headline-1" in ids

    # 3. Document
    doc = Document.from_markdown("# Title\n\nParagraph text here.", title="AST Doc")
    ast_d = SpatialAST.from_document(doc)
    assert ast_d.engine == "document"
    assert len(ast_d.nodes) >= 2


def test_exact_delta_diagnostics_catch_os_e001_os_e002_and_html_low_contrast_eyebrow() -> None:
    """Verify OS-E001 overflow, OS-E002 overlap deltas, and OS-E003 micro-eyebrow detection."""
    c = Canvas(600, 300, background="#0B1120", id="broken_canvas")
    with c.transaction("broken", validate_bounds=False):
        # OS-E001: overflows right edge
        c.add_text("OVERFLOWING TITLE TEXT", x=480, y=30, font_size=36, color="#F8FAFC", id="over")
        # OS-E002: colliding headline and subtitle
        c.add_text("Main Headline", x=40, y=100, font_size=44, color="#F8FAFC", id="head")
        c.add_text("Colliding Subtitle", x=40, y=118, font_size=24, color="#CBD5E1", id="sub")
        # OS-E003: low contrast dark gray on dark navy
        c.add_text("Low Contrast Tag", x=40, y=220, font_size=14, color="#1E293B", id="eyebrow")

    diags = analyze_spatial_ast(SpatialAST.from_canvas(c))
    codes = {d.code for d in diags}
    assert {"OS-E001", "OS-E002", "OS-E003"} <= codes

    e002 = next(d for d in diags if d.code == "OS-E002")
    assert e002.measured["overlap_dy"] > 0.0
    assert any(p.action == "shift_y" and p.delta["dy"] > 0 for p in e002.patches)

    e003 = next(d for d in diags if d.code == "OS-E003")
    assert e003.measured["ratio"] < 4.5
    assert e003.patches[0].action == "set_color"

    # Also verify low-contrast orange-on-yellow micro-eyebrow inside HtmlBlock!
    hb = HtmlBlock(
        markup=(
            '<div style="background:#FACC15;padding:24px;">'
            '<div class="eyebrow text-xs" style="color:#FB923C;">ORANGE ON YELLOW</div>'
            "</div>"
        ),
        width=480,
        height=200,
        style="Brutalist",
    )
    html_diags = analyze_spatial_ast(SpatialAST.from_html_block(hb))
    assert any(d.code == "OS-E003" and d.target_id == "eyebrow-1" for d in html_diags)
    eyebrow_diag = next(d for d in html_diags if d.code == "OS-E003")
    assert eyebrow_diag.patches[0].css_rule is not None
    assert '[data-os-id="eyebrow-1"]' in eyebrow_diag.patches[0].css_rule


def test_perf_benchmark_distinguishes_uncached_warm_and_cached_warm_ms() -> None:
    """Verify benchmark_turn1_render() reports both uncached_warm_ms and cached_warm_ms."""
    perf = benchmark_turn1_render()
    assert "cold_ms" in perf
    assert "uncached_warm_ms" in perf
    assert "cached_warm_ms" in perf
    assert perf["uncached_warm_ms"] > 0.0
    assert perf["cached_warm_ms"] < 1500.0
    assert perf["cached_warm_ms"] <= perf["uncached_warm_ms"]
