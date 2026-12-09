"""Track, Clip, and Transition models for headless motion sequencing."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from PIL import Image

from openstudio.canvas.effects import FillSpec, serialize_fill
from openstudio.core.protocols import RenderableCanvas
from openstudio.timeline.keyframes import Keyframe, interpolate_keyframes
from openstudio.timeline.widgets import TimeRenderable

AnimatableFloat = float | list[Keyframe]
ClipSource = RenderableCanvas | TimeRenderable | Image.Image | FillSpec


def _default_clip_id() -> str:
    return f"clip_{uuid4().hex[:8]}"


def _default_track_id() -> str:
    return f"track_{uuid4().hex[:8]}"


@dataclass(frozen=True, slots=True)
class Transition:
    """Specify an entry transition effect applied at the start of a ``Clip``.

    Parameters
    ----------
    kind : str, default="cut"
        Transition style (``"cut"``, ``"crossfade"``, or ``"slide_left"``).
    duration : float, default=0.0
        Transition duration in seconds (must be ``>= 0.0``).
    """

    kind: str = "cut"
    duration: float = 0.0

    def __post_init__(self) -> None:
        """Validate transition kind and non-negative duration."""
        if self.kind not in {"cut", "crossfade", "slide_left"}:
            raise ValueError(
                f"Transition kind must be 'cut', 'crossfade', or 'slide_left', got {self.kind!r}."
            )
        if self.duration < 0.0:
            raise ValueError(f"Transition duration must be >= 0.0, got {self.duration}.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize transition specification into a JSON-compatible dictionary."""
        return {"kind": self.kind, "duration": self.duration}


def _eval_prop(prop: AnimatableFloat, local_t: float) -> float:
    """Evaluate a static float or keyframed animation track at ``local_t``."""
    if isinstance(prop, list):
        return interpolate_keyframes(prop, local_t)
    return float(prop)


def _serialize_prop(prop: AnimatableFloat) -> float | list[dict[str, Any]]:
    """Serialize a static float or keyframe list."""
    if isinstance(prop, list):
        return [kf.to_dict() for kf in prop]
    return float(prop)


@dataclass(slots=True)
class Clip:
    """Represent a timed visual element placed on a ``Timeline`` ``Track``.

    Parameters
    ----------
    source : ClipSource
        ``Canvas`` (or ``RenderableCanvas``), ``PIL.Image.Image``, or ``FillSpec`` backdrop.
    start : float, default=0.0
        Clip start timestamp in seconds.
    duration : float, default=1.0
        Clip duration in seconds (must be ``> 0.0``).
    x : float or list[Keyframe], default=0.0
        Horizontal pixel offset (static or keyframed).
    y : float or list[Keyframe], default=0.0
        Vertical pixel offset (static or keyframed).
    opacity : float or list[Keyframe], default=1.0
        Opacity in ``[0.0, 1.0]`` (static or keyframed).
    scale : float or list[Keyframe], default=1.0
        Uniform scale multiplier (static or keyframed).
    rotation : float or list[Keyframe], default=0.0
        Clockwise rotation in degrees (static or keyframed).
    transition_in : Transition or None, default=None
        Optional entry transition (``"cut"``, ``"crossfade"``, or ``"slide_left"``).
    id : str, optional
        Unique clip identifier.
    """

    source: ClipSource
    start: float = 0.0
    duration: float = 1.0
    x: AnimatableFloat = 0.0
    y: AnimatableFloat = 0.0
    opacity: AnimatableFloat = 1.0
    scale: AnimatableFloat = 1.0
    rotation: AnimatableFloat = 0.0
    transition_in: Transition | None = None
    id: str = field(default_factory=_default_clip_id)

    def __post_init__(self) -> None:
        """Validate non-negative start and positive clip duration."""
        if self.start < 0.0:
            raise ValueError(f"Clip {self.id!r} start must be >= 0.0, got {self.start}.")
        if self.duration <= 0.0:
            raise ValueError(f"Clip {self.id!r} duration must be > 0.0, got {self.duration}.")

    @property
    def end(self) -> float:
        """Return the exclusive end timestamp (``start + duration``) in seconds."""
        return self.start + self.duration

    def is_active(self, t: float) -> bool:
        """Return ``True`` when timeline timestamp ``t`` falls inside ``[start, end)``."""
        return self.start <= t < self.end or (t == self.end and t == self.start)

    def evaluate_transform(self, t: float) -> dict[str, float]:
        """Evaluate animated ``x``, ``y``, ``opacity``, ``scale``, and ``rotation`` at ``t``."""
        local_t = max(0.0, t - self.start)
        return {
            "x": _eval_prop(self.x, local_t),
            "y": _eval_prop(self.y, local_t),
            "opacity": max(0.0, min(1.0, _eval_prop(self.opacity, local_t))),
            "scale": max(0.01, _eval_prop(self.scale, local_t)),
            "rotation": _eval_prop(self.rotation, local_t),
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialize clip metadata and animated property tracks into a JSON-compatible dict."""
        if isinstance(self.source, RenderableCanvas):
            src_desc: Any = f"Canvas({self.source.id}, {self.source.width}x{self.source.height})"
        elif isinstance(self.source, TimeRenderable):
            src_desc = type(self.source).__name__
        elif isinstance(self.source, Image.Image):
            src_desc = f"PIL.Image({self.source.width}x{self.source.height})"
        else:
            src_desc = serialize_fill(self.source)
        return {
            "id": self.id,
            "source": src_desc,
            "start": self.start,
            "duration": self.duration,
            "end": self.end,
            "x": _serialize_prop(self.x),
            "y": _serialize_prop(self.y),
            "opacity": _serialize_prop(self.opacity),
            "scale": _serialize_prop(self.scale),
            "rotation": _serialize_prop(self.rotation),
            "transition_in": self.transition_in.to_dict() if self.transition_in else None,
        }


@dataclass(slots=True)
class Track:
    """Represent a z-ordered timeline layer track holding sequential or timed ``Clip`` objects."""

    id: str = field(default_factory=_default_track_id)
    z_index: int = 0
    clips: list[Clip] = field(default_factory=list)
    _cursor: float = 0.0

    @property
    def cursor(self) -> float:
        """Return the current sequential append timestamp cursor in seconds."""
        max_end = max((c.end for c in self.clips), default=0.0)
        return max(self._cursor, max_end)

    def add_pause(self, seconds: float) -> Track:
        """Advance the sequential choreography cursor by ``seconds`` of empty pause."""
        if seconds < 0.0:
            raise ValueError(f"Pause duration must be >= 0.0, got {seconds}.")
        self._cursor = self.cursor + float(seconds)
        return self

    def append_clip(
        self,
        source: ClipSource,
        duration: float,
        *,
        transition: Transition | None = None,
        overlap_transition: float = 0.0,
        x: AnimatableFloat = 0.0,
        y: AnimatableFloat = 0.0,
        opacity: AnimatableFloat = 1.0,
        scale: AnimatableFloat = 1.0,
        rotation: AnimatableFloat = 0.0,
        id: str | None = None,
    ) -> Clip:
        """Append a ``Clip`` sequentially at the track cursor without manual timestamp math."""
        if overlap_transition < 0.0:
            raise ValueError(f"overlap_transition must be >= 0.0, got {overlap_transition}.")
        start_t = max(0.0, self.cursor - float(overlap_transition))
        clip = Clip(
            source=source,
            start=start_t,
            duration=duration,
            x=x,
            y=y,
            opacity=opacity,
            scale=scale,
            rotation=rotation,
            transition_in=transition,
            id=id if id is not None else _default_clip_id(),
        )
        self.clips.append(clip)
        self._cursor = max(self._cursor, clip.end)
        return clip

    def set_clip_duration(self, clip_id: str, new_duration: float) -> Clip:
        """Resize ``clip_id`` to ``new_duration`` and ripple-shift all downstream clips."""
        if new_duration <= 0.0:
            raise ValueError(f"new_duration must be > 0.0, got {new_duration}.")
        ordered = sorted(self.clips, key=lambda c: c.start)
        target_idx: int | None = None
        for idx, clip in enumerate(ordered):
            if clip.id == clip_id:
                target_idx = idx
                break
        if target_idx is None:
            raise KeyError(f"Clip {clip_id!r} not found on track {self.id!r}.")

        target = ordered[target_idx]
        delta = float(new_duration) - target.duration
        target.duration = float(new_duration)
        for downstream in ordered[target_idx + 1 :]:
            downstream.start = max(0.0, downstream.start + delta)
        self._cursor = max(0.0, self._cursor + delta)
        return target

    def to_dict(self) -> dict[str, Any]:
        """Serialize track ordering and clips into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "z_index": self.z_index,
            "clip_count": len(self.clips),
            "clips": [clip.to_dict() for clip in sorted(self.clips, key=lambda c: c.start)],
        }


__all__ = ["AnimatableFloat", "Clip", "ClipSource", "Track", "Transition"]
