"""Phase 9 tests: Scene.from_spec() 2.0 (17 blocks, genre frames, and Spec-to-Typst PDF bridge)."""

from __future__ import annotations

from pathlib import Path

from openstudio import Scene
from openstudio.blocks import BLOCK_REGISTRY


def test_scene_from_spec_v2_17_blocks_and_typst_document_bridge(tmp_path: Path) -> None:
    """Verify all 17 blocks register, compile to Canvas, and export byte-identical Typst PDF."""
    assert len(BLOCK_REGISTRY) >= 17
    for name in (
        "AsymmetricGrid",
        "HeroIllustrationBlock",
        "ChartPanel",
        "DraftingFrame",
        "DoubleBorderFrame",
    ):
        assert name in BLOCK_REGISTRY

    spec = {
        "style": "MidnightPro",
        "width": 900,
        "height": 1125,
        "id": "spec_v2_demo",
        "blocks": [
            {"type": "DraftingFrame", "title_block": "OPENSTUDIO V3.5", "code": "ISO-09"},
            {
                "type": "SplitHero",
                "eyebrow": "SPEC 2.0",
                "headline": "Unified Poster & PDF Brief",
                "subtitle": "One JSON spec compiling to responsive Canvas and Typst PDF.",
            },
            {
                "type": "AsymmetricGrid",
                "left_html": "<p>Left golden column</p>",
                "right_html": "<p>Right column</p>",
                "ratio": "1.618fr 1fr",
            },
            {
                "type": "HeroIllustrationBlock",
                "kind": "orbital_trajectory",
                "caption": "Orbital insertion schematic",
                "coord_tag": "FIG 1.0",
                "scale_bar": "1:500",
                "width": 380,
                "height": 260,
            },
            {
                "type": "ChartPanel",
                "chart_type": "line",
                "eyebrow": "TELEMETRY",
                "title": "Latency Drop",
                "finding": "8.5x parallel test speedup",
                "source": "Source: OpenStudio CI",
                "data": {"x": ["v1", "v2", "v3.5"], "ms": [477.0, 95.0, 43.2]},
                "width": 620,
                "height": 260,
            },
            {"type": "DoubleBorderFrame", "label": "ARCHIVAL EDITION"},
        ],
    }

    scene = Scene.from_spec(spec)
    canvas = scene.render_canvas()
    assert canvas.render_image().size == (900, 1125)

    doc1 = scene.to_document(size="A4", title="Unified Brief")
    doc2 = scene.to_document(size="A4", title="Unified Brief")
    pdf1 = doc1.export_pdf(tmp_path / "brief1.pdf", backend="typst").read_bytes()
    pdf2 = doc2.export_pdf(tmp_path / "brief2.pdf", backend="typst").read_bytes()
    assert pdf1.startswith(b"%PDF-")
    assert pdf1 == pdf2


def test_drafting_frame_safe_area_prevents_metric_row_and_header_overlap() -> None:
    """Verify DraftingFrame chrome never overlaps top EditorialMasthead or bottom MetricRow."""
    from openstudio.compiler.ast import SpatialAST
    from openstudio.compiler.diagnostics import analyze_spatial_ast

    spec = {
        "style": "MidnightPro",
        "width": 900,
        "height": 1125,
        "id": "drafting_safe_area_test",
        "blocks": [
            {
                "type": "DraftingFrame",
                "title_block": "OPENSTUDIO V3.5-RC",
                "code": "ASTRO-01",
                "scale": "1:1",
            },
            {
                "type": "EditorialMasthead",
                "eyebrow": "RELATIVITY PLATE 01",
                "title": "Event Horizon Lensing",
                "subtitle": "Parametric pure-SVG hero illustration inside DraftingFrame.",
            },
            {
                "type": "HeroIllustrationBlock",
                "kind": "black_hole_lensing",
                "caption": "Photon sphere lensing ring",
                "coord_tag": "FIG 1.1",
                "scale_bar": "1:1000",
                "width": 460,
                "height": 340,
            },
            {
                "type": "MetricRow",
                "metrics": [
                    ("ILLUSTRATIONS", "22", "Pure SVG"),
                    ("DISPLAY FONTS", "6", "Bundled OFL"),
                    ("BENCHMARK", "56/56", "PASS"),
                ],
            },
        ],
    }
    scene = Scene.from_spec(spec)
    html_block = scene.to_html_block()
    ast = SpatialAST.from_html_block(html_block)
    overlaps = [d for d in analyze_spatial_ast(ast) if d.code == "OS-E002"]
    assert not overlaps, f"Unexpected OS-E002 overlaps with DraftingFrame: {overlaps}"

    title_nodes = [n for n in ast.nodes if "ASTRO-01" in (n.text or "")]
    metric_nodes = [n for n in ast.nodes if "56/56" in (n.text or "")]
    coord_nodes = [n for n in ast.nodes if (n.text or "").strip() == "A1"]
    eyebrow_nodes = [n for n in ast.nodes if "RELATIVITY PLATE 01" in (n.text or "")]

    assert title_nodes and metric_nodes and coord_nodes and eyebrow_nodes
    assert metric_nodes[0].bounds.bottom <= title_nodes[0].bounds.y, (
        f"MetricRow bottom ({metric_nodes[0].bounds.bottom}) overlaps "
        f"DraftingFrame title block top ({title_nodes[0].bounds.y})"
    )
    assert coord_nodes[0].bounds.bottom <= eyebrow_nodes[0].bounds.y, (
        f"DraftingFrame coords bottom ({coord_nodes[0].bounds.bottom}) overlaps "
        f"eyebrow top ({eyebrow_nodes[0].bounds.y})"
    )
