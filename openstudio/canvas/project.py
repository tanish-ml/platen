"""Headless 2D vector/raster ``Canvas`` project API with anchoring and spatial assertions."""

from __future__ import annotations

import base64
import copy
import io
import json
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from openstudio.canvas.effects import (
    BlendMode,
    ColorAdjustment,
    DropShadow,
    FillSpec,
    LayerFilter,
    LinearGradient,
    RadialGradient,
    deserialize_fill,
    extract_palette_from_image,
    parse_hex_color,
    serialize_fill,
)
from openstudio.canvas.layers import (
    ArrowHead,
    GroupLayer,
    ImageLayer,
    Layer,
    PathLayer,
    RichTextLayer,
    ShapeLayer,
    TextLayer,
    TextSpan,
)
from openstudio.canvas.layout_containers import FlexContainer
from openstudio.canvas.renderer import CanvasRenderer, _load_source_image, layout_rich_text
from openstudio.core.errors import (
    ContrastError,
    InvalidTransactionError,
    LayerNotFoundError,
    LayerOverlapError,
    OpenStudioError,
    SpatialBoundsError,
    UnsupportedGlyphError,
)
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.core.geometry import (
    Anchor,
    Padding,
    Rect,
    align_rect,
    place_rect_above,
    place_rect_below,
    place_rect_left_of,
    place_rect_right_of,
)
from openstudio.core.graph import StateDiff, TransactionRecord, VersionedStateGraph
from openstudio.core.ipc import ViewportEvent
from openstudio.core.session import Session
from openstudio.core.theme import BrandTheme


def _clone_layer_map(layers: dict[str, Layer]) -> dict[str, Layer]:
    """Deep-copy a layer dictionary while preserving Pillow and NumPy image buffers."""
    cloned: dict[str, Layer] = {}
    for layer_id, layer in layers.items():
        if isinstance(layer, ImageLayer):
            src = layer.source
            if isinstance(src, Image.Image):
                src_copy: Image.Image | NDArray[np.uint8] | Path | str = src.copy()
            elif isinstance(src, np.ndarray):
                src_copy = src.copy()
            else:
                src_copy = src
            cloned[layer_id] = ImageLayer(
                id=layer.id,
                x=layer.x,
                y=layer.y,
                width=layer.width,
                height=layer.height,
                opacity=layer.opacity,
                blend_mode=layer.blend_mode,
                shadow=layer.shadow,
                adjustment=layer.adjustment,
                layer_filter=layer.layer_filter,
                rotation=layer.rotation,
                scale=layer.scale,
                z_index=layer.z_index,
                visible=layer.visible,
                locked=layer.locked,
                source=src_copy,
                fit=layer.fit,
                corner_radius=layer.corner_radius,
                clip_shape=layer.clip_shape,
                crop_rect=layer.crop_rect,
                focal_point=layer.focal_point,
            )
        else:
            cloned[layer_id] = copy.deepcopy(layer)
    return cloned


def _infer_image_dimensions(
    source: Image.Image | NDArray[np.uint8] | Path | str,
) -> tuple[float, float]:
    """Infer intrinsic ``(width, height)`` from a Pillow image, NumPy array, or file path."""
    if isinstance(source, Image.Image):
        return (float(source.width), float(source.height))
    if isinstance(source, np.ndarray):
        if source.ndim < 2:
            raise ValueError(f"Expected 2D or 3D image array, got shape {source.shape}.")
        return (float(source.shape[1]), float(source.shape[0]))
    with Image.open(Path(source)) as img:
        return (float(img.width), float(img.height))


def _encode_preview_png_b64(image: Image.Image, max_dim: int = 960) -> str:
    """Encode a Pillow image into a compact base64 PNG string for IPC viewport previews."""
    preview = image
    if max(image.width, image.height) > max_dim:
        scale = max_dim / float(max(image.width, image.height))
        preview = image.resize(
            (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
            Image.Resampling.BILINEAR,
        )
    buf = io.BytesIO()
    preview.save(buf, format="PNG", compress_level=1)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _serialize_layer_for_project(layer: Layer) -> dict[str, Any]:
    """Serialize a layer into a lossless ``.osproj`` dictionary (embedding raster pixels)."""
    data = layer.to_dict()
    if isinstance(layer, ImageLayer):
        if isinstance(layer.source, Image.Image):
            buf = io.BytesIO()
            layer.source.convert("RGBA").save(buf, format="PNG")
            data["source_png_b64"] = base64.b64encode(buf.getvalue()).decode("ascii")
        elif isinstance(layer.source, np.ndarray):
            buf = io.BytesIO()
            Image.fromarray(layer.source).convert("RGBA").save(buf, format="PNG")
            data["source_png_b64"] = base64.b64encode(buf.getvalue()).decode("ascii")
        else:
            data["source_path"] = str(layer.source)
    return data


def _deserialize_layer_from_project(data: dict[str, Any]) -> Layer:
    """Reconstruct a typed ``Layer`` instance from a ``.osproj`` dictionary."""
    layer_type = data["type"]
    shadow = DropShadow(**data["shadow"]) if data.get("shadow") is not None else None
    adjustment = (
        ColorAdjustment(**data["adjustment"]) if data.get("adjustment") is not None else None
    )
    layer_filter = (
        LayerFilter(**data["layer_filter"]) if data.get("layer_filter") is not None else None
    )
    common: dict[str, Any] = {
        "id": str(data["id"]),
        "x": float(data.get("x", data["bounds"]["x"])),
        "y": float(data.get("y", data["bounds"]["y"])),
        "width": float(data.get("width", data["bounds"]["width"])),
        "height": float(data.get("height", data["bounds"]["height"])),
        "opacity": float(data.get("opacity", 1.0)),
        "blend_mode": BlendMode(str(data.get("blend_mode", "normal"))),
        "shadow": shadow,
        "adjustment": adjustment,
        "layer_filter": layer_filter,
        "rotation": float(data.get("rotation", 0.0)),
        "scale": float(data.get("scale", 1.0)),
        "z_index": int(data.get("z_index", 0)),
        "visible": bool(data.get("visible", True)),
        "locked": bool(data.get("locked", False)),
    }
    if layer_type == "ShapeLayer":
        pts_raw = data.get("points")
        pts = tuple((float(p[0]), float(p[1])) for p in pts_raw) if pts_raw is not None else None
        return ShapeLayer(
            **common,
            shape_kind=str(data.get("shape_kind", "rect")),
            fill=deserialize_fill(data.get("fill")),
            stroke=data.get("stroke"),
            stroke_width=float(data.get("stroke_width", 0.0)),
            corner_radius=float(data.get("corner_radius", 0.0)),
            points=pts,
            clip_shape=data.get("clip_shape"),
        )
    if layer_type == "TextLayer":
        return TextLayer(
            **common,
            text=str(data.get("text", "")),
            font_family=str(data.get("font_family", "sans")),
            font_style=FontStyle(str(data.get("font_style", "regular"))),
            font_size=int(data.get("font_size", 32)),
            color=str(data.get("color", "#0F172A")),
            max_width=float(data["max_width"]) if data.get("max_width") is not None else None,
            line_height=float(data.get("line_height", 1.25)),
            text_align=str(data.get("text_align", "left")),
        )
    if layer_type == "ImageLayer":
        source: Image.Image | str
        if "source_png_b64" in data:
            raw = base64.b64decode(data["source_png_b64"])
            with Image.open(io.BytesIO(raw)) as opened:
                source = opened.convert("RGBA")
        else:
            source = str(data.get("source_path", data.get("source", "")))
        cr_raw = data.get("crop_rect")
        crop_rect = (
            Rect(
                float(cr_raw["x"]),
                float(cr_raw["y"]),
                float(cr_raw["width"]),
                float(cr_raw["height"]),
            )
            if cr_raw is not None
            else None
        )
        fp_raw = data.get("focal_point", [0.5, 0.5])
        return ImageLayer(
            **common,
            source=source,
            fit=str(data.get("fit", "contain")),
            corner_radius=float(data.get("corner_radius", 0.0)),
            clip_shape=data.get("clip_shape"),
            crop_rect=crop_rect,
            focal_point=(float(fp_raw[0]), float(fp_raw[1])),
        )
    if layer_type == "GroupLayer":
        return GroupLayer(
            **common,
            children=[str(cid) for cid in data.get("children", [])],
        )
    raise ValueError(f"Unsupported serialized layer type {layer_type!r}.")


class Canvas:
    """Manage a transactional 2D layer scene graph with declarative spatial layout.

    Parameters
    ----------
    width : int, default=1920
        Canvas width in pixels.
    height : int, default=1080
        Canvas height in pixels.
    background : FillSpec, default="#FFFFFF"
        Base canvas background hex color string, ``LinearGradient``, or ``RadialGradient``.
    id : str or None, default=None
        Optional stable identifier; auto-generated when omitted.
    session : Session or None, default=None
        Optional workspace ``Session`` for automatic registration and live IPC updates.
    strict_bounds : bool, default=True
        Enforce ``assert_within_bounds()`` automatically when transactions commit.

    Examples
    --------
    >>> canvas = Canvas(1200, 630, background="#0F172A")
    >>> with canvas.transaction("hero_banner"):
    ...     title = canvas.add_text("OpenStudio", font_size=64, color="#FFFFFF")
    ...     canvas.align_to(title.id, anchor=Anchor.CENTER)
    """

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        background: FillSpec | None = None,
        *,
        id: str | None = None,
        session: Session | None = None,
        strict_bounds: bool = True,
        theme: BrandTheme | str | None = None,
    ) -> None:
        if width <= 0 or height <= 0:
            raise ValueError(f"Canvas dimensions must be positive, got {width}x{height}.")
        self._theme: BrandTheme | None = BrandTheme.resolve(theme) if theme is not None else None
        resolved_bg: FillSpec = (
            background
            if background is not None
            else (self._theme.background if self._theme is not None else "#FFFFFF")
        )
        if isinstance(resolved_bg, str):
            parse_hex_color(resolved_bg)
        self._id: str = id if id is not None else f"canvas_{uuid4().hex[:8]}"
        self._width: int = int(width)
        self._height: int = int(height)
        self._background: FillSpec = resolved_bg
        self._session: Session | None = session
        self._strict_bounds: bool = strict_bounds
        self._graph: VersionedStateGraph[dict[str, Layer]] = VersionedStateGraph(
            {},
            clone_fn=_clone_layer_map,
        )
        self._flex_containers: dict[str, FlexContainer] = {}
        if session is not None:
            session.register(self)

    def _layers_dict(self) -> dict[str, Layer]:
        """Return internal layer mapping for layout container reflow."""
        return self._graph.state

    def _reflow_flex_containers_for(self, layer_id: str) -> None:
        """Reflow any ``FlexContainer`` that manages ``layer_id``."""
        for container in self._flex_containers.values():
            if layer_id in container.children:
                container.reflow()

    @property
    def theme(self) -> BrandTheme | None:
        """Return the active ``BrandTheme`` design token preset, if configured."""
        return self._theme

    @property
    def id(self) -> str:
        """Return the unique identifier of this canvas."""
        return self._id

    @property
    def width(self) -> int:
        """Return the canvas width in pixels."""
        return self._width

    @property
    def height(self) -> int:
        """Return the canvas height in pixels."""
        return self._height

    @property
    def background(self) -> FillSpec:
        """Return the canvas background hex color string or gradient."""
        return self._background

    @property
    def strict_bounds(self) -> bool:
        """Return ``True`` when automatic transaction bounds checking is enabled."""
        return self._strict_bounds

    @property
    def version(self) -> int:
        """Return the current committed transaction version number."""
        return self._graph.version

    @property
    def bounds(self) -> Rect:
        """Return the canvas bounding ``Rect`` from ``(0, 0)`` to ``(width, height)``."""
        return Rect(0.0, 0.0, float(self._width), float(self._height))

    @property
    def layers(self) -> tuple[Layer, ...]:
        """Return all registered layers ordered by ascending ``z_index``."""
        return tuple(sorted(self._graph.state.values(), key=lambda layer: layer.z_index))

    def _next_z_index(self) -> int:
        if not self._graph.state:
            return 0
        return max(layer.z_index for layer in self._graph.state.values()) + 1

    def _register_layer(self, layer: Layer) -> None:
        self._graph.state[layer.id] = layer

    def _broadcast_commit(self, record: TransactionRecord, _state: dict[str, Layer]) -> None:
        if self._session is None or not self._session.enable_ipc:
            return
        preview_b64 = _encode_preview_png_b64(self.render_image())
        event = ViewportEvent(
            event_type="state_committed",
            artifact_id=self._id,
            artifact_kind="canvas",
            version=record.version,
            timestamp=record.timestamp,
            label=record.label,
            state=self.inspect_state(),
            diff=record.diff.to_dict(),
            preview_png_b64=preview_b64,
        )
        self._session.broadcast(event)

    def _broadcast_rollback(self, exc: BaseException, _state: dict[str, Layer]) -> None:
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
            artifact_kind="canvas",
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
        label: str = "canvas_edit",
        *,
        validate_bounds: bool | None = None,
        forbid_text_overlap: bool = False,
    ) -> Iterator[Canvas]:
        """Open an atomic copy-on-write mutation transaction on the canvas.

        Parameters
        ----------
        label : str, default="canvas_edit"
            Human- or agent-readable description of the edit batch.
        validate_bounds : bool or None, default=None
            Override ``strict_bounds`` invariant validation at commit time.
        forbid_text_overlap : bool, default=False
            Assert zero text-layer bounding-box collisions before committing.

        Yields
        ------
        Canvas
            This ``Canvas`` instance ready for transactional layer mutations.

        Raises
        ------
        SpatialBoundsError
            Raised on commit if any layer overflows canvas boundaries.
        LayerOverlapError
            Raised on commit when ``forbid_text_overlap=True`` and text layers collide.
        InvalidTransactionError
            Raised if transactions are nested on the same canvas.
        """
        check_bounds = self._strict_bounds if validate_bounds is None else validate_bounds

        def _validate(_state: dict[str, Layer]) -> None:
            if check_bounds:
                self.assert_within_bounds(padding=0.0)
            if forbid_text_overlap:
                self.assert_no_overlaps(only_text=True)

        with self._graph.transaction(
            label=label,
            validator=_validate,
            on_commit=self._broadcast_commit,
            on_rollback=self._broadcast_rollback,
        ):
            yield self

    def undo(self) -> bool:
        """Revert the canvas scene graph to the previous committed snapshot.

        Returns
        -------
        bool
            ``True`` if undone, ``False`` when already at the initial state.
        """
        return self._graph.undo()

    def redo(self) -> bool:
        """Re-apply the most recently undone canvas snapshot.

        Returns
        -------
        bool
            ``True`` if redone, ``False`` when no redo snapshots exist.
        """
        return self._graph.redo()

    def history(self) -> list[dict[str, Any]]:
        """Return serialized transaction history records for this canvas.

        Returns
        -------
        list[dict[str, Any]]
            Ordered list of committed ``TransactionRecord`` dictionaries.
        """
        return self._graph.inspect_history()

    def diff_versions(self, v1: int, v2: int) -> StateDiff:
        """Compute added, modified, and removed layer IDs between versions ``v1`` and ``v2``.

        Parameters
        ----------
        v1 : int
            Baseline version number.
        v2 : int
            Target version number.

        Returns
        -------
        StateDiff
            Structural diff between snapshots ``v1`` and ``v2``.
        """
        return self._graph.diff_versions(v1, v2)

    def add_shape(
        self,
        shape_kind: str = "rect",
        *,
        x: float = 0.0,
        y: float = 0.0,
        width: float = 100.0,
        height: float = 100.0,
        fill: FillSpec | None = "#3B82F6",
        stroke: str | None = None,
        stroke_width: float = 0.0,
        corner_radius: float = 0.0,
        points: list[tuple[float, float]] | None = None,
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        adjustment: ColorAdjustment | None = None,
        layer_filter: LayerFilter | None = None,
        rotation: float = 0.0,
        scale: float = 1.0,
        clip_shape: str | None = None,
        z_index: int | None = None,
        id: str | None = None,
    ) -> ShapeLayer:
        """Add a vector geometric ``ShapeLayer`` to the canvas scene graph.

        Parameters
        ----------
        shape_kind : str, default="rect"
            Primitive shape kind (``"rect"``, ``"ellipse"``, ``"circle"``, ``"polygon"``,
            or ``"line"``).
        x : float, default=0.0
            Initial left X coordinate in pixels.
        y : float, default=0.0
            Initial top Y coordinate in pixels.
        width : float, default=100.0
            Bounding-box width in pixels.
        height : float, default=100.0
            Bounding-box height in pixels.
        fill : FillSpec or None, default="#3B82F6"
            Hex color string, ``LinearGradient``, ``RadialGradient``, or ``None``.
        stroke : str or None, default=None
            Outline stroke hex color string, or ``None`` for no stroke.
        stroke_width : float, default=0.0
            Outline stroke thickness in pixels.
        corner_radius : float, default=0.0
            Rounded corner radius for ``"rect"`` shapes in pixels.
        points : list[tuple[float, float]] or None, default=None
            Explicit coordinate vertices for ``"polygon"`` or ``"line"`` shapes.
        opacity : float, default=1.0
            Layer opacity multiplier in ``[0.0, 1.0]``.
        blend_mode : BlendMode or str, default=BlendMode.NORMAL
            Layer blend mode against backdrop pixels.
        shadow : DropShadow or None, default=None
            Optional drop-shadow effect.
        adjustment : ColorAdjustment or None, default=None
            Optional tonal color adjustment filter.
        layer_filter : LayerFilter or None, default=None
            Optional raster blur/sharpen/vignette filter.
        rotation : float, default=0.0
            Clockwise rotation angle in degrees around layer center.
        scale : float, default=1.0
            Uniform scale multiplier around layer center.
        clip_shape : str or None, default=None
            Optional clipping mask (``"circle"``, ``"ellipse"``, or ``"rounded_rect"``).
        z_index : int or None, default=None
            Explicit stacking order; defaults to top of stack.
        id : str or None, default=None
            Optional deterministic layer ID.

        Returns
        -------
        ShapeLayer
            Newly created and registered ``ShapeLayer``.
        """
        layer_id = id if id is not None else f"shape_{uuid4().hex[:8]}"
        pts_tuple = tuple(points) if points is not None else None
        if pts_tuple and shape_kind.lower() in {"polygon", "line"}:
            xs = [pt[0] for pt in pts_tuple]
            ys = [pt[1] for pt in pts_tuple]
            x = min(xs)
            y = min(ys)
            width = max(1.0, max(xs) - x)
            height = max(1.0, max(ys) - y)
        layer = ShapeLayer(
            id=layer_id,
            x=float(x),
            y=float(y),
            width=float(width),
            height=float(height),
            opacity=float(opacity),
            blend_mode=BlendMode(str(blend_mode)),
            shadow=shadow,
            adjustment=adjustment,
            layer_filter=layer_filter,
            rotation=float(rotation),
            scale=float(scale),
            z_index=self._next_z_index() if z_index is None else int(z_index),
            shape_kind=shape_kind,
            fill=fill,
            stroke=stroke,
            stroke_width=float(stroke_width),
            corner_radius=float(corner_radius),
            points=pts_tuple,
            clip_shape=clip_shape,
        )
        self._register_layer(layer)
        return layer

    def add_text(
        self,
        text: str,
        *,
        x: float = 0.0,
        y: float = 0.0,
        font_family: str = "sans",
        font_style: FontStyle | str = FontStyle.REGULAR,
        font_size: int = 32,
        color: str = "#0F172A",
        max_width: float | None = None,
        line_height: float = 1.25,
        text_align: str = "left",
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        layer_filter: LayerFilter | None = None,
        rotation: float = 0.0,
        scale: float = 1.0,
        z_index: int | None = None,
        id: str | None = None,
    ) -> TextLayer:
        """Add an automatically measured typographic ``TextLayer`` to the canvas.

        Parameters
        ----------
        text : str
            UTF-8 string content to render.
        x : float, default=0.0
            Initial left X coordinate in pixels.
        y : float, default=0.0
            Initial top Y coordinate in pixels.
        font_family : str, default="sans"
            Logical font family resolved via ``FontRegistry``.
        font_style : FontStyle or str, default=FontStyle.REGULAR
            Font weight and posture variant.
        font_size : int, default=32
            Font size in pixels.
        color : str, default="#0F172A"
            Foreground hex color string.
        max_width : float or None, default=None
            Optional maximum wrapping width in pixels.
        line_height : float, default=1.25
            Line-spacing multiplier relative to ``font_size``.
        text_align : str, default="left"
            Horizontal alignment (``"left"``, ``"center"``, or ``"right"``).
        opacity : float, default=1.0
            Layer opacity multiplier in ``[0.0, 1.0]``.
        blend_mode : BlendMode or str, default=BlendMode.NORMAL
            Layer blend mode.
        shadow : DropShadow or None, default=None
            Optional drop-shadow effect.
        layer_filter : LayerFilter or None, default=None
            Optional raster blur/sharpen/vignette filter.
        rotation : float, default=0.0
            Clockwise rotation angle in degrees around layer center.
        scale : float, default=1.0
            Uniform scale multiplier around layer center.
        z_index : int or None, default=None
            Explicit stacking order; defaults to top of stack.
        id : str or None, default=None
            Optional deterministic layer ID.

        Returns
        -------
        TextLayer
            Newly measured and registered ``TextLayer``.
        """
        layer_id = id if id is not None else f"text_{uuid4().hex[:8]}"
        resolved_style = FontStyle(str(font_style))
        parse_hex_color(color)
        _, measured_w, measured_h = FontRegistry.wrap_and_measure_text(
            text,
            family=font_family,
            style=resolved_style,
            font_size=float(font_size),
            max_width=max_width,
            line_height=line_height,
        )
        layer = TextLayer(
            id=layer_id,
            x=float(x),
            y=float(y),
            width=float(measured_w),
            height=float(measured_h),
            opacity=float(opacity),
            blend_mode=BlendMode(str(blend_mode)),
            shadow=shadow,
            layer_filter=layer_filter,
            rotation=float(rotation),
            scale=float(scale),
            z_index=self._next_z_index() if z_index is None else int(z_index),
            text=text,
            font_family=font_family,
            font_style=resolved_style,
            font_size=int(font_size),
            color=color,
            max_width=max_width,
            line_height=float(line_height),
            text_align=text_align,
        )
        self._register_layer(layer)
        return layer

    def add_image(
        self,
        source: Image.Image | NDArray[np.uint8] | Path | str,
        *,
        x: float = 0.0,
        y: float = 0.0,
        width: float | None = None,
        height: float | None = None,
        fit: str = "contain",
        corner_radius: float = 0.0,
        clip_shape: str | None = None,
        crop_rect: Rect | None = None,
        focal_point: tuple[float, float] = (0.5, 0.5),
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        adjustment: ColorAdjustment | None = None,
        layer_filter: LayerFilter | None = None,
        rotation: float = 0.0,
        scale: float = 1.0,
        z_index: int | None = None,
        id: str | None = None,
    ) -> ImageLayer:
        """Add a raster ``ImageLayer`` from a Pillow image, NumPy array, or file path.

        Parameters
        ----------
        source : Image.Image or NDArray[np.uint8] or Path or str
            In-memory raster image buffer or path to an image file on disk.
        x : float, default=0.0
            Initial left X coordinate in pixels.
        y : float, default=0.0
            Initial top Y coordinate in pixels.
        width : float or None, default=None
            Target bounding width in pixels; inferred from source when omitted.
        height : float or None, default=None
            Target bounding height in pixels; inferred from source when omitted.
        fit : str, default="contain"
            Aspect scaling behavior (``"contain"``, ``"cover"``, or ``"fill"``).
        corner_radius : float, default=0.0
            Rounded clipping mask radius in pixels.
        clip_shape : str or None, default=None
            Optional clipping mask (``"circle"``, ``"ellipse"``, or ``"rounded_rect"``).
        opacity : float, default=1.0
            Layer opacity multiplier in ``[0.0, 1.0]``.
        blend_mode : BlendMode or str, default=BlendMode.NORMAL
            Layer blend mode.
        shadow : DropShadow or None, default=None
            Optional drop-shadow effect.
        adjustment : ColorAdjustment or None, default=None
            Optional tonal color adjustment filter.
        layer_filter : LayerFilter or None, default=None
            Optional raster blur/sharpen/vignette filter.
        rotation : float, default=0.0
            Clockwise rotation angle in degrees around layer center.
        scale : float, default=1.0
            Uniform scale multiplier around layer center.
        z_index : int or None, default=None
            Explicit stacking order; defaults to top of stack.
        id : str or None, default=None
            Optional deterministic layer ID.

        Returns
        -------
        ImageLayer
            Newly created and registered ``ImageLayer``.
        """
        layer_id = id if id is not None else f"image_{uuid4().hex[:8]}"
        src_w, src_h = _infer_image_dimensions(source)
        if width is None and height is None:
            resolved_w, resolved_h = src_w, src_h
        elif width is not None and height is None:
            resolved_w = float(width)
            resolved_h = resolved_w * (src_h / src_w) if src_w > 0 else src_h
        elif width is None and height is not None:
            resolved_h = float(height)
            resolved_w = resolved_h * (src_w / src_h) if src_h > 0 else src_w
        else:
            assert width is not None and height is not None
            resolved_w, resolved_h = float(width), float(height)

        layer = ImageLayer(
            id=layer_id,
            x=float(x),
            y=float(y),
            width=resolved_w,
            height=resolved_h,
            opacity=float(opacity),
            blend_mode=BlendMode(str(blend_mode)),
            shadow=shadow,
            adjustment=adjustment,
            layer_filter=layer_filter,
            rotation=float(rotation),
            scale=float(scale),
            z_index=self._next_z_index() if z_index is None else int(z_index),
            source=source,
            fit=fit,
            corner_radius=float(corner_radius),
            clip_shape=clip_shape,
            crop_rect=crop_rect,
            focal_point=focal_point,
        )
        self._register_layer(layer)
        return layer

    def get_layer(self, layer_id: str) -> Layer:
        """Retrieve a layer from the scene graph by its ``layer_id``.

        Parameters
        ----------
        layer_id : str
            Identifier of the target layer.

        Returns
        -------
        Layer
            Matching scene-graph ``Layer`` instance.

        Raises
        ------
        LayerNotFoundError
            Raised when ``layer_id`` does not exist in the canvas.
        """
        layer = self._graph.state.get(layer_id)
        if layer is None:
            available = sorted(self._graph.state.keys())
            raise LayerNotFoundError(
                f"Layer {layer_id!r} not found in canvas {self._id!r}. "
                f"Available layers: {available}.",
                remediation="Call canvas.inspect_state() to list valid layer IDs.",
                details={"layer_id": layer_id, "available_ids": available},
            )
        return layer

    def _assert_unlocked(self, layer: Layer) -> None:
        if layer.locked:
            raise InvalidTransactionError(
                f"Layer {layer.id!r} is locked and cannot be mutated.",
                remediation=f"Unlock first via canvas.update_layer({layer.id!r}, locked=False).",
                details={"layer_id": layer.id},
            )

    def group_layers(self, layer_ids: list[str], *, id: str | None = None) -> GroupLayer:
        """Group multiple existing layers into a hierarchical ``GroupLayer``.

        Parameters
        ----------
        layer_ids : list[str]
            Non-empty list of child layer IDs to group together.
        id : str or None, default=None
            Optional deterministic group identifier.

        Returns
        -------
        GroupLayer
            Created ``GroupLayer`` with union bounding box over its children.
        """
        if not layer_ids:
            raise ValueError("group_layers requires at least one layer_id.")
        children = [self.get_layer(lid) for lid in layer_ids]
        for child in children:
            self._assert_unlocked(child)
        min_x = min(c.bounds.left for c in children)
        min_y = min(c.bounds.top for c in children)
        max_x = max(c.bounds.right for c in children)
        max_y = max(c.bounds.bottom for c in children)
        group = GroupLayer(
            id=id if id is not None else f"group_{uuid4().hex[:8]}",
            x=min_x,
            y=min_y,
            width=max_x - min_x,
            height=max_y - min_y,
            z_index=self._next_z_index(),
            children=list(layer_ids),
        )
        self._register_layer(group)
        return group

    def ungroup_layer(self, group_id: str) -> list[str]:
        """Remove a ``GroupLayer`` while keeping all child layers at their current positions.

        Parameters
        ----------
        group_id : str
            Identifier of the ``GroupLayer`` to dissolve.

        Returns
        -------
        list[str]
            Ordered list of released child layer IDs.
        """
        layer = self.get_layer(group_id)
        if not isinstance(layer, GroupLayer):
            raise TypeError(f"Layer {group_id!r} is not a GroupLayer.")
        self._assert_unlocked(layer)
        child_ids = list(layer.children)
        del self._graph.state[group_id]
        return child_ids

    def fit_text_to_box(
        self,
        layer_id: str,
        max_width: float,
        max_height: float,
        *,
        min_size: int = 12,
        max_size: int = 120,
    ) -> int:
        """Auto-scale a ``TextLayer`` via binary search to fit ``max_width x max_height``.

        Parameters
        ----------
        layer_id : str
            Identifier of the target ``TextLayer``.
        max_width : float
            Maximum allowed text box width in pixels.
        max_height : float
            Maximum allowed text box height in pixels.
        min_size : int, default=12
            Minimum font size in pixels.
        max_size : int, default=120
            Maximum font size in pixels.

        Returns
        -------
        int
            Selected largest fitting font size in pixels.
        """
        layer = self.get_layer(layer_id)
        if not isinstance(layer, TextLayer):
            raise TypeError(f"fit_text_to_box requires a TextLayer, got {type(layer).__name__}.")
        self._assert_unlocked(layer)
        lo = max(1, int(min_size))
        hi = max(lo, int(max_size))
        best = lo
        while lo <= hi:
            mid = (lo + hi) // 2
            _, mw, mh = FontRegistry.wrap_and_measure_text(
                layer.text,
                family=layer.font_family,
                style=layer.font_style,
                font_size=float(mid),
                max_width=max_width,
                line_height=layer.line_height,
            )
            if mw <= max_width + 1e-3 and mh <= max_height + 1e-3:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        self.update_layer(layer_id, font_size=best, max_width=max_width)
        return best

    def update_layer(self, layer_id: str, **changes: Any) -> Layer:
        """Mutate attributes on an existing layer and recompute any dependent metrics."""
        layer = self.get_layer(layer_id)
        if layer.locked and not (len(changes) == 1 and changes.get("locked") is False):
            self._assert_unlocked(layer)
        old_x, old_y, old_scale = layer.x, layer.y, layer.scale
        for key, value in changes.items():
            if not hasattr(layer, key):
                raise AttributeError(f"{type(layer).__name__} has no attribute {key!r}.")
            if key == "blend_mode":
                value = BlendMode(str(value))
            elif key == "font_style":
                value = FontStyle(str(value))
            elif key in {"points", "spans"} and value is not None:
                value = tuple(value)
            setattr(layer, key, value)

        if isinstance(layer, GroupLayer):
            dx = layer.x - old_x
            dy = layer.y - old_y
            scale_ratio = layer.scale / old_scale if old_scale > 0.0 else 1.0
            cx = layer.x + layer.width / 2.0
            cy = layer.y + layer.height / 2.0
            for cid in layer.children:
                child = self.get_layer(cid)
                if dx != 0.0 or dy != 0.0:
                    self._shift_layer_tree(child, dx, dy)
                if scale_ratio != 1.0:
                    child.scale *= scale_ratio
                    child_cx = child.x + child.width / 2.0
                    child_cy = child.y + child.height / 2.0
                    new_cx = cx + (child_cx - cx) * scale_ratio
                    new_cy = cy + (child_cy - cy) * scale_ratio
                    child.x += new_cx - child_cx
                    child.y += new_cy - child_cy

        if isinstance(layer, TextLayer) and any(
            k in changes
            for k in ("text", "font_family", "font_style", "font_size", "max_width", "line_height")
        ):
            _, measured_w, measured_h = FontRegistry.wrap_and_measure_text(
                layer.text,
                family=layer.font_family,
                style=layer.font_style,
                font_size=float(layer.font_size),
                max_width=layer.max_width,
                line_height=layer.line_height,
            )
            layer.width = float(measured_w)
            layer.height = float(measured_h)
        elif isinstance(layer, RichTextLayer) and any(
            k in changes for k in ("spans", "font_family", "font_size", "max_width", "line_height")
        ):
            _, measured_w, measured_h = layout_rich_text(
                layer.spans,
                font_family=layer.font_family,
                font_size=layer.font_size,
                default_color=layer.color,
                max_width=layer.max_width,
                line_height=layer.line_height,
            )
            layer.width = max(1.0, float(measured_w))
            layer.height = max(1.0, float(measured_h))

        if any(
            k in changes
            for k in (
                "width",
                "height",
                "scale",
                "rotation",
                "text",
                "spans",
                "font_size",
                "max_width",
            )
        ):
            self._reflow_flex_containers_for(layer_id)
        return layer

    def remove_layer(self, layer_id: str) -> None:
        """Remove a layer from the canvas scene graph."""
        layer = self.get_layer(layer_id)
        self._assert_unlocked(layer)
        del self._graph.state[layer_id]

    def reorder_layer(self, layer_id: str, z_index: int) -> Layer:
        """Assign a new ``z_index`` stacking value to an existing layer."""
        layer = self.get_layer(layer_id)
        self._assert_unlocked(layer)
        layer.z_index = int(z_index)
        return layer

    def _shift_layer_tree(self, layer: Layer, dx: float, dy: float) -> None:
        """Translate a layer (and all descendants if ``GroupLayer``) by ``(dx, dy)``."""
        self._assert_unlocked(layer)
        layer.x += dx
        layer.y += dy
        if isinstance(layer, GroupLayer):
            for cid in layer.children:
                child = self._graph.state.get(cid)
                if child is not None:
                    self._shift_layer_tree(child, dx, dy)

    def _move_layer_to_bounds(self, layer: Layer, target_bounds: Rect) -> Rect:
        """Shift ``layer.x`` and ``layer.y`` so ``layer.bounds`` matches ``target_bounds``."""
        current = layer.bounds
        self._shift_layer_tree(layer, target_bounds.x - current.x, target_bounds.y - current.y)
        return layer.bounds

    def align_to(
        self,
        layer_id: str,
        target: str = "canvas",
        anchor: Anchor | str = Anchor.CENTER,
        *,
        offset_x: float = 0.0,
        offset_y: float = 0.0,
        margin: float = 0.0,
    ) -> Rect:
        """Align ``layer_id`` to a 9-point ``Anchor`` on the canvas or another layer.

        Parameters
        ----------
        layer_id : str
            Identifier of the layer to position.
        target : str, default="canvas"
            ``"canvas"`` to align within canvas bounds, or a reference ``layer_id``.
        anchor : Anchor or str, default=Anchor.CENTER
            9-point cardinal/ordinal alignment anchor.
        offset_x : float, default=0.0
            Additional horizontal nudge in pixels applied after anchoring.
        offset_y : float, default=0.0
            Additional vertical nudge in pixels applied after anchoring.
        margin : float, default=0.0
            Uniform inset margin applied to the ``target`` bounding box before anchoring.

        Returns
        -------
        Rect
            Updated bounding ``Rect`` of the positioned layer.

        Raises
        ------
        LayerNotFoundError
            Raised when ``layer_id`` or ``target`` layer ID is unknown.
        """
        layer = self.get_layer(layer_id)
        target_rect = self.bounds if target == "canvas" else self.get_layer(target).bounds
        new_rect = align_rect(
            layer.bounds,
            target_rect,
            anchor,
            offset_x=offset_x,
            offset_y=offset_y,
            margin=margin,
        )
        return self._move_layer_to_bounds(layer, new_rect)

    def place_below(
        self,
        layer_id: str,
        reference_id: str,
        *,
        gap: float = 16.0,
        align: str = "left",
    ) -> Rect:
        """Position ``layer_id`` directly below ``reference_id`` separated by ``gap``."""
        layer = self.get_layer(layer_id)
        ref = self.get_layer(reference_id)
        new_rect = place_rect_below(layer.bounds, ref.bounds, gap=gap, align=align)
        return self._move_layer_to_bounds(layer, new_rect)

    def place_above(
        self,
        layer_id: str,
        reference_id: str,
        *,
        gap: float = 16.0,
        align: str = "left",
    ) -> Rect:
        """Position ``layer_id`` directly above ``reference_id`` separated by ``gap``."""
        layer = self.get_layer(layer_id)
        ref = self.get_layer(reference_id)
        new_rect = place_rect_above(layer.bounds, ref.bounds, gap=gap, align=align)
        return self._move_layer_to_bounds(layer, new_rect)

    def place_right_of(
        self,
        layer_id: str,
        reference_id: str,
        *,
        gap: float = 16.0,
        align: str = "top",
    ) -> Rect:
        """Position ``layer_id`` directly to the right of ``reference_id`` separated by ``gap``."""
        layer = self.get_layer(layer_id)
        ref = self.get_layer(reference_id)
        new_rect = place_rect_right_of(layer.bounds, ref.bounds, gap=gap, align=align)
        return self._move_layer_to_bounds(layer, new_rect)

    def place_left_of(
        self,
        layer_id: str,
        reference_id: str,
        *,
        gap: float = 16.0,
        align: str = "top",
    ) -> Rect:
        """Position ``layer_id`` directly to the left of ``reference_id`` separated by ``gap``."""
        layer = self.get_layer(layer_id)
        ref = self.get_layer(reference_id)
        new_rect = place_rect_left_of(layer.bounds, ref.bounds, gap=gap, align=align)
        return self._move_layer_to_bounds(layer, new_rect)

    def distribute_horizontally(
        self,
        layer_ids: list[str],
        *,
        gap: float | None = None,
        bounds: Rect | None = None,
    ) -> list[Rect]:
        """Distribute layers evenly along the horizontal axis.

        Parameters
        ----------
        layer_ids : list[str]
            Ordered list of layer IDs to distribute left-to-right.
        gap : float or None, default=None
            Fixed horizontal spacing between consecutive layers; when ``None``,
            layers are distributed evenly across ``bounds`` (or canvas width).
        bounds : Rect or None, default=None
            Container ``Rect`` defining the distribution span when ``gap`` is ``None``.

        Returns
        -------
        list[Rect]
            Updated bounding ``Rect`` for each layer in ``layer_ids``.
        """
        if not layer_ids:
            return []
        layers = [self.get_layer(lid) for lid in layer_ids]
        if gap is not None:
            cursor_x = bounds.left if bounds is not None else layers[0].bounds.left
            spacing = float(gap)
        else:
            container = bounds if bounds is not None else self.bounds
            total_w = sum(layer.bounds.width for layer in layers)
            spacing = (
                (container.width - total_w) / float(len(layers) - 1) if len(layers) > 1 else 0.0
            )
            cursor_x = container.left

        results: list[Rect] = []
        for layer in layers:
            cur = layer.bounds
            updated = self._move_layer_to_bounds(layer, cur.with_position(cursor_x, cur.y))
            results.append(updated)
            cursor_x += updated.width + spacing
        return results

    def distribute_vertically(
        self,
        layer_ids: list[str],
        *,
        gap: float | None = None,
        bounds: Rect | None = None,
    ) -> list[Rect]:
        """Distribute layers evenly along the vertical axis.

        Parameters
        ----------
        layer_ids : list[str]
            Ordered list of layer IDs to distribute top-to-bottom.
        gap : float or None, default=None
            Fixed vertical spacing between consecutive layers; when ``None``,
            layers are distributed evenly across ``bounds`` (or canvas height).
        bounds : Rect or None, default=None
            Container ``Rect`` defining the distribution span when ``gap`` is ``None``.

        Returns
        -------
        list[Rect]
            Updated bounding ``Rect`` for each layer in ``layer_ids``.
        """
        if not layer_ids:
            return []
        layers = [self.get_layer(lid) for lid in layer_ids]
        if gap is not None:
            cursor_y = bounds.top if bounds is not None else layers[0].bounds.top
            spacing = float(gap)
        else:
            container = bounds if bounds is not None else self.bounds
            total_h = sum(layer.bounds.height for layer in layers)
            spacing = (
                (container.height - total_h) / float(len(layers) - 1) if len(layers) > 1 else 0.0
            )
            cursor_y = container.top

        results: list[Rect] = []
        for layer in layers:
            cur = layer.bounds
            updated = self._move_layer_to_bounds(layer, cur.with_position(cur.x, cursor_y))
            results.append(updated)
            cursor_y += updated.height + spacing
        return results

    def align_group(self, layer_ids: list[str], edge: str = "left") -> list[Rect]:
        """Align a group of layers along a shared horizontal or vertical edge.

        Parameters
        ----------
        layer_ids : list[str]
            Layer IDs to align together.
        edge : str, default="left"
            Alignment axis/edge: ``"left"``, ``"center_x"``, ``"right"``,
            ``"top"``, ``"center_y"``, or ``"bottom"``.

        Returns
        -------
        list[Rect]
            Updated bounding ``Rect`` for each layer in ``layer_ids``.
        """
        if not layer_ids:
            return []
        layers = [self.get_layer(lid) for lid in layer_ids]
        rects = [layer.bounds for layer in layers]
        valid = {"left", "center_x", "right", "top", "center_y", "bottom"}
        if edge not in valid:
            raise ValueError(f"Invalid align_group edge {edge!r}; expected one of {sorted(valid)}.")

        if edge == "left":
            target_val = min(r.left for r in rects)
        elif edge == "right":
            target_val = max(r.right for r in rects)
        elif edge == "center_x":
            target_val = (min(r.left for r in rects) + max(r.right for r in rects)) / 2.0
        elif edge == "top":
            target_val = min(r.top for r in rects)
        elif edge == "bottom":
            target_val = max(r.bottom for r in rects)
        else:
            target_val = (min(r.top for r in rects) + max(r.bottom for r in rects)) / 2.0

        updated: list[Rect] = []
        for layer in layers:
            r = layer.bounds
            if edge == "left":
                nr = r.with_position(target_val, r.y)
            elif edge == "right":
                nr = r.with_position(target_val - r.width, r.y)
            elif edge == "center_x":
                nr = r.with_position(target_val - r.width / 2.0, r.y)
            elif edge == "top":
                nr = r.with_position(r.x, target_val)
            elif edge == "bottom":
                nr = r.with_position(r.x, target_val - r.height)
            else:
                nr = r.with_position(r.x, target_val - r.height / 2.0)
            updated.append(self._move_layer_to_bounds(layer, nr))
        return updated

    def assert_within_bounds(self, padding: float = 0.0) -> None:
        """Verify that every visible layer fits inside the canvas inset by ``padding``."""
        safe_bounds = self.bounds.inset(padding)
        for layer in self.layers:
            if not layer.visible:
                continue
            if not safe_bounds.contains(layer.bounds):
                deltas = layer.bounds.overflow_deltas(safe_bounds)
                overflow_parts = [
                    f"{edge}={delta:.1f}px" for edge, delta in deltas.items() if delta > 0.0
                ]
                raise SpatialBoundsError(
                    f"Layer {layer.id!r} overflows safe canvas bounds "
                    f"({', '.join(overflow_parts)}). "
                    f"Layer bounds={layer.bounds.to_dict()}, safe={safe_bounds.to_dict()}.",
                    remediation=(
                        f"Reposition with canvas.align_to({layer.id!r}, target='canvas', "
                        f"anchor=Anchor.CENTER, margin={max(padding, 32.0):.1f}) or reduce size."
                    ),
                    details={
                        "layer_id": layer.id,
                        "layer_bounds": layer.bounds.to_dict(),
                        "canvas_bounds": safe_bounds.to_dict(),
                        "overflow_left": deltas["left"],
                        "overflow_top": deltas["top"],
                        "overflow_right": deltas["right"],
                        "overflow_bottom": deltas["bottom"],
                    },
                )

    def assert_no_overlaps(
        self,
        layer_ids: list[str] | None = None,
        *,
        only_text: bool = False,
    ) -> None:
        """Verify that candidate layers have zero pairwise bounding-box intersections."""
        if layer_ids is not None:
            candidates = [self.get_layer(lid) for lid in layer_ids]
        else:
            candidates = [layer for layer in self.layers if layer.visible]
        if only_text:
            candidates = [layer for layer in candidates if isinstance(layer, TextLayer)]

        for idx, layer_a in enumerate(candidates):
            for layer_b in candidates[idx + 1 :]:
                overlap = layer_a.bounds.intersection(layer_b.bounds)
                if overlap is not None and overlap.area > 0.0:
                    raise LayerOverlapError(
                        f"Layers {layer_a.id!r} and {layer_b.id!r} overlap by "
                        f"{overlap.width:.1f}x{overlap.height:.1f}px "
                        f"(area={overlap.area:.1f}px^2).",
                        remediation=(
                            f"Separate them with canvas.place_below({layer_b.id!r}, "
                            f"{layer_a.id!r}, gap=16.0) or canvas.place_right_of(...)."
                        ),
                        details={
                            "layer_a_id": layer_a.id,
                            "layer_b_id": layer_b.id,
                            "intersection_rect": overlap.to_dict(),
                            "overlap_area": overlap.area,
                        },
                    )

    def assert_contrast(self, layer_id: str, *, min_ratio: float = 4.5) -> float:
        """Verify that a ``TextLayer`` satisfies WCAG relative luminance contrast."""
        layer = self.get_layer(layer_id)
        if not isinstance(layer, TextLayer):
            raise TypeError(
                f"assert_contrast requires a TextLayer, got {type(layer).__name__} ({layer_id!r})."
            )
        ordered = self.layers
        target_pos = ordered.index(layer)
        underneath = ordered[:target_pos]
        backdrop = CanvasRenderer.render_array(
            self._width, self._height, self._background, underneath
        )
        bg_rgb = CanvasRenderer.sample_backdrop_rgb(layer, backdrop)
        ratio = CanvasRenderer.measure_contrast_ratio(layer, backdrop)
        if ratio < min_ratio:
            recommended = CanvasRenderer.recommended_text_color(bg_rgb)
            bg_hex = f"#{bg_rgb[0]:02X}{bg_rgb[1]:02X}{bg_rgb[2]:02X}"
            raise ContrastError(
                f"TextLayer {layer_id!r} contrast ratio {ratio:.2f}:1 is below "
                f"minimum {min_ratio:.2f}:1 (fg={layer.color}, bg={bg_hex}).",
                remediation=(
                    f"Update color with canvas.update_layer({layer_id!r}, color={recommended!r}) "
                    f"or adjust the backing shape contrast."
                ),
                details={
                    "layer_id": layer_id,
                    "measured_ratio": round(ratio, 3),
                    "min_ratio": min_ratio,
                    "foreground_color": layer.color,
                    "background_color": bg_hex,
                    "recommended_color": recommended,
                },
            )
        return ratio

    def assert_glyphs_supported(self) -> None:
        """Assert that every ``TextLayer`` and ``RichTextLayer`` glyph exists in its active font.

        Raises
        ------
        UnsupportedGlyphError
            Raised (``OS-E005``) with missing characters, layer ID, and remediation guidance.
        """
        for layer in self.layers:
            if not layer.visible:
                continue
            if isinstance(layer, TextLayer):
                missing = FontRegistry.check_glyph_coverage(
                    layer.text, family=layer.font_family, style=layer.font_style
                )
                if missing:
                    raise UnsupportedGlyphError(
                        f"TextLayer {layer.id!r} contains unsupported glyph(s) {missing!r} "
                        f"for font family {layer.font_family!r}.",
                        remediation=(
                            "Register a Unicode font via FontRegistry.register_font("
                            f"{layer.font_family!r}, '/path/to/unicode.ttf') or replace the "
                            "unsupported characters."
                        ),
                        details={
                            "layer_id": layer.id,
                            "font_family": layer.font_family,
                            "missing_chars": missing,
                        },
                    )
            elif isinstance(layer, RichTextLayer):
                for span in layer.spans:
                    missing = FontRegistry.check_glyph_coverage(
                        span.text, family=layer.font_family, style=span.resolved_style()
                    )
                    if missing:
                        raise UnsupportedGlyphError(
                            f"RichTextLayer {layer.id!r} contains unsupported glyph(s) {missing!r} "
                            f"for font family {layer.font_family!r}.",
                            remediation=(
                                "Register a Unicode font via FontRegistry.register_font(...) "
                                "or replace the unsupported characters."
                            ),
                            details={
                                "layer_id": layer.id,
                                "font_family": layer.font_family,
                                "missing_chars": missing,
                            },
                        )

    def render_image(self) -> Image.Image:
        """Render the current canvas scene graph into an RGBA ``PIL.Image.Image``."""
        return CanvasRenderer.render_image(self._width, self._height, self._background, self.layers)

    def render_array(self) -> NDArray[np.uint8]:
        """Render the current canvas scene graph into an ``(H, W, 4)`` RGBA NumPy array."""
        return CanvasRenderer.render_array(self._width, self._height, self._background, self.layers)

    def export_png(self, path: str | Path, *, scale: float = 1.0) -> Path:
        """Render and save the canvas as a lossless PNG file on disk.

        Parameters
        ----------
        path : str or Path
            Destination PNG path.
        scale : float, default=1.0
            Export scale multiplier (for example ``2.0`` for Retina/4K output).

        Returns
        -------
        Path
            Resolved path to the written PNG file.
        """
        if scale <= 0.0:
            raise ValueError(f"export_png scale must be > 0.0, got {scale}.")
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        image = self.render_image()
        if scale != 1.0:
            image = image.resize(
                (max(1, round(self._width * scale)), max(1, round(self._height * scale))),
                Image.Resampling.LANCZOS,
            )
        image.save(out_path, format="PNG")
        return out_path.resolve()

    def add_flex_container(
        self,
        *,
        direction: str = "row",
        x: float = 0.0,
        y: float = 0.0,
        width: float | None = None,
        height: float | None = None,
        gap: float = 16.0,
        padding: Padding | float = 0.0,
        justify: str = "start",
        align_items: str = "start",
        wrap: bool = False,
        children: Sequence[str] = (),
        id: str | None = None,
    ) -> FlexContainer:
        """Create an auto-layout ``FlexContainer`` that manages child layer coordinates.

        Parameters
        ----------
        direction : str, default="row"
            Flex main axis (``"row"`` or ``"column"``).
        x : float, default=0.0
            Container top-left X coordinate in canvas pixels.
        y : float, default=0.0
            Container top-left Y coordinate in canvas pixels.
        width : float or None, default=None
            Optional fixed container width in pixels.
        height : float or None, default=None
            Optional fixed container height in pixels.
        gap : float, default=16.0
            Spacing between child layers in pixels.
        padding : Padding or float, default=0.0
            Interior container padding in pixels.
        justify : str, default="start"
            Main-axis distribution (``"start"``, ``"center"``, ``"end"``, ``"space_between"``).
        align_items : str, default="start"
            Cross-axis alignment (``"start"``, ``"center"``, ``"end"``).
        wrap : bool, default=False
            Wrap overflowing children onto additional flex lines when bounded.
        children : Sequence[str], optional
            Optional initial child layer IDs to add and reflow immediately.
        id : str or None, default=None
            Optional stable container identifier.

        Returns
        -------
        FlexContainer
            Registered auto-layout flex container.
        """
        cid = id if id is not None else f"flex_{uuid4().hex[:8]}"
        container = FlexContainer(
            id=cid,
            direction=direction,
            x=x,
            y=y,
            width=width,
            height=height,
            gap=gap,
            padding=Padding.from_value(padding),
            justify=justify,
            align_items=align_items,
            wrap=wrap,
            children=list(children),
            _canvas=self,
        )
        self._flex_containers[cid] = container
        if container.children:
            container.reflow()
        return container

    def add_rich_text(
        self,
        spans: Sequence[TextSpan],
        *,
        x: float = 0.0,
        y: float = 0.0,
        font_family: str = "sans",
        font_size: int = 32,
        color: str = "#0F172A",
        max_width: float | None = None,
        line_height: float = 1.3,
        text_align: str = "left",
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        z_index: int | None = None,
        id: str | None = None,
    ) -> RichTextLayer:
        """Create and register a mixed-style ``RichTextLayer`` from inline ``TextSpan`` runs.

        Parameters
        ----------
        spans : Sequence[TextSpan]
            Ordered inline text spans with per-span styling.
        x : float, default=0.0
            Left edge X coordinate in pixels.
        y : float, default=0.0
            Top edge Y coordinate in pixels.
        font_family : str, default="sans"
            Logical font family resolved via ``FontRegistry``.
        font_size : int, default=32
            Base font size in pixels.
        color : str, default="#0F172A"
            Default hex color inherited by spans without an explicit color.
        max_width : float or None, default=None
            Optional word-wrap width limit in pixels.
        line_height : float, default=1.3
            Line-spacing multiplier.
        text_align : str, default="left"
            Horizontal alignment (``"left"``, ``"center"``, ``"right"``).
        opacity : float, default=1.0
            Layer opacity in ``[0.0, 1.0]``.
        blend_mode : BlendMode or str, default=BlendMode.NORMAL
            Compositing blend mode.
        shadow : DropShadow or None, default=None
            Optional drop shadow.
        z_index : int or None, default=None
            Optional explicit stacking order.
        id : str or None, default=None
            Optional stable layer identifier.

        Returns
        -------
        RichTextLayer
            Created and measured mixed-style text layer.
        """
        span_tuple = tuple(spans)
        _, measured_w, measured_h = layout_rich_text(
            span_tuple,
            font_family=font_family,
            font_size=font_size,
            default_color=color,
            max_width=max_width,
            line_height=line_height,
        )
        box_w = max_width if (max_width is not None and text_align != "left") else measured_w
        layer = RichTextLayer(
            id=id if id is not None else f"richtext_{uuid4().hex[:8]}",
            x=x,
            y=y,
            width=max(1.0, box_w),
            height=max(1.0, measured_h),
            spans=span_tuple,
            font_family=font_family,
            font_size=font_size,
            color=color,
            max_width=max_width,
            line_height=line_height,
            text_align=text_align,
            opacity=opacity,
            blend_mode=BlendMode(blend_mode),
            shadow=shadow,
            z_index=self._next_z_index() if z_index is None else z_index,
        )
        self._graph.state[layer.id] = layer
        return layer

    def add_path(
        self,
        *,
        points: Sequence[tuple[float, float]] = (),
        bezier_segments: Sequence[
            tuple[tuple[float, float], tuple[float, float], tuple[float, float]]
        ] = (),
        closed: bool = False,
        fill: FillSpec | None = None,
        stroke: str | None = "#38BDF8",
        stroke_width: float = 3.0,
        dash_pattern: Sequence[float] | None = None,
        arrow: ArrowHead | None = None,
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        z_index: int | None = None,
        id: str | None = None,
    ) -> PathLayer:
        """Create and register a vector ``PathLayer`` (polyline, Bezier, polygon, or arrow).

        Parameters
        ----------
        points : Sequence[tuple[float, float]], optional
            Ordered ``(x, y)`` polyline/polygon vertices.
        bezier_segments : Sequence[tuple[...]], optional
            Ordered quadratic Bezier triples ``(p0, control, p1)``.
        closed : bool, default=False
            Close the path back to the starting point.
        fill : FillSpec or None, default=None
            Optional fill for closed paths.
        stroke : str or None, default="#38BDF8"
            Optional stroke hex color.
        stroke_width : float, default=3.0
            Stroke width in pixels.
        dash_pattern : Sequence[float] or None, default=None
            Optional alternating ``(dash, gap, ...)`` lengths in pixels.
        arrow : ArrowHead or None, default=None
            Optional endpoint arrowhead configuration.
        opacity : float, default=1.0
            Layer opacity in ``[0.0, 1.0]``.
        blend_mode : BlendMode or str, default=BlendMode.NORMAL
            Compositing blend mode.
        shadow : DropShadow or None, default=None
            Optional drop shadow.
        z_index : int or None, default=None
            Optional explicit stacking order.
        id : str or None, default=None
            Optional stable layer identifier.

        Returns
        -------
        PathLayer
            Created vector path layer with computed bounding box.
        """
        all_pts: list[tuple[float, float]] = list(points)
        for p0, ctrl, p1 in bezier_segments:
            all_pts.extend([p0, ctrl, p1])
        if all_pts:
            xs = [p[0] for p in all_pts]
            ys = [p[1] for p in all_pts]
            min_x, max_x = min(xs), max(xs)
            min_y, max_y = min(ys), max(ys)
            px, py = min_x, min_y
            pw, ph = max(1.0, max_x - min_x), max(1.0, max_y - min_y)
        else:
            px, py, pw, ph = 0.0, 0.0, 1.0, 1.0

        layer = PathLayer(
            id=id if id is not None else f"path_{uuid4().hex[:8]}",
            x=px,
            y=py,
            width=pw,
            height=ph,
            points=tuple((float(a), float(b)) for a, b in points),
            bezier_segments=tuple(
                (
                    (float(s[0][0]), float(s[0][1])),
                    (float(s[1][0]), float(s[1][1])),
                    (float(s[2][0]), float(s[2][1])),
                )
                for s in bezier_segments
            ),
            closed=closed,
            fill=fill,
            stroke=stroke,
            stroke_width=stroke_width,
            dash_pattern=tuple(float(d) for d in dash_pattern)
            if dash_pattern is not None
            else None,
            arrow=arrow,
            opacity=opacity,
            blend_mode=BlendMode(blend_mode),
            shadow=shadow,
            z_index=self._next_z_index() if z_index is None else z_index,
        )
        self._graph.state[layer.id] = layer
        return layer

    def extract_image_palette(self, layer_id: str, *, num_colors: int = 5) -> list[str]:
        """Extract a deterministic WCAG-sorted hex color palette from an ``ImageLayer``.

        Parameters
        ----------
        layer_id : str
            Identifier of an existing ``ImageLayer`` on this canvas.
        num_colors : int, default=5
            Number of representative hex colors to extract.

        Returns
        -------
        list[str]
            List of ``#RRGGBB`` hex color strings sorted darkest-to-lightest by WCAG luminance.
        """
        layer = self.get_layer(layer_id)
        if not isinstance(layer, ImageLayer):
            raise TypeError(
                f"extract_image_palette requires an ImageLayer, got {type(layer).__name__} "
                f"for {layer_id!r}."
            )
        img = _load_source_image(layer.source)
        return extract_palette_from_image(img, num_colors=num_colors)

    def export_svg(self, path: str | Path) -> Path:
        """Render and save the canvas as a standards-compliant vector SVG file.

        Parameters
        ----------
        path : str or Path
            Destination ``.svg`` file path.

        Returns
        -------
        Path
            Resolved path to the written SVG file.
        """
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        svg_text = CanvasRenderer.render_svg_string(
            self._width, self._height, self._background, self.layers
        )
        out_path.write_text(svg_text, encoding="utf-8")
        return out_path.resolve()

    def to_project_dict(self) -> dict[str, Any]:
        """Serialize the complete canvas into a portable ``.osproj`` dictionary."""
        return {
            "format": "openstudio.osproj",
            "schema_version": "1.0",
            "kind": "canvas",
            "id": self._id,
            "version": self._graph.version,
            "width": self._width,
            "height": self._height,
            "background": serialize_fill(self._background),
            "strict_bounds": self._strict_bounds,
            "layers": [_serialize_layer_for_project(layer) for layer in self.layers],
        }

    @classmethod
    def from_project_dict(
        cls,
        data: dict[str, Any],
        *,
        session: Session | None = None,
    ) -> Canvas:
        """Reconstruct a ``Canvas`` from a portable ``.osproj`` dictionary."""
        bg = deserialize_fill(data.get("background", "#FFFFFF"))
        assert bg is not None
        canvas = cls(
            width=int(data["width"]),
            height=int(data["height"]),
            background=bg,
            id=str(data["id"]),
            session=session,
            strict_bounds=bool(data.get("strict_bounds", True)),
        )
        for layer_data in data.get("layers", []):
            layer = _deserialize_layer_from_project(layer_data)
            canvas._graph.state[layer.id] = layer
        return canvas

    def save_project(self, path: str | Path) -> Path:
        """Save the canvas state to a portable deterministic ``.osproj`` JSON file.

        Parameters
        ----------
        path : str or Path
            Destination ``.osproj`` file path.

        Returns
        -------
        Path
            Resolved path to the written project file.
        """
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(self.to_project_dict(), indent=2) + "\n", encoding="utf-8")
        return out_path.resolve()

    @classmethod
    def load_project(cls, path: str | Path, *, session: Session | None = None) -> Canvas:
        """Load a ``Canvas`` from a portable ``.osproj`` JSON file.

        Parameters
        ----------
        path : str or Path
            Path to an existing ``.osproj`` canvas file.
        session : Session or None, default=None
            Optional ``Session`` to bind to the loaded canvas.

        Returns
        -------
        Canvas
            Restored ``Canvas`` instance.
        """
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("kind") != "canvas":
            raise ValueError(f"Expected canvas .osproj file, got kind={data.get('kind')!r}.")
        return cls.from_project_dict(data, session=session)

    def inspect_state(self) -> dict[str, Any]:
        """Return a complete JSON-serializable snapshot of canvas dimensions and layers."""
        return {
            "id": self._id,
            "kind": "canvas",
            "version": self._graph.version,
            "width": self._width,
            "height": self._height,
            "background": serialize_fill(self._background),
            "strict_bounds": self._strict_bounds,
            "layer_count": len(self._graph.state),
            "layers": [layer.to_dict() for layer in self.layers],
            "flex_containers": [c.to_dict() for c in self._flex_containers.values()],
        }


__all__ = ["Canvas", "LinearGradient", "RadialGradient"]
