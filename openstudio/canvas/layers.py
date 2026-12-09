"""Typed 2D scene-graph layer models for shapes, typography, and raster images."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from openstudio.canvas.effects import BlendMode, ColorAdjustment, DropShadow
from openstudio.core.fonts import FontStyle
from openstudio.core.geometry import Rect


@dataclass(slots=True)
class Layer:
    """Represent a base positioned visual element inside a ``Canvas`` scene graph.

    Parameters
    ----------
    id : str
        Unique layer identifier within its parent ``Canvas``.
    x : float, default=0.0
        Left edge X coordinate in canvas pixels.
    y : float, default=0.0
        Top edge Y coordinate in canvas pixels.
    width : float, default=100.0
        Bounding-box width in pixels.
    height : float, default=100.0
        Bounding-box height in pixels.
    opacity : float, default=1.0
        Layer alpha multiplier in ``[0.0, 1.0]``.
    blend_mode : BlendMode, default=BlendMode.NORMAL
        Compositing blend mode against underlying backdrop pixels.
    shadow : DropShadow or None, default=None
        Optional drop-shadow effect rendered behind the layer.
    adjustment : ColorAdjustment or None, default=None
        Optional tonal/color adjustment filter applied to the layer.
    z_index : int, default=0
        Stacking order index (higher values render on top).
    visible : bool, default=True
        Whether the layer participates in rendering and spatial assertions.
    """

    id: str
    x: float = 0.0
    y: float = 0.0
    width: float = 100.0
    height: float = 100.0
    opacity: float = 1.0
    blend_mode: BlendMode = BlendMode.NORMAL
    shadow: DropShadow | None = None
    adjustment: ColorAdjustment | None = None
    z_index: int = 0
    visible: bool = True

    @property
    def bounds(self) -> Rect:
        """Return the axis-aligned ``Rect`` bounding box of the layer."""
        return Rect(x=self.x, y=self.y, width=self.width, height=self.height)

    def to_dict(self) -> dict[str, Any]:
        """Serialize layer attributes and geometry into a JSON-compatible dictionary.

        Returns
        -------
        dict[str, Any]
            Structured dictionary describing the layer state.
        """
        raise NotImplementedError("Phase 0 stub: Layer.to_dict is implemented in Phase 2.")


@dataclass(slots=True)
class ShapeLayer(Layer):
    """Represent a vector geometric primitive layer (rectangle, ellipse, polygon, line).

    Parameters
    ----------
    shape_kind : str, default="rect"
        Geometric shape primitive (``"rect"``, ``"ellipse"``, ``"polygon"``, or ``"line"``).
    fill : str or None, default="#3B82F6"
        Hex color fill string, or ``None`` for transparent fill.
    stroke : str or None, default=None
        Hex color stroke outline string, or ``None`` for no outline.
    stroke_width : float, default=0.0
        Outline thickness in pixels.
    corner_radius : float, default=0.0
        Rounded-rectangle corner radius in pixels.
    points : tuple[tuple[float, float], ...] or None, default=None
        Vertex coordinates for ``"polygon"`` or ``"line"`` primitives.
    """

    shape_kind: str = "rect"
    fill: str | None = "#3B82F6"
    stroke: str | None = None
    stroke_width: float = 0.0
    corner_radius: float = 0.0
    points: tuple[tuple[float, float], ...] | None = None


@dataclass(slots=True)
class TextLayer(Layer):
    """Represent a single- or multi-line typographic layer backed by ``FontRegistry``.

    Parameters
    ----------
    text : str, default=""
        UTF-8 text string rendered by the layer.
    font_family : str, default="sans"
        Logical font family resolved via ``FontRegistry`` (``"sans"``, ``"serif"``, ``"mono"``).
    font_style : FontStyle, default=FontStyle.REGULAR
        Font weight and posture variant.
    font_size : int, default=32
        Font size in pixels.
    color : str, default="#0F172A"
        Hex foreground text color string.
    max_width : float or None, default=None
        Optional word-wrap width limit in pixels.
    line_height : float, default=1.25
        Line-spacing multiplier relative to ``font_size``.
    text_align : str, default="left"
        Horizontal line alignment (``"left"``, ``"center"``, or ``"right"``).
    """

    text: str = ""
    font_family: str = "sans"
    font_style: FontStyle = FontStyle.REGULAR
    font_size: int = 32
    color: str = "#0F172A"
    max_width: float | None = None
    line_height: float = 1.25
    text_align: str = "left"


@dataclass(slots=True)
class ImageLayer(Layer):
    """Represent a raster image layer sourced from Pillow, NumPy, or disk path.

    Parameters
    ----------
    source : Image.Image or NDArray[np.uint8] or Path or str, default=""
        Raster source object or filesystem image path.
    fit : str, default="contain"
        Aspect-ratio scaling strategy (``"contain"``, ``"cover"``, or ``"fill"``).
    corner_radius : float, default=0.0
        Optional alpha-mask rounded corner radius in pixels.
    """

    source: Image.Image | NDArray[np.uint8] | Path | str = ""
    fit: str = "contain"
    corner_radius: float = 0.0


__all__ = ["ImageLayer", "Layer", "ShapeLayer", "TextLayer"]
