"""Tests for Phase 10: Choreographed Motion Engine (spring, stagger, reveals, wipes, MP4)."""

from __future__ import annotations

from pathlib import Path

import pytest

from openstudio import AnimatedHtmlClip, Timeline
from openstudio.advanced import AnimatedChartClip, AudioClip, detect_beats
from openstudio.motion import (
    beat_locked_end_card,
    card_slide,
    compose_motion_vars,
    cubic_bezier,
    ease_out_expo,
    overshoot,
    reveal_lines,
    spring,
    stagger_children,
    wipe_transition,
)


def test_spring_cubic_bezier_and_named_easings_convergence() -> None:
    """Verify spring and cubic_bezier hit exact boundaries and remain deterministic."""
    assert spring(0.0) == 0.0
    assert spring(1.0) == 1.0
    mid = spring(0.35, stiffness=180.0, damping=18.0)
    assert mid == spring(0.35, stiffness=180.0, damping=18.0)
    assert 0.5 < mid < 1.35  # underdamped spring settles rapidly with natural overshoot

    assert cubic_bezier(0.0, 0.16, 1.0, 0.3, 1.0) == 0.0
    assert cubic_bezier(1.0, 0.16, 1.0, 0.3, 1.0) == 1.0
    assert 0.0 < ease_out_expo(0.5) < 1.0
    assert overshoot(0.6) > 1.0


def test_choreography_stagger_reveals_wipes_and_beat_locked_end_card() -> None:
    """Verify stagger_children, reveal_lines, wipe_transition, card_slide, and end-card snap."""
    v0 = stagger_children(0.05, 3, delay=0.10, duration=0.40)
    v1 = stagger_children(0.35, 3, delay=0.10, duration=0.40)
    assert float(v0["--item-0-opacity"]) > float(v0["--item-2-opacity"])
    assert float(v1["--item-2-opacity"]) > float(v0["--item-2-opacity"])

    lines = reveal_lines(0.20, 2, delay=0.08, duration=0.35)
    assert "--line-0-y" in lines and "--line-1-y" in lines

    assert wipe_transition(0.0, direction="left") == "inset(0% 100.00% 0% 0%)"
    assert wipe_transition(1.0, direction="left") == "inset(0% 0.00% 0% 0%)"
    assert "inset(50.00%" in wipe_transition(0.5, direction="up")

    merged = compose_motion_vars(v1, card_slide(0.25))
    assert "--slide-x" in merged and "--item-0-y" in merged

    start, dur = beat_locked_end_card([0.0, 0.5, 1.0, 1.5, 2.0], min_start=1.4, total_duration=2.5)
    assert start == pytest.approx(1.5)
    assert dur == pytest.approx(1.0)


@pytest.mark.slow
def test_choreographed_timeline_with_animated_chart_and_audio_exports_mp4(tmp_path: Path) -> None:
    """Verify choreographed AnimatedHtmlClip + AnimatedChartClip + audio exports clean H.264 MP4."""
    pulse = AudioClip.pulse(bpm=120.0, duration=1.2, gain_db=-10.0)
    beats = detect_beats(pulse)
    assert len(beats) >= 2

    hero = AnimatedHtmlClip(
        (
            "<div class='w-full h-full flex flex-col justify-center p-4 bg-primary'>"
            "<div style='overflow:hidden;'><div class='font-heading text-xl' "
            "style='transform:translateY(var(--line-0-y));opacity:var(--line-0-opacity);'>"
            "Choreographed Launch</div></div>"
            "<div class='grid grid-cols-2 gap-3 mt-2'>"
            "<div class='p-3 rounded-xl bg-surface' "
            "style='opacity:var(--item-0-opacity);transform:translateY(var(--item-0-y));'>A</div>"
            "<div class='p-3 rounded-xl bg-surface' "
            "style='opacity:var(--item-1-opacity);transform:translateY(var(--item-1-y));'>B</div>"
            "</div></div>"
        ),
        duration=0.6,
        style="MidnightPro",
        beat_times=beats,
        css_vars_fn=lambda t, _p, _b: compose_motion_vars(
            reveal_lines(t, 1), stagger_children(t, 2, delay=0.1)
        ),
        quantize_steps=3,
    )
    chart_clip = AnimatedChartClip(
        kind="bar",
        labels=["Q1", "Q2", "Q3"],
        series={"Rev": [40.0, 75.0, 96.0]},
        duration=0.6,
    )

    tl = Timeline(width=480, height=270, fps=6, background="#0B1120", id="motion_v3")
    with tl.transaction("build_reel", validate_sync=True):
        tl.add_clip("main", hero, start=0.0, duration=0.6, id="hero_clip")
        tl.add_clip("main", chart_clip, start=0.6, duration=0.6, id="chart_clip")
        tl.add_audio_clip(pulse)

    out_mp4 = tl.export_mp4(tmp_path / "choreographed_test.mp4")
    assert out_mp4.is_file()
    assert out_mp4.stat().st_size > 1500


def test_staggered_animated_html_clip_frames_visibly_differ_across_time() -> None:
    """Assert t=0.15, t=0.75, and t=1.60 produce distinct frames (catches frozen choreography)."""
    from openstudio import diff_visual

    clip = AnimatedHtmlClip(
        (
            "<div style='width:640px;height:360px;padding:32px;background:#0B1120;"
            "color:#F8FAFC;box-sizing:border-box;'>"
            "<div style='font-size:36px;font-weight:800;opacity:var(--line-0-opacity);"
            "transform:translateY(var(--line-0-y));'>Kinetic Title</div>"
            "<div style='display:grid;grid-template-columns:repeat(3,1fr);gap:16px;"
            "margin-top:24px;'>"
            "<div style='background:#38BDF8;height:120px;border-radius:12px;"
            "opacity:var(--item-0-opacity);transform:translateY(var(--item-0-y));'>1</div>"
            "<div style='background:#34D399;height:120px;border-radius:12px;"
            "opacity:var(--item-1-opacity);transform:translateY(var(--item-1-y));'>2</div>"
            "<div style='background:#A78BFA;height:120px;border-radius:12px;"
            "opacity:var(--item-2-opacity);transform:translateY(var(--item-2-y));'>3</div>"
            "</div></div>"
        ),
        duration=2.2,
        style="MidnightPro",
        css_vars_fn=lambda t, _p, _b: compose_motion_vars(
            reveal_lines(t, 1, start=0.05, duration=0.55),
            stagger_children(t, 3, start=0.45, delay=0.25, duration=0.55, y_offset=48.0),
        ),
        quantize_steps=20,
    )
    f_early = clip.render_at(0.15, 640, 360)
    f_mid = clip.render_at(0.75, 640, 360)
    f_late = clip.render_at(1.60, 640, 360)

    assert diff_visual(f_early, f_mid).diff_ratio > 0.01
    assert diff_visual(f_mid, f_late).diff_ratio > 0.01
    assert diff_visual(f_early, f_late).diff_ratio > 0.02
