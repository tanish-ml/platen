"""Tests for Phase 3: Taste Cookbook (22 Visual Idioms) & plan_design() discovery engine."""

from __future__ import annotations

from openstudio import Style, plan_design
from openstudio.canvas.html_tags import expand_os_tags
from openstudio.cookbook import COOKBOOK_IDIOMS, get_idiom, list_idioms
from openstudio.core.cache import RenderCache


def test_all_cookbook_idioms_valid_within_fx_budget_and_compile_cleanly() -> None:
    """Verify >= 20 idioms exist, respect fx_energy <= 1.0, and expand all <os-*> snippets."""
    idioms = list_idioms()
    assert len(idioms) >= 20
    seen_ids: set[str] = set()
    cache = RenderCache()
    for idiom in idioms:
        assert idiom.id not in seen_ids
        seen_ids.add(idiom.id)
        assert 0.0 <= idiom.fx_energy <= 1.0
        assert idiom.finish_class in {"crisp", "soft", "organic", "brutal"}
        assert idiom.modules_used
        assert idiom.snippet.strip()
        assert get_idiom(idiom.id) == idiom

        st = Style.get(idiom.recommended_style)
        expanded = expand_os_tags(idiom.snippet, style=st, width=640, height=400, cache=cache)
        assert "<os-" not in expanded, f"Idiom {idiom.id!r} left unexpanded <os-*> tag"


def test_plan_design_diverse_vague_prompts_produce_distinct_relevant_idioms() -> None:
    """Verify plan_design() maps diverse vague prompts to distinct styles and cookbook idioms."""
    botanical = plan_design("Kyoto botanical tea & analog vinyl evening", medium="poster")
    brutalist = plan_design("Zurich concrete architecture biennale", medium="poster")
    telemetry = plan_design(
        "Deep space satellite telemetry dossier with equation and chart", medium="poster"
    )
    benchmark = plan_design("Edge AI model accuracy benchmark evaluation", medium="infographic")

    assert botanical.idioms[0].id in {"botanical_risograph", "analog_vinyl_sleeve"}
    assert brutalist.idioms[0].id in {"swiss_architectural_monolith", "brutalist_exhibition_poster"}
    assert telemetry.idioms[0].id in {"telemetry_dossier", "orbital_mission_brief"}
    assert benchmark.idioms[0].id in {"ml_evaluation_card", "minimalist_data_sheet"}

    top_ids = {
        botanical.idioms[0].id,
        brutalist.idioms[0].id,
        telemetry.idioms[0].id,
        benchmark.idioms[0].id,
    }
    assert len(top_ids) == 4, f"Expected 4 distinct top idioms, got {top_ids}"

    # Verify JSON-serializable payload structure for MCP discovery.
    payload = telemetry.to_dict()
    assert payload["medium"] == "poster"
    assert len(payload["idioms"]) == 3
    assert payload["recommended_dimensions"] == {"width": 1080, "height": 1350}
    assert "lineage" in payload["style"]
    assert payload["directive_summary"]
    assert len(COOKBOOK_IDIOMS) >= 20
