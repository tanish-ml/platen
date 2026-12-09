"""2D virtual camera rig supporting keyframed zoom, pan, and rotation on ``Timeline``."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from PIL import Image

from openstudio.timeline.keyframes import Easing, Keyframe, interpolate_keyframes


@dataclass(slots=True)
class Camera2D:
    """Animate 2D camera pan (``x``, ``y``), ``zoom``, and ``rotation`` across a timeline.

    Parameters
    ----------
    x_keyframes : list[Keyframe], optional
        Horizontal camera pan offsets in pixels (positive pans camera right).
    y_keyframes : list[Keyframe], optional
        Vertical camera pan offsets in pixels (positive pans camera down).
    zoom_keyframes : list[Keyframe], optional
        Zoom scale factors (``1.0`` = identity, ``> 1.0`` zooms in).
    rotation_keyframes : list[Keyframe], optional
        Camera rotation angles in degrees.
    """

    x_keyframes: list[Keyframe] = field(default_factory=list)
    y_keyframes: list[Keyframe] = field(default_factory=list)
    zoom_keyframes: list[Keyframe] = field(default_factory=list)
    rotation_keyframes: list[Keyframe] = field(default_factory=list)

    def add_keyframe(
        self,
        time: float,
        *,
        x: float | None = None,
        y: float | None = None,
        zoom: float | None = None,
        rotation: float | None = None,
        easing: Easing | str = Easing.LINEAR,
    ) -> Camera2D:
        """Register one or more camera transform keyframes at timestamp ``time``.

        Parameters
        ----------
        time : float
            Keyframe timestamp in seconds (must be ``>= 0.0``).
        x : float or None, default=None
            Optional horizontal pan offset in pixels.
        y : float or None, default=None
            Optional vertical pan offset in pixels.
        zoom : float or None, default=None
            Optional positive zoom factor (``> 0.0``).
        rotation : float or None, default=None
            Optional rotation angle in degrees.
        easing : Easing or str, default=Easing.LINEAR
            Easing curve from this keyframe to the next keyframe.

        Returns
        -------
        Camera2D
            This ``Camera2D`` instance for fluent chaining.
        """
        if zoom is not None and zoom <= 0.0:
            raise ValueError(f"Camera2D zoom must be > 0.0, got {zoom}.")
        if x is not None:
            self.x_keyframes.append(Keyframe(time=time, value=float(x), easing=easing))
        if y is not None:
            self.y_keyframes.append(Keyframe(time=time, value=float(y), easing=easing))
        if zoom is not None:
            self.zoom_keyframes.append(Keyframe(time=time, value=float(zoom), easing=easing))
        if rotation is not None:
            self.rotation_keyframes.append(
                Keyframe(time=time, value=float(rotation), easing=easing)
            )
        return self

    def evaluate(self, t: float) -> dict[str, float]:
        """Evaluate camera ``x``, ``y``, ``zoom``, and ``rotation`` at timestamp ``t``."""
        return {
            "x": interpolate_keyframes(self.x_keyframes, t, default=0.0),
            "y": interpolate_keyframes(self.y_keyframes, t, default=0.0),
            "zoom": max(0.05, interpolate_keyframes(self.zoom_keyframes, t, default=1.0)),
            "rotation": interpolate_keyframes(self.rotation_keyframes, t, default=0.0),
        }

    def is_identity(self, t: float) -> bool:
        """Return ``True`` if camera transform at ``t`` is an exact no-op."""
        vals = self.evaluate(t)
        return (
            abs(vals["x"]) < 1e-6
            and abs(vals["y"]) < 1e-6
            and abs(vals["zoom"] - 1.0) < 1e-6
            and abs(vals["rotation"]) < 1e-6
        )

    def apply_to_frame(self, frame: Image.Image, t: float) -> Image.Image:
        """Apply evaluated camera zoom, pan, and rotation to ``frame`` at timestamp ``t``.

        Parameters
        ----------
        frame : PIL.Image.Image
            Composited RGBA video frame.
        t : float
            Evaluation timestamp in seconds.

        Returns
        -------
        PIL.Image.Image
            Transformed RGBA frame with identical ``(width, height)``.
        """
        if self.is_identity(t):
            return frame

        vals = self.evaluate(t)
        w, h = frame.size
        cx = w / 2.0
        cy = h / 2.0
        inv_zoom = 1.0 / vals["zoom"]
        rad = math.radians(vals["rotation"])
        cos_a = math.cos(rad) * inv_zoom
        sin_a = math.sin(rad) * inv_zoom

        # Inverse affine mapping from output pixel (ox, oy) to source pixel (sx, sy)
        # Pan (x, y) shifts camera center in source space.
        src_cx = cx + vals["x"]
        src_cy = cy + vals["y"]
        a = cos_a
        b = -sin_a
        c = src_cx - a * cx - b * cy
        d = sin_a
        e = cos_a
        f = src_cy - d * cx - e * cy

        return frame.transform(
            (w, h),
            Image.Transform.AFFINE,
            (a, b, c, d, e, f),
            resample=Image.Resampling.BICUBIC,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize all camera keyframe tracks into a JSON-compatible dictionary."""
        return {
            "x": [kf.to_dict() for kf in self.x_keyframes],
            "y": [kf.to_dict() for kf in self.y_keyframes],
            "zoom": [kf.to_dict() for kf in self.zoom_keyframes],
            "rotation": [kf.to_dict() for kf in self.rotation_keyframes],
        }


__all__ = ["Camera2D"]
