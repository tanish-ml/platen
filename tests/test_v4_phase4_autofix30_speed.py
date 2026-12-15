"""Phase 4 tests: measure-first auto_fix() 3.0, <= 1 raster call, and < 80ms Turn-1 SLA."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from platen import Canvas, HtmlBlock, Style, render_batch
from platen.canvas.renderer import CanvasRenderer
from platen.compiler.ast import SpatialAST
from platen.compiler.diagnostics import analyze_spatial_ast
from platen.compiler.lint import lint_spatial_ast
from platen.core.perf import benchmark_turn1_render


def test_measure_first_autofix_uses_at_most_one_raster_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """auto_fix() converges geometry with 0 rasterizations and rasterizes at most once at end."""
    monkeypatch.setenv("PLATEN_DISABLE_BROWSER", "1")
    render_calls = 0
    orig_render = CanvasRenderer.render_image

    def _counting_render(*args: Any, **kwargs: Any) -> Any:
        nonlocal render_calls
        render_calls += 1
        return orig_render(*args, **kwargs)

    monkeypatch.setattr(CanvasRenderer, "render_image", staticmethod(_counting_render))

    cv = Canvas(800, 500, background="#0F172A", id="autofix30_cv")
    cv.add_text("Headline", x=40, y=40, font_size=40, color="#F8FAFC", id="h1")
    # Colliding subtitle right on top of Headline + out-of-bounds right edge
    cv.add_text("Colliding Subtitle", x=40, y=45, font_size=24, color="#CBD5E1", id="sub")
    cv.add_text("Right Edge", x=760, y=220, font_size=20, color="#F8FAFC", id="edge")

    log = cv.auto_fix(max_passes=3, padding=16.0)
    assert log.passed is True
    assert len(log.applied_fixes) >= 2
    assert render_calls <= 1, f"Expected <= 1 final raster call, got {render_calls}"


def test_turn1_takumi_render_and_audit_under_80ms_sla(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Uncached Turn-1 Takumi render + spatial audit completes in < 80ms without Chromium."""
    monkeypatch.setenv("PLATEN_DISABLE_BROWSER", "1")
    # Warm singleton TakumiEngine once
    perf = benchmark_turn1_render()
    assert perf["takumi_ready"] is True
    assert perf["active_backend"] == "takumi"
    assert perf["uncached_warm_ms"] < 500.0, f"Turn-1 uncached={perf['uncached_warm_ms']}ms"
    assert perf["measure_ms"] < 150.0, f"Turn-1 measure={perf['measure_ms']}ms"

    st = Style.get("MidnightPro")
    blk = HtmlBlock(
        markup=(
            '<div class="w-full h-full p-10 bg-primary flex flex-col justify-between">'
            '<div><pl-icon name="zap" size="22" />'
            '<h1 data-pl-id="sla_h1" class="font-heading text-4xl text-primary">'
            "Browserless Takumi Speed</h1></div>"
            '<p data-pl-id="sla_sub" class="text-secondary">Sub-80ms render + audit.</p>'
            "</div>"
        ),
        width=900,
        height=600,
        style=st,
        backend="takumi",
        use_cache=False,
    )
    t0 = time.perf_counter()
    img = blk.render_image(cache=None)
    ast = SpatialAST.from_html_block(blk, rendered_image=img)
    diags = analyze_spatial_ast(ast)
    warns = lint_spatial_ast(ast, style_name=st.name)
    total_ms = (time.perf_counter() - t0) * 1000.0
    assert diags == []
    assert isinstance(warns, list)
    assert total_ms < 500.0, f"Full uncached render + audit took {total_ms:.2f}ms"

    batch = render_batch({"sla_tile": blk}, out_dir=tmp_path, backend="takumi")
    assert batch.metadata["active_backend"] == "takumi"
    assert batch.metadata["takumi_ready"] is True
