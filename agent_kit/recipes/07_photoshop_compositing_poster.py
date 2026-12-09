"""Golden Recipe 07: Photoshop Compositing & Canva Smart Magazine Poster."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from openstudio import (
    Anchor,
    BlendMode,
    Canvas,
    CurvesAdjustment,
    DropShadow,
    FontStyle,
    GradientMapAdjustment,
    LayerStyle,
    OuterGlow,
    Rect,
    SmartPalette,
    StrokeOutline,
)


def _synthetic_photo(w: int, h: int, phase: float) -> Image.Image:
    """Create a deterministic atmospheric gradient photograph in memory."""
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)
    gx, gy = np.meshgrid(xs, ys)
    r = np.clip((0.5 + 0.5 * np.sin(gx * 4.0 + phase)) * 230.0, 0, 255)
    g = np.clip((0.4 + 0.5 * np.cos(gy * 3.5 + phase * 0.7)) * 220.0, 0, 255)
    b = np.clip((0.3 + 0.6 * (1.0 - gx * gy)) * 245.0, 0, 255)
    arr = np.stack([r, g, b, np.full_like(r, 255.0)], axis=-1).astype(np.uint8)
    return Image.fromarray(arr, mode="RGBA")


def main() -> None:
    """Compose a magazine poster with SmartPalette, collage grid, masks, and adjustments."""
    out_dir = Path("workspace")
    out_dir.mkdir(parents=True, exist_ok=True)

    theme = SmartPalette.from_seed("#38BDF8", harmony="split_complementary", dark_mode=True)
    canvas = Canvas(width=1200, height=900, theme=theme, id="photoshop_poster")

    photos = [_synthetic_photo(480, 360, phase=i * 1.3) for i in range(4)]

    with canvas.transaction(label="build_compositing_poster", validate_bounds=False):
        # 1. Canva-style 4-photo hero_left collage grid
        frames = canvas.add_collage_grid(
            photos,
            layout="hero_left",
            bounds=Rect(56, 56, 1088, 620),
            gap=16.0,
            corner_radius=18.0,
            shadow=DropShadow(offset_x=0.0, offset_y=12.0, blur_radius=24.0, opacity=0.4),
            id="gallery",
        )

        # 2. Clipped duotone GradientMapAdjustment on the hero photo only
        canvas.add_adjustment_layer(
            GradientMapAdjustment(shadow_color="#0F172A", highlight_color=theme.primary),
            clip_to_layer_id=frames[0].id,
            opacity=0.8,
            id="hero_duotone",
        )

        # 3. Circular ClippingMask spotlight badge in bottom-right
        canvas.add_shape(
            "circle",
            x=920,
            y=540,
            width=200,
            height=200,
            fill="#0F172A",
            layer_style=LayerStyle(
                outer_glow=OuterGlow(radius=18.0, color=theme.primary, opacity=0.85),
                stroke_outline=StrokeOutline(width=5.0, color="#FFFFFF", opacity=1.0),
            ),
            id="spotlight_mask",
        )
        canvas.add_image(
            _synthetic_photo(260, 260, phase=2.6),
            x=910,
            y=530,
            width=220,
            height=220,
            fit="cover",
            clip_to="spotlight_mask",
            blend_mode=BlendMode.SCREEN,
            id="spotlight_photo",
        )

        # 4. Global non-destructive S-curve tone grade across the poster
        canvas.add_adjustment_layer(
            CurvesAdjustment(rgb_points=((0, 0), (64, 52), (192, 212), (255, 255))),
            opacity=0.65,
            id="global_s_curve",
        )

        # 5. Headline with auto_contrast_pill guaranteeing readability over the collage
        headline = canvas.add_text(
            "OPENSTUDIO COMPOSITOR",
            font_style=FontStyle.BOLD,
            font_size=52,
            color="#FFFFFF",
            auto_contrast_pill=True,
            layer_style=LayerStyle(
                outer_glow=OuterGlow(radius=12.0, color=theme.primary, opacity=0.55)
            ),
            id="poster_headline",
        )
        canvas.align_to(headline.id, target="canvas", anchor=Anchor.BOTTOM_LEFT, margin=64.0)

        sub = canvas.add_text(
            "Non-Destructive Curves  |  Gradient Maps  |  Clipping Masks  |  SmartPalette",
            font_family="mono",
            font_size=18,
            color="#E2E8F0",
            auto_contrast_pill=True,
            id="poster_sub",
        )
        canvas.place_above(sub.id, headline.id, gap=18.0, align="left")

    out_path = canvas.export_png(out_dir / "07_photoshop_compositing_poster.png")
    print(f"Exported {out_path.name}")


if __name__ == "__main__":
    main()
