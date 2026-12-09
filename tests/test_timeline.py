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
