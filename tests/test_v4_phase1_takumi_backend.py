"""Phase 1 tests: RenderBackend protocol, PyO3 platen._takumi extension, and zero-browser mode."""

from __future__ import annotations

import pytest

from platen import Canvas, HtmlBlock, Style
from platen.canvas.backend import (
    TakumiBackend,
    get_takumi_engine,
    resolve_backend,
    takumi_available,
)
from platen.canvas.browser_pool import GLOBAL_BROWSER_POOL, is_browser_disabled


def test_takumi_extension_loads_bundled_fonts_and_primitives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify platen._takumi compiles, loads bundled OFL fonts, and exposes all primitives."""
    monkeypatch.setenv("PLATEN_DISABLE_BROWSER", "1")
    assert is_browser_disabled() is True
    assert takumi_available() is True

    eng = get_takumi_engine()
    assert eng.font_count >= 17

    backend = TakumiBackend()
    caps = backend.capabilities()
    assert caps.browserless is True
    assert caps.supports_measure is True
    assert caps.supports_svg is True
    assert caps.supports_pdf is True

    html = (
        "<!DOCTYPE html><html><head><style>"
        "body { margin: 0; background: #0F172A; color: #F8FAFC; font-family: 'Inter', sans-serif; }"
        "</style></head><body>"
        '<div data-pl-id="hero_box" style="padding: 36px;">'
        '<h1 data-pl-id="hero_title" style="font-size: 42px;">Platen Takumi</h1>'
        "</div></body></html>"
    )

    m = backend.measure(html, 800, 400)
    assert m.backend == "takumi"
    assert m.tree["width"] == 800.0
    assert len(m.tree["children"]) >= 1

    img, dom_nodes = backend.render_rgba(html, 800, 400)
    assert img.size == (800, 400)
    assert any(n["id"] == "hero_title" for n in dom_nodes)

    svg = backend.render_svg(html, 800, 400)
    assert svg.lstrip().startswith("<svg")

    pdf = backend.render_pdf(html, 800, 400)
    assert pdf.startswith(b"%PDF-")

    needs = backend.inspect_needs(html, 800, 400)
    assert needs["images"] == []
    assert needs["missing_characters"] == []


def test_takumi_write_animation_and_browser_disable_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify write_animation streams WebP/GIF and PLATEN_DISABLE_BROWSER=1 blocks Playwright."""
    monkeypatch.setenv("PLATEN_DISABLE_BROWSER", "1")
    assert GLOBAL_BROWSER_POOL._run_playwright_shot("<div>x</div>", 64, 64) is None

    eng = get_takumi_engine()
    frames = [
        f"<!DOCTYPE html><html><body style='margin:0;background:#0F172A;color:#38BDF8;'>"
        f"<div style='padding:20px;font-size:24px;'>F{i}</div></body></html>"
        for i in range(3)
    ]
    webp_bytes = eng.write_animation(frames, 12, 160, 90, "webp")
    assert webp_bytes[:4] == b"RIFF"

    assert resolve_backend("auto").name == "takumi"

    st = Style.get("MidnightPro")
    blk = HtmlBlock(
        markup='<div class="w-full h-full p-8 bg-primary text-primary"><h1>Zero Browser</h1></div>',
        width=600,
        height=320,
        style=st,
        use_cache=False,
    )
    rendered = blk.render_image(cache=None)
    assert rendered.size == (600, 320)
    assert blk.last_render_backend == "takumi"

    cv = Canvas(600, 320, background=st.palette.bg_primary, id="p1_takumi")
    cv.add_html_block(
        '<div class="w-full h-full p-8 bg-primary text-primary"><h1>Canvas Takumi</h1></div>',
        width=600,
        height=320,
        style=st,
        id="main_html",
    )
    assert cv.render_image().size == (600, 320)
