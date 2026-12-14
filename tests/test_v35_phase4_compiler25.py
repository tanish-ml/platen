"""Phase 4 tests: Spatial Compiler 2.5 foreground-motif OS-E002 detection and deeper auto_fix()."""

from __future__ import annotations

from openstudio import Canvas, HtmlBlock, Style
from openstudio.compiler import (
    SpatialAST,
    analyze_spatial_ast,
    auto_fix_html_block,
    lint_spatial_ast,
)


def test_foreground_motif_collision_caught_while_backdrop_and_frame_ignored() -> None:
    """Opaque foreground motif overlapping text triggers OS-E002; backdrop/frame are ignored."""
    fg_block = HtmlBlock(
        markup=(
            '<div style="position:relative;padding:40px;">'
            '<os-motif kind="deco_fan" width="420" height="220" opacity="0.85" '
            'role="foreground" style="position:absolute;left:24px;top:16px;" />'
            '<h1 style="position:absolute;left:48px;top:40px;font-size:48px;'
            'color:#F8FAFC;">Headline Over Motif</h1>'
            "</div>"
        ),
        width=800,
        height=500,
        style=Style.get("MidnightPro"),
    )
    fg_diags = analyze_spatial_ast(SpatialAST.from_html_block(fg_block))
    e002 = [d for d in fg_diags if d.code == "OS-E002"]
    assert e002, "Expected OS-E002 for opaque foreground motif colliding with headline"
    assert e002[0].patches[0].action == "soften_motif"

    # Low-opacity backdrop motif must NOT trigger OS-E002.
    bg_block = HtmlBlock(
        markup=(
            '<div style="position:relative;padding:40px;">'
            '<os-motif kind="deco_fan" width="420" height="220" opacity="0.18" '
            'style="position:absolute;left:24px;top:16px;" />'
            '<h1 style="position:absolute;left:48px;top:40px;font-size:48px;'
            'color:#F8FAFC;">Headline Over Backdrop</h1>'
            "</div>"
        ),
        width=800,
        height=500,
        style=Style.get("MidnightPro"),
    )
    bg_diags = [
        d for d in analyze_spatial_ast(SpatialAST.from_html_block(bg_block)) if d.code == "OS-E002"
    ]
    assert not bg_diags

    # Full-canvas registration_marks frame motif must NOT trigger OS-E002.
    frame_block = HtmlBlock(
        markup=(
            '<div style="position:relative;padding:40px;">'
            '<os-motif kind="registration_marks" width="800" height="500" opacity="0.7" '
            'style="position:absolute;left:0px;top:0px;" />'
            '<h1 style="position:absolute;left:48px;top:40px;font-size:48px;'
            'color:#F8FAFC;">Framed Poster</h1>'
            "</div>"
        ),
        width=800,
        height=500,
        style=Style.get("MidnightPro"),
    )
    frame_diags = [
        d
        for d in analyze_spatial_ast(SpatialAST.from_html_block(frame_block))
        if d.code == "OS-E002"
    ]
    assert not frame_diags


def test_auto_fix_heals_foreground_motif_collision_and_surfaces_os_w206() -> None:
    """Verify auto_fix heals foreground motif overlap on both HtmlBlock and native Canvas."""
    block = HtmlBlock(
        markup=(
            '<div style="position:relative;padding:40px;">'
            '<os-motif kind="bauhaus_triad" width="380" height="200" opacity="0.90" '
            'style="position:absolute;left:20px;top:20px;" />'
            '<os-icon name="nonexistent_glyph" size="20" />'
            '<h1 style="position:absolute;left:48px;top:40px;font-size:44px;'
            'color:#F8FAFC;">Colliding Title</h1>'
            "</div>"
        ),
        width=800,
        height=500,
        style=Style.get("MidnightPro"),
    )
    patched, fix_log = auto_fix_html_block(block, max_passes=3)
    assert fix_log.passed is True
    assert any(f.action == "soften_motif" for f in fix_log.applied_fixes)
    assert "opacity: 0.22 !important" in patched.autofix_css
    assert any(w.code == "OS-W206" for w in fix_log.warnings)

    # Native Canvas foreground motif layer + headline auto_fix()
    c = Canvas(720, 400, background="#0B1120", id="motif_canvas")
    with c.transaction("setup", validate_bounds=False):
        c.add_shape(
            "rect", x=40, y=40, width=320, height=140, fill="#38BDF8", opacity=0.9, id="deco_motif"
        )
        c.add_text("Native Headline", x=56, y=64, font_size=40, color="#F8FAFC", id="headline")
    log = c.auto_fix(max_passes=3)
    assert log.passed is True
    assert c.get_layer("deco_motif").opacity <= 0.30
    assert isinstance(lint_spatial_ast(SpatialAST.from_canvas(c)), list)
