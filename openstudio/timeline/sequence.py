"""Headless ``Timeline`` motion and video sequencer supporting keyframed Canvas clips."""

from __future__ import annotations

import base64
import copy
import io
import time
from collections.abc import Iterator
from contextlib import contextmanager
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
from openstudio.core.errors import OpenStudioError, TimelineOverlapError
from openstudio.core.graph import StateDiff, TransactionRecord, VersionedStateGraph
from openstudio.core.ipc import ViewportEvent
from openstudio.core.protocols import RenderableCanvas
from openstudio.core.session import Session
from openstudio.core.theme import BrandTheme
from openstudio.timeline.tracks import AnimatableFloat, Clip, ClipSource, Track, Transition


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


def _clone_tracks(tracks: dict[str, Track]) -> dict[str, Track]:
    """Deep-copy track dictionary while keeping embedded ``RenderableCanvas`` zero-copy."""
    return {
        tid: Track(
            id=tr.id,
            z_index=tr.z_index,
            clips=[_clone_clip(c) for c in tr.clips],
        )
        for tid, tr in tracks.items()
    }


def _diff_tracks(before: dict[str, Track], after: dict[str, Track]) -> StateDiff:
    """Compute added, modified, and removed clip IDs across all tracks."""
    b_clips = {c.id: c.to_dict() for tr in before.values() for c in tr.clips}
    a_clips = {c.id: c.to_dict() for tr in after.values() for c in tr.clips}
    added = tuple(sorted(k for k in a_clips if k not in b_clips))
    removed = tuple(sorted(k for k in b_clips if k not in a_clips))
    modified = tuple(sorted(k for k in a_clips if k in b_clips and b_clips[k] != a_clips[k]))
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
        self._graph: VersionedStateGraph[dict[str, Track]] = VersionedStateGraph(
            {},
            clone_fn=_clone_tracks,
            diff_fn=_diff_tracks,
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
        return tuple(sorted(self._graph.state.values(), key=lambda tr: tr.z_index))

    @property
    def duration(self) -> float:
        """Return total sequence duration in seconds across all tracks."""
        ends = [clip.end for tr in self._graph.state.values() for clip in tr.clips]
        return max(ends, default=0.0)

    @property
    def frame_count(self) -> int:
        """Return total integer frame count at ``self.fps``."""
        return max(1, round(self.duration * self._fps)) if self.duration > 0.0 else 1

    def _broadcast_commit(self, record: TransactionRecord, _state: dict[str, Track]) -> None:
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

    def _broadcast_rollback(self, exc: BaseException, _state: dict[str, Track]) -> None:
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
    ) -> Iterator[Timeline]:
        """Open an atomic copy-on-write mutation transaction on the timeline."""

        def _validate(_state: dict[str, Track]) -> None:
            if validate_overlaps:
                self.assert_no_track_overlaps()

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
            max((tr.z_index for tr in self._graph.state.values()), default=-1) + 1
            if z_index is None
            else int(z_index)
        )
        track = Track(id=track_id, z_index=next_z)
        self._graph.state[track_id] = track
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
        track = self._graph.state.get(track_id)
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

    def _render_clip_source(self, source: ClipSource) -> Image.Image:
        if isinstance(source, RenderableCanvas):
            return source.render_image()
        if isinstance(source, Image.Image):
            return source.convert("RGBA")
        if isinstance(source, (LinearGradient, RadialGradient)):
            return render_gradient_image(self._width, self._height, source)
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

                patch = self._render_clip_source(clip.source)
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

    def inspect_state(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of tracks, clips, duration, and fps."""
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
            "track_count": len(self._graph.state),
            "tracks": [tr.to_dict() for tr in self.tracks],
        }


__all__ = ["Timeline", "TimelineFrameAdapter"]
