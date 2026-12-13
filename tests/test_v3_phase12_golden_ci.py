"""Phase 12 tests: deterministic golden visual baselines via diff_visual() and CI readiness."""

from __future__ import annotations

from pathlib import Path

from openstudio import Canvas, Document, LineChart, Style, diff_visual
from openstudio.blocks import Scene
from openstudio.charts import FacetGrid
from openstudio.motifs import render_parametric_motif


def test_golden_visual_determinism_svg_charts_and_motifs() -> None:
    """Verify identical SVG charts, FacetGrid, and motifs render byte/pixel-identically."""
    style = Style.get("MidnightPro")
    c1 = LineChart.from_df(
        {"x": ["Q1", "Q2", "Q3", "Q4"], "v": [82.0, 88.5, 93.0, 97.4]},
        x="x",
        y=["v"],
        title="Golden Latency Trajectory",
        band_low=[80.0, 86.0, 91.0, 95.5],
        band_high=[84.0, 91.0, 95.0, 99.0],
        style=style,
        width=640,
        height=320,
    )
    c2 = LineChart.from_df(
        {"x": ["Q1", "Q2", "Q3", "Q4"], "v": [82.0, 88.5, 93.0, 97.4]},
        x="x",
        y=["v"],
        title="Golden Latency Trajectory",
        band_low=[80.0, 86.0, 91.0, 95.5],
        band_high=[84.0, 91.0, 95.0, 99.0],
        style=style,
        width=640,
        height=320,
    )
    assert c1.to_svg() == c2.to_svg()
    report = diff_visual(c1.render_canvas(), c2.render_canvas())
    assert report.passed is True
    assert report.diff_ratio == 0.0

    fg1 = FacetGrid([c1, c2], columns=2, title="Golden Facet", style=style)
    fg2 = FacetGrid([c1, c2], columns=2, title="Golden Facet", style=style)
    assert fg1.to_svg() == fg2.to_svg()

    m1 = render_parametric_motif("orbital_rings", width=400, height=300, seed=42, style=style)
    m2 = render_parametric_motif("orbital_rings", width=400, height=300, seed=42, style=style)
    assert m1 == m2


def test_golden_typst_pdf_and_scene_spec_determinism(tmp_path: Path) -> None:
    """Verify Typst PDF bytes and Scene.from_spec() renders are deterministic across runs."""
    md = (
        "# Golden Spec\n\n"
        "> [!NOTE] Deterministic Typst + MiTeX check.\n\n"
        "$$\\int_0^1 x^2 \\, dx = \\frac{1}{3}$$\n"
    )
    doc1 = Document.from_markdown(md, style="SwissEditorial")
    doc2 = Document.from_markdown(md, style="SwissEditorial")
    pdf1 = doc1.export_pdf(tmp_path / "g1.pdf", backend="typst").read_bytes()
    pdf2 = doc2.export_pdf(tmp_path / "g2.pdf", backend="typst").read_bytes()
    assert pdf1 == pdf2

    spec = {
        "style": "MidnightPro",
        "width": 800,
        "height": 600,
        "blocks": [
            {"type": "SplitHero", "headline": "Deterministic Scene", "eyebrow": "V3.0-RC"},
            {"type": "MetricRow", "metrics": [("Pass", "100%", "CI")]},
        ],
    }
    s1 = Scene.from_spec(spec).render_canvas()
    s2 = Scene.from_spec(spec).render_canvas()
    assert isinstance(s1, Canvas) and isinstance(s2, Canvas)
    assert diff_visual(s1, s2).passed is True
