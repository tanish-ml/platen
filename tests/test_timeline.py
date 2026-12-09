"""Unit and 3-way cross-app integration tests for ``openstudio.Timeline``."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from openstudio import (
    Anchor,
    Canvas,
    Document,
    Easing,
    Keyframe,
    Timeline,
    TimelineOverlapError,
    Transition,
)
from openstudio.timeline.keyframes import evaluate_easing, interpolate_keyframes


def test_keyframe_easing_and_interpolation() -> None:
    """Verify all 5 easing curves and piecewise keyframe interpolation."""
    for curve in Easing:
        assert evaluate_easing(0.0, curve) == pytest.approx(0.0)
        assert evaluate_easing(1.0, curve) == pytest.approx(1.0)
    assert evaluate_easing(0.5, Easing.LINEAR) == pytest.approx(0.5)
    assert evaluate_easing(0.5, Easing.EASE_IN) < 0.5
    assert evaluate_easing(0.5, Easing.EASE_OUT) > 0.5

    kfs = [
        Keyframe(0.0, 0.0, Easing.LINEAR),
        Keyframe(1.0, 100.0, Easing.EASE_IN_OUT),
        Keyframe(2.0, 200.0, Easing.LINEAR),
    ]
    assert interpolate_keyframes(kfs, -0.5) == pytest.approx(0.0)
    assert interpolate_keyframes(kfs, 0.5) == pytest.approx(50.0)
    assert interpolate_keyframes(kfs, 1.5) == pytest.approx(150.0)
    assert interpolate_keyframes(kfs, 3.0) == pytest.approx(200.0)


def test_timeline_overlap_rollback_and_undo_redo() -> None:
    """Verify overlapping clips on one track raise TimelineOverlapError and roll back."""
    tl = Timeline(width=320, height=180, fps=10, id="tl_err")
    with tl.transaction("c1"):
        tl.add_clip("main", "#38BDF8", start=0.0, duration=1.0, id="clip_a")
    assert tl.version == 1

    with pytest.raises(TimelineOverlapError) as exc_info, tl.transaction("overlap_attempt"):
        tl.add_clip("main", "#22C55E", start=0.5, duration=1.0, id="clip_b")

    assert exc_info.value.code == "OS-E301"
    assert exc_info.value.details["overlap_seconds"] == pytest.approx(0.5)
    assert tl.version == 1
    assert len(tl.tracks[0].clips) == 1

    with tl.transaction("c2"):
        tl.add_clip("main", "#22C55E", start=1.0, duration=1.0, id="clip_b")
    assert tl.version == 2
    assert tl.duration == pytest.approx(2.0)

    with pytest.raises(TimelineOverlapError):
        tl.assert_duration_bounds(1.5)

    assert tl.diff_versions(1, 2).added == ("clip_b",)
    assert tl.undo() is True
    assert tl.version == 1
    assert tl.redo() is True
    assert tl.version == 2


def test_three_way_canvas_timeline_document_pipeline(tmp_path: Path) -> None:
    """Verify Canvas -> Timeline (GIF + PNG frames) -> Document zero-copy embedding."""
    c1 = Canvas(320, 180, background="#0F172A", id="scene_a")
    with c1.transaction("s1"):
        box = c1.add_shape("rect", width=120, height=60, fill="#38BDF8", id="b1")
        c1.align_to(box.id, anchor=Anchor.CENTER)

    c2 = Canvas(320, 180, background="#1E293B", id="scene_b")
    with c2.transaction("s2"):
        box = c2.add_shape("ellipse", width=90, height=90, fill="#22C55E", id="b2")
        c2.align_to(box.id, anchor=Anchor.CENTER)

    tl = Timeline(width=320, height=180, fps=10, background="#000000", id="pipe_tl")
    with tl.transaction("compose"):
        tl.add_clip(
            "video",
            c1,
            start=0.0,
            duration=0.5,
            opacity=[Keyframe(0.0, 0.2), Keyframe(0.5, 1.0, Easing.EASE_OUT)],
            id="first",
        )
        tl.add_clip(
            "video",
            c2,
            start=0.5,
            duration=0.5,
            transition_in=Transition("crossfade", duration=0.2),
            id="second",
        )

    frames = tl.render_frames_array()
    assert frames.shape == (10, 180, 320, 4)
    assert frames.dtype == np.uint8

    gif_out = tl.export_gif(tmp_path / "teaser.gif")
    assert gif_out.exists()
    assert gif_out.stat().st_size > 100

    png_frames = tl.export_frames_png(tmp_path / "frames", prefix="f")
    assert len(png_frames) == 10
    assert all(p.exists() for p in png_frames)

    # Zero-copy Timeline hero frame -> Document PDF
    doc = Document(size="16:9", margins=36.0, title="Timeline Keyframe Report")
    with doc.transaction("embed_frame"):
        doc.add_heading("Hero Frame Capture", level=1)
        doc.add_canvas_embed(tl.frame_as_canvas(0.7), width=320.0, caption="t=0.7s")
    assert doc.render_pdf_bytes().startswith(b"%PDF-")


def test_phase13_camera2d_captions_srt_mp4_and_sync_rollback(tmp_path: Path) -> None:
    """Verify Camera2D zoom/pan, captions, SRT/MP4 export, and TimelineSyncError rollback."""
    from openstudio import AudioCue, Caption, FontStyle, TimelineSyncError

    scene = Canvas(width=320, height=180, background="#0F172A", id="cam_scene")
    with scene.transaction("draw_scene"):
        card = scene.add_shape("rect", width=160, height=90, fill="#38BDF8", corner_radius=12.0)
        scene.align_to(card.id, anchor=Anchor.CENTER)
        lbl = scene.add_text("CAMERA RIG", font_style=FontStyle.BOLD, font_size=22, color="#0F172A")
        scene.align_to(lbl.id, target=card.id, anchor=Anchor.CENTER)

    tl = Timeline(width=320, height=180, fps=10, background="#0B1120", id="p13_video")
    with tl.transaction("build_video", validate_sync=True):
        tl.add_clip("main", scene, start=0.0, duration=1.0, id="clip_main")
        tl.camera.add_keyframe(0.0, zoom=1.0, x=0.0, y=0.0, rotation=0.0, easing="ease_in_out")
        tl.camera.add_keyframe(1.0, zoom=1.35, x=24.0, y=-10.0, rotation=3.0)
        tl.add_captions(
            [
                Caption(0.0, 0.5, "Headless Motion Engine", highlight_word="Motion"),
                Caption(0.5, 1.0, "Zero-Copy Video Export", highlight_word="Video"),
            ],
            style="pill_dark",
        )
        tl.add_audio_cue(AudioCue(id="vo_intro", start=0.0, duration=0.95, label="voiceover"))

    # Verify Camera2D interpolation & visible frame transformation
    cam_mid = tl.camera.evaluate(0.5)
    assert 1.1 < cam_mid["zoom"] < 1.25
    frame_start = np.array(tl.render_frame(0.0), dtype=np.uint8)
    frame_late = np.array(tl.render_frame(0.8), dtype=np.uint8)
    assert not np.array_equal(frame_start, frame_late)

    # Verify SRT subtitle export
    srt_path = tl.export_srt(tmp_path / "captions.srt")
    srt_text = srt_path.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:00,500" in srt_text
    assert "Headless Motion Engine" in srt_text
    assert "00:00:00,500 --> 00:00:01,000" in srt_text

    # Verify real H.264 MP4 export with ISO-BMFF ftyp box header
    mp4_path = tl.export_mp4(tmp_path / "teaser.mp4", crf=24, preset="ultrafast")
    assert mp4_path.exists()
    mp4_bytes = mp4_path.read_bytes()
    assert len(mp4_bytes) > 1000
    assert b"ftyp" in mp4_bytes[:32]

    # Verify AudioCue overrun raises TimelineSyncError (OS-E302) and rolls back cleanly
    pre_version = tl.version
    with (
        pytest.raises(TimelineSyncError) as exc_info,
        tl.transaction("bad_audio", validate_sync=True),
    ):
        tl.add_audio_cue(AudioCue(id="too_long", start=0.0, duration=2.5, label="overflow_vo"))

    assert exc_info.value.code == "OS-E302"
    assert tl.version == pre_version
    assert len(tl.audio_cues) == 1
    assert tl.audio_cues[0].id == "vo_intro"


def test_phase17_choreography_audio_mux_widgets_and_parallel_render(tmp_path: Path) -> None:
    """Verify append_clip ripple, AudioTrack MP4 muxing, waveform, data widgets, and parallel."""
    from openstudio import (
        AnimatedChartClip,
        AnimatedCounterClip,
        AudioClip,
        AudioTrack,
    )

    tl = Timeline(width=320, height=180, fps=8, background="#0B1120", id="p17_tl")
    counter = AnimatedCounterClip(
        start_val=0.0,
        end_val=100.0,
        suffix="%",
        duration=0.75,
        label="Uptime",
    )
    chart = AnimatedChartClip(
        kind="bar",
        labels=["Q1", "Q2", "Q3"],
        series={"Rev": [20.0, 55.0, 90.0]},
        duration=0.75,
        title="Growth",
    )

    with tl.transaction("choreograph"):
        tr = tl.add_track("main")
        c1 = tr.append_clip(counter, duration=0.75, id="counter_clip")
        tr.add_pause(0.25)
        c2 = tr.append_clip(chart, duration=0.75, id="chart_clip")
        assert c1.start == pytest.approx(0.0)
        assert c2.start == pytest.approx(1.0)

        # Rippling c1 duration from 0.75 -> 1.0 shifts c2 from 1.0 -> 1.25 automatically!
        tr.set_clip_duration(c1.id, 1.0)
        assert c2.start == pytest.approx(1.25)
        assert tl.duration == pytest.approx(2.0)

        # Synthesize procedural chord bed + WAV roundtrip.
        bed = AudioClip.tone(
            freq_hz=261.63,
            duration=1.8,
            start=0.0,
            gain_db=-8.0,
            fade_in=0.1,
            fade_out=0.1,
            waveform="chord",
            id="chord_bed",
        )
        tl.add_audio_clip(bed)
        assert isinstance(tl.audio_track, AudioTrack)

    # Test WAV roundtrip via AudioClip.from_wav
    wav_path = tmp_path / "bed.wav"
    wav_path.write_bytes(tl.audio_track.render_wav_bytes(tl.duration))
    reloaded_audio = AudioClip.from_wav(wav_path)
    assert reloaded_audio.duration > 1.5

    # Waveform visualization Canvas
    wf_canvas = tl.render_waveform_canvas(width=400, height=80, bars=32)
    assert wf_canvas.width == 400
    assert len(wf_canvas.layers) == 32
    wf_arr = wf_canvas.render_array()
    assert float(np.std(wf_arr[:, :, :3])) > 3.0

    # Parallel frame rendering is byte-identical to sequential rendering
    seq_frames = [
        np.array(tl.render_frame(i / float(tl.fps)), dtype=np.uint8) for i in range(tl.frame_count)
    ]
    par_frames = [np.array(img, dtype=np.uint8) for img in tl.render_frames_parallel(max_workers=4)]
    assert len(seq_frames) == len(par_frames) == tl.frame_count
    for s_arr, p_arr in zip(seq_frames, par_frames, strict=True):
        assert np.array_equal(s_arr, p_arr)

    # Verify counter & chart frames actually animate across time
    assert not np.array_equal(seq_frames[0], seq_frames[6])
    assert not np.array_equal(seq_frames[10], seq_frames[-1])

    # Export real audio-muxed H.264 + AAC MP4
    mp4_out = tl.export_mp4(tmp_path / "muxed.mp4", crf=26, preset="ultrafast")
    assert mp4_out.exists()
    mp4_bytes = mp4_out.read_bytes()
    assert len(mp4_bytes) > 2000
    assert b"ftyp" in mp4_bytes[:32]
