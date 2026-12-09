"""Layer compositing blend modes, drop shadows, and color adjustment primitives."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class BlendMode(StrEnum):
    """Enumerate supported 2D porter-duff and separable RGB blend modes."""

    NORMAL = "normal"
    MULTIPLY = "multiply"
    SCREEN = "screen"
    OVERLAY = "overlay"


@dataclass(frozen=True, slots=True)
class DropShadow:
    """Specify a Gaussian drop-shadow effect rendered beneath a canvas layer.

    Parameters
    ----------
    offset_x : float, default=0.0
        Horizontal shadow displacement in pixels.
    offset_y : float, default=8.0
        Vertical shadow displacement in pixels.
    blur_radius : float, default=16.0
        Gaussian blur radius in pixels.
    color : str, default="#000000"
        Hex RGB/RGBA color string for the shadow tint.
    opacity : float, default=0.25
        Shadow alpha multiplier in ``[0.0, 1.0]``.
    """

    offset_x: float = 0.0
    offset_y: float = 8.0
    blur_radius: float = 16.0
    color: str = "#000000"
    opacity: float = 0.25


@dataclass(frozen=True, slots=True)
class ColorAdjustment:
    """Specify non-destructive tonal and color enhancements for a canvas layer.

    Parameters
    ----------
    brightness : float, default=1.0
        Brightness factor where ``1.0`` preserves original luminance.
    contrast : float, default=1.0
        Contrast factor where ``1.0`` preserves original dynamic range.
    saturation : float, default=1.0
        Chroma factor where ``0.0`` is grayscale and ``1.0`` is unchanged.
    sharpness : float, default=1.0
        Sharpness factor where ``1.0`` preserves original edge acutance.
    """

    brightness: float = 1.0
    contrast: float = 1.0
    saturation: float = 1.0
    sharpness: float = 1.0


__all__ = ["BlendMode", "ColorAdjustment", "DropShadow"]
