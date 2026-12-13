"""Phase 5 tests: BrowserPool sandboxing, HtmlBlock, LatexBlock, RenderCache, and v2.0-alpha."""

from __future__ import annotations

from pathlib import Path

import pytest

from openstudio import (
    Anchor,
    BrowserPool,
    BrowserSandboxPolicy,
    Canvas,
    ContrastError,
    HtmlBlock,
    LatexBlock,
    RenderCache,
    SandboxSecurityError,
    SpatialBoundsError,
    Style,
    audit_dom_nodes,
)


def test_browser_sandbox_policy_blocks_ssrf_scripts_and_allows_packs_root(tmp_path: Path) -> None:
    """Verify OS-E601 blocks scripts, SSRF, remote @import, and unjailed file:/// URIs."""
    policy = BrowserSandboxPolicy(
        workspace_root=tmp_path / "workspace",
        packs_root=tmp_path / ".openstudio" / "packs",
    )
    # Pre-registered ~/.openstudio/packs/ is allowed even when directory doesn't exist yet.
    assert policy.is_request_url_allowed((policy.packs_root / "icons" / "zap.svg").as_uri())
    assert policy.is_request_url_allowed((policy.workspace_root / "hero.png").as_uri())
    assert policy.is_request_url_allowed("data:image/png;base64,AAAA")
    assert policy.is_request_url_allowed("about:blank")

    # Blocked external HTTP(S) SSRF & arbitrary host file:/// traversal.
    assert not policy.is_request_url_allowed("https://evil.example.com/exfil")
    assert not policy.is_request_url_allowed("http://169.254.169.254/latest/meta-data/")
    assert not policy.is_request_url_allowed("file:///etc/passwd")

    for bad_html in [
        "<div><script>alert(1)</script></div>",
        '<iframe src="file:///etc/passwd"></iframe>',
        '<style>@import url("https://cdn.evil.com/x.css");</style>',
        '<img src="https://evil.example.com/pixel.png" />',
    ]:
        with pytest.raises(SandboxSecurityError) as exc_info:
            policy.validate_html_markup(bad_html)
        assert exc_info.value.code == "OS-E601"
        assert "[SandboxSecurity]" in str(exc_info.value)


def test_html_block_tailwind_lite_dom_auditor_and_render_cache() -> None:
    """Verify HtmlBlock renders with Style CSS vars, hits RenderCache, and audits DOM nodes."""
    cache = RenderCache(max_entries=32)
    pool = BrowserPool(prefer_host_browser=False)
    style = Style.get("MidnightPro")

    block = HtmlBlock(
        markup=(
            '<div class="p-8 bg-surface rounded-card shadow-card">'
            '<h1 class="font-heading text-primary">OpenStudio v2.0</h1>'
            '<p class="text-secondary">Unified RGBA Backplane</p>'
            "</div>"
        ),
        width=640,
        height=320,
        style=style,
        css_vars={"--frame": "12", "--progress": "0.5"},
    )
    doc_html = block.build_document()
    assert "--os-bg-primary:" in doc_html
    assert ".grid-cols-2" in doc_html
    assert "--frame: 12;" in doc_html

    img1 = block.render_image(pool=pool, cache=cache)
    assert img1.size == (640, 320)
    assert cache.stats()["misses"] == 1
    assert cache.stats()["hits"] == 0

    img2 = block.render_image(pool=pool, cache=cache)
    assert img2.size == (640, 320)
    assert cache.stats()["hits"] == 1

    # DOM-to-Auditor bridge catches OS-E001 overflow and OS-E003 low contrast.
    with pytest.raises(SpatialBoundsError) as exc_b:
        audit_dom_nodes(
            [{"id": "wide", "rect": {"x": 0, "y": 0, "width": 900, "height": 40}}],
            width=640,
            height=320,
        )
    assert exc_b.value.code == "OS-E001"

    with pytest.raises(ContrastError) as exc_c:
        audit_dom_nodes(
            [
                {
                    "id": "dim",
                    "rect": {"x": 10, "y": 10, "width": 100, "height": 20},
                    "color": "#1E293B",
                    "background": "#0F172A",
                }
            ],
            width=640,
            height=320,
        )
    assert exc_c.value.code == "OS-E003"


def test_latex_block_sandbox_offline_render_and_cache() -> None:
    """Verify LatexBlock blocks dangerous TeX macros (OS-E601), renders offline, and caches."""
    for dangerous in [
        r"\immediate\write18{rm -rf /}",
        r"\write18{echo pwned}",
        r"\input{../../etc/passwd}",
    ]:
        with pytest.raises(SandboxSecurityError) as exc_info:
            LatexBlock(dangerous).render_image()
        assert exc_info.value.code == "OS-E601"

    cache = RenderCache(max_entries=16)
    eq = LatexBlock(r"\Delta E = \sum_{i=1}^{n} \frac{1}{2} m v_i^2", font_size=34, style="ArtDeco")
    img1 = eq.render_image(cache=cache)
    assert img1.width > 40 and img1.height > 20
    assert cache.stats()["misses"] == 1

    img2 = eq.render_image(cache=cache)
    assert img2.size == img1.size
    assert cache.stats()["hits"] == 1


def test_v2_alpha_checkpoint_end_to_end_smoke(tmp_path: Path) -> None:
    """Verify v2.0-alpha smoke: Style.resolve() + centered pill + HtmlBlock + LatexBlock."""
    style = Style.resolve(["technical", "dark"], seed_hex="#38BDF8")
    canvas = Canvas(width=1080, height=720, theme=style.to_brand_theme(), id="v2_alpha_smoke")

    with canvas.transaction("compose_alpha", validate_bounds=True):
        pill = canvas.add_pill(
            "OPENSTUDIO V2.0-ALPHA",
            bg_color=style.palette.surface,
            text_color=style.palette.accent_bright,
            border_color=style.palette.border_subtle,
            id="alpha_pill",
        )
        canvas.align_to(pill.id, anchor=Anchor.TOP_CENTER, margin=36.0)

        html_layer = canvas.add_html_block(
            '<div class="p-6 bg-surface rounded-card">'
            '<h2 class="font-heading text-primary">Unified RGBA Backplane</h2>'
            '<p class="text-secondary">Offline Tailwind-Lite + DOM Auditor + RenderCache</p>'
            "</div>",
            width=760,
            height=220,
            style=style,
            id="html_card",
        )
        canvas.place_below(html_layer.id, pill.id, gap=28.0, align="center")

        eq_layer = canvas.add_latex_block(
            r"E = mc^2 \rightarrow \Delta H",
            font_size=38,
            style=style,
            id="eq_card",
        )
        canvas.place_below(eq_layer.id, html_layer.id, gap=28.0, align="center")

    out = canvas.export_png(tmp_path / "v2_alpha_smoke.png")
    assert out.exists() and out.stat().st_size > 2000
    assert canvas.audit_proportions()["score"] >= 70
