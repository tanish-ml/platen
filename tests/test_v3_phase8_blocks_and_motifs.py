"""Tests for Phase 8: 12 Semantic Layout Blocks, Scene.from_spec(), and 36 Parametric Motifs."""

from __future__ import annotations

import json

from openstudio import GOLDEN_API, Scene, Style
from openstudio.blocks import (
    BLOCK_REGISTRY,
    BentoGrid,
    CalloutBanner,
    ComparisonTable,
    EditorialMasthead,
    EquationCard,
    FooterBar,
    GalleryStrip,
    MetricRow,
    QuotePanel,
    SpecGrid,
    SplitHero,
    TimelineStrip,
)
from openstudio.canvas.html_tags import expand_os_tags
from openstudio.motifs import list_motifs, render_parametric_motif


def test_all_36_parametric_motifs_render_deterministic_svg_via_os_motif() -> None:
    """Verify >= 35 offline parametric motifs render harmonized deterministic SVG via <os-motif>."""
    motifs = list_motifs()
    assert len(motifs) >= 35
    style = Style.get("MidnightPro")
    for slug in motifs:
        svg_a = render_parametric_motif(slug, width=160, height=160, style=style, seed=7)
        svg_b = render_parametric_motif(slug, width=160, height=160, style=style, seed=7)
        assert svg_a is not None
        assert svg_a == svg_b
        assert "<svg" in svg_a and "</svg>" in svg_a

    # Verify integration directly through Phase 2's <os-motif> TagRenderer.
    expanded = expand_os_tags(
        '<os-motif kind="isometric_grid" width="180" height="180" opacity="0.4" />',
        style=style,
        cache=None,
    )
    assert "<svg" in expanded
    assert "<os-motif" not in expanded


def test_all_12_semantic_blocks_render_across_portrait_and_landscape() -> None:
    """Verify all 12 token-locked semantic blocks exist and produce valid responsive HTML."""
    assert len(BLOCK_REGISTRY) == 12
    instances = [
        EditorialMasthead(
            "Masthead Title", eyebrow="VOL 01", subtitle="Subcopy", meta_right="2026"
        ),
        SplitHero("Split Hero", subtitle="Copy", eyebrow="HERO", cta="Explore"),
        BentoGrid(cards=({"kicker": "A", "title": "Card A", "body": "Body A"},)),
        MetricRow(metrics=(("Latency", "3.5 ms", "-94%"), ("Tests", "250+", "PASS"))),
        ComparisonTable(headers=("Engine", "Status"), rows=(("typst-py", "OK"),)),
        EquationCard(tex=r"E = mc^2", label="RELATIVITY"),
        TimelineStrip(steps=(("01", "Plan"), ("02", "Compile"), ("03", "Heal"))),
        CalloutBanner(title="Heads Up", body="Zero host TeX needed."),
        SpecGrid(specs=(("Core", "5.4 MB"), ("Fonts", "Bundled"))),
        GalleryStrip(items=({"motif": "swiss_cross", "label": "Cross"},)),
        QuotePanel(quote="Determinism beats guesswork.", attribution="OpenStudio"),
        FooterBar(left="OPENSTUDIO", center="v3.0-beta", right="2026"),
    ]
    for blk in instances:
        h_port = blk.to_html(landscape=False)
        h_land = blk.to_html(landscape=True)
        assert h_port.strip() and h_land.strip()


def test_scene_from_spec_dict_json_and_reformat_and_golden_api() -> None:
    """Verify Scene is in GOLDEN_API (<= 20 symbols) and compiles from dict/JSON + reformat()."""
    assert "Scene" in GOLDEN_API
    assert len(GOLDEN_API) <= 20

    spec = {
        "id": "spec_demo",
        "style": "MidnightPro",
        "aspect": "4:5",
        "motif": {"kind": "ecliptic_tracks", "opacity": 0.25},
        "shader": {"kind": "grain", "opacity": 0.14},
        "blocks": [
            {
                "type": "EditorialMasthead",
                "eyebrow": "SPEC-DRIVEN DESIGN",
                "title": "Autonomous Telemetry",
                "subtitle": "Compiled from 40 lines of structured JSON.",
                "meta_right": "v3.0-beta",
            },
            {
                "type": "MetricRow",
                "metrics": [
                    ["Warm Paint", "3.5 ms", "PASS"],
                    ["Motifs", "36 SVG", "OFFLINE"],
                ],
            },
            {
                "type": "EquationCard",
                "label": "VIS-VIVA",
                "tex": r"v^2 = GM\left(\frac{2}{r} - \frac{1}{a}\right)",
            },
            {"type": "FooterBar", "left": "OPENSTUDIO", "right": "SCENE.FROM_SPEC"},
        ],
    }

    scene_from_dict = Scene.from_spec(spec)
    scene_from_json = Scene.from_spec(json.dumps(spec))
    assert len(scene_from_dict.blocks) == 4
    assert len(scene_from_json.blocks) == 4

    c = scene_from_dict.render_canvas()
    assert (c.width, c.height) == (1080, 1350)

    bundle = scene_from_dict.reformat(targets=("1:1", "16:9"))
    assert (bundle["1:1"].width, bundle["1:1"].height) == (1080, 1080)
    assert (bundle["16:9"].width, bundle["16:9"].height) == (1920, 1080)
