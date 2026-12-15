"""Regression tests for the 5 v2.0-alpha rendering & contrast fixes."""

from __future__ import annotations

import numpy as np
import pytest

from platen import Canvas, ContrastError, MeshGradient, Style
from platen.canvas.browser_pool import BrowserPool
from platen.canvas.html_block import HtmlBlock
from platen.canvas.latex_block import (
    LatexBlock,
    _tex_to_unicode_math,
    normalize_mathtext_expr,
)
from platen.core.fonts import FontRegistry, FontStyle
from platen.core.probe import probe_browser


@pytest.mark.browser
def test_html_block_transparent_corners_chromium_and_tailwind_lite() -> None:
    """Verify HtmlBlock renders transparent corners, logs backend, and injects Tailwind-Lite."""
    markup = (
        '<div class="grid grid-cols-2 gap-4 p-6 rounded-2xl bg-surface '
        'border-subtle w-full h-full">'
        '<div class="p-4 rounded-xl bg-elevated">'
        '<div class="text-xs font-mono text-accent uppercase tracking-wider mb-1">'
        "MESH + SHADER</div>"
        '<div class="text-lg font-heading text-primary">IDW Color Field</div>'
        "</div>"
        '<div class="p-4 rounded-xl bg-elevated">'
        '<div class="text-xs font-mono text-accent uppercase tracking-wider mb-1">'
        "STYLE REMIX</div>"
        '<div class="text-lg font-heading text-primary">Synthwave x CyberNeon</div>'
        "</div>"
        "</div>"
    )
    block = HtmlBlock(
        markup=markup,
        width=820,
        height=220,
        style="MidnightPro",
        use_cache=False,
        backend="chromium",
    )
    doc = block.build_document()
    assert "background: transparent !important" in doc
    assert ".grid-cols-2" in doc
    assert ".rounded-2xl" in doc
    assert ".bg-surface" in doc

    # 1. Verify default pool uses Chromium when a host browser is available.
    img = block.render_image()
    assert img.size == (820, 220)
    if probe_browser().available:
        assert block.last_render_backend == "chromium"
    # Corner pixel (0, 0) outside the rounded-2xl card must be transparent (alpha == 0).
    assert img.getpixel((0, 0))[3] == 0
    assert img.getpixel((819, 0))[3] == 0

    # 2. Verify offline fallback also keeps transparent outer corners and logs "fallback".
    fb_pool = BrowserPool(prefer_host_browser=False)
    fb_img = block.render_image(pool=fb_pool)
    assert block.last_render_backend == "fallback"
    assert fb_img.getpixel((0, 0))[3] == 0


def test_latex_block_real_math_typesetting_and_macro_normalization() -> None:
    """Verify LatexBlock normalizes macros and renders real math without raw backslashes."""
    tex = (
        r"I(x,y) = \frac{\sum_i w_i C_i}{\sum_i w_i}, "
        r"\quad w_i = (\|p - p_i\|^2 + \varepsilon)^{-p/2}"
    )

    normalized = normalize_mathtext_expr(tex)
    assert r"\quad" not in normalized
    assert r"\|" not in normalized
    assert r"\varepsilon" not in normalized
    assert r"\Vert" in normalized

    unicode_text = _tex_to_unicode_math(tex)
    assert r"\quad" not in unicode_text
    assert r"\|" not in unicode_text
    assert "\\" not in unicode_text

    block = LatexBlock(tex=tex, font_size=34, color="#F8FAFC", use_cache=False)
    img = block.render_image()
    assert img.mode == "RGBA"
    assert img.width > 120 and img.height > 24
    # Background must be transparent, with opaque foreground ink inside.
    assert img.getpixel((0, 0))[3] == 0
    arr = np.array(img, dtype=np.uint8)
    assert int((arr[:, :, 3] >= 128).sum()) > 100
    assert block.last_render_backend in {
        "tectonic",
        "xelatex",
        "pdflatex",
        "mathtext",
        "unicode_fallback",
    }


def test_add_pill_monospace_text_not_clipped() -> None:
    """Verify JetBrains Mono pill text width accounts for Pillow advance and never clips."""
    text = "DETERMINISTIC * LOCAL-FIRST * WCAG LOCKED"
    c = Canvas(900, 200, background="#0B1120", id="pill_test")
    with c.transaction("pill"):
        grp = c.add_pill(
            text,
            x=100,
            y=60,
            bg_color="#0F172A",
            text_color="#FFFFFF",
            border_color="#38BDF8",
            font_family="mono",
            font_style=FontStyle.BOLD,
            font_size=16,
            padding_x=24.0,
            padding_y=12.0,
            id="footer_pill",
        )
    lbl = c.get_layer("footer_pill_text")
    bg = c.get_layer("footer_pill_bg")
    pil_font = FontRegistry.get_pil_font("mono", FontStyle.BOLD, 16)
    exact_w = pil_font.getlength(text)

    assert lbl.width >= exact_w
    assert bg.width >= exact_w + 48.0
    assert grp.bounds.width == pytest.approx(bg.width)
    # Right edge of text must sit comfortably inside the pill background.
    assert lbl.bounds.right <= bg.bounds.right - 20.0


def test_os_e003_catches_white_text_and_latex_on_bright_mesh_gradient() -> None:
    """Verify PL-E003 samples actual composited MeshGradient pixels behind Text and LatexBlock."""
    bright_mesh = MeshGradient(
        points=(
            (0.2, 0.2, "#38BDF8"),
            (0.8, 0.2, "#67E8F9"),
            (0.5, 0.8, "#0EA5E9"),
        ),
        base_color="#22D3EE",
    )
    c = Canvas(800, 400, background=bright_mesh, id="contrast_mesh")
    with c.transaction("add_white_layers"):
        c.add_text(
            "White Headline on Bright Cyan",
            x=80,
            y=60,
            font_size=40,
            color="#FFFFFF",
            id="bad_title",
        )
        c.add_latex_block(
            r"E = mc^2",
            x=80,
            y=180,
            font_size=36,
            color="#FFFFFF",
            id="bad_latex",
        )

    # Both white TextLayer and white LatexBlock over bright cyan MeshGradient must raise PL-E003.
    with pytest.raises(ContrastError) as exc_text:
        c.assert_contrast("bad_title", min_ratio=4.5)
    assert exc_text.value.code == "PL-E003"

    with pytest.raises(ContrastError) as exc_latex:
        c.assert_contrast("bad_latex", min_ratio=4.5)
    assert exc_latex.value.code == "PL-E003"

    # Switching headline to dark ink passes WCAG AA over the bright cyan MeshGradient.
    with c.transaction("fix_title"):
        c.update_layer("bad_title", color="#0F172A")
    ratio = c.assert_contrast("bad_title", min_ratio=4.5)
    assert ratio >= 4.5

    # Style smoke check: ensure Style.get works cleanly alongside MeshGradient.
    assert Style.get("MidnightPro").name == "MidnightPro"
