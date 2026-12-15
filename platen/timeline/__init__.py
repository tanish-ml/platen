"""Headless motion graphics and video sequence engine (``platen.timeline``)."""

from __future__ import annotations

from platen.timeline.audio import AudioClip, AudioTrack, detect_beats, pulse_on_beats
from platen.timeline.camera import Camera2D
from platen.timeline.captions import AudioCue, Caption, format_srt, render_caption_overlay
from platen.timeline.html_clip import AnimatedHtmlClip
from platen.timeline.keyframes import Easing, Keyframe, evaluate_easing, interpolate_keyframes
from platen.timeline.manim_bridge import ManimClip
from platen.timeline.sequence import Timeline, TimelineFrameAdapter
from platen.timeline.tracks import AnimatableFloat, Clip, ClipSource, Track, Transition
from platen.timeline.video_exporter import export_mp4
from platen.timeline.widgets import AnimatedChartClip, AnimatedCounterClip, TimeRenderable

__all__ = [
    "AnimatableFloat",
    "AnimatedChartClip",
    "AnimatedCounterClip",
    "AnimatedHtmlClip",
    "AudioClip",
    "AudioCue",
    "AudioTrack",
    "Camera2D",
    "Caption",
    "Clip",
    "ClipSource",
    "Easing",
    "Keyframe",
    "ManimClip",
    "TimeRenderable",
    "Timeline",
    "TimelineFrameAdapter",
    "Track",
    "Transition",
    "detect_beats",
    "evaluate_easing",
    "export_mp4",
    "format_srt",
    "interpolate_keyframes",
    "pulse_on_beats",
    "render_caption_overlay",
]
