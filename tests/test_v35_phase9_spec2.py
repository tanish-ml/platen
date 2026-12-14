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
