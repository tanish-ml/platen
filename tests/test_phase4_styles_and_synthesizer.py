"""Phase 4 tests: StylePalette, 15 signature Styles, Style.remix/resolve, and harmonization."""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from openstudio import (
    StrokeFinishSpec,
    Style,
    StylePalette,
    SurfaceFXSpec,
    SurfaceShader,
    harmonize_image,
    harmonize_svg,
)


def test_all_15_signature_styles_pass_wcag_and_compile_cross_engine() -> None:
    """Verify all 15 base styles meet contrast locks, fx budget, and cross-engine compilers."""
    names = Style.list_styles()
    assert len(names) == 15

    for name in names:
        st = Style.get(name)
        ratios = st.palette.verify_contrast()
        assert ratios["text_primary_vs_bg"] >= 7.0, f"{name}: {ratios}"
        assert ratios["text_secondary_vs_bg"] >= 4.5, f"{name}: {ratios}"
        assert ratios["accent_bright_vs_bg"] >= 4.5, f"{name}: {ratios}"
        assert ratios["on_accent_vs_accent"] >= 4.5, f"{name}: {ratios}"
        assert st.surface_fx.total_energy <= 1.0

        css = st.to_css_vars()
        assert "--os-bg-primary:" in css
        assert "--os-font-heading:" in css
        assert "\\definecolor{osAccent}" in st.to_latex_preamble()
        assert st.to_shader_uniforms()["style"] == name
        assert st.to_manim_theme()["background_color"] == st.palette.bg_primary
        assert len(st.style_hash()) == 16

    with pytest.raises(ValueError, match="Unknown Style preset"):
        Style.get("NonExistentStyle")


def test_style_remix_clash_guards_and_lineage() -> None:
    """Verify Style.remix enforces fx budget <= 1.0, finish compatibility, and lineage."""
    # 1. FX budget guard: ascii_grid (0.8) + halftone (0.6) = 1.4 -> halftone dropped!
    heavy_fx = SurfaceFXSpec(
        (
            SurfaceShader("ascii_grid", intensity=0.2),
            SurfaceShader("halftone", intensity=0.2),
            SurfaceShader("grain", intensity=0.15),
        )
    )
    # 2. Organic jitter + blurred shadow normalizes shadow_blur -> 0.0.
    organic_clash = StrokeFinishSpec(
        finish_class="organic",
        border_width=1.5,
        jitter=0.4,
        shadow_blur=24.0,
    )
    hybrid = Style.remix(
        skeleton="MonoBlueprint",
        palette="WarmStudio",
        typography="MonoBlueprint",
        surface_fx=heavy_fx,
        stroke_finish=organic_clash,
    )
    assert hybrid.surface_fx.total_energy <= 1.0
    kinds = [s.kind for s in hybrid.surface_fx.shaders]
    assert "ascii_grid" in kinds and "grain" in kinds and "halftone" not in kinds
    assert hybrid.stroke_finish.shadow_blur == 0.0
    assert "WarmStudio[palette]" in hybrid.lineage
    assert "MonoBlueprint[skeleton, typography]" in hybrid.lineage

    # 3. Brutal finish forces corner_radius == 0.0 even on rounded WarmStudio skeleton.
    brutal_mix = Style.remix(skeleton="WarmStudio", stroke_finish="Brutalist")
    assert brutal_mix.skeleton.corner_radius == 0.0
    assert brutal_mix.stroke_finish.shadow_blur == 0.0


def test_style_resolve_from_seed_and_asset_harmonization() -> None:
    """Verify Style.resolve, Style.from_seed, harmonize_svg, and harmonize_image."""
    resolved = Style.resolve(["technical", "engineering", "dark"])
    assert resolved.name == "MonoBlueprint"

    seeded = Style.resolve(["editorial", "light"], seed_hex="#6366F1")
    assert seeded.palette.verify_contrast()["text_primary_vs_bg"] >= 7.0
    assert seeded.palette.verify_contrast()["accent_bright_vs_bg"] >= 4.5

    direct_seed = Style.from_seed("#10B981", base="MidnightPro", dark_mode=True)
    assert direct_seed.palette.verify_contrast()["text_primary_vs_bg"] >= 7.0

    svg_in = '<svg><path d="M0 0 L10 10" stroke="currentColor" stroke-width="1"/></svg>'
    svg_out = harmonize_svg(svg_in, resolved)
    assert resolved.palette.accent_bright in svg_out

    photo = Image.new("RGBA", (64, 64), (120, 120, 120, 255))
    graded = harmonize_image(photo, Style.get("Risograph"), tint_strength=0.25)
    assert graded.size == (64, 64)
    assert not np.array_equal(np.array(photo), np.array(graded))

    # Direct StylePalette.from_seed check
    pal = StylePalette.from_seed("#F43F5E", dark_mode=False)
    assert pal.verify_contrast()["text_primary_vs_bg"] >= 7.0
