"""Phase 3 tests: MeshGradient, ImageFrame scrims, Stickers, SurfaceShaders, jitter, and widgets."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from openstudio import (
    Anchor,
    Canvas,
    MeshGradient,
    SurfaceShader,
    jitter_polyline,
)


def test_mesh_gradient_image_frame_scrim_and_stickers(tmp_path: Path) -> None:
    """Verify MeshGradient, clipped ImageFrame with bottom scrim, and die-cut StickerLayer."""
    photo = Image.new("RGBA", (320, 240), (240, 240, 245, 255))
    canvas = Canvas(width=800, height=600, background="#0F172A", id="p3_visual")

    with canvas.transaction("visuals"):
        canvas.add_mesh_background(
            MeshGradient(
                points=((0.2, 0.2, "#38BDF8"), (0.8, 0.3, "#A855F7"), (0.5, 0.9, "#0EA5E9")),
                base_color="#0F172A",
            ),
            id="mesh_bg",
        )
        canvas.add_image_frame(
            photo,
            x=60,
            y=60,
            width=360,
            height=260,
            clip_shape="rounded",
            scrim="bottom",
            scrim_color="#0F172A",
            scrim_opacity=0.85,
            id="hero_frame",
        )
        # White caption overlaid at bottom of bright photo passes OS-E003 thanks to bottom scrim!
        canvas.add_text(
            "SCRIM PROTECTED CAPTION",
            x=84,
            y=270,
            font_size=20,
            color="#FFFFFF",
            id="frame_caption",
        )
        canvas.add_sticker("star", x=620, y=80, size=110, fill="#F59E0B", die_cut=True, id="star")
        canvas.add_sticker("bolt", x=620, y=220, size=96, fill="#38BDF8", die_cut=True, id="bolt")

    assert canvas.assert_contrast("frame_caption", min_ratio=4.5) >= 4.5
    out = canvas.export_png(tmp_path / "p3_visual.png")
    assert out.exists() and out.stat().st_size > 2000


def test_surface_shaders_and_jitter_strokes() -> None:
    """Verify all 4 SurfaceShaders and deterministic hand-drawn jitter_polyline."""
    for kind in ("grain", "scanlines", "halftone", "ascii_grid"):
        c = Canvas(width=240, height=160, background="#0F172A")
        with c.transaction(f"shader_{kind}", validate_bounds=False):
            c.add_surface_shader(SurfaceShader(kind=kind, intensity=0.3, scale=8.0, seed=7))
        arr = c.render_array()
        assert float(arr[:, :, :3].std()) > 1.0

    pts = [(20.0, 20.0), (220.0, 20.0), (220.0, 120.0)]
    j1 = jitter_polyline(pts, jitter=0.4, seed=42)
    j2 = jitter_polyline(pts, jitter=0.4, seed=42)
    assert j1 == j2
    assert len(j1) > len(pts)

    jc = Canvas(width=300, height=200, background="#FFFFFF")
    with jc.transaction("jitter"):
        jc.add_jitter_path(pts, jitter=0.4, stroke="#0F172A", stroke_width=3.0, id="doodle")
    assert np.any(jc.render_array()[:, :, 0] < 50)


def test_self_centering_widgets_and_layout_containers(tmp_path: Path) -> None:
    """Verify add_pill, add_header_block, add_kpi_card, add_cta_button, vstack, hstack, grid."""
    canvas = Canvas(width=1080, height=760, background="#0F172A", id="widgets")
    with canvas.transaction("build_widgets"):
        pill = canvas.add_pill("OPENSTUDIO V2.0", id="eyebrow_pill")
        canvas.align_to(pill.id, anchor=Anchor.TOP_CENTER, margin=40.0)

        header = canvas.add_header_block(
            "Headless Design Runtime",
            eyebrow="DETERMINISTIC ENGINE",
            subtitle="Auto-centered widgets and compile-time spatial assertions.",
            max_width=760.0,
            align="center",
            id="hero_header",
        )
        canvas.place_below(header.id, pill.id, gap=24.0, align="center")

        k1 = canvas.add_kpi_card("RENDER P95", "38 ms", delta="+18% faster", id="k1")
        k2 = canvas.add_kpi_card("CONTRAST", "14.2:1", delta="WCAG AAA", id="k2")
        k3 = canvas.add_kpi_card("FOOTPRINT", "3.1 MB", delta="<= 2 GB", id="k3")
        canvas.hstack([k1.id, k2.id, k3.id], x=96.0, y=380.0, gap=24.0, align="top")

        cta = canvas.add_cta_button("Get Started ->", id="cta_btn")
        canvas.align_to(cta.id, anchor=Anchor.BOTTOM_CENTER, margin=56.0)

    # Verify pill text is dead-center inside pill background.
    pill_bg = canvas.get_layer("eyebrow_pill_bg")
    pill_txt = canvas.get_layer("eyebrow_pill_text")
    assert abs(pill_bg.bounds.center_x - pill_txt.bounds.center_x) < 1.5
    assert abs(pill_bg.bounds.center_y - pill_txt.bounds.center_y) < 1.5

    # Verify grid_layout arranges 4 boxes into a 2x2 grid cleanly.
    g_canvas = Canvas(width=400, height=300, background="#0F172A")
    with g_canvas.transaction("grid"):
        ids = [
            g_canvas.add_shape("rect", width=80, height=60, fill="#38BDF8", id=f"g{i}").id
            for i in range(4)
        ]
        g_canvas.grid_layout(ids, columns=2, x=40.0, y=40.0, gap_x=20.0, gap_y=20.0)
    assert g_canvas.get_layer("g1").x > g_canvas.get_layer("g0").x
    assert g_canvas.get_layer("g2").y > g_canvas.get_layer("g0").y

    out = canvas.export_png(tmp_path / "p3_widgets.png")
    assert out.exists() and out.stat().st_size > 2000
