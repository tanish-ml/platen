"""Typed 2D scene-graph layer models for shapes, typography, and raster images."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from openstudio.canvas.adjustments import AdjustmentSpec, CurvesAdjustment
from openstudio.canvas.effects import (
    BlendMode,
    ColorAdjustment,
    DropShadow,
    FillSpec,
    LayerFilter,
    LayerStyle,
    serialize_fill,
)
from openstudio.canvas.vector import VectorPath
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
    layer_filter : LayerFilter or None, default=None
        Optional spatial raster filter (blur, sharpen, vignette).
    rotation : float, default=0.0
        Clockwise rotation angle in degrees around the layer center.
    scale : float, default=1.0
        Uniform scale factor applied around the layer center (must be ``> 0``).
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
    layer_filter: LayerFilter | None = None
    rotation: float = 0.0
    scale: float = 1.0
    z_index: int = 0
    visible: bool = True
    locked: bool = False
    layer_style: LayerStyle | None = None
    clip_to: str | None = None

    def __post_init__(self) -> None:
        """Validate layer geometry, scale, and opacity constraints."""
        if self.width < 0.0 or self.height < 0.0:
            raise ValueError(
                f"Layer {self.id!r} dimensions must be non-negative, "
                f"got width={self.width}, height={self.height}."
            )
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError(f"Layer {self.id!r} opacity must be in [0.0, 1.0], got {self.opacity}")
        if self.scale <= 0.0:
            raise ValueError(f"Layer {self.id!r} scale must be > 0.0, got {self.scale}.")

    @property
    def bounds(self) -> Rect:
        """Return the axis-aligned ``Rect`` bounding box including scale and rotation."""
        if self.rotation == 0.0 and self.scale == 1.0:
            return Rect(x=self.x, y=self.y, width=self.width, height=self.height)
        cx = self.x + self.width / 2.0
        cy = self.y + self.height / 2.0
        sw = self.width * self.scale
        sh = self.height * self.scale
        rad = math.radians(self.rotation)
        cos_a = abs(math.cos(rad))
        sin_a = abs(math.sin(rad))
        rot_w = sw * cos_a + sh * sin_a
        rot_h = sw * sin_a + sh * cos_a
        return Rect(x=cx - rot_w / 2.0, y=cy - rot_h / 2.0, width=rot_w, height=rot_h)

    def to_dict(self) -> dict[str, Any]:
        """Serialize layer attributes and geometry into a JSON-compatible dictionary.

        Returns
        -------
        dict[str, Any]
            Structured dictionary describing the layer state.
        """
        return {
            "id": self.id,
            "type": type(self).__name__,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "bounds": self.bounds.to_dict(),
            "opacity": self.opacity,
            "blend_mode": str(self.blend_mode),
            "shadow": asdict(self.shadow) if self.shadow is not None else None,
            "adjustment": asdict(self.adjustment) if self.adjustment is not None else None,
            "layer_filter": asdict(self.layer_filter) if self.layer_filter is not None else None,
            "rotation": self.rotation,
            "scale": self.scale,
            "z_index": self.z_index,
            "visible": self.visible,
            "locked": self.locked,
            "layer_style": asdict(self.layer_style) if self.layer_style is not None else None,
            "clip_to": self.clip_to,
        }


@dataclass(slots=True)
class ShapeLayer(Layer):
    """Represent a vector geometric primitive layer (rectangle, ellipse, polygon, line).

    Parameters
    ----------
    shape_kind : str, default="rect"
        Geometric shape primitive (``"rect"``, ``"ellipse"``, ``"circle"``, ``"polygon"``,
        or ``"line"``).
    fill : FillSpec or None, default="#3B82F6"
        Hex color fill string, ``LinearGradient``, ``RadialGradient``, or ``None``.
    stroke : str or None, default=None
        Hex color stroke outline string, or ``None`` for no outline.
    stroke_width : float, default=0.0
        Outline thickness in pixels.
    corner_radius : float, default=0.0
        Rounded-rectangle corner radius in pixels.
    points : tuple[tuple[float, float], ...] or None, default=None
        Vertex coordinates for ``"polygon"`` or ``"line"`` primitives.
    clip_shape : str or None, default=None
        Optional clipping mask (``"circle"``, ``"ellipse"``, or ``"rounded_rect"``).
    """

    shape_kind: str = "rect"
    fill: FillSpec | None = "#3B82F6"
    stroke: str | None = None
    stroke_width: float = 0.0
    corner_radius: float = 0.0
    points: tuple[tuple[float, float], ...] | None = None
    clip_shape: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize shape layer geometry and styling into a JSON-compatible dictionary.

        Returns
        -------
        dict[str, Any]
            Structured dictionary describing the shape layer.
        """
        data = Layer.to_dict(self)
        data.update(
            {
                "shape_kind": self.shape_kind,
                "fill": serialize_fill(self.fill),
                "stroke": self.stroke,
                "stroke_width": self.stroke_width,
                "corner_radius": self.corner_radius,
                "points": [list(pt) for pt in self.points] if self.points is not None else None,
                "clip_shape": self.clip_shape,
            }
        )
        return data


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
    auto_contrast_pill: bool = False

    def __post_init__(self) -> None:
        """Validate text layer base constraints and alignment option."""
        Layer.__post_init__(self)
        if self.text_align not in {"left", "center", "right"}:
            raise ValueError(
                f"text_align must be 'left', 'center', or 'right', got {self.text_align!r}."
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize text layer geometry and typography into a JSON-compatible dictionary.

        Returns
        -------
        dict[str, Any]
            Structured dictionary describing the text layer.
        """
        data = Layer.to_dict(self)
        data.update(
            {
                "text": self.text,
                "font_family": self.font_family,
                "font_style": str(self.font_style),
                "font_size": self.font_size,
                "color": self.color,
                "max_width": self.max_width,
                "line_height": self.line_height,
                "text_align": self.text_align,
                "auto_contrast_pill": self.auto_contrast_pill,
            }
        )
        return data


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
    clip_shape : str or None, default=None
        Optional clipping mask (``"circle"``, ``"ellipse"``, or ``"rounded_rect"``).
    """

    source: Image.Image | NDArray[np.uint8] | Path | str = ""
    fit: str = "contain"
    corner_radius: float = 0.0
    clip_shape: str | None = None
    crop_rect: Rect | None = None
    focal_point: tuple[float, float] = (0.5, 0.5)

    def __post_init__(self) -> None:
        """Validate image layer base constraints, scaling fit mode, and focal point."""
        Layer.__post_init__(self)
        if self.fit not in {"contain", "cover", "fill"}:
            raise ValueError(f"fit must be 'contain', 'cover', or 'fill', got {self.fit!r}.")
        fx, fy = self.focal_point
        if not (0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0):
            raise ValueError(
                f"focal_point coordinates must be in [0.0, 1.0], got {self.focal_point}."
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize image layer geometry and source metadata into a JSON-compatible dict.

        Returns
        -------
        dict[str, Any]
            Structured dictionary describing the image layer without raw pixel bytes.
        """
        data = Layer.to_dict(self)
        if isinstance(self.source, Image.Image):
            source_meta: str = f"PIL.Image({self.source.width}x{self.source.height})"
        elif isinstance(self.source, np.ndarray):
            source_meta = f"ndarray{tuple(self.source.shape)}"
        else:
            source_meta = str(self.source)
        data.update(
            {
                "source": source_meta,
                "fit": self.fit,
                "corner_radius": self.corner_radius,
                "clip_shape": self.clip_shape,
                "crop_rect": self.crop_rect.to_dict() if self.crop_rect is not None else None,
                "focal_point": [self.focal_point[0], self.focal_point[1]],
            }
        )
        return data


@dataclass(slots=True)
class GroupLayer(Layer):
    """Represent a hierarchical container grouping multiple child layer IDs.

    Parameters
    ----------
    children : list[str], optional
        Ordered list of child layer IDs controlled as a single composite group.
    """

    children: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize group container metadata and child IDs into a JSON-compatible dict."""
        data = Layer.to_dict(self)
        data["children"] = list(self.children)
        return data


@dataclass(frozen=True, slots=True)
class TextSpan:
    """Represent an inline styled text run inside a ``RichTextLayer``.

    Parameters
    ----------
    text : str
        UTF-8 text content of this span.
    color : str or None, default=None
        Optional hex foreground override; inherits parent layer color when ``None``.
    font_style : FontStyle or str or None, default=None
        Optional weight/posture override (e.g. ``FontStyle.BOLD``, ``"italic"``).
    underline : bool, default=False
        Whether to draw an underline beneath this span.
    highlight_bg : str or None, default=None
        Optional hex background highlight pill color behind this span.
    """

    text: str
    color: str | None = None
    font_style: FontStyle | str | None = None
    underline: bool = False
    highlight_bg: str | None = None

    def resolved_style(self) -> FontStyle:
        """Return the normalized ``FontStyle`` enum value for this span."""
        if self.font_style is None:
            return FontStyle.REGULAR
        return (
            self.font_style
            if isinstance(self.font_style, FontStyle)
            else FontStyle(self.font_style)
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize span attributes into a JSON-compatible dictionary."""
        return {
            "text": self.text,
            "color": self.color,
            "font_style": str(self.resolved_style()) if self.font_style is not None else None,
            "underline": self.underline,
            "highlight_bg": self.highlight_bg,
        }


@dataclass(slots=True)
class RichTextLayer(Layer):
    """Represent a mixed-style inline text layer composed of ordered ``TextSpan`` runs.

    Parameters
    ----------
    spans : tuple[TextSpan, ...], optional
        Ordered inline text spans with per-span colors, weights, underlines, and highlights.
    font_family : str, default="sans"
        Logical font family resolved via ``FontRegistry``.
    font_size : int, default=32
        Base font size in pixels.
    color : str, default="#0F172A"
        Default hex color inherited by spans that omit ``color``.
    max_width : float or None, default=None
        Optional word-wrap width limit in pixels.
    line_height : float, default=1.3
        Line-spacing multiplier relative to ``font_size``.
    text_align : str, default="left"
        Horizontal line alignment (``"left"``, ``"center"``, or ``"right"``).
    """

    spans: tuple[TextSpan, ...] = ()
    font_family: str = "sans"
    font_size: int = 32
    color: str = "#0F172A"
    max_width: float | None = None
    line_height: float = 1.3
    text_align: str = "left"

    def __post_init__(self) -> None:
        """Validate rich text layer alignment and base constraints."""
        Layer.__post_init__(self)
        if self.text_align not in {"left", "center", "right"}:
            raise ValueError(
                f"text_align must be 'left', 'center', or 'right', got {self.text_align!r}."
            )

    @property
    def plain_text(self) -> str:
        """Return concatenated plain text across all spans."""
        return "".join(span.text for span in self.spans)

    def to_dict(self) -> dict[str, Any]:
        """Serialize rich text spans and typography metadata into a JSON-compatible dict."""
        data = Layer.to_dict(self)
        data.update(
            {
                "spans": [span.to_dict() for span in self.spans],
                "plain_text": self.plain_text,
                "font_family": self.font_family,
                "font_size": self.font_size,
                "color": self.color,
                "max_width": self.max_width,
                "line_height": self.line_height,
                "text_align": self.text_align,
            }
        )
        return data


@dataclass(frozen=True, slots=True)
class ArrowHead:
    """Configure vector arrowheads rendered at the endpoints of a ``PathLayer``.

    Parameters
    ----------
    kind : str, default="triangle"
        Arrowhead style (``"triangle"`` or ``"open"``).
    size : float, default=12.0
        Arrowhead length in pixels.
    at_start : bool, default=False
        Draw an arrowhead at the start of the path.
    at_end : bool, default=True
        Draw an arrowhead at the end of the path.
    """

    kind: str = "triangle"
    size: float = 12.0
    at_start: bool = False
    at_end: bool = True

    def __post_init__(self) -> None:
        """Validate arrowhead kind and size."""
        if self.kind not in {"triangle", "open"}:
            raise ValueError(f"ArrowHead kind must be 'triangle' or 'open', got {self.kind!r}.")
        if self.size <= 0.0:
            raise ValueError(f"ArrowHead size must be > 0.0, got {self.size}.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize arrowhead configuration into a JSON-compatible dictionary."""
        return {
            "kind": self.kind,
            "size": self.size,
            "at_start": self.at_start,
            "at_end": self.at_end,
        }


@dataclass(slots=True)
class PathLayer(Layer):
    """Represent a vector polyline, quadratic Bezier curve, closed polygon, or arrow path.

    Parameters
    ----------
    points : tuple[tuple[float, float], ...], optional
        Ordered ``(x, y)`` canvas-space vertices for polylines or closed polygons.
    bezier_segments : tuple[tuple[tuple[float, float], ...], ...], optional
        Ordered quadratic Bezier triples ``(p0, control, p1)`` in canvas coordinates.
    closed : bool, default=False
        Close the path by connecting the final point back to the start point.
    fill : FillSpec or None, default=None
        Optional interior fill for closed paths.
    stroke : str or None, default="#38BDF8"
        Optional hex stroke color string.
    stroke_width : float, default=3.0
        Stroke thickness in pixels.
    dash_pattern : tuple[float, ...] or None, default=None
        Optional alternating ``(dash_len, gap_len, ...)`` pattern in pixels.
    arrow : ArrowHead or None, default=None
        Optional arrowhead specification for path endpoints.
    """

    points: tuple[tuple[float, float], ...] = ()
    bezier_segments: tuple[
        tuple[tuple[float, float], tuple[float, float], tuple[float, float]], ...
    ] = ()
    vector_path: VectorPath | None = None
    closed: bool = False
    fill: FillSpec | None = None
    stroke: str | None = "#38BDF8"
    stroke_width: float = 3.0
    dash_pattern: tuple[float, ...] | None = None
    arrow: ArrowHead | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize path geometry, stroke, dashes, and arrowheads into a JSON dict."""
        data = Layer.to_dict(self)
        data.update(
            {
                "points": [list(pt) for pt in self.points],
                "bezier_segments": [[list(p) for p in seg] for seg in self.bezier_segments],
                "vector_path_d": self.vector_path.to_svg_d()
                if self.vector_path is not None
                else None,
                "closed": self.closed,
                "fill": serialize_fill(self.fill),
                "stroke": self.stroke,
                "stroke_width": self.stroke_width,
                "dash_pattern": list(self.dash_pattern) if self.dash_pattern is not None else None,
                "arrow": self.arrow.to_dict() if self.arrow is not None else None,
            }
        )
        return data


@dataclass(slots=True)
class TextOnPathLayer(Layer):
    """Represent typographic glyphs placed tangentially along a ``VectorPath``.

    Parameters
    ----------
    text : str, default=""
        UTF-8 text string rendered along the curve.
    path : VectorPath, optional
        Guide ``VectorPath`` defining glyph positions and tangent rotations.
    font_family : str, default="sans"
        Logical font family resolved via ``FontRegistry``.
    font_style : FontStyle, default=FontStyle.REGULAR
        Font weight and posture variant.
    font_size : int, default=24
        Font size in pixels.
    color : str, default="#F8FAFC"
        Hex foreground text color string.
    start_offset : float, default=0.0
        Arc-length offset in pixels along the guide path before placing the first glyph.
    letter_spacing : float, default=0.0
        Extra horizontal tracking in pixels between consecutive glyphs.
    """

    text: str = ""
    path: VectorPath = field(default_factory=VectorPath)
    font_family: str = "sans"
    font_style: FontStyle = FontStyle.REGULAR
    font_size: int = 24
    color: str = "#F8FAFC"
    start_offset: float = 0.0
    letter_spacing: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize text-on-path attributes and SVG path string into a JSON dict."""
        data = Layer.to_dict(self)
        data.update(
            {
                "text": self.text,
                "path_d": self.path.to_svg_d(),
                "font_family": self.font_family,
                "font_style": str(self.font_style),
                "font_size": self.font_size,
                "color": self.color,
                "start_offset": self.start_offset,
                "letter_spacing": self.letter_spacing,
            }
        )
        return data


@dataclass(slots=True)
class AdjustmentLayer(Layer):
    """Represent a non-destructive Photoshop-style adjustment layer.

    When ``clip_to_layer_id`` is ``None``, the adjustment modifies all composited
    layers beneath it in the z-order stack. When ``clip_to_layer_id`` references
    a sibling layer ID, the adjustment applies exclusively to that target layer.

    Parameters
    ----------
    adjustment_spec : AdjustmentSpec
        Adjustment definition (``CurvesAdjustment``, ``LevelsAdjustment``,
        ``HSLAdjustment``, or ``GradientMapAdjustment``).
    clip_to_layer_id : str or None, default=None
        Optional sibling layer ID to restrict the adjustment exclusively to that layer.
    """

    adjustment_spec: AdjustmentSpec = field(default_factory=CurvesAdjustment)
    clip_to_layer_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize adjustment layer metadata into a JSON-compatible dictionary."""
        data = Layer.to_dict(self)
        data.update(
            {
                "adjustment_spec": self.adjustment_spec.to_dict(),
                "clip_to_layer_id": self.clip_to_layer_id,
            }
        )
        return data


__all__ = [
    "AdjustmentLayer",
    "ArrowHead",
    "GroupLayer",
    "ImageLayer",
    "Layer",
    "PathLayer",
    "RichTextLayer",
    "ShapeLayer",
    "TextLayer",
    "TextOnPathLayer",
    "TextSpan",
]
