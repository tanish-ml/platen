"""Headless motion graphics and video sequence engine (``openstudio.timeline``)."""

from __future__ import annotations

from openstudio.timeline.audio import AudioClip, AudioTrack, detect_beats, pulse_on_beats
from openstudio.timeline.camera import Camera2D
from openstudio.timeline.captions import AudioCue, Caption, format_srt, render_caption_overlay
from openstudio.timeline.html_clip import AnimatedHtmlClip
from openstudio.timeline.keyframes import Easing, Keyframe, evaluate_easing, interpolate_keyframes
from openstudio.timeline.manim_bridge import ManimClip
from openstudio.timeline.sequence import Timeline, TimelineFrameAdapter
from openstudio.timeline.tracks import AnimatableFloat, Clip, ClipSource, Track, Transition
from openstudio.timeline.video_exporter import export_mp4
from openstudio.timeline.widgets import AnimatedChartClip, AnimatedCounterClip, TimeRenderable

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
