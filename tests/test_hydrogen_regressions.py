"""Regression tests for the 3 visual/validation defects discovered with Hydrogen Low."""

from __future__ import annotations

from pathlib import Path

import pytest

from openstudio import (
    Canvas,
    FontStyle,
    LayerOverlapError,
    LinearGradient,
    TextSpan,
    UnsupportedGlyphError,
    VectorPath,
)
from openstudio.mcp_server import WorkspaceRuntime


def test_multiline_wrapped_text_bounds_caught_by_os_e002() -> None:
    """Verify multi-line wrapped headline bounds catch subtitle collisions in OS-E002."""
    canvas = Canvas(width=1080, height=1350, background="#0F172A", id="wrapped_overlap")

    # Case 1: 3-line wrapped headline via max_width colliding with subtitle placed too high.
    with (
        pytest.raises(LayerOverlapError) as exc_info,
        canvas.transaction(label="colliding_wrapped", forbid_text_overlap=True),
    ):
        h1 = canvas.add_text(
            "BUILDING DETERMINISTIC AI CREATIVE ENGINES FOR EVERYONE",
            x=80,
            y=100,
            font_style=FontStyle.BOLD,
            font_size=64,
            color="#F8FAFC",
            max_width=620.0,
            line_height=1.2,
            id="headline",
        )
        # Single-line height would be ~77px, but 3 wrapped lines are > 220px tall.
        assert h1.height > 200.0
        canvas.add_text(
            "Subtitle colliding with line 3 of the headline",
            x=80,
            y=240,
            font_size=28,
            color="#CBD5E1",
            id="subtitle",
        )
    assert exc_info.value.code == "OS-E002"

    # Case 2: Updating width on an existing TextLayer recalculates wrapped height before OS-E002.
    with (
        pytest.raises(LayerOverlapError) as exc_info2,
        canvas.transaction(label="width_constrained_wrap", forbid_text_overlap=True),
    ):
        t1 = canvas.add_text(
            "A VERY LONG DISPLAY HEADLINE THAT WRAPS INTO THREE LINES",
            x=80,
            y=100,
            font_size=52,
            color="#F8FAFC",
            id="h_narrow",
        )
        canvas.update_layer(t1.id, width=420.0)
        canvas.add_text(
            "Colliding subtitle",
            x=80,
            y=210,
            font_size=26,
            color="#CBD5E1",
            id="sub_narrow",
        )
    assert exc_info2.value.code == "OS-E002"

    # Case 3: RichTextLayer also participates in only_text=True overlap checks.
    with (
        pytest.raises(LayerOverlapError) as exc_info3,
        canvas.transaction(label="rich_overlap", forbid_text_overlap=True),
    ):
        canvas.add_rich_text(
            [TextSpan("MULTI LINE RICH HEADLINE SPAN FOR OVERLAP CHECK")],
            x=80,
            y=100,
            font_size=48,
            color="#F8FAFC",
            max_width=400.0,
            id="rich_h",
        )
        canvas.add_text("Sub", x=80, y=180, font_size=24, color="#CBD5E1", id="sub_r")
    assert exc_info3.value.code == "OS-E002"


def test_full_canvas_occlusion_and_mcp_export_artifact_guard(tmp_path: Path) -> None:
    """Verify full-canvas layer occlusion raises OS-E002 and MCP export_artifact rejects it."""
    # Direct SDK: adding a 100% canvas gradient rect AFTER foreground layers triggers OS-E002.
    poster = Canvas(width=1080, height=1350, background="#0B1120", id="poster_13")
    with (
        pytest.raises(LayerOverlapError) as exc_info,
        poster.transaction(label="occluded_poster", validate_bounds=True),
    ):
        for i in range(12):
            poster.add_text(
                f"Line {i}",
                x=80,
                y=80 + i * 80,
                font_size=36,
                color="#F8FAFC",
                id=f"fg_{i}",
            )
        # Mistakenly added full-canvas background gradient rect LAST (highest z_index).
        poster.add_shape(
            "rect",
            x=0,
            y=0,
            width=1080,
            height=1350,
            fill=LinearGradient("#0F172A", "#1E293B", angle=90.0),
            id="bg_cover",
        )
    assert exc_info.value.code == "OS-E006"
    assert "CanvasOcclusion" in str(exc_info.value)
    assert "bg_cover" in str(exc_info.value)
    assert "reorder_layer" in (exc_info.value.remediation or "")

    # MCP export_artifact also blocks occluded posters even if validate_bounds=False was used.
    runtime = WorkspaceRuntime(enable_ipc=False)
    try:
        script = (
            "c = Canvas(width=600, height=800, background='#0F172A', id='mcp_poster')\n"
            "with c.transaction('build', validate_bounds=False):\n"
            "    c.add_text('HELLO', x=80, y=120, font_size=48, color='#FFFFFF', id='t1')\n"
            "    c.add_shape('rect', x=0, y=0, width=600, height=800, fill='#1E293B', id='cover')\n"
        )
        exec_res = runtime.execute_script(script)
        assert exec_res["ok"] is True

        bad_export = runtime.export_artifact("mcp_poster", "png", tmp_path / "bad.png")
        assert bad_export["ok"] is False
        assert "OS-E006" in bad_export["error"]

        # Repair by reordering cover to bottom -> export succeeds cleanly with visible pixels.
        fix_res = runtime.execute_script("c.reorder_layer('cover', 0)")
        assert fix_res["ok"] is True
        ok_export = runtime.export_artifact("mcp_poster", "png", tmp_path / "good.png")
        assert ok_export["ok"] is True
        assert (tmp_path / "good.png").exists()
    finally:
        runtime.close()


def test_unsupported_unicode_arrow_raises_os_e005_with_ascii_hint(tmp_path: Path) -> None:
    """Verify bundled Inter renders '->'/'→' cleanly while unsupported glyphs raise OS-E005."""
    # Bundled Inter + DejaVu Sans triad covers Unicode arrows natively.
    ok_canvas = Canvas(width=600, height=240, background="#0F172A", id="arrow_ok")
    with ok_canvas.transaction(label="add_arrow_ok"):
        ok_canvas.add_text("Step 1 \u2192 Step 2", x=40, y=80, font_size=36, color="#F8FAFC")
    assert ok_canvas.export_png(tmp_path / "arrow_ok.png").exists()

    # Unsupported emoji glyph still raises OS-E005 automatically during render (no tofu box).
    canvas = Canvas(width=600, height=240, background="#0F172A", id="emoji_test")
    with canvas.transaction(label="add_emoji"):
        canvas.add_text(
            "Launch \U0001f680 Now",
            x=40,
            y=80,
            font_size=36,
            color="#F8FAFC",
            id="emoji_lbl",
        )

    with pytest.raises(UnsupportedGlyphError) as exc_info:
        canvas.export_png(tmp_path / "emoji.png")
    assert exc_info.value.code == "OS-E005"
    assert "\U0001f680" in exc_info.value.details["missing_chars"]

    # TextOnPathLayer also enforces OS-E005.
    arc_canvas = Canvas(width=500, height=240, background="#0F172A", id="arc_emoji")
    arc = VectorPath().move_to(40, 180).quad_to(250, 40, 460, 180)
    with arc_canvas.transaction(label="arc_emoji"):
        arc_canvas.add_text_on_path("A \U0001f680 B", arc, font_size=24, id="curved_emoji")
    with pytest.raises(UnsupportedGlyphError) as exc_info2:
        arc_canvas.render_image()
    assert exc_info2.value.code == "OS-E005"

    # Replacing with ASCII renders cleanly.
    with canvas.transaction(label="fix_emoji"):
        canvas.update_layer("emoji_lbl", text="Launch -> Now")
    out = canvas.export_png(tmp_path / "emoji_fixed.png")
    assert out.exists() and out.stat().st_size > 500
