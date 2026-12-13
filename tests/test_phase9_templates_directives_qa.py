"""Tests for Phase 9 dual-API templates, Design Directives precedence, and advisory VLM QA."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from openstudio import (
    Canvas,
    DirectiveEngine,
    Document,
    EventFlyer,
    ExecutiveBrief,
    LaunchPoster,
    ManimExplainerVideo,
    MetricInfographic,
    ProductTeaserMotion,
    Style,
    TechnicalSpecSheet,
    TelemetryHeroBanner,
    Timeline,
    get_template_code,
    list_templates,
    verify_visual,
)


def test_all_8_templates_build_and_expose_source_code() -> None:
    """Verify all 8 templates support .build(style=...) and .source_code() with remixed styles."""
    assert len(list_templates()) == 8
    remixed = Style.get("Synthwave").remix(palette="CyberNeon", name="TemplateRemix")

    for canvas_tpl in (LaunchPoster, TelemetryHeroBanner, MetricInfographic, EventFlyer):
        art = canvas_tpl.build(style=remixed)
        assert isinstance(art, Canvas)
        assert art.render_image().mode == "RGBA"
        code = get_template_code(canvas_tpl.name, style="MidnightPro")
        assert canvas_tpl.name in code

    for doc_tpl in (ExecutiveBrief, TechnicalSpecSheet):
        doc = doc_tpl.build(style="MidnightPro")
        assert isinstance(doc, Document)
        assert doc.render_pdf_bytes().startswith(b"%PDF-")
        assert doc_tpl.name in doc_tpl.source_code()

    for tl_tpl in (ProductTeaserMotion, ManimExplainerVideo):
        tl = tl_tpl.build(style="MidnightPro")
        assert isinstance(tl, Timeline)
        assert tl.render_frame(0.0).mode == "RGBA"
        assert tl_tpl.name in tl_tpl.source_code()


def test_design_directives_strict_precedence_hierarchy(tmp_path: Path) -> None:
    """Verify User Prompt > User Custom Directive > Built-in Default precedence."""
    engine = DirectiveEngine(custom_dir=tmp_path / "custom_directives")
    assert {"poster", "report_pdf", "infographic", "motion_video", "slide_deck"} <= set(
        engine.list_task_types()
    )

    # 1. Built-in default when no custom directive exists.
    default_brief = engine.get_design_brief("poster")
    assert default_brief.source == "builtin_default"
    assert len(default_brief.rules) >= 3

    # 2. Custom user directive overrides built-in default.
    engine.save_custom_directive(
        "poster",
        "# Brand Poster\n- Brand Accent: Always use crimson #DC2626 for primary CTA.\n",
    )
    custom_brief = engine.get_design_brief("poster")
    assert custom_brief.source == "user_custom"
    assert "crimson #DC2626" in custom_brief.content

    # 3. User prompt override takes top precedence over custom directive.
    prompt_brief = engine.get_design_brief(
        "poster", user_overrides={"accent": "Use emerald #10B981 per user prompt"}
    )
    assert prompt_brief.source == "user_prompt+user_custom"
    assert prompt_brief.rules[0].startswith("User Prompt Override (accent):")

    # 4. Deleting custom directive reverts cleanly to built-in default.
    assert engine.delete_custom_directive("poster") is True
    assert engine.get_design_brief("poster").source == "builtin_default"


def test_advisory_verify_visual_offline_skip_and_one_pass_cap() -> None:
    """Verify verify_visual() skips cleanly offline, runs custom critic, and caps at 1 pass."""
    poster = LaunchPoster.build(style="MidnightPro")

    # Offline skip when no VLM endpoint/key is configured.
    offline_rep = verify_visual(poster, endpoint_url="", api_key="")
    assert offline_rep.status == "skipped_offline"
    assert offline_rep.max_refinements == 1
    assert offline_rep.score > 0

    # Custom critic_fn executes pass 1 and returns structured rubric fields.
    def _mock_critic(img: Image.Image) -> dict[str, object]:
        assert img.mode == "RGBA"
        return {
            "hierarchy": 0.94,
            "alignment": 0.96,
            "whitespace": 0.88,
            "contrast": 0.99,
            "score": 94,
            "suggestions": ["Increase CTA bottom margin by 8px."],
        }

    pass1 = verify_visual(poster, critic_fn=_mock_critic, max_refinements=5, refinement_pass=0)
    assert pass1.status == "reviewed"
    assert pass1.refinement_pass == 1
    assert pass1.max_refinements == 1  # hard-capped at 1
    assert pass1.score == 94

    # Pass 2 is strictly capped without calling critic_fn again.
    called = False

    def _should_not_run(_img: Image.Image) -> dict[str, object]:
        nonlocal called
        called = True
        return {}

    pass2 = verify_visual(poster, critic_fn=_should_not_run, refinement_pass=1)
    assert pass2.status == "capped"
    assert called is False
