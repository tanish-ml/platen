"""Phase 2 tests: hybrid routing, PL-E601 pre-render audit, PL-E004, PL-W214, PL-W215, fit-text."""

from __future__ import annotations

import pytest

from platen import HtmlBlock, Style
from platen.canvas.backend import resolve_backend
from platen.canvas.html_block import apply_fit_text
from platen.compiler.ast import SpatialAST
from platen.compiler.diagnostics import inspect_uncovered_glyphs, pre_render_audit_html
from platen.compiler.lint import lint_spatial_ast
from platen.core.errors import SandboxSecurityError


def test_pre_render_audit_blocks_remote_and_traversal_urls() -> None:
    """takumi::needs() rejects remote URLs and path-traversal before layout/rasterization."""
    with pytest.raises(SandboxSecurityError) as exc_remote:
        pre_render_audit_html(
            '<html><body><img src="https://evil.example.com/x.png" /></body></html>'
        )
    assert exc_remote.value.code == "PL-E601"

    with pytest.raises(SandboxSecurityError) as exc_trav:
        pre_render_audit_html('<html><body><img src="../../etc/passwd.png" /></body></html>')
    assert exc_trav.value.code == "PL-E601"

    blk = HtmlBlock(
        markup='<div><img src="https://evil.example.com/leak.png" /></div>',
        width=400,
        height=200,
        use_cache=False,
    )
    with pytest.raises(SandboxSecurityError) as exc_blk:
        blk.render_image(cache=None)
    assert exc_blk.value.code == "PL-E601"


def test_missing_glyph_pl_e004_and_unknown_motif_pl_w214() -> None:
    """Verify PL-E004 via takumi::uncovered_characters() and PL-W214 [UnknownMotif]."""
    diags = inspect_uncovered_glyphs(
        "<!DOCTYPE html><html><body style='font-family:Inter,sans-serif;'>"
        "<p>Missing glyph: \u9f99</p></body></html>"
    )
    assert len(diags) == 1
    assert diags[0].code == "PL-E004"
    assert diags[0].slug == "MissingGlyph"
    assert "\u9f99" in diags[0].measured["missing_characters"]

    st = Style.get("MidnightPro")
    blk = HtmlBlock(
        markup=(
            '<div class="w-full h-full p-8 bg-primary text-primary">'
            '<pl-motif kind="orbital_arcz" width="200" height="200" />'
            "<h1>Motif Lint</h1></div>"
        ),
        width=600,
        height=400,
        style=st,
    )
    ast = SpatialAST.from_html_block(blk)
    warns = lint_spatial_ast(ast, style_name=st.name)
    w214 = [w for w in warns if w.code == "PL-W214"]
    assert len(w214) == 1
    assert w214[0].slug == "UnknownMotif"
    assert "orbital_arcs" in w214[0].measured["suggestions"]


def test_capability_routing_pl_w215_and_pure_rust_fit_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify PL-W215 under Takumi, backend='auto' routing, and pure-Rust fit-text."""
    monkeypatch.setenv("PLATEN_DISABLE_BROWSER", "1")
    st = Style.get("MidnightPro")
    glass_markup = (
        '<div class="w-full h-full p-8 bg-primary text-primary">'
        '<div style="backdrop-filter: blur(12px); padding: 20px;">Glass</div>'
        "</div>"
    )
    blk = HtmlBlock(
        markup=glass_markup,
        width=600,
        height=320,
        style=st,
        backend="takumi",
        use_cache=False,
    )
    img = blk.render_image(cache=None)
    assert img.size == (600, 320)
    assert blk.last_render_backend == "takumi"
    assert any(w["code"] == "PL-W215" for w in blk.last_render_warnings)

    ast = SpatialAST.from_html_block(blk)
    warns = lint_spatial_ast(ast, style_name=st.name)
    assert any(w.code == "PL-W215" for w in warns)

    # Under PLATEN_DISABLE_BROWSER=1, backend='auto' stays on Takumi even with backdrop-filter
    assert resolve_backend("auto", html=glass_markup).name == "takumi"

    # Pure-Rust takumi::measure() fit-text convergence
    fitted = apply_fit_text(
        '<h1 data-pl-fit="true" data-pl-fit-min="16" data-pl-fit-max="88">PLATEN V4 RUST</h1>',
        container_width=700,
        family="sans",
    )
    assert "font-size:" in fitted
    assert "px;" in fitted
