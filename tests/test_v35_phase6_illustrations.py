"""Phase 6 tests: 22+ parametric SVG hero illustrations and <os-illustration> TagRenderer."""

from __future__ import annotations

from openstudio import Style, plan_design
from openstudio.canvas.html_tags import expand_os_tags, tag_schema_summary
from openstudio.core.cache import RenderCache
from openstudio.illustrations import (
    is_known_illustration,
    list_illustrations,
    render_illustration_svg,
    suggest_illustrations,
)


def test_all_22_hero_illustrations_render_deterministically_across_dark_and_light_styles() -> None:
    """Verify >= 22 hero illustrations render deterministic SVGs across dark & light Styles."""
    kinds = list_illustrations()
    assert len(kinds) >= 22

    dark = Style.get("MidnightPro")
    light = Style.get("SwissEditorial")
    for kind in kinds:
        assert is_known_illustration(kind)
        svg_dark_1 = render_illustration_svg(kind, width=480, height=360, style=dark, seed=42)
        svg_dark_2 = render_illustration_svg(kind, width=480, height=360, style=dark, seed=42)
        svg_light = render_illustration_svg(kind, width=480, height=360, style=light, seed=42)
        assert svg_dark_1 is not None and svg_dark_1.startswith("<svg")
        assert svg_dark_1 == svg_dark_2
        assert svg_light is not None and svg_light != svg_dark_1


def test_os_illustration_tag_expansion_cache_schema_and_unknown_diagnostic() -> None:
    """Verify <os-illustration> expands via RenderCache, appears in schema, and flags unknowns."""
    st = Style.get("MidnightPro")
    cache = RenderCache(max_entries=32)
    markup = '<os-illustration kind="black_hole_lensing" width="420" height="320" detail="high" />'
    out1 = expand_os_tags(markup, style=st, width=420, height=320, cache=cache)
    out2 = expand_os_tags(markup, style=st, width=420, height=320, cache=cache)
    assert out1 == out2
    assert "<svg" in out1 and 'data-os-illustration-kind="black_hole_lensing"' in out1
    assert cache.stats()["hits"] >= 1

    summary = tag_schema_summary()
    assert "os-illustration" in summary["registered_tags"]
    assert len(summary["valid_illustrations"]) >= 22
    plan = plan_design("deep space black hole poster", medium="poster").to_dict()
    assert len(plan["tag_guidance"]["valid_illustrations"]) >= 22

    # Unknown illustration falls back safely and flags data-os-unknown-illustration
    assert not is_known_illustration("warp_drive_xyz")
    assert len(suggest_illustrations("black_hole")) == 3
    bad_out = expand_os_tags('<os-illustration kind="warp_drive_xyz" />', style=st)
    assert 'data-os-unknown-illustration="warp_drive_xyz"' in bad_out
