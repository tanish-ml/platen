"""Phase 2 tests: P0 HtmlBlock cache isolation, <os-chart> JSON hardening, and Y-axis clamping."""

from __future__ import annotations

import gc
import re
from pathlib import Path

import pytest

from openstudio import BarChart, Canvas, LineChart, Style, diff_visual
from openstudio.canvas.html_tags import expand_os_tags
from openstudio.charts import FacetGrid


def test_cross_canvas_same_layer_id_html_block_isolation(tmp_path: Path) -> None:
    """Two distinct Canvas instances both using id='main_html' must never collide in cache."""
    p1 = tmp_path / "canvas_1.png"
    p2 = tmp_path / "canvas_2.png"

    def render_first() -> None:
        c1 = Canvas(520, 320, background="#0B1120", id="poster_a")
        with c1.transaction("c1"):
            c1.add_html_block(
                '<div style="width:100%;height:100%;background:#0F172A;color:#38BDF8;'
                'padding:32px;font-size:44px;font-weight:800;">ALPHA DARK POSTER</div>',
                x=0,
                y=0,
                width=520,
                height=320,
                style="MidnightPro",
                id="main_html",
            )
        c1.export_png(p1)

    render_first()
    gc.collect()  # Force CPython address reuse for the next Canvas/PIL.Image allocation.

    c2 = Canvas(520, 320, background="#FFFBEB", id="poster_b")
    with c2.transaction("c2"):
        c2.add_html_block(
            '<div style="width:100%;height:100%;background:#FEF3C7;color:#92400E;'
            'padding:32px;font-size:44px;font-weight:800;">BETA WARM EDITION</div>',
            x=0,
            y=0,
            width=520,
            height=320,
            style="WarmStudio",
            id="main_html",
        )
    c2.export_png(p2)

    report = diff_visual(p1, p2)
    assert report.diff_ratio > 0.10


def test_os_chart_inner_html_json_special_chars_and_invalid_json() -> None:
    """Verify <os-chart> parses inner-HTML JSON, unescapes titles, and reports bad JSON."""
    st = Style.get("MidnightPro")
    markup = (
        '<os-chart type="line" title="R&amp;D Latency | P50 / P99" width="520" height="260" '
        'y-auto="true">'
        '{"x": ["Q1", "Q2", "Q3"], "Series A": [0.0, 12.5, 95.0],}'
        "</os-chart>"
    )
    expanded = expand_os_tags(markup, style=st, width=520, height=260)
    assert "<svg" in expanded
    assert "R&amp;D Latency | P50 / P99" in expanded
    assert ">-0.0<" not in expanded

    bad_markup = '<os-chart type="line">{not valid json}</os-chart>'
    with pytest.raises(ValueError, match="Invalid JSON in <os-chart>"):
        expand_os_tags(bad_markup, style=st, width=520, height=260)


def test_non_negative_y_axis_clamping_and_zero_formatting() -> None:
    """Verify y_auto_domain clamps lower bound >= 0.0 for non-negative data and avoids -0.0."""
    st = Style.get("MidnightPro")
    lc = LineChart.from_df(
        {"x": ["A", "B", "C"], "Primary": [0.0, 20.0, 400.0]},
        x="x",
        y=["Primary"],
        secondary_y={"Secondary": [0.0, 15.0, 250.0]},
        y_auto_domain=True,
        style=st,
        width=600,
        height=300,
    )
    svg = lc.to_svg()
    ticks = [float(m) for m in re.findall(r">(-?\d+\.\d+)</text>", svg)]
    assert ticks, "Expected numeric Y-axis ticks in SVG"
    assert min(ticks) >= 0.0, f"Unexpected negative tick on non-negative data: {ticks}"
    assert ">-0.0</text>" not in svg

    # Negative data must preserve negative lower bounds.
    neg_lc = LineChart.from_df(
        {"x": ["A", "B", "C"], "Delta": [-25.0, 0.0, 40.0]},
        x="x",
        y=["Delta"],
        y_auto_domain=True,
        style=st,
        width=600,
        height=300,
    )
    neg_ticks = [float(m) for m in re.findall(r">(-?\d+\.\d+)</text>", neg_lc.to_svg())]
    assert min(neg_ticks) < 0.0

    # Explicit clamp_zero=False opts out of zero clamping.
    unclamped = LineChart.from_df(
        {"x": ["A", "B", "C"], "V": [0.0, 50.0, 400.0]},
        x="x",
        y=["V"],
        y_auto_domain=True,
        clamp_zero=False,
        style=st,
        width=600,
        height=300,
    )
    unclamped_ticks = [float(m) for m in re.findall(r">(-?\d+\.\d+)</text>", unclamped.to_svg())]
    assert min(unclamped_ticks) < 0.0

    # FacetGrid of non-negative BarCharts must also clamp >= 0.0.
    b1 = BarChart.from_df(
        {"x": ["X", "Y"], "v": [0.0, 300.0]}, x="x", y=["v"], y_auto_domain=True, style=st
    )
    fg = FacetGrid([b1, b1], columns=2, style=st)
    fg_ticks = [float(m) for m in re.findall(r">(-?\d+\.\d+)</text>", fg.to_svg())]
    assert min(fg_ticks) >= 0.0
