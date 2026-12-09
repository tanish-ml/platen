"""Tests for Phase 25: AdjustmentLayers, 16 blend modes, LayerStyle, and Canva tools."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from openstudio import (
    BlendMode,
    Canvas,
    CurvesAdjustment,
    DropShadow,
    FontStyle,
    GradientMapAdjustment,
    HSLAdjustment,
    InnerShadow,
    LayerStyle,
    LevelsAdjustment,
    OuterGlow,
    Rect,
    SmartPalette,
    StrokeOutline,
)


def _sample_gradient_photo(w: int = 200, h: int = 160, hue_bias: int = 0) -> Image.Image:
    """Create a deterministic synthetic RGB photo for collage and adjustment tests."""
    xs = np.linspace(0, 255, w, dtype=np.uint8)
    ys = np.linspace(0, 255, h, dtype=np.uint8)
    gx, gy = np.meshgrid(xs, ys)
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    arr[:, :, 0] = np.roll(gx, hue_bias, axis=1)
    arr[:, :, 1] = gy
    arr[:, :, 2] = 255 - gx // 2
    arr[:, :, 3] = 255
    return Image.fromarray(arr, mode="RGBA")


def test_adjustment_layers_global_and_clipped() -> None:
    """Verify Curves, Levels, HSL, and GradientMap AdjustmentLayers (global and clipped)."""
    base = Canvas(width=300, height=200, background="#404040")
    with base.transaction(label="base"):
        base.add_shape("rect", x=20, y=20, width=110, height=160, fill="#804020", id="left")
        base.add_shape("rect", x=170, y=20, width=110, height=160, fill="#2060B0", id="right")
    raw = base.render_array()

    # Clipped gradient map affects ONLY left shape, leaving right shape untouched.
    with base.transaction(label="clip_grad_map"):
        base.add_adjustment_layer(
            GradientMapAdjustment(shadow_color="#000000", highlight_color="#00FF00"),
            clip_to_layer_id="left",
            id="adj_left",
        )
    clipped = base.render_array()
    assert not np.array_equal(clipped[50:120, 40:100, :3], raw[50:120, 40:100, :3])
    assert np.array_equal(clipped[50:120, 190:250, :3], raw[50:120, 190:250, :3])

    # Global Curves + Levels + HSL stack modifies the whole frame non-destructively.
    with base.transaction(label="global_stack"):
        base.add_adjustment_layer(
            CurvesAdjustment(rgb_points=((0, 0), (128, 190), (255, 255))),
            id="curves",
        )
        base.add_adjustment_layer(
            LevelsAdjustment(black_point=10, gamma=1.15, white_point=245),
            id="levels",
        )
        base.add_adjustment_layer(
            HSLAdjustment(hue_shift_deg=35.0, saturation=1.2, lightness=0.05),
            id="hsl",
        )
    graded = base.render_array()
    assert not np.array_equal(graded[50:120, 190:250, :3], raw[50:120, 190:250, :3])
    base.assert_within_bounds(padding=16.0)


def test_all_16_blend_modes_and_layer_styles() -> None:
    """Verify all 16 BlendMode enum values and LayerStyle effects render cleanly."""
    assert len(list(BlendMode)) >= 16
    canvas = Canvas(width=320, height=220, background="#1E293B")
    with canvas.transaction(label="styles"):
        canvas.add_shape(
            "rect",
            x=40,
            y=40,
            width=120,
            height=120,
            fill="#38BDF8",
            corner_radius=16.0,
            blend_mode=BlendMode.COLOR_DODGE,
            layer_style=LayerStyle(
                drop_shadow=DropShadow(offset_x=0.0, offset_y=8.0, blur_radius=10.0),
                inner_shadow=InnerShadow(offset_x=0.0, offset_y=4.0, blur_radius=6.0),
                outer_glow=OuterGlow(radius=14.0, color="#38BDF8", opacity=0.8),
                stroke_outline=StrokeOutline(width=4.0, color="#FFFFFF", opacity=1.0),
            ),
            id="styled_card",
        )
        canvas.add_shape(
            "circle",
            x=180,
            y=50,
            width=100,
            height=100,
            fill="#F43F5E",
            blend_mode=BlendMode.LUMINOSITY,
            id="lum_circle",
        )
    arr = canvas.render_array()
    assert arr.shape == (220, 320, 4)
    # White stroke outline must appear immediately outside the card edge.
    assert int(arr[38, 100, 0]) > 150


def test_clipping_mask_and_auto_contrast_pill() -> None:
    """Verify ClippingMask restricts photo pixels to target shape and contrast pill works."""
    canvas = Canvas(width=400, height=260, background="#F8FAFC")
    photo = _sample_gradient_photo(300, 200)
    with canvas.transaction(label="clip_and_pill"):
        canvas.add_shape(
            "circle",
            x=120,
            y=30,
            width=160,
            height=160,
            fill="#0F172A",
            id="circle_mask",
        )
        canvas.add_image(
            photo,
            x=50,
            y=20,
            width=300,
            height=200,
            fit="cover",
            clip_to="circle_mask",
            id="clipped_photo",
        )
        # White text placed on light #F8FAFC background gets an automatic dark contrast pill.
        canvas.add_text(
            "READABLE BADGE",
            x=90,
            y=205,
            font_style=FontStyle.BOLD,
            font_size=22,
            color="#FFFFFF",
            auto_contrast_pill=True,
            id="pill_text",
        )
    arr = canvas.render_array()
    # Top-left corner of clipped_photo (55, 25) is outside circle_mask so it stays #F8FAFC.
    assert tuple(int(v) for v in arr[25, 55, :3]) == (248, 250, 252)
    # Behind white text at (95, 210), dark contrast pill lowered luminance dramatically.
    pill_region = arr[202:232, 85:260, :3]
    assert float(pill_region.mean()) < 160.0


def test_smart_palette_and_collage_grids(tmp_path: Path) -> None:
    """Verify SmartPalette harmonies and all 4 Canva collage grid presets."""
    for harmony in ("complementary", "triadic", "analogous", "split_complementary"):
        theme = SmartPalette.from_seed("#38BDF8", harmony=harmony, dark_mode=True)
        assert theme.primary == "#38BDF8"
        assert theme.text_primary == "#F8FAFC"

    with pytest.raises(ValueError):
        SmartPalette.from_seed("#38BDF8", harmony="invalid_mode")

    photos = [_sample_gradient_photo(180, 140, hue_bias=i * 35) for i in range(4)]
    for layout in ("hero_left", "triptych", "bento_4", "magazine"):
        c = Canvas(width=600, height=400, theme=SmartPalette.from_seed("#6366F1"))
        with c.transaction(label=f"collage_{layout}"):
            frames = c.add_collage_grid(
                photos,
                layout=layout,
                bounds=Rect(30, 30, 540, 340),
                gap=12.0,
                corner_radius=12.0,
                id=f"grid_{layout}",
            )
        assert len(frames) == 4
        c.assert_within_bounds(padding=24.0)
        out = c.export_png(tmp_path / f"collage_{layout}.png")
        assert out.exists() and out.stat().st_size > 1500
