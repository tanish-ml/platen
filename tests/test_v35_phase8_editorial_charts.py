"""Phase 8 tests: editorial charts (hlines/vlines/vspans, unit formats, SlopeChart, Heatmap)."""

from __future__ import annotations

from pathlib import Path

from openstudio import Document, LineChart, Style
from openstudio.canvas.html_tags import expand_os_tags
from openstudio.charts import Heatmap, SlopeChart


def test_hlines_vlines_vspans_and_unit_formatting_in_svg() -> None:
    """Verify reference lines, shaded event spans, and unit format templates render in SVG."""
    st = Style.get("SwissEditorial")
    lc = LineChart.from_df(
        {"x": ["2020", "2022", "2024", "2026"], "Cost": [180.0, 138.0, 96.0, 72.0]},
        x="x",
        y=["Cost"],
        secondary_y={"GWh": [120.0, 340.0, 780.0, 1450.0]},
        title="Battery Pack Cost Parity",
        y_auto_domain=True,
        y_format="${v:.0f}",
        secondary_y_format="{v:.0f} GWh",
        hlines=[{"y": 100.0, "label": "$100/kWh Parity Threshold"}],
        vlines=[{"x": "2024", "label": "Parity Crossed"}],
        vspans=[{"x0": "2022", "x1": "2024", "label": "Scale-Up Phase"}],
        direct_labels=True,
        style=st,
        width=760,
        height=380,
    )
    svg = lc.to_svg()
    assert "$100/kWh Parity Threshold" in svg
    assert "Parity Crossed" in svg
    assert "Scale-Up Phase" in svg
    assert "$72" in svg
    assert "GWh" in svg


def test_slope_chart_and_heatmap_svg_os_chart_and_typst_pdf(tmp_path: Path) -> None:
    """Verify SlopeChart & Heatmap emit vector SVG, work in <os-chart>, and embed in Typst PDF."""
    st = Style.get("MidnightPro")
    slope = SlopeChart(
        labels=["Core", "Edge", "Mobile"],
        left_values=[48.0, 62.0, 35.0],
        right_values=[92.0, 88.0, 79.0],
        left_title="2024",
        right_title="2026",
        title="Pass Rate Lift",
        highlight=["Core", "Mobile"],
        value_format="{v:.0f}%",
        style=st,
    )
    slope_svg = slope.to_svg()
    assert "<svg" in slope_svg and "92%" in slope_svg and "Pass Rate Lift" in slope_svg

    hm = Heatmap(
        matrix=[[0.95, 0.42, 0.18], [0.31, 0.89, 0.55], [0.12, 0.64, 0.98]],
        x_labels=["M1", "M2", "M3"],
        y_labels=["Poster", "PDF", "Video"],
        title="Reliability Correlation",
        value_format="{v:.2f}",
        style=st,
    )
    hm_svg = hm.to_svg()
    assert "<svg" in hm_svg and "0.98" in hm_svg and "Reliability Correlation" in hm_svg

    # Inline <os-chart type="slope"> and <os-chart type="heatmap">
    out_s = expand_os_tags(
        '<os-chart type="slope" title="Lift">'
        '{"labels":["A","B"],"left":[20,40],"right":[80,60]}</os-chart>',
        style=st,
    )
    out_h = expand_os_tags(
        '<os-chart type="heatmap" title="Matrix">'
        '{"matrix":[[1,2],[3,4]],"x_labels":["X","Y"],"y_labels":["R1","R2"]}</os-chart>',
        style=st,
    )
    assert "<svg" in out_s and "<svg" in out_h

    # Embed directly into Typst PDF (native vector SVG)
    doc = Document.from_markdown("# Editorial Charts\n", style="SwissEditorial")
    with doc.transaction("embeds"):
        doc.add_canvas_embed(slope, width=420.0, caption="Figure 1: SlopeChart vector embed.")
        doc.add_canvas_embed(hm, width=420.0, caption="Figure 2: Heatmap vector embed.")
    pdf = doc.export_pdf(tmp_path / "editorial.pdf", backend="typst")
    assert pdf.read_bytes().startswith(b"%PDF-")
