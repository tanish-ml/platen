"""Headless ``Timeline`` motion and video sequencer supporting keyframed Canvas clips."""

from __future__ import annotations

import base64
import copy
import io
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from openstudio.canvas.effects import (
    FillSpec,
    LinearGradient,
    RadialGradient,
    apply_opacity,
    parse_hex_color,
    render_gradient_image,
    serialize_fill,
)
from openstudio.canvas.project import Canvas
from openstudio.core.cache import GLOBAL_RENDER_CACHE, compute_content_key
from openstudio.core.errors import OpenStudioError, TimelineOverlapError, TimelineSyncError
from openstudio.core.graph import StateDiff, TransactionRecord, VersionedStateGraph
from openstudio.core.ipc import ViewportEvent
from openstudio.core.protocols import RenderableCanvas
from openstudio.core.session import Session
from openstudio.core.theme import BrandTheme
from openstudio.timeline.audio import AudioClip, AudioTrack
from openstudio.timeline.camera import Camera2D
from openstudio.timeline.captions import (
    AudioCue,
    Caption,
    format_srt,
    render_caption_overlay,
)
from openstudio.timeline.tracks import AnimatableFloat, Clip, ClipSource, Track, Transition
from openstudio.timeline.video_exporter import export_mp4 as _export_mp4_file
from openstudio.timeline.widgets import TimeRenderable


def _clone_clip(clip: Clip) -> Clip:
    """Clone a ``Clip`` while preserving live ``RenderableCanvas`` references."""
    src = clip.source.copy() if isinstance(clip.source, Image.Image) else clip.source
    return Clip(
        source=src,
        start=clip.start,
        duration=clip.duration,
        x=copy.deepcopy(clip.x),
        y=copy.deepcopy(clip.y),
        opacity=copy.deepcopy(clip.opacity),
        scale=copy.deepcopy(clip.scale),
        rotation=copy.deepcopy(clip.rotation),
        transition_in=clip.transition_in,
        id=clip.id,
    )


@dataclass(slots=True)
class _TimelineState:
    """Internal versioned snapshot container for tracks, camera, captions, and audio."""

    tracks: dict[str, Track] = field(default_factory=dict)
    camera: Camera2D = field(default_factory=Camera2D)
    captions: list[Caption] = field(default_factory=list)
    caption_style: str = "pill_dark"
    audio_cues: list[AudioCue] = field(default_factory=list)
    audio_track: AudioTrack = field(default_factory=AudioTrack)


def _clone_timeline_state(state: _TimelineState) -> _TimelineState:
    """Deep-copy timeline state while keeping embedded ``RenderableCanvas`` zero-copy."""
    return _TimelineState(
        tracks={
            tid: Track(
                id=tr.id,
                z_index=tr.z_index,
                clips=[_clone_clip(c) for c in tr.clips],
                _cursor=tr._cursor,
            )
            for tid, tr in state.tracks.items()
        },
        camera=copy.deepcopy(state.camera),
        captions=copy.deepcopy(state.captions),
        caption_style=state.caption_style,
        audio_cues=copy.deepcopy(state.audio_cues),
        audio_track=AudioTrack(
            id=state.audio_track.id,
            sample_rate=state.audio_track.sample_rate,
            clips=[
                AudioClip(
                    samples=c.samples,
                    sample_rate=c.sample_rate,
                    start=c.start,
                    gain_db=c.gain_db,
                    fade_in=c.fade_in,
                    fade_out=c.fade_out,
                    label=c.label,
                    id=c.id,
                )
                for c in state.audio_track.clips
            ],
        ),
    )


def _diff_timeline_state(before: _TimelineState, after: _TimelineState) -> StateDiff:
    """Compute added, modified, and removed clip and audio cue IDs."""
    b_items: dict[str, Any] = {c.id: c.to_dict() for tr in before.tracks.values() for c in tr.clips}
    a_items: dict[str, Any] = {c.id: c.to_dict() for tr in after.tracks.values() for c in tr.clips}
    for cue in before.audio_cues:
        b_items[cue.id] = cue.to_dict()
    for cue in after.audio_cues:
        a_items[cue.id] = cue.to_dict()
    added = tuple(sorted(k for k in a_items if k not in b_items))
    removed = tuple(sorted(k for k in b_items if k not in a_items))
    modified = tuple(sorted(k for k in a_items if k in b_items and b_items[k] != a_items[k]))
    return StateDiff(added=added, modified=modified, removed=removed)


def _encode_frame_b64(img: Image.Image, max_dim: int = 640) -> str:
    """Encode a Pillow frame to a compact base64 PNG string for viewport scrubbing."""
    preview = img
    if max(img.width, img.height) > max_dim:
        scale = max_dim / float(max(img.width, img.height))
        preview = img.resize(
            (max(1, round(img.width * scale)), max(1, round(img.height * scale))),
            Image.Resampling.BILINEAR,
        )
    buf = io.BytesIO()
    preview.save(buf, format="PNG", compress_level=1)
    return base64.b64encode(buf.getvalue()).decode("ascii")


class TimelineFrameAdapter:
    """Expose a single rendered ``Timeline`` timestamp as a ``RenderableCanvas`` for ``Document``.

    Parameters
    ----------
    timeline : Timeline
        Parent ``Timeline`` sequence.
    time : float
        Timestamp in seconds to sample when embedded in a ``Document``.
    """

    def __init__(self, timeline: Timeline, time: float) -> None:
        self._timeline = timeline
        self._time = float(time)

    @property
    def id(self) -> str:
        """Return a stable frame identifier."""
        return f"{self._timeline.id}_t{self._time:.2f}s"

    @property
    def width(self) -> int:
        """Return frame width in pixels."""
        return self._timeline.width

    @property
    def height(self) -> int:
        """Return frame height in pixels."""
        return self._timeline.height

    def render_image(self) -> Image.Image:
        """Render the sampled timeline frame into an RGBA Pillow image."""
        return self._timeline.render_frame(self._time)

    def render_array(self) -> NDArray[np.uint8]:
        """Render the sampled timeline frame into an ``(H, W, 4)`` RGBA NumPy array."""
        return np.array(self.render_image(), dtype=np.uint8)

    def inspect_state(self) -> dict[str, Any]:
        """Return metadata for this sampled timeline frame."""
        return {
            "id": self.id,
            "kind": "timeline_frame",
            "timeline_id": self._timeline.id,
            "time": self._time,
            "width": self.width,
            "height": self.height,
        }


class Timeline:
    """Manage a transactional multi-track headless motion and video sequence.

    Parameters
    ----------
    width : int, default=1280
        Output frame width in pixels.
    height : int, default=720
        Output frame height in pixels.
    fps : int, default=30
        Frames per second for GIF and frame-sequence rendering.
    background : FillSpec, default="#0F172A"
        Base frame background hex color or gradient.
    id : str or None, default=None
        Optional stable identifier; auto-generated when omitted.
    session : Session or None, default=None
        Optional workspace ``Session`` for live viewport synchronization.
    """

    def __init__(
        self,
        width: int = 1280,
        height: int = 720,
        fps: int = 30,
        background: FillSpec | None = None,
        *,
        id: str | None = None,
        session: Session | None = None,
        theme: BrandTheme | str | None = None,
    ) -> None:
        if width <= 0 or height <= 0:
            raise ValueError(f"Timeline dimensions must be positive, got {width}x{height}.")
        if fps <= 0:
            raise ValueError(f"Timeline fps must be positive, got {fps}.")
        self._theme: BrandTheme | None = BrandTheme.resolve(theme) if theme is not None else None
        resolved_bg: FillSpec = (
            background
            if background is not None
            else (self._theme.background if self._theme is not None else "#0F172A")
        )
        if isinstance(resolved_bg, str):
            parse_hex_color(resolved_bg)
        self._id: str = id if id is not None else f"timeline_{uuid4().hex[:8]}"
        self._width: int = int(width)
        self._height: int = int(height)
        self._fps: int = int(fps)
        self._background: FillSpec = resolved_bg
        self._session: Session | None = session
        self._graph: VersionedStateGraph[_TimelineState] = VersionedStateGraph(
            _TimelineState(),
            clone_fn=_clone_timeline_state,
            diff_fn=_diff_timeline_state,
        )
        if session is not None:
            session.register(self)

    @property
    def id(self) -> str:
        """Return the unique identifier of this timeline."""
        return self._id

    @property
    def width(self) -> int:
        """Return frame width in pixels."""
        return self._width

    @property
    def height(self) -> int:
        """Return frame height in pixels."""
        return self._height

    @property
    def fps(self) -> int:
        """Return sequence frame rate in frames per second."""
        return self._fps

    @property
    def version(self) -> int:
        """Return the current committed transaction version."""
        return self._graph.version

    @property
    def tracks(self) -> tuple[Track, ...]:
        """Return all tracks ordered by ascending ``z_index``."""
        return tuple(sorted(self._graph.state.tracks.values(), key=lambda tr: tr.z_index))

    @property
    def camera(self) -> Camera2D:
        """Return the 2D virtual camera rig attached to this timeline."""
        return self._graph.state.camera

    @property
    def captions(self) -> tuple[Caption, ...]:
        """Return all timed kinetic captions registered on this timeline."""
        return tuple(self._graph.state.captions)

    @property
    def audio_cues(self) -> tuple[AudioCue, ...]:
        """Return all audio cues registered on this timeline."""
        return tuple(self._graph.state.audio_cues)

    @property
    def audio_track(self) -> AudioTrack:
        """Return the active PCM ``AudioTrack`` mixed into MP4 exports."""
        return self._graph.state.audio_track

    @property
    def duration(self) -> float:
        """Return total sequence duration in seconds across all tracks."""
        ends = [clip.end for tr in self._graph.state.tracks.values() for clip in tr.clips]
        return max(ends, default=0.0)

    @property
    def frame_count(self) -> int:
        """Return total integer frame count at ``self.fps``."""
        return max(1, round(self.duration * self._fps)) if self.duration > 0.0 else 1

    def _broadcast_commit(self, record: TransactionRecord, _state: _TimelineState) -> None:
        if self._session is None or not self._session.enable_ipc:
            return
        sample_count = min(12, self.frame_count)
        dur = self.duration
        encoded: list[str] = []
        for idx in range(sample_count):
            t = (dur * idx / float(max(1, sample_count - 1))) if sample_count > 1 else 0.0
            encoded.append(_encode_frame_b64(self.render_frame(min(t, max(0.0, dur - 1e-4)))))
        event = ViewportEvent(
            event_type="state_committed",
            artifact_id=self._id,
            artifact_kind="timeline",
            version=record.version,
            timestamp=record.timestamp,
            label=record.label,
            state=self.inspect_state(),
            diff=record.diff.to_dict(),
            preview_png_b64=encoded[0] if encoded else None,
            pages_png_b64=encoded,
        )
        self._session.broadcast(event)

    def _broadcast_rollback(self, exc: BaseException, _state: _TimelineState) -> None:
        if self._session is None or not self._session.enable_ipc:
            return
        diagnostics = (
            exc.to_dict()
            if isinstance(exc, OpenStudioError)
            else {"error_type": type(exc).__name__, "message": str(exc)}
        )
        event = ViewportEvent(
            event_type="transaction_rolled_back",
            artifact_id=self._id,
            artifact_kind="timeline",
            version=self._graph.version,
            timestamp=time.time(),
            label="rollback",
            state=self.inspect_state(),
            diagnostics=diagnostics,
        )
        self._session.broadcast(event)

    @contextmanager
    def transaction(
        self,
        label: str = "timeline_edit",
        *,
        validate_overlaps: bool = True,
        validate_sync: bool = False,
    ) -> Iterator[Timeline]:
        """Open an atomic copy-on-write mutation transaction on the timeline."""

        def _validate(_state: _TimelineState) -> None:
            if validate_overlaps:
                self.assert_no_track_overlaps()
            if validate_sync:
                self.assert_audio_video_sync()

        with self._graph.transaction(
            label=label,
            validator=_validate,
            on_commit=self._broadcast_commit,
            on_rollback=self._broadcast_rollback,
        ):
            yield self

    def undo(self) -> bool:
        """Revert the timeline to the previous committed snapshot."""
        return self._graph.undo()

    def redo(self) -> bool:
        """Re-apply the most recently undone timeline snapshot."""
        return self._graph.redo()

    def history(self) -> list[dict[str, Any]]:
        """Return serialized transaction history records for this timeline."""
        return self._graph.inspect_history()

    def diff_versions(self, v1: int, v2: int) -> StateDiff:
        """Compute added, modified, and removed clip IDs between versions ``v1`` and ``v2``."""
        return self._graph.diff_versions(v1, v2)

    def add_track(self, id: str | None = None, *, z_index: int | None = None) -> Track:
        """Create and register a new ordered ``Track`` on the timeline."""
        track_id = id if id is not None else f"track_{uuid4().hex[:8]}"
        next_z = (
            max((tr.z_index for tr in self._graph.state.tracks.values()), default=-1) + 1
            if z_index is None
            else int(z_index)
        )
        track = Track(id=track_id, z_index=next_z)
        self._graph.state.tracks[track_id] = track
        return track

    def add_clip(
        self,
        track_id: str,
        source: ClipSource,
        *,
        start: float = 0.0,
        duration: float = 1.0,
        x: AnimatableFloat = 0.0,
        y: AnimatableFloat = 0.0,
        opacity: AnimatableFloat = 1.0,
        scale: AnimatableFloat = 1.0,
        rotation: AnimatableFloat = 0.0,
        transition_in: Transition | None = None,
        id: str | None = None,
    ) -> Clip:
        """Add a ``Clip`` onto ``track_id`` (creating the track if not yet present)."""
        track = self._graph.state.tracks.get(track_id)
        if track is None:
            track = self.add_track(id=track_id)
        clip = Clip(
            source=source,
            start=start,
            duration=duration,
            x=x,
            y=y,
            opacity=opacity,
            scale=scale,
            rotation=rotation,
            transition_in=transition_in,
            id=id if id is not None else f"clip_{uuid4().hex[:8]}",
        )
        track.clips.append(clip)
        return clip

    def add_captions(
        self,
        captions: Sequence[Caption],
        *,
        style: str = "pill_dark",
    ) -> list[Caption]:
        """Register kinetic subtitle ``Caption`` segments rendered onto video frames.

        Parameters
        ----------
        captions : Sequence[Caption]
            Ordered timed caption segments.
        style : str, default="pill_dark"
            Visual overlay style (``"pill_dark"``, ``"bold_outline"``, or ``"minimal"``).

        Returns
        -------
        list[Caption]
            List of registered ``Caption`` instances.
        """
        if style not in {"pill_dark", "bold_outline", "minimal"}:
            raise ValueError(
                f"Unknown caption style {style!r}. Expected 'pill_dark', 'bold_outline', or "
                "'minimal'."
            )
        self._graph.state.caption_style = style
        added = list(captions)
        self._graph.state.captions.extend(added)
        return added

    def add_audio_cue(self, cue: AudioCue) -> AudioCue:
        """Register a timed ``AudioCue`` on the timeline for audio-video sync validation.

        Parameters
        ----------
        cue : AudioCue
            Timed audio cue metadata.

        Returns
        -------
        AudioCue
            Registered audio cue.
        """
        self._graph.state.audio_cues.append(cue)
        return cue

    def add_audio_clip(self, clip: AudioClip) -> AudioClip:
        """Add a PCM ``AudioClip`` to the timeline's ``AudioTrack`` for MP4 muxing.

        Parameters
        ----------
        clip : AudioClip
            Mono PCM audio clip (e.g. from ``AudioClip.tone(...)`` or ``AudioClip.from_wav(...)``).

        Returns
        -------
        AudioClip
            Registered audio clip.
        """
        return self._graph.state.audio_track.add_clip(clip)

    def render_waveform_canvas(
        self,
        width: int = 800,
        height: int = 120,
        *,
        color: str = "#38BDF8",
        background: str = "#0F172A",
        bars: int = 64,
    ) -> Canvas:
        """Visualize the mixed ``AudioTrack`` waveform as a standalone ``Canvas``.

        Parameters
        ----------
        width : int, default=800
            Output canvas width in pixels.
        height : int, default=120
            Output canvas height in pixels.
        color : str, default="#38BDF8"
            Waveform bar hex color.
        background : str, default="#0F172A"
            Canvas background hex color.
        bars : int, default=64
            Number of symmetric amplitude bars across the width.

        Returns
        -------
        Canvas
            Rendered ``Canvas`` containing the waveform visualization.
        """
        mix = self._graph.state.audio_track.mix_samples(max(0.1, self.duration))
        n_bars = max(4, int(bars))
        chunks = np.array_split(np.abs(mix), n_bars)
        peaks = [float(np.max(ch)) if ch.size > 0 else 0.0 for ch in chunks]
        max_peak = max(peaks, default=1.0)
        if max_peak <= 1e-6:
            max_peak = 1.0

        pad_x = 16.0
        usable_w = max(20.0, float(width) - 2.0 * pad_x)
        step = usable_w / float(n_bars)
        bar_w = max(2.0, step * 0.65)
        max_bar_h = max(8.0, float(height) - 20.0)
        mid_y = float(height) / 2.0

        wf_canvas = Canvas(width=width, height=height, background=background, id=f"{self._id}_wf")
        with wf_canvas.transaction("draw_waveform", validate_bounds=True):
            for idx, peak in enumerate(peaks):
                bh = max(4.0, (peak / max_peak) * max_bar_h)
                bx = pad_x + idx * step
                by = mid_y - bh / 2.0
                wf_canvas.add_shape(
                    "rect",
                    x=bx,
                    y=by,
                    width=bar_w,
                    height=bh,
                    fill=color,
                    corner_radius=min(3.0, bar_w / 2.0),
                    id=f"wf_bar_{idx}",
                )
        return wf_canvas

    def assert_audio_video_sync(self, *, tolerance: float = 0.05) -> None:
        """Assert that all ``AudioCue`` segments stay within video duration plus ``tolerance``.

        Parameters
        ----------
        tolerance : float, default=0.05
            Allowed timing drift tolerance in seconds.

        Raises
        ------
        TimelineSyncError
            Raised (``OS-E302``) when an audio cue overruns the video timeline duration.
        """
        vid_dur = self.duration
        for cue in self._graph.state.audio_cues:
            drift = cue.end - vid_dur
            if drift > tolerance + 1e-6:
                raise TimelineSyncError(
                    f"AudioCue {cue.id!r} ({cue.label or 'unnamed'}) ends at {cue.end:.3f}s, "
                    f"overrunning video duration {vid_dur:.3f}s by {drift:.3f}s "
                    f"(tolerance={tolerance:.3f}s).",
                    remediation=(
                        f"Trim AudioCue {cue.id!r} duration to "
                        f"<= {max(0.0, vid_dur - cue.start):.3f}s "
                        "or extend video clip durations to match."
                    ),
                    details={
                        "cue_id": cue.id,
                        "cue_end": round(cue.end, 4),
                        "video_duration": round(vid_dur, 4),
                        "drift_seconds": round(drift, 4),
                        "tolerance": tolerance,
                    },
                )

    def assert_no_track_overlaps(self) -> None:
        """Assert that no two clips on the same track overlap in time.

        Raises
        ------
        TimelineOverlapError
            Raised with overlapping clip IDs and overlap duration in seconds.
        """
        for track in self.tracks:
            ordered = sorted(track.clips, key=lambda c: (c.start, c.end))
            for idx in range(len(ordered) - 1):
                clip_a = ordered[idx]
                clip_b = ordered[idx + 1]
                overlap_s = clip_a.end - clip_b.start
                if overlap_s > 1e-6:
                    raise TimelineOverlapError(
                        f"Track {track.id!r} clips {clip_a.id!r} [{clip_a.start:.2f}s.."
                        f"{clip_a.end:.2f}s] and {clip_b.id!r} [{clip_b.start:.2f}s.."
                        f"{clip_b.end:.2f}s] overlap by {overlap_s:.3f}s.",
                        remediation=(
                            f"Shift {clip_b.id!r} start to >= {clip_a.end:.2f}s or place it on "
                            "a separate track for layered compositing."
                        ),
                        details={
                            "track_id": track.id,
                            "clip_a_id": clip_a.id,
                            "clip_b_id": clip_b.id,
                            "overlap_seconds": round(overlap_s, 4),
                            "suggested_start": round(clip_a.end, 4),
                        },
                    )

    def assert_duration_bounds(self, max_seconds: float) -> None:
        """Assert that total timeline duration does not exceed ``max_seconds``.

        Raises
        ------
        TimelineOverlapError
            Raised when ``self.duration > max_seconds``.
        """
        if self.duration > max_seconds + 1e-6:
            overflow = self.duration - max_seconds
            raise TimelineOverlapError(
                f"Timeline {self._id!r} duration {self.duration:.2f}s exceeds maximum "
                f"{max_seconds:.2f}s by {overflow:.2f}s.",
                remediation=f"Trim clip durations or start times by at least {overflow:.2f}s.",
                details={
                    "timeline_id": self._id,
                    "duration": round(self.duration, 4),
                    "max_seconds": max_seconds,
                    "overflow_seconds": round(overflow, 4),
                },
            )

    def _render_clip_source(self, source: ClipSource, local_t: float = 0.0) -> Image.Image:
        if isinstance(source, TimeRenderable):
            return source.render_at(local_t, self._width, self._height).convert("RGBA")
        if isinstance(source, RenderableCanvas):
            cache_key = compute_content_key(
                {"kind": "tl_canvas_plate", "state": source.inspect_state()}
            )
            cached = GLOBAL_RENDER_CACHE.get(cache_key)
            if isinstance(cached, Image.Image):
                return cached
            rendered = source.render_image()
            GLOBAL_RENDER_CACHE.put(cache_key, rendered)
            return rendered
        if isinstance(source, Image.Image):
            return source.convert("RGBA")
        if isinstance(source, (LinearGradient, RadialGradient)):
            cache_key = compute_content_key(
                {
                    "kind": "tl_grad_plate",
                    "w": self._width,
                    "h": self._height,
                    "fill": serialize_fill(source),
                }
            )
            cached = GLOBAL_RENDER_CACHE.get(cache_key)
            if isinstance(cached, Image.Image):
                return cached
            rendered = render_gradient_image(self._width, self._height, source)
            GLOBAL_RENDER_CACHE.put(cache_key, rendered)
            return rendered
        return Image.new("RGBA", (self._width, self._height), parse_hex_color(source))

    def render_frame(self, t: float) -> Image.Image:
        """Render a single composited RGBA frame at timestamp ``t`` seconds.

        Parameters
        ----------
        t : float
            Timestamp in seconds.

        Returns
        -------
        Image.Image
            Composited RGBA Pillow frame of size ``(width, height)``.
        """
        if isinstance(self._background, (LinearGradient, RadialGradient)):
            frame = render_gradient_image(self._width, self._height, self._background)
        else:
            frame = Image.new(
                "RGBA", (self._width, self._height), parse_hex_color(self._background)
            )

        for track in self.tracks:
            for clip in track.clips:
                if not clip.is_active(t):
                    continue
                xform = clip.evaluate_transform(t)
                opacity = xform["opacity"]
                pos_x = xform["x"]
                pos_y = xform["y"]

                if clip.transition_in is not None and clip.transition_in.duration > 0.0:
                    local_t = max(0.0, t - clip.start)
                    if local_t < clip.transition_in.duration:
                        frac = local_t / clip.transition_in.duration
                        if clip.transition_in.kind == "crossfade":
                            opacity *= frac
                        elif clip.transition_in.kind == "slide_left":
                            pos_x += (1.0 - frac) * float(self._width)

                if opacity <= 0.0:
                    continue

                patch = self._render_clip_source(clip.source, local_t=max(0.0, t - clip.start))
                if opacity < 1.0:
                    patch = apply_opacity(patch, opacity)

                scale = xform["scale"]
                rotation = xform["rotation"]
                if scale != 1.0:
                    nw = max(1, round(patch.width * scale))
                    nh = max(1, round(patch.height * scale))
                    patch = patch.resize((nw, nh), Image.Resampling.BILINEAR)
                if rotation != 0.0:
                    patch = patch.rotate(-rotation, resample=Image.Resampling.BICUBIC, expand=True)

                ox = round(pos_x)
                oy = round(pos_y)
                dst_x0 = max(0, ox)
                dst_y0 = max(0, oy)
                dst_x1 = min(self._width, ox + patch.width)
                dst_y1 = min(self._height, oy + patch.height)
                if dst_x0 < dst_x1 and dst_y0 < dst_y1:
                    sx0 = dst_x0 - ox
                    sy0 = dst_y0 - oy
                    frame.alpha_composite(
                        patch,
                        dest=(dst_x0, dst_y0),
                        source=(sx0, sy0, sx0 + (dst_x1 - dst_x0), sy0 + (dst_y1 - dst_y0)),
                    )

        frame = self._graph.state.camera.apply_to_frame(frame, t)

        for cap in self._graph.state.captions:
            if cap.is_active(t):
                frame = render_caption_overlay(
                    frame,
                    cap,
                    style=self._graph.state.caption_style,
                )

        return frame

    def frame_as_canvas(self, t: float) -> TimelineFrameAdapter:
        """Return a zero-copy ``RenderableCanvas`` adapter sampling this timeline at ``t``."""
        return TimelineFrameAdapter(self, t)

    def render_image(self) -> Image.Image:
        """Render the midpoint hero frame so ``Timeline`` satisfies ``RenderableCanvas``."""
        hero_t = self.duration / 2.0 if self.duration > 0.0 else 0.0
        return self.render_frame(hero_t)

    def render_array(self) -> NDArray[np.uint8]:
        """Render the midpoint hero frame into an ``(H, W, 4)`` RGBA NumPy array."""
        return np.array(self.render_image(), dtype=np.uint8)

    def render_frames_array(self) -> NDArray[np.uint8]:
        """Render every frame of the sequence into an ``(N, H, W, 4)`` RGBA NumPy array."""
        n = self.frame_count
        frames = [
            np.array(self.render_frame(idx / float(self._fps)), dtype=np.uint8) for idx in range(n)
        ]
        return np.stack(frames, axis=0)

    def render_frames_parallel(self, *, max_workers: int | None = None) -> list[Image.Image]:
        """Render all frames concurrently using a thread pool while preserving exact order.

        Parameters
        ----------
        max_workers : int or None, default=None
            Optional maximum worker thread count; defaults to Python's executor default.

        Returns
        -------
        list[Image.Image]
            Ordered list of rendered RGBA Pillow frames identical to sequential rendering.
        """
        timestamps = [idx / float(self._fps) for idx in range(self.frame_count)]
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            return list(pool.map(self.render_frame, timestamps))

    def export_gif(self, path: str | Path, *, loop: int = 0) -> Path:
        """Render and save the timeline sequence as an animated GIF.

        Parameters
        ----------
        path : str or Path
            Destination ``.gif`` file path.
        loop : int, default=0
            Loop count (``0`` loops forever).

        Returns
        -------
        Path
            Resolved path to the written GIF file.
        """
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        n = self.frame_count
        pil_frames = [
            self.render_frame(idx / float(self._fps)).convert("P", palette=Image.Palette.ADAPTIVE)
            for idx in range(n)
        ]
        frame_ms = max(20, round(1000.0 / float(self._fps)))
        pil_frames[0].save(
            out_path,
            format="GIF",
            save_all=True,
            append_images=pil_frames[1:],
            duration=frame_ms,
            loop=loop,
            optimize=False,
        )
        return out_path.resolve()

    def export_frames_png(
        self,
        output_dir: str | Path,
        *,
        prefix: str = "frame",
    ) -> list[Path]:
        """Render and save every frame of the timeline as numbered PNG files."""
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        written: list[Path] = []
        for idx in range(self.frame_count):
            img = self.render_frame(idx / float(self._fps))
            target = out_dir / f"{prefix}_{idx:04d}.png"
            img.save(target, format="PNG")
            written.append(target.resolve())
        return written

    def export_mp4(
        self,
        path: str | Path,
        *,
        crf: int = 20,
        preset: str = "medium",
    ) -> Path:
        """Render and encode the timeline into an H.264 ``.mp4`` video file headlessly.

        Parameters
        ----------
        path : str or Path
            Destination ``.mp4`` file path.
        crf : int, default=20
            Constant Rate Factor controlling H.264 quality (lower = higher quality).
        preset : str, default="medium"
            x264 speed/compression preset.

        Returns
        -------
        Path
            Resolved path to the written ``.mp4`` file.
        """
        return _export_mp4_file(self, path, crf=crf, preset=preset)

    def export_srt(self, path: str | Path) -> Path:
        """Export registered kinetic captions as a SubRip (``.srt``) subtitle file.

        Parameters
        ----------
        path : str or Path
            Destination ``.srt`` file path.

        Returns
        -------
        Path
            Resolved path to the written ``.srt`` file.
        """
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(format_srt(self._graph.state.captions), encoding="utf-8")
        return out_path.resolve()

    def inspect_state(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of tracks, clips, camera, captions, and cues."""
        return {
            "id": self._id,
            "kind": "timeline",
            "version": self._graph.version,
            "width": self._width,
            "height": self._height,
            "fps": self._fps,
            "duration": round(self.duration, 4),
            "frame_count": self.frame_count,
            "background": serialize_fill(self._background),
            "track_count": len(self._graph.state.tracks),
            "tracks": [tr.to_dict() for tr in self.tracks],
            "camera": self._graph.state.camera.to_dict(),
            "caption_style": self._graph.state.caption_style,
            "captions": [c.to_dict() for c in self._graph.state.captions],
            "audio_cues": [cue.to_dict() for cue in self._graph.state.audio_cues],
            "audio_track": self._graph.state.audio_track.to_dict(),
        }


__all__ = ["Timeline", "TimelineFrameAdapter"]
