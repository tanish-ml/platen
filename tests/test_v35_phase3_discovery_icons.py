"""Phase 3 tests: tag_schema_summary(), expanded offline icon registry, and OS-W206 warnings."""

from __future__ import annotations

from openstudio import Style, icon, plan_design
from openstudio.canvas.html_tags import (
    collect_unknown_icon_warnings,
    expand_os_tags,
    format_tag_schema_markdown,
    tag_schema_summary,
)
from openstudio.packs.icons import is_known_icon, list_builtin_icons, suggest_icons


def test_tag_schema_summary_and_plan_design_guidance() -> None:
    """Verify tag_schema_summary() exposes all 7 tags, 36 motifs, and >= 35 icons."""
    summary = tag_schema_summary()
    for tag in (
        "os-icon",
        "os-motif",
        "os-boolean",
        "os-shader",
        "os-chart",
        "os-math",
        "os-image",
    ):
        assert tag in summary["registered_tags"]
        assert tag in summary["tags"]
        assert summary["tags"][tag]["attributes"]
    assert len(summary["valid_motifs"]) >= 36
    assert len(summary["valid_icons"]) >= 35

    md = format_tag_schema_markdown()
    assert "<os-chart>" in md and "Valid Motifs" in md and "Built-in Icons" in md

    plan = plan_design("editorial analytics poster", medium="poster").to_dict()
    assert "tag_guidance" in plan
    assert len(plan["tag_guidance"]["valid_motifs"]) >= 36
    assert len(plan["tag_guidance"]["valid_icons"]) >= 35


def test_expanded_offline_icons_distinct_from_sparkles_and_os_w206_unknown_warning() -> None:
    """Verify 35+ distinct offline icons render properly and unknown icons emit OS-W206."""
    icons = list_builtin_icons()
    assert len(icons) >= 35

    required = (
        "trending-down",
        "trending-up",
        "activity",
        "bar-chart-2",
        "line-chart",
        "pie-chart",
        "cpu",
        "database",
        "globe",
        "layers",
        "arrow-right",
        "arrow-up-right",
        "check-circle",
        "alert-triangle",
        "clock",
        "calendar",
        "map-pin",
        "music",
        "flame",
        "compass",
        "radio",
        "orbit",
        "terminal",
        "code",
        "award",
        "ticket",
        "coffee",
        "leaf",
        "zap",
        "shield",
        "sparkles",
        "star",
        "sun",
        "moon",
        "sliders",
        "volume-2",
        "target",
        "rocket",
    )
    sparkles_svg = icon("sparkles")
    for slug in required:
        assert is_known_icon(slug), f"Missing built-in icon {slug!r}"
        rendered = icon(slug)
        assert "<svg" in rendered
        if slug != "sparkles":
            assert rendered != sparkles_svg, f"Icon {slug!r} silently fell back to sparkles"

    # Unknown icon must emit OS-W206 with 3 close-match suggestions
    assert not is_known_icon("trending_downward_xyz")
    sugg = suggest_icons("trend-down", n=3)
    assert len(sugg) == 3
    assert "trending-down" in sugg

    bad_html = '<div><os-icon name="trend-down" size="20" /></div>'
    warnings = collect_unknown_icon_warnings(bad_html)
    assert len(warnings) == 1
    assert warnings[0]["code"] == "OS-W206"
    assert warnings[0]["slug"] == "UnknownIcon"
    assert "trending-down" in warnings[0]["suggestions"]

    expanded = expand_os_tags(bad_html, style=Style.get("MidnightPro"))
    assert 'data-os-unknown-icon="trend-down"' in expanded
