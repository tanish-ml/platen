"""Unit, visual rendering, spatial assertion, and performance tests for ``openstudio.Canvas``."""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from openstudio import (
    Anchor,
    BlendMode,
    Canvas,
    ColorAdjustment,
    ContrastError,
    DropShadow,
    FontStyle,
    InvalidTransactionError,
    LayerNotFoundError,
    LayerOverlapError,
    Session,
    SpatialBoundsError,
)
from openstudio.canvas.renderer import CanvasRenderer
from openstudio.core.ipc import LocalWebSocketHub


def test_canvas_init_and_state_inspection() -> None:
    """Verify Canvas creation, dimensions, and JSON-serializable inspect_state."""
    canvas = Canvas(800, 600, background="#0F172A", id="hero")
    assert canvas.id == "hero"
    assert canvas.width == 800
    assert canvas.height == 600
    assert canvas.version == 0
    state = canvas.inspect_state()
    assert state["id"] == "hero"
    assert state["kind"] == "canvas"
    assert state["layer_count"] == 0
    json.dumps(state)


def test_canvas_invalid_dimensions_rejected() -> None:
    """Verify non-positive Canvas dimensions raise ValueError."""
    with pytest.raises(ValueError, match="positive"):
        Canvas(0, 100)
    with pytest.raises(ValueError, match="positive"):
        Canvas(100, -10)


def test_shape_text_and_image_layers_render(tmp_path: Path) -> None:
    """Verify ShapeLayer, TextLayer, and ImageLayer render onto the RGBA buffer."""
    src_img = Image.new("RGBA", (80, 40), (255, 0, 128, 255))
    img_path = tmp_path / "swatch.png"
    src_img.save(img_path)

    canvas = Canvas(640, 360, background="#0F172A", id="composite")
    with canvas.transaction("draw_all", validate_bounds=True):
        card = canvas.add_shape(
            "rect",
            width=560,
            height=280,
            fill="#1E293B",
            stroke="#38BDF8",
            stroke_width=2.0,
            corner_radius=20.0,
            shadow=DropShadow(offset_x=0.0, offset_y=8.0, blur_radius=10.0, opacity=0.4),
            id="card",
        )
        canvas.align_to(card.id, anchor=Anchor.CENTER)

        dot = canvas.add_shape("ellipse", width=40, height=40, fill="#22C55E", id="dot")
        canvas.align_to(dot.id, target=card.id, anchor=Anchor.TOP_LEFT, margin=24.0)

        tri = canvas.add_shape(
            "polygon",
            points=[(500.0, 80.0), (540.0, 80.0), (520.0, 120.0)],
            fill="#F59E0B",
            id="tri",
        )
        assert tri.width == 40.0

        line = canvas.add_shape(
            "line",
            points=[(100.0, 290.0), (500.0, 290.0)],
            stroke="#94A3B8",
            stroke_width=2.0,
            id="rule",
        )
        assert line.width == 400.0

        title = canvas.add_text(
            "OpenStudio Headless Compositor",
            font_style=FontStyle.BOLD,
            font_size=26,
            color="#F8FAFC",
            max_width=360.0,
            id="title",
        )
        canvas.place_right_of(title.id, dot.id, gap=16.0, align="top")

        pic_disk = canvas.add_image(
            img_path,
            width=80,
            height=40,
            fit="cover",
            corner_radius=8.0,
            adjustment=ColorAdjustment(brightness=1.1, contrast=1.05, saturation=0.9),
            id="pic_disk",
        )
        canvas.align_to(pic_disk.id, target=card.id, anchor=Anchor.BOTTOM_LEFT, margin=24.0)

        arr_src = np.full((30, 30, 4), [0, 200, 255, 255], dtype=np.uint8)
        pic_arr = canvas.add_image(arr_src, fit="fill", opacity=0.8, id="pic_arr")
        canvas.place_right_of(pic_arr.id, pic_disk.id, gap=12.0, align="center")

    out_png = canvas.export_png(tmp_path / "out.png")
    assert out_png.exists()
    arr = canvas.render_array()
    assert arr.shape == (360, 640, 4)
    assert arr.dtype == np.uint8
    assert canvas.version == 1
    assert json.dumps(canvas.inspect_state())


def test_blend_modes_math() -> None:
    """Verify NORMAL, MULTIPLY, SCREEN, and OVERLAY blend math on uniform patches."""
    dst = np.full((4, 4, 4), [128, 64, 200, 255], dtype=np.uint8)
    src = np.full((4, 4, 4), [200, 128, 50, 255], dtype=np.uint8)

    normal = CanvasRenderer.blend_rgba(dst, src, BlendMode.NORMAL)
    assert np.array_equal(normal, src)

    mult = CanvasRenderer.blend_rgba(dst, src, BlendMode.MULTIPLY)
    expected_r = round((128 / 255.0) * (200 / 255.0) * 255.0)
    assert abs(int(mult[0, 0, 0]) - expected_r) <= 1

    screen = CanvasRenderer.blend_rgba(dst, src, BlendMode.SCREEN)
    expected_scr = round((1.0 - (1.0 - 128 / 255.0) * (1.0 - 200 / 255.0)) * 255.0)
    assert abs(int(screen[0, 0, 0]) - expected_scr) <= 1

    overlay = CanvasRenderer.blend_rgba(dst, src, BlendMode.OVERLAY)
    assert overlay.shape == (4, 4, 4)
    assert overlay[0, 0, 3] == 255


def test_relative_placement_methods_and_update_layer() -> None:
    """Verify align_to, place_below/above/right_of/left_of, and text re-measurement."""
    canvas = Canvas(800, 600, background="#FFFFFF")
    with canvas.transaction("layout", validate_bounds=True):
        center = canvas.add_shape("rect", width=120, height=80, id="center")
        canvas.align_to("center", anchor=Anchor.CENTER)
        assert center.x == pytest.approx(340.0)
        assert center.y == pytest.approx(260.0)

        below = canvas.add_shape("rect", width=60, height=40, id="below")
        canvas.place_below("below", "center", gap=20.0, align="center")
        assert below.y == pytest.approx(360.0)
        assert below.bounds.center_x == pytest.approx(center.bounds.center_x)

        above = canvas.add_shape("rect", width=60, height=40, id="above")
        canvas.place_above("above", "center", gap=20.0, align="right")
        assert above.bounds.bottom == pytest.approx(240.0)
        assert above.bounds.right == pytest.approx(center.bounds.right)

        right = canvas.add_shape("rect", width=50, height=30, id="right")
        canvas.place_right_of("right", "center", gap=10.0, align="bottom")
        assert right.x == pytest.approx(470.0)
        assert right.bounds.bottom == pytest.approx(center.bounds.bottom)

        left = canvas.add_shape("rect", width=50, height=30, id="left")
        canvas.place_left_of("left", "center", gap=10.0, align="center")
        assert left.bounds.right == pytest.approx(330.0)
        assert left.bounds.center_y == pytest.approx(center.bounds.center_y)

        txt = canvas.add_text("Short", font_size=24, id="txt")
        old_w = txt.width
        canvas.update_layer("txt", text="Much Longer Heading Text")
        assert txt.width > old_w
        canvas.align_to("txt", anchor=Anchor.TOP_LEFT, margin=20.0)

        canvas.reorder_layer("center", 99)
        assert canvas.layers[-1].id == "center"
        canvas.remove_layer("left")

    with pytest.raises(LayerNotFoundError) as exc_info:
        canvas.get_layer("left")
    assert exc_info.value.code == "OS-E004"


def test_spatial_bounds_error_rolls_back_atomically() -> None:
    """Verify SpatialBoundsError rolls back failed transaction without partial leaks."""
    canvas = Canvas(400, 300, background="#FFFFFF", strict_bounds=True)
    with canvas.transaction("valid"):
        box = canvas.add_shape("rect", width=100, height=100, id="safe")
        canvas.align_to(box.id, anchor=Anchor.CENTER)

    assert canvas.version == 1

    with pytest.raises(SpatialBoundsError) as exc_info, canvas.transaction("overflow_attempt"):
        canvas.add_shape("rect", x=350, y=50, width=100, height=50, id="clipped")

    err = exc_info.value
    assert err.code == "OS-E001"
    assert err.details["layer_id"] == "clipped"
    assert err.details["overflow_right"] == pytest.approx(50.0)
    assert err.remediation is not None
    assert canvas.version == 1
    assert len(canvas.layers) == 1
    with pytest.raises(LayerNotFoundError):
        canvas.get_layer("clipped")


def test_text_overlap_error_rolls_back_and_passes_after_separation() -> None:
    """Verify forbid_text_overlap catches collisions and rolls back cleanly."""
    canvas = Canvas(600, 400, background="#FFFFFF")
    with (
        pytest.raises(LayerOverlapError) as exc_info,
        canvas.transaction("overlap", forbid_text_overlap=True),
    ):
        canvas.add_text("Line One", x=40, y=40, font_size=32, id="t1")
        canvas.add_text("Line Two", x=50, y=45, font_size=32, id="t2")

    assert exc_info.value.code == "OS-E002"
    assert exc_info.value.details["overlap_area"] > 0.0
    assert len(canvas.layers) == 0

    with canvas.transaction("clean", forbid_text_overlap=True):
        canvas.add_text("Line One", x=40, y=40, font_size=32, id="t1")
        canvas.add_text("Line Two", font_size=32, id="t2")
        canvas.place_below("t2", "t1", gap=16.0, align="left")

    canvas.assert_no_overlaps(only_text=True)
    assert canvas.version == 1


def test_wcag_contrast_assertion_and_repair() -> None:
    """Verify assert_contrast catches low-contrast text and suggests high-contrast color."""
    canvas = Canvas(500, 200, background="#0F172A")
    with canvas.transaction("low_contrast"):
        txt = canvas.add_text("Unreadable", font_size=32, color="#1E293B", id="bad_txt")
        canvas.align_to(txt.id, anchor=Anchor.CENTER)

    with pytest.raises(ContrastError) as exc_info:
        canvas.assert_contrast("bad_txt", min_ratio=4.5)

    assert exc_info.value.code == "OS-E003"
    recommended = exc_info.value.details["recommended_color"]
    assert recommended == "#FFFFFF"

    with canvas.transaction("fix_contrast"):
        canvas.update_layer("bad_txt", color=recommended)

    ratio = canvas.assert_contrast("bad_txt", min_ratio=4.5)
    assert ratio > 15.0


def test_nested_canvas_transaction_raises_invalid_transaction_error() -> None:
    """Verify nested Canvas transactions raise InvalidTransactionError (OS-E201)."""
    canvas = Canvas(400, 300)
    with (
        canvas.transaction("outer"),
        pytest.raises(InvalidTransactionError) as exc_info,
        canvas.transaction("inner"),
    ):
        pass
    assert exc_info.value.code == "OS-E201"


def test_canvas_render_determinism_and_1080p_latency_sla() -> None:
    """Verify byte-identical renders across runs and <150ms 1080p compositing SLA."""

    def build() -> Canvas:
        c = Canvas(1920, 1080, background="#0B1120", id="perf_banner")
        with c.transaction("hero", validate_bounds=True, forbid_text_overlap=True):
            card = c.add_shape(
                "rect",
                width=1600,
                height=840,
                fill="#1E293B",
                stroke="#334155",
                stroke_width=2.0,
                corner_radius=32.0,
                shadow=DropShadow(offset_x=0.0, offset_y=16.0, blur_radius=20.0, opacity=0.4),
                id="card",
            )
            c.align_to(card.id, anchor=Anchor.CENTER)
            glow = c.add_shape(
                "ellipse",
                width=420,
                height=420,
                fill="#38BDF8",
                opacity=0.2,
                blend_mode=BlendMode.SCREEN,
                id="glow",
            )
            c.align_to(glow.id, target=card.id, anchor=Anchor.TOP_RIGHT, margin=48.0)
            title = c.add_text(
                "OpenStudio Headless Engine",
                font_style=FontStyle.BOLD,
                font_size=64,
                color="#F8FAFC",
                max_width=1000.0,
                id="title",
            )
            c.align_to(title.id, target=card.id, anchor=Anchor.TOP_LEFT, margin=96.0)
            sub = c.add_text(
                "Deterministic 2D compositing and zero-copy PDF embedding.",
                font_size=28,
                color="#CBD5E1",
                max_width=920.0,
                id="sub",
            )
            c.place_below(sub.id, title.id, gap=24.0, align="left")
        return c

    c1 = build()
    c2 = build()
    arr1 = c1.render_array()

    start = time.perf_counter()
    arr2 = c2.render_array()
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    import os

    sla_ms = 350.0 if os.environ.get("PYTEST_XDIST_WORKER") else 150.0
    assert np.array_equal(arr1, arr2)
    assert elapsed_ms < sla_ms, f"1080p Canvas render took {elapsed_ms:.1f} ms (SLA < {sla_ms} ms)"


def test_canvas_session_broadcasts_commit() -> None:
    """Verify Canvas commits broadcast ViewportEvent payloads through Session IPC."""
    with LocalWebSocketHub(port=0) as hub:
        with Session(port=hub.bound_port, enable_ipc=True) as session:
            canvas = Canvas(320, 180, background="#0F172A", id="ipc_c", session=session)
            with canvas.transaction("add_box"):
                box = canvas.add_shape("rect", width=80, height=40, fill="#38BDF8", id="b1")
                canvas.align_to(box.id, anchor=Anchor.CENTER)
            assert session.flush_ipc(timeout=2.0)
        events = hub.recent_events()
        commit_events = [e for e in events if e.event_type == "state_committed"]
        assert commit_events
        assert commit_events[-1].artifact_id == "ipc_c"
        assert commit_events[-1].preview_png_b64 is not None


def test_canvas_gradients_transforms_filters_and_group_distribution(tmp_path: Path) -> None:
    """Verify LinearGradient, RadialGradient, rotation/scale, LayerFilter, and distribution."""
    from openstudio import LayerFilter, LinearGradient, RadialGradient, Rect

    bg = LinearGradient("#0B1120", "#1E3A8A", angle=45.0)
    canvas = Canvas(800, 480, background=bg, id="rich_canvas")

    with canvas.transaction("rich_elements", validate_bounds=True):
        orb = canvas.add_shape(
            "ellipse",
            width=180,
            height=180,
            fill=RadialGradient("#38BDF8", "#0F172A"),
            layer_filter=LayerFilter(gaussian_blur=2.0, sharpen=0.5, vignette=0.25),
            id="orb",
        )
        canvas.align_to(orb.id, anchor=Anchor.TOP_RIGHT, margin=32.0)

        rot_box = canvas.add_shape(
            "rect",
            width=100,
            height=60,
            fill=LinearGradient("#22C55E", "#0EA5E9", angle=0.0),
            rotation=45.0,
            scale=1.2,
            id="rot_box",
        )
        canvas.align_to(rot_box.id, anchor=Anchor.CENTER)
        assert rot_box.bounds.width > 100.0
        assert rot_box.bounds.height > 60.0

        c1 = canvas.add_shape("rect", width=80, height=40, fill="#F59E0B", id="c1")
        c2 = canvas.add_shape("rect", width=80, height=60, fill="#EC4899", id="c2")
        c3 = canvas.add_shape("rect", width=80, height=50, fill="#8B5CF6", id="c3")
        canvas.distribute_horizontally(
            [c1.id, c2.id, c3.id],
            bounds=Rect(40.0, 360.0, 500.0, 80.0),
        )
        canvas.align_group([c1.id, c2.id, c3.id], edge="bottom")
        assert c1.bounds.bottom == pytest.approx(c2.bounds.bottom)
        assert c2.bounds.bottom == pytest.approx(c3.bounds.bottom)
        assert c2.bounds.left > c1.bounds.right

        img_src = Image.new("RGBA", (64, 64), (255, 200, 50, 255))
        avatar = canvas.add_image(
            img_src,
            width=64,
            height=64,
            clip_shape="circle",
            id="avatar",
        )
        canvas.align_to(avatar.id, anchor=Anchor.TOP_LEFT, margin=24.0)

    arr1 = canvas.render_array()
    assert arr1.shape == (480, 800, 4)

    # Undo / Redo + .osproj roundtrip
    with canvas.transaction("extra_box"):
        canvas.add_shape("rect", x=20, y=20, width=20, height=20, id="tmp_box")
    assert canvas.version == 2
    assert canvas.diff_versions(1, 2).added == ("tmp_box",)
    assert canvas.undo() is True
    assert canvas.version == 1
    assert canvas.redo() is True
    assert canvas.version == 2
    assert canvas.undo() is True

    proj_path = canvas.save_project(tmp_path / "scene.osproj")
    reloaded = Canvas.load_project(proj_path)
    assert reloaded.id == "rich_canvas"
    assert np.array_equal(reloaded.render_array(), arr1)


def test_phase11_brand_theme_groups_fit_text_focal_crop_locked_and_svg(tmp_path: Path) -> None:
    """Verify BrandTheme, GroupLayer, fit_text_to_box, focal cropping, locking, and SVG/Retina."""
    from openstudio import BrandTheme, GroupLayer, LinearGradient, Rect

    theme = BrandTheme.resolve("midnight_pro")
    assert set(BrandTheme.list_presets()) == {
        "editorial_light",
        "midnight_pro",
        "swiss_grid",
        "warm_studio",
    }

    canvas = Canvas(800, 480, theme=theme, id="p11_canvas")
    assert canvas.background == theme.background
    assert canvas.theme == theme

    with canvas.transaction("build_group", validate_bounds=True):
        bg_card = canvas.add_shape(
            "rect",
            x=20,
            y=20,
            width=260,
            height=140,
            fill=LinearGradient(theme.surface, theme.primary, angle=90.0),
            corner_radius=theme.radius,
            id="card_bg",
        )
        lbl = canvas.add_text(
            "Auto-Fitted Headline Inside Compact Card",
            x=36,
            y=36,
            font_size=80,
            color=theme.text_primary,
            id="card_lbl",
        )
        chosen_size = canvas.fit_text_to_box(lbl.id, max_width=220.0, max_height=90.0)
        assert 12 <= chosen_size < 80
        assert lbl.width <= 220.5
        assert lbl.height <= 90.5

        grp = canvas.group_layers([bg_card.id, lbl.id], id="hero_group")
        assert isinstance(grp, GroupLayer)
        old_lbl_x = lbl.x
        canvas.align_to(grp.id, anchor=Anchor.CENTER)
        assert lbl.x > old_lbl_x

        # Verify extended blend modes.
        for mode in (BlendMode.SOFT_LIGHT, BlendMode.HARD_LIGHT, BlendMode.DIFFERENCE):
            p = np.full((8, 8, 4), [140, 90, 200, 255], dtype=np.uint8)
            out = CanvasRenderer.blend_rgba(p, p, mode)
            assert out.shape == (8, 8, 4)

        # Focal-point cover crop on an asymmetric test image (left red, right green).
        img = Image.new("RGBA", (200, 100), (255, 0, 0, 255))
        right_half = Image.new("RGBA", (100, 100), (0, 255, 0, 255))
        img.paste(right_half, (100, 0))
        pic = canvas.add_image(
            img,
            width=80,
            height=80,
            fit="cover",
            focal_point=(0.95, 0.5),
            crop_rect=Rect(0, 0, 200, 100),
            id="focal_pic",
        )
        canvas.align_to(pic.id, anchor=Anchor.TOP_LEFT, margin=20.0)

        # Locked layer protection.
        canvas.update_layer(pic.id, locked=True)

    with pytest.raises(InvalidTransactionError) as exc_info:
        canvas.update_layer("focal_pic", x=100.0)
    assert exc_info.value.code == "OS-E201"

    # Unlock and ungroup cleanly.
    canvas.update_layer("focal_pic", locked=False)
    released = canvas.ungroup_layer("hero_group")
    assert released == ["card_bg", "card_lbl"]

    # Verify SVG export and 2x Retina PNG export.
    svg_path = canvas.export_svg(tmp_path / "design.svg")
    svg_text = svg_path.read_text(encoding="utf-8")
    assert svg_text.startswith("<svg ")
    assert "linearGradient" in svg_text
    assert "card_lbl" in svg_text

    retina_png = canvas.export_png(tmp_path / "design_2x.png", scale=2.0)
    with Image.open(retina_png) as img_2x:
        assert img_2x.size == (1600, 960)


def test_phase15_flex_container_rich_text_path_and_palette(tmp_path: Path) -> None:
    """Verify FlexContainer reflow/wrap, RichTextLayer, PathLayer SVG+PNG, and palette."""
    from openstudio import ArrowHead, FlexContainer, PathLayer, RichTextLayer, TextSpan

    canvas = Canvas(800, 600, background="#0F172A", id="phase15_canvas")
    with canvas.transaction("build_p15", validate_bounds=True):
        # 1. FlexContainer row with wrap=True and automatic reflow on resize.
        b1 = canvas.add_shape("rect", width=120, height=50, fill="#38BDF8", id="chip_1")
        b2 = canvas.add_shape("rect", width=120, height=50, fill="#22C55E", id="chip_2")
        b3 = canvas.add_shape("rect", width=120, height=50, fill="#A855F7", id="chip_3")

        flex = canvas.add_flex_container(
            direction="row",
            x=40.0,
            y=40.0,
            width=300.0,
            gap=16.0,
            padding=12.0,
            wrap=True,
            id="chips_flex",
        )
        assert isinstance(flex, FlexContainer)
        flex.add(b1.id).add(b2.id).add(b3.id)

        # b1 + b2 fit on row 1 (120 + 16 + 120 = 256 <= 276); b3 wraps to row 2.
        assert b1.y == pytest.approx(52.0)
        assert b2.y == pytest.approx(52.0)
        assert b2.x == pytest.approx(52.0 + 120.0 + 16.0)
        assert b3.y == pytest.approx(52.0 + 50.0 + 16.0)

        # Resizing b1 automatically triggers FlexContainer reflow on b2.
        canvas.update_layer(b1.id, width=100.0)
        assert b2.x == pytest.approx(52.0 + 100.0 + 16.0)

        # 2. RichTextLayer with mixed spans (bold accent, underline, highlight pill).
        rich = canvas.add_rich_text(
            [
                TextSpan("Build "),
                TextSpan("AI-Native ", color="#38BDF8", font_style=FontStyle.BOLD),
                TextSpan("Graphics", color="#0F172A", highlight_bg="#FACC15", underline=True),
                TextSpan(" with deterministic layout."),
            ],
            x=40.0,
            y=220.0,
            font_size=26,
            color="#F8FAFC",
            max_width=340.0,
            id="hero_rich",
        )
        assert isinstance(rich, RichTextLayer)
        assert rich.width > 100.0
        assert rich.height > 30.0

        # 3. PathLayer with quadratic Bezier curve, dashed stroke, and arrowhead.
        arrow_path = canvas.add_path(
            bezier_segments=[((420.0, 120.0), (560.0, 40.0), (700.0, 140.0))],
            stroke="#38BDF8",
            stroke_width=4.0,
            dash_pattern=(10.0, 6.0),
            arrow=ArrowHead(kind="triangle", size=14.0, at_end=True),
            id="curve_arrow",
        )
        assert isinstance(arrow_path, PathLayer)

        # 4. ImageLayer + deterministic WCAG-sorted palette extraction.
        stripe_img = Image.new("RGBA", (120, 40), (15, 23, 42, 255))
        stripe_img.paste(Image.new("RGBA", (40, 40), (56, 189, 248, 255)), (40, 0))
        stripe_img.paste(Image.new("RGBA", (40, 40), (248, 250, 252, 255)), (80, 0))
        pic = canvas.add_image(stripe_img, x=440.0, y=240.0, width=240.0, height=80.0, id="swatch")
        palette = canvas.extract_image_palette(pic.id, num_colors=3)
        assert len(palette) == 3
        assert all(c.startswith("#") and len(c) == 7 for c in palette)
        assert palette == canvas.extract_image_palette(pic.id, num_colors=3)

    # Render PNG and SVG and verify vector elements exist cleanly.
    png_out = canvas.export_png(tmp_path / "phase15.png")
    assert png_out.exists()
    assert png_out.stat().st_size > 1000

    svg_out = canvas.export_svg(tmp_path / "phase15.svg")
    svg_text = svg_out.read_text(encoding="utf-8")
    assert "<tspan " in svg_text
    assert "<path " in svg_text
    assert "stroke-dasharray=" in svg_text
    assert "<polygon " in svg_text


def test_phase20_render_cache_speedup_and_glyph_assertion_rollback() -> None:
    """Verify RenderCache accelerates repeated renders and UnsupportedGlyphError rolls back."""
    from openstudio import LinearGradient, UnsupportedGlyphError
    from openstudio.core.cache import GLOBAL_RENDER_CACHE

    GLOBAL_RENDER_CACHE.clear()
    GLOBAL_RENDER_CACHE.reset_stats()

    canvas = Canvas(1200, 680, background="#0B1120", id="cache_canvas")
    with canvas.transaction("heavy_scene"):
        for idx in range(4):
            canvas.add_shape(
                "rect",
                x=40.0 + idx * 270.0,
                y=80.0,
                width=240.0,
                height=480.0,
                fill=LinearGradient("#1E293B", "#334155", angle=45.0),
                corner_radius=20.0,
                shadow=DropShadow(offset_x=0.0, offset_y=16.0, blur_radius=24.0, opacity=0.45),
                id=f"heavy_card_{idx}",
            )
        canvas.add_text("Headline", x=60.0, y=24.0, font_size=36, color="#F8FAFC", id="hdr")

    t0 = time.perf_counter()
    first = canvas.render_array()
    cold_ms = (time.perf_counter() - t0) * 1000.0

    # Mutate only the lightweight headline; all 4 heavy shadowed gradient cards hit RenderCache!
    with canvas.transaction("tweak_headline"):
        canvas.update_layer("hdr", text="Updated Headline")

    t1 = time.perf_counter()
    second = canvas.render_array()
    warm_ms = (time.perf_counter() - t1) * 1000.0

    assert not np.array_equal(first, second)
    stats = GLOBAL_RENDER_CACHE.stats()
    assert stats["hits"] >= 4
    assert warm_ms < cold_ms

    # UnsupportedGlyphError (OS-E005) inside transaction rolls back cleanly.
    pre_version = canvas.version
    with pytest.raises(UnsupportedGlyphError) as exc_info, canvas.transaction("bad_glyph"):
        canvas.add_text("Launch 🚀", x=60.0, y=600.0, font_size=28, color="#FFFFFF", id="emoji")
        canvas.assert_glyphs_supported()

    assert exc_info.value.code == "OS-E005"
    assert "🚀" in exc_info.value.details["missing_chars"]
    assert canvas.version == pre_version
    assert "emoji" not in [layer.id for layer in canvas.layers]
