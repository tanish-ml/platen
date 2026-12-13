"""Regression tests for OpenStudio v2.1.0 Hardening & Agent Ergonomics Sprint."""

from __future__ import annotations

import numpy as np
import pytest

from openstudio import (
    AnimatedHtmlClip,
    BarChart,
    BulletList,
    Canvas,
    CanvasOcclusionError,
    Document,
    Keyframe,
    LineChart,
    Style,
    SurfaceShader,
    Table,
    Timeline,
)
from openstudio.core.fonts import FontRegistry


def test_style_remix_instance_lineage_and_multi_parent_resolve() -> None:
    """Verify instance Style.remix() preserves base lineage and Style.resolve() blends parents."""
    remixed = Style.get("WarmStudio").remix(surface_fx="Risograph")
    assert "WarmStudio[" in remixed.lineage
    assert "Risograph[surface_fx]" in remixed.lineage
    assert "MidnightPro" not in remixed.lineage

    resolved = Style.resolve(["vintage", "space", "warm", "technical"])
    assert "Rubberhose" not in resolved.lineage
    assert "+" in resolved.lineage, f"Expected multi-parent synthesis, got {resolved.lineage!r}"

    css_fonts = FontRegistry.css_font_face_rules()
    assert "font-family: 'Inter'" in css_fonts
    assert "font-family: 'Source Serif 4'" in css_fonts
    assert "font-family: 'JetBrains Mono'" in css_fonts


def test_os_e006_alpha_aware_surface_shader_and_params() -> None:
    """Verify SurfaceShader accepts opacity/blend_mode and never false-positives OS-E006."""
    canvas = Canvas(640, 400, background="#0B1120", id="shader_test")
    with canvas.transaction("html_and_shader", validate_bounds=False):
        canvas.add_html_block(
            "<div class='w-full h-full flex items-center justify-center text-xl font-heading'>"
            "Alpha-Aware Shader Test</div>",
            x=0,
            y=0,
            width=640,
            height=400,
            style="MidnightPro",
            id="hero_html",
        )
        # Default opacity=1.0, blend_mode="normal" grain shader has translucent alpha channel.
        shader_layer = canvas.add_surface_shader(
            SurfaceShader(kind="grain", intensity=0.18),
            id="grain_default",
        )
        assert shader_layer.opacity == 1.0

        # Explicit opacity and blend_mode accepted directly on add_surface_shader().
        shader_mul = canvas.add_surface_shader(
            SurfaceShader(kind="scanlines", intensity=0.14),
            opacity=0.45,
            blend_mode="multiply",
            id="scan_mul",
        )
        assert shader_mul.opacity == pytest.approx(0.45)

    # Must NOT raise OS-E006 for translucent SurfaceShader overlays.
    canvas.assert_no_full_occlusion()

    # A truly opaque solid full-canvas shape on top MUST still raise OS-E006.
    with (
        pytest.raises(CanvasOcclusionError),
        canvas.transaction("opaque_blocker", validate_bounds=False),
    ):
        canvas.add_shape("rect", x=0, y=0, width=640, height=400, fill="#000000", id="blocker")
        canvas.assert_no_full_occlusion()


def test_charts_y_domain_legends_annotations_direct_labels_and_transparent_bg() -> None:
    """Verify LineChart/BarChart y_auto_domain, legends, annotations, direct_labels, transparent."""
    data = {
        "epoch": ["E1", "E2", "E3", "E4"],
        "train_acc": [72.4, 81.2, 88.9, 94.6],
        "val_acc": [70.1, 78.5, 85.0, 91.3],
    }
    chart = LineChart.from_df(
        data,
        x="epoch",
        y=["train_acc", "val_acc"],
        title="Model Accuracy (%)",
        style="MidnightPro",
        y_auto_domain=True,
        show_legend=True,
        direct_labels=True,
        transparent_bg=True,
        annotations=[{"x": "E4", "y": 94.6, "text": "Peak 94.6%"}],
    )
    canvas = chart.render_canvas()
    ytick_0 = canvas.get_layer("ytick_0")
    # With y_auto_domain=True on [70.1..94.6], the lowest Y tick must be zoomed well above 0.0.
    assert float(getattr(ytick_0, "text", "0")) > 60.0
    assert canvas.get_layer("leg_pill_0") is not None
    assert canvas.get_layer("leg_pill_1") is not None
    assert canvas.get_layer("ann_bg_0") is not None
    assert canvas.get_layer("dval_0") is not None

    arr = np.asarray(canvas.render_image())
    assert int(arr[0, 0, 3]) == 0, "Expected transparent_bg=True corner alpha == 0"

    bar = BarChart(
        labels=["A", "B"],
        series={"S1": [80.0, 92.0], "S2": [76.0, 88.0]},
        y_min=60.0,
        y_max=100.0,
        direct_labels=True,
        transparent_bg=True,
    )
    bar_arr = np.asarray(bar.render_image())
    assert int(bar_arr[0, 0, 3]) == 0


def test_markdown_high_dpi_math_ordered_lists_gfm_bold_tables_and_unicode_math() -> None:
    """Verify Markdown $$math$$ >= 220 DPI (no OS-W102), ordered lists, bold tables, and R^n."""
    md = (
        "# Vector Space Analysis\n\n"
        "Consider a vector $x \\in \\mathbb{R}^n$ with norm $\\|x\\|_2 \\leq 1$.\n\n"
        "$$I(x, y) = \\frac{\\sum_i w_i C_i}{\\sum_i w_i}$$\n\n"
        "1. First ordered step with **emphasis**\n"
        "2. Second ordered step with `code`\n\n"
        "| **Metric** | `Value` |\n"
        "| --- | --- |\n"
        "| **Throughput** | `94.6%` |\n"
    )
    doc = Document.from_markdown(md, title="v2.1 Markdown QA")
    blocks = doc.pages[0].blocks

    # Check inline math normalized \mathbb{R}^n cleanly without raw 'mathbb' leakage.
    para_texts = [getattr(b, "text", "") for b in blocks if hasattr(b, "text")]
    joined = " ".join(para_texts)
    assert "\u211d\u207f" in joined
    assert "mathbb" not in joined

    # Check ordered list parsed as an ordered BulletList with 2 separate items.
    ordered_lists = [b for b in blocks if isinstance(b, BulletList) and b.ordered]
    assert len(ordered_lists) == 1
    assert list(ordered_lists[0].items) == [
        "First ordered step with emphasis",
        "Second ordered step with code",
    ]

    # Check GFM table stripped **bold** and `code` markers cleanly.
    tables = [b for b in blocks if isinstance(b, Table)]
    assert len(tables) == 1
    assert list(tables[0].headers) == ["Metric", "Value"]
    assert [list(r) for r in tables[0].rows] == [["Throughput", "94.6%"]]

    # Check preflight_audit produces ZERO OS-W102 low-DPI warnings for default $$...$$ math!
    audit = doc.preflight_audit()
    low_dpi_warnings = [w for w in audit["warnings"] if w.get("code") == "OS-W102"]
    assert low_dpi_warnings == [], f"Unexpected OS-W102 warnings: {low_dpi_warnings}"


def test_animated_html_clip_timeline_css_vars_beats_and_quantize_cache() -> None:
    """Verify native AnimatedHtmlClip drives CSS vars, beat pulses, caching, and Timeline."""
    clip = AnimatedHtmlClip(
        "<div class='w-full h-full flex items-center justify-center font-heading text-2xl' "
        "style='opacity: var(--progress); transform: scale(var(--pulse-scale));'>v2.1</div>",
        duration=2.0,
        style="MidnightPro",
        beat_times=[0.0, 0.5, 1.0, 1.5],
        css_vars_fn=lambda _t, _p, beat: {"--pulse-scale": 1.0 + 0.1 * beat},
        quantize_steps=8,
    )
    vars_t0 = clip.css_vars_at(0.0)
    assert vars_t0["--progress"] == "0.000"
    assert float(vars_t0["--beat-pulse"]) == pytest.approx(1.0)
    assert float(vars_t0["--pulse-scale"]) == pytest.approx(1.1)

    # Quantized neighboring timestamps on the same beat phase map to the identical CSS bucket.
    assert clip.css_vars_at(1.01) == clip.css_vars_at(1.02)

    tl = Timeline(width=320, height=180, fps=6, background="#0B1120", id="html_clip_tl")
    with tl.transaction("add_animated_html", validate_sync=True):
        tl.add_clip(
            "main",
            clip,
            start=0.0,
            duration=1.0,
            opacity=[Keyframe(0.0, 0.2), Keyframe(1.0, 1.0)],
            id="kinetic_1",
        )
    frame = tl.render_frame(0.5)
    assert frame.size == (320, 180)
    assert frame.mode == "RGBA"
