"""Regression tests for the 3 v2.0.0 last-mile visual & contrast fixes."""

from __future__ import annotations

import pytest

from openstudio import (
    Callout,
    Canvas,
    ContrastError,
    Document,
    LaunchPoster,
    MeshGradient,
    Style,
    reformat,
    render_contact_sheet,
)
from openstudio.canvas.creative import _hex_luminance


def test_reformat_landscape_two_column_split_launch_poster_and_dict_labels() -> None:
    """Verify 16:9 2-column reflow, populated LaunchPoster features, and dict labels."""
    poster = LaunchPoster.build(title="OpenStudio v2.0", style="MidnightPro")
    # LaunchPoster must populate default feature cards rather than an empty hollow box.
    assert poster.get_layer("poster_feat_title_0") is not None
    assert poster.get_layer("poster_feat_desc_0") is not None

    bundle = reformat(poster, targets=("1:1", "16:9", "9:16", "4:5"))
    wide = bundle["16:9"]
    assert isinstance(wide, Canvas)
    assert (wide.width, wide.height) == (1920, 1080)

    # 16:9 landscape must place title on left column and hero card on right column.
    title_layer = wide.get_layer("poster_title")
    card_layer = wide.get_layer("poster_card")
    assert title_layer.bounds.center_x < wide.width * 0.5
    assert card_layer.bounds.left > wide.width * 0.45
    assert getattr(title_layer, "font_size", 0) >= 72

    # render_contact_sheet accepts reformat() dict directly with target keys as tile labels.
    sheet = render_contact_sheet(bundle, columns=2, thumb_width=320)
    assert sheet.mode == "RGBA"
    assert sheet.width > 640


def test_dark_mode_mesh_gradient_clamping_and_secondary_text_os_e003() -> None:
    """Verify dark-mode MeshGradient.from_style() clamps luminance and OS-E003 catches secondary."""
    remixed = Style.get("MidnightPro").remix(palette="CyberNeon", name="DarkMixTest")
    safe_mesh = remixed.to_mesh_gradient()
    assert isinstance(safe_mesh, MeshGradient)
    for _, _, col in safe_mesh.points:
        assert _hex_luminance(col) <= 0.08

    # Both primary and secondary text pass WCAG over clamped dark-mode MeshGradient.
    c_safe = Canvas(800, 400, background=safe_mesh, id="safe_mesh_c")
    with c_safe.transaction("txt"):
        c_safe.add_text(
            "Primary Title", x=60, y=60, font_size=48, color=remixed.palette.text_primary, id="h1"
        )
        c_safe.add_text(
            "Secondary Subtitle",
            x=60,
            y=150,
            font_size=24,
            color=remixed.palette.text_secondary,
            id="sub",
        )
    ratios = c_safe.assert_all_contrast(min_ratio=4.5)
    assert ratios["h1"] >= 7.0
    assert ratios["sub"] >= 4.5

    # Unclamped bright turquoise MeshGradient triggers OS-E003 on muted-gray secondary text.
    bright_mesh = MeshGradient(
        points=((0.2, 0.2, "#22D3EE"), (0.8, 0.5, "#67E8F9"), (0.5, 0.9, "#06B6D4")),
        base_color="#22D3EE",
    )
    c_bad = Canvas(800, 400, background=bright_mesh, id="bad_mesh_c")
    with c_bad.transaction("bad_txt"):
        c_bad.add_text("Muted Subtitle", x=80, y=140, font_size=24, color="#94A3B8", id="muted_sub")
    with pytest.raises(ContrastError) as exc_info:
        c_bad.assert_all_contrast(min_ratio=4.5)
    assert exc_info.value.code == "OS-E003"


def test_markdown_fenced_code_block_uses_jetbrains_mono() -> None:
    """Verify fenced code blocks in doc.add_markdown() use the registered 'mono' font family."""
    md = "# Code Test\n\n```python\ndef hello():\n    return 42\n```\n"
    doc = Document.from_markdown(md, title="Mono Code Test")
    callouts = [b for p in doc.pages for b in p.blocks if isinstance(b, Callout)]
    assert len(callouts) == 1
    assert callouts[0].font_family == "mono"
    assert doc.render_pdf_bytes().startswith(b"%PDF-")
