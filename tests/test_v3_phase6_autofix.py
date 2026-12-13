"""Tests for Phase 6: Transactional auto_fix(), Scoped HTML CSS Patching, and OS-W201..W205."""

from __future__ import annotations

from openstudio import Canvas, HtmlBlock
from openstudio.compiler import (
    SpatialAST,
    analyze_spatial_ast,
    auto_fix_html_block,
    lint_spatial_ast,
)


def test_canvas_auto_fix_heals_overlap_overflow_and_low_contrast_in_one_call() -> None:
    """Verify Canvas.auto_fix() deterministically heals OS-E001, OS-E002, and OS-E003."""
    c = Canvas(720, 480, background="#FACC15", id="broken_poster")
    with c.transaction("broken_layout", validate_bounds=False):
        # OS-E003: orange-on-yellow low-contrast eyebrow
        c.add_text("LOW CONTRAST EYEBROW", x=48, y=36, font_size=16, color="#FB923C", id="eyebrow")
        # OS-E002: colliding headline and subtitle
        c.add_text("Headline Text", x=48, y=100, font_size=48, color="#09090B", id="headline")
        c.add_text("Colliding Subtitle", x=48, y=120, font_size=26, color="#09090B", id="subtitle")
        # OS-E001: overflowing right edge
        c.add_text("CLIPPED BADGE", x=620, y=360, font_size=24, color="#09090B", id="badge")

    before = analyze_spatial_ast(SpatialAST.from_canvas(c), padding=16.0)
    assert {"OS-E001", "OS-E002", "OS-E003"} <= {d.code for d in before}

    log = c.auto_fix(max_passes=3, padding=16.0)
    assert log.passed is True
    assert len(log.applied_fixes) >= 3
    assert log.remaining_errors == ()
    assert analyze_spatial_ast(SpatialAST.from_canvas(c), padding=16.0) == []


def test_html_block_scoped_css_autofix_preserves_raw_html_structure() -> None:
    """Verify auto_fix_html_block() injects <style data-os-autofix> without mutating HTML tags."""
    raw = (
        '<div style="background:#FACC15;padding:24px;">'
        '<div class="eyebrow text-xs" style="color:#FB923C;">ORANGE ON YELLOW</div>'
        '<h1 style="color:#09090B;font-size:44px;">Clean Heading</h1>'
        "</div>"
    )
    hb = HtmlBlock(markup=raw, width=560, height=240, style="Brutalist", use_cache=False)
    patched, log = auto_fix_html_block(hb, max_passes=2)
    assert log.passed is True
    assert '[data-os-id="eyebrow-1"]' in patched.autofix_css
    assert "color:" in patched.autofix_css
    doc_html = patched.build_document()
    assert "<style data-os-autofix>" in doc_html
    assert "ORANGE ON YELLOW" in patched.markup
    # Renders cleanly through BrowserPool
    img = patched.render_image()
    assert img.size == (560, 240)


def test_canvas_auto_fix_rolls_back_regressive_candidate_on_crowded_frame() -> None:
    """Verify transactional rollback invariant when nudging a layer pushes it out of bounds."""
    # Tiny frame (240x86) where two overlapping lines have no room to shift down without OS-E001.
    c = Canvas(240, 86, background="#0B1120", id="crowded")
    with c.transaction("crowded", validate_bounds=False):
        c.add_text("Line One", x=20, y=14, font_size=36, color="#F8FAFC", id="l1")
        c.add_text("Line Two", x=20, y=30, font_size=36, color="#F8FAFC", id="l2")

    orig_y = c.get_layer("l2").y
    log = c.auto_fix(max_passes=2, padding=10.0)
    # The shift_y candidate pushes l2 off the bottom edge -> must be rolled back!
    assert any(f.action == "shift_y" and f.status == "rolled_back" for f in log.rolled_back_fixes)
    # Either rolled back cleanly or healed via non-regressive font resize without pushing off-frame.
    assert c.get_layer("l2").bounds.bottom <= 86.0 or c.get_layer("l2").y == orig_y


def test_aesthetic_lint_os_w201_through_os_w205_and_style_opt_out() -> None:
    """Verify OS-W201..OS-W205 aesthetic warnings and Brutalist opt-out for OS-W205."""
    c = Canvas(800, 600, background="#0B1120", id="lint_canvas")
    with c.transaction("lint_setup", validate_bounds=False):
        # Dead space top > 38% (y=260 on 600px frame) + alignment drift (5px between x=40 and x=45)
        c.add_text("Title", x=40, y=260, font_size=32, color="#F8FAFC", id="title")
        c.add_text("Drifted", x=45, y=320, font_size=20, color="#CBD5E1", id="sub")
        # Long body line exceeding 85 chars/line measure
        c.add_text(
            "A" * 120,
            x=40,
            y=380,
            font_size=12,
            color="#CBD5E1",
            id="long_body",
        )
        # Large accent CTA covering > 20% of frame area
        c.add_shape("rect", x=40, y=420, width=700, height=160, fill="#38BDF8", id="cta_block")

    ast = SpatialAST.from_canvas(c)
    warns = lint_spatial_ast(ast, style_name="MidnightPro")
    codes = {w.code for w in warns}
    assert "OS-W202" in codes  # DeadSpace
    assert "OS-W203" in codes  # AlignmentDrift
    assert "OS-W204" in codes  # LineMeasure
    assert "OS-W205" in codes  # AccentOveruse

    # Brutalist style must opt out of OS-W205 AccentOveruse.
    brutal_warns = lint_spatial_ast(ast, style_name="Brutalist")
    assert "OS-W205" not in {w.code for w in brutal_warns}
