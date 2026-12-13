"""Tests for Step 0 (v3.0-beta QA fixes) & Phase 9 (Vector SVG Charts & FacetGrid)."""

from __future__ import annotations

import pypdfium2 as pdfium

from openstudio import (
    AreaChart,
    BarChart,
    ConfusionMatrix,
    DonutChart,
    LineChart,
    Style,
)
from openstudio.canvas.html_tags import expand_os_tags
from openstudio.charts import (
    FacetGrid,
    FeatureImportance,
    FlowDiagram,
    ResidualPlot,
    RocCurve,
    Sparkline,
    dodge_label_positions,
)
from openstudio.charts.svg import compute_header_and_legend_layout
from openstudio.document.typst_backend import compile_markdown_pdf


def test_beta_qa_fixes_typst_alerts_no_duplicate_figure_and_wrapped_code() -> None:
    """Verify all 3 Typst beta QA fixes: GitHub alerts, single Figure N:, wrapped table code."""
    chart = LineChart(
        labels=["A", "B", "C"],
        series={"Pass": [80.0, 90.0, 99.6], "Clean": [75.0, 88.0, 97.2]},
        title="Very Long OpenStudio Autonomous Benchmark Trajectory Title",
        style="SwissEditorial",
        y_auto_domain=True,
        show_legend=True,
        direct_labels=True,
    )
    md = (
        "# QA Regression Check\n\n"
        "> [!NOTE] Clean callout without raw bracket marker.\n\n"
        "| **Subsystem** | **Call** |\n"
        "| --- | --- |\n"
        "| **Healer** | `canvas.auto_fix(max_passes=3)` |\n\n"
        "![Figure 1: Vector SVG trajectory chart.](embed:c1)\n"
    )
    pdf_bytes = compile_markdown_pdf(md, title="QA", embeds={"c1": chart})
    assert pdf_bytes.startswith(b"%PDF-")

    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        txt = doc[0].get_textpage().get_text_range()
        assert "[!NOTE]" not in txt
        assert "Note" in txt
        assert "Figure 1: Figure 1:" not in txt
        assert "Vector SVG trajectory chart." in txt
    finally:
        doc.close()


def test_title_vs_legend_auto_stacking_and_label_dodging() -> None:
    """Verify long chart titles auto-stack legends below and close labels dodge cleanly."""
    pad_t, legend_y, stacked = compute_header_and_legend_layout(
        width=640,
        pad_l=70.0,
        pad_r=28.0,
        title="OpenStudio Autonomous Benchmark Trajectory",
        series_names=["Pass Rate (%)", "Turn-1 Clean (%)"],
        show_legend=True,
    )
    assert stacked is True
    assert legend_y >= 44.0
    assert pad_t >= 84.0

    # Closely spaced endpoints (100.0 and 103.0) must separate by >= 16px.
    dodged = dodge_label_positions([100.0, 103.0], min_gap=16.0, y_min=20.0, y_max=300.0)
    assert abs(dodged[1] - dodged[0]) >= 15.9


def test_all_10_charts_emit_svg_with_bands_dual_y_facet_grid_and_os_chart() -> None:
    """Verify all 10 chart classes emit SVG, plus fill_between, secondary_y, FacetGrid, os-chart."""
    st = Style.get("MidnightPro")
    line = LineChart(
        labels=["E1", "E2", "E3", "E4"],
        series={"Accuracy": [80.0, 86.0, 92.0, 95.4]},
        title="Accuracy + Band + Dual Y",
        style=st,
        y_auto_domain=True,
        direct_labels=True,
        band_low=[77.0, 83.0, 89.5, 93.0],
        band_high=[83.0, 89.0, 94.5, 97.8],
        secondary_y={"Latency (ms)": [42.0, 38.0, 31.0, 24.0]},
        annotations=[{"x": "E4", "y": 95.4, "text": "Peak 95.4"}],
    )
    charts = [
        line,
        BarChart(labels=["A", "B"], series={"S1": [10.0, 20.0]}, style=st),
        AreaChart(labels=["A", "B", "C"], series={"S1": [10.0, 25.0, 18.0]}, style=st),
        DonutChart(labels=["Core", "Edge"], values=[60.0, 40.0], style=st),
        Sparkline(values=[1.0, 3.0, 2.0, 5.0], style=st),
        FlowDiagram(nodes=["Plan", "Compile", "Heal"], style=st),
        ConfusionMatrix(y_true=[0, 0, 1, 1], y_pred=[0, 1, 0, 1], style=st),
        FeatureImportance(feature_names=["A", "B"], importances=[0.7, 0.3], style=st),
        RocCurve(y_true=[0, 0, 1, 1], y_scores=[0.1, 0.4, 0.6, 0.9], style=st),
        ResidualPlot(y_true=[1.0, 2.0, 3.0], y_pred=[1.1, 1.9, 3.2], style=st),
    ]
    for ch in charts:
        svg = ch.to_svg()
        assert "<svg" in svg and "</svg>" in svg

    # Verify fill_between polygon & secondary Y dashed polyline appear in LineChart SVG.
    line_svg = line.to_svg()
    assert "<polygon" in line_svg
    assert 'stroke-dasharray="6 4"' in line_svg

    # Verify FacetGrid tiles synchronized subplots into a single vector SVG.
    fg = FacetGrid(
        charts=[
            LineChart(
                labels=["1", "2", "3"],
                series={"A": [70.0, 80.0, 90.0]},
                width=360,
                height=220,
                style=st,
            ),
            BarChart(
                labels=["1", "2", "3"],
                series={"B": [65.0, 75.0, 85.0]},
                width=360,
                height=220,
                style=st,
            ),
        ],
        columns=2,
        title="Small Multiples",
        share_y=True,
        style=st,
    )
    fg_svg = fg.to_svg()
    assert fg_svg.count("<svg") >= 3

    # Verify <os-chart> emits inline <svg> directly through TagRenderer.
    expanded = expand_os_tags(
        '<os-chart type="line" width="420" height="220" />', style=st, cache=None
    )
    assert "<svg" in expanded
    assert 'data-chart-type="line"' in expanded
