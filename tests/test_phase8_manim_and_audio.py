"""Tests for Phase 8 ManimClip bridge, RenderCache hits, beat detection, and H.264 MP4 export."""

from __future__ import annotations

from pathlib import Path

from openstudio import (
    AudioClip,
    Caption,
    ManimClip,
    Timeline,
    detect_beats,
    pulse_on_beats,
)


def test_manim_clip_theme_injection_cache_hits_and_mp4_export(tmp_path: Path) -> None:
    """Verify ManimClip injects Style theme, caches frames, and exports H.264 MP4 with beats."""
    clip = ManimClip(
        scene_code="class WaveScene:\n    pass\n",
        scene_class="WaveScene",
        duration=1.0,
        fps=12,
        width=480,
        height=270,
        style="Synthwave",
        title="Harmonic Oscillator",
        use_cache=True,
    )
    themed = clip.build_themed_script()
    assert "OS_THEME =" in themed
    assert "OS_ACCENT =" in themed

    # First render populates RenderCache; second render hits cache cleanly.
    frames_1 = clip.render_sequence()
    assert len(frames_1) == 12
    assert frames_1[0].mode == "RGBA"
    assert frames_1[0].getpixel((0, 0))[3] == 0  # transparent alpha backplane
    assert clip.last_render_backend in {"manim", "fallback"}

    frames_2 = clip.render_sequence()
    assert len(frames_2) == 12
    assert clip.cache_hits >= 1

    # Beat-synced audio synthesis + onset detection + Camera2D pulse + H.264 MP4 export.
    pulse_audio = AudioClip.pulse(bpm=120.0, duration=1.0, start=0.0)
    whoosh_audio = AudioClip.whoosh(duration=0.4, start=0.0)
    beats = detect_beats(pulse_audio, threshold=0.35, min_interval=0.2)
    assert len(beats) >= 2

    tl = Timeline(width=480, height=270, fps=12, background="#0B1120", id="manim_demo")
    with tl.transaction("compose_manim_mp4"):
        tl.add_clip("main", clip, start=0.0, duration=1.0, id="m1")
        tl.add_audio_clip(pulse_audio)
        tl.add_audio_clip(whoosh_audio)
        pulse_on_beats(tl, beats, zoom_boost=0.08)
        tl.add_captions([Caption(0.1, 0.9, "Beat-Synced Manim Motion", highlight_word="Manim")])

    out_mp4 = tl.export_mp4(tmp_path / "manim_demo.mp4")
    assert out_mp4.is_file()
    raw = out_mp4.read_bytes()
    assert b"ftyp" in raw[:64]
