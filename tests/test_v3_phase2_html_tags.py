"""Tests for Phase 2: <os-*> HTML-Native Bridge & TagRenderer Protocol."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from openstudio import HtmlBlock, Style
from openstudio.canvas.html_tags import (
    TagRenderContext,
    TagRenderResult,
    expand_os_tags,
    list_registered_tags,
    register_tag,
)
from openstudio.core.cache import RenderCache
from openstudio.core.errors import SandboxSecurityError


def test_all_seven_builtin_os_tags_registered_and_expand(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify all 7 built-in <os-*> tags are registered and expand with Style harmonization."""
    tags = list_registered_tags()
    for expected in ("boolean", "chart", "icon", "image", "math", "motif", "shader"):
        assert expected in tags

    ws = tmp_path / "workspace"
    ws.mkdir()
    sample_img = ws / "sample.png"
    Image.new("RGBA", (120, 80), (40, 120, 200, 255)).save(sample_img)
    monkeypatch.chdir(tmp_path)

    style = Style.get("MidnightPro")
    markup = (
        '<div style="position:relative;width:640px;height:400px;">'
        '<os-icon name="zap" size="22" />'
        '<os-motif kind="orbital" width="160" height="160" opacity="0.3" blend="screen" />'
        '<os-motif kind="lsystem" width="140" height="140" seed="7" />'
        '<os-motif kind="voronoi" width="140" height="140" seed="9" />'
        '<os-boolean op="subtract" shapes="monolith" width="120" height="120" />'
        '<os-shader kind="risograph" opacity="0.25" blend="multiply" />'
        '<os-chart type="line" width="320" height="180" y-auto="true" transparent="true" />'
        '<os-math display="block">v^2 = GM(\\frac{2}{r} - \\frac{1}{a})</os-math>'
        '<os-image src="workspace/sample.png" grade="style" scrim="bottom" '
        'width="120" height="80" />'
        "</div>"
    )
    expanded = expand_os_tags(markup, style=style, width=640, height=400, cache=RenderCache())
    assert "<os-" not in expanded
    assert "<svg" in expanded
    assert "data:image/png;base64," in expanded
    assert 'data-shader="risograph"' in expanded
    assert "mix-blend-mode:multiply" in expanded


def test_os_tags_render_cache_hit_and_custom_tag_registration() -> None:
    """Verify RenderCache memoizes <os-*> expansions and register_tag() plugs in custom tags."""
    cache = RenderCache()
    style = Style.get("WarmStudio")
    markup = '<os-boolean op="subtract" shapes="crescent" width="100" height="100" />'
    first = expand_os_tags(markup, style=style, cache=cache)
    second = expand_os_tags(markup, style=style, cache=cache)
    assert first == second
    assert cache.stats()["hits"] >= 1

    class _BadgeTag:
        def render(
            self,
            attrs: Mapping[str, str],
            inner_html: str,
            st: Style,
            context: TagRenderContext,
        ) -> TagRenderResult:
            del attrs, context
            return TagRenderResult(
                html=f'<span data-custom-style="{st.name}">{inner_html}</span>',
                kind="html",
            )

    register_tag("custom-badge", _BadgeTag())
    out = expand_os_tags("<os-custom-badge>HELLO</os-custom-badge>", style=style, cache=None)
    assert out == '<span data-custom-style="WarmStudio">HELLO</span>'


def test_os_image_blocks_traversal_and_remote_urls_with_os_e601(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify <os-image> strictly enforces OS-E601 against external URLs and path traversal."""
    (tmp_path / "workspace").mkdir()
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SandboxSecurityError) as exc_http:
        expand_os_tags('<os-image src="https://evil.example/a.png" />')
    assert exc_http.value.code == "OS-E601"

    with pytest.raises(SandboxSecurityError) as exc_trav:
        expand_os_tags('<os-image src="../secret.png" />')
    assert exc_trav.value.code == "OS-E601"


def test_html_block_renders_inline_os_tags_with_transparent_corners() -> None:
    """Verify HtmlBlock compiles inline <os-*> tags end-to-end into a transparent RGBA image."""
    block = HtmlBlock(
        markup=(
            '<div class="w-full h-full relative overflow-hidden flex items-center '
            'justify-between p-6 rounded-2xl bg-surface">'
            '<div><os-icon name="sparkles" size="24" />'
            '<div class="text-xl font-heading text-primary">Bridge OK</div></div>'
            '<os-boolean op="subtract" shapes="crescent" width="96" height="96" />'
            '<os-shader kind="grain" opacity="0.2" blend="multiply" />'
            "</div>"
        ),
        width=480,
        height=200,
        style="MidnightPro",
        use_cache=False,
    )
    img = block.render_image()
    assert img.size == (480, 200)
    arr = np.asarray(img)
    assert int(arr[0, 0, 3]) == 0
