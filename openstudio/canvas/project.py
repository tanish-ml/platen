"""Headless 2D vector/raster ``Canvas`` project API with anchoring and spatial assertions."""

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

from openstudio.canvas.effects import BlendMode, ColorAdjustment, DropShadow, parse_hex_color
from openstudio.canvas.layers import ImageLayer, Layer, ShapeLayer, TextLayer
from openstudio.canvas.renderer import CanvasRenderer
from openstudio.core.errors import (
    ContrastError,
    LayerNotFoundError,
    LayerOverlapError,
    OpenStudioError,
    SpatialBoundsError,
)
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.core.geometry import (
    Anchor,
    Rect,
    align_rect,
    place_rect_above,
    place_rect_below,
    place_rect_left_of,
    place_rect_right_of,
)
from openstudio.core.graph import TransactionRecord, VersionedStateGraph
from openstudio.core.ipc import ViewportEvent
from openstudio.core.session import Session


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
                z_index=layer.z_index,
                visible=layer.visible,
                source=src_copy,
                fit=layer.fit,
                corner_radius=layer.corner_radius,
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


class Canvas:
    """Manage a transactional 2D layer scene graph with declarative spatial layout.

    Parameters
    ----------
    width : int, default=1920
        Canvas width in pixels.
    height : int, default=1080
        Canvas height in pixels.
    background : str, default="#FFFFFF"
        Base canvas background hex color string.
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
        background: str = "#FFFFFF",
        *,
        id: str | None = None,
        session: Session | None = None,
        strict_bounds: bool = True,
    ) -> None:
        if width <= 0 or height <= 0:
            raise ValueError(f"Canvas dimensions must be positive, got {width}x{height}.")
        parse_hex_color(background)
        self._id: str = id if id is not None else f"canvas_{uuid4().hex[:8]}"
        self._width: int = int(width)
        self._height: int = int(height)
        self._background: str = background
        self._session: Session | None = session
        self._strict_bounds: bool = strict_bounds
        self._graph: VersionedStateGraph[dict[str, Layer]] = VersionedStateGraph(
            {},
            clone_fn=_clone_layer_map,
        )
        if session is not None:
            session.register(self)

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
    def background(self) -> str:
        """Return the canvas background hex color string."""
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

    def add_shape(
        self,
        shape_kind: str = "rect",
        *,
        x: float = 0.0,
        y: float = 0.0,
        width: float = 100.0,
        height: float = 100.0,
        fill: str | None = "#3B82F6",
        stroke: str | None = None,
        stroke_width: float = 0.0,
        corner_radius: float = 0.0,
        points: list[tuple[float, float]] | None = None,
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        adjustment: ColorAdjustment | None = None,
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
        fill : str or None, default="#3B82F6"
            Fill hex color string, or ``None`` for transparent fill.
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
            z_index=self._next_z_index() if z_index is None else int(z_index),
            shape_kind=shape_kind,
            fill=fill,
            stroke=stroke,
            stroke_width=float(stroke_width),
            corner_radius=float(corner_radius),
            points=pts_tuple,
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
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        adjustment: ColorAdjustment | None = None,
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
        opacity : float, default=1.0
            Layer opacity multiplier in ``[0.0, 1.0]``.
        blend_mode : BlendMode or str, default=BlendMode.NORMAL
            Layer blend mode.
        shadow : DropShadow or None, default=None
            Optional drop-shadow effect.
        adjustment : ColorAdjustment or None, default=None
            Optional tonal color adjustment filter.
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
            z_index=self._next_z_index() if z_index is None else int(z_index),
            source=source,
            fit=fit,
            corner_radius=float(corner_radius),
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

    def update_layer(self, layer_id: str, **changes: Any) -> Layer:
        """Mutate attributes on an existing layer and recompute any dependent metrics.

        Parameters
        ----------
        layer_id : str
            Identifier of the layer to update.
        **changes : Any
            Keyword fields to update on the target layer.

        Returns
        -------
        Layer
            Updated ``Layer`` instance.

        Raises
        ------
        LayerNotFoundError
            Raised when ``layer_id`` does not exist in the canvas.
        """
        layer = self.get_layer(layer_id)
        for key, value in changes.items():
            if not hasattr(layer, key):
                raise AttributeError(f"{type(layer).__name__} has no attribute {key!r}.")
            if key == "blend_mode":
                value = BlendMode(str(value))
            elif key == "font_style":
                value = FontStyle(str(value))
            elif key == "points" and value is not None:
                value = tuple(value)
            setattr(layer, key, value)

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
        return layer

    def remove_layer(self, layer_id: str) -> None:
        """Remove a layer from the canvas scene graph.

        Parameters
        ----------
        layer_id : str
            Identifier of the layer to delete.

        Raises
        ------
        LayerNotFoundError
            Raised when ``layer_id`` does not exist in the canvas.
        """
        self.get_layer(layer_id)
        del self._graph.state[layer_id]

    def reorder_layer(self, layer_id: str, z_index: int) -> Layer:
        """Assign a new ``z_index`` stacking value to an existing layer.

        Parameters
        ----------
        layer_id : str
            Identifier of the layer to reorder.
        z_index : int
            New integer stacking index.

        Returns
        -------
        Layer
            Updated ``Layer`` instance.

        Raises
        ------
        LayerNotFoundError
            Raised when ``layer_id`` does not exist in the canvas.
        """
        layer = self.get_layer(layer_id)
        layer.z_index = int(z_index)
        return layer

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
        layer.x = new_rect.x
        layer.y = new_rect.y
        return new_rect

    def place_below(
        self,
        layer_id: str,
        reference_id: str,
        *,
        gap: float = 16.0,
        align: str = "left",
    ) -> Rect:
        """Position ``layer_id`` directly below ``reference_id`` separated by ``gap``.

        Parameters
        ----------
        layer_id : str
            Identifier of the layer to move.
        reference_id : str
            Identifier of the anchor reference layer above.
        gap : float, default=16.0
            Vertical spacing in pixels between ``reference_id.bottom`` and ``layer_id.top``.
        align : str, default="left"
            Cross-axis horizontal alignment (``"left"``, ``"center"``, or ``"right"``).

        Returns
        -------
        Rect
            Updated bounding ``Rect`` of ``layer_id``.

        Raises
        ------
        LayerNotFoundError
            Raised when ``layer_id`` or ``reference_id`` does not exist.
        """
        layer = self.get_layer(layer_id)
        ref = self.get_layer(reference_id)
        new_rect = place_rect_below(layer.bounds, ref.bounds, gap=gap, align=align)
        layer.x = new_rect.x
        layer.y = new_rect.y
        return new_rect

    def place_above(
        self,
        layer_id: str,
        reference_id: str,
        *,
        gap: float = 16.0,
        align: str = "left",
    ) -> Rect:
        """Position ``layer_id`` directly above ``reference_id`` separated by ``gap``.

        Parameters
        ----------
        layer_id : str
            Identifier of the layer to move.
        reference_id : str
            Identifier of the anchor reference layer below.
        gap : float, default=16.0
            Vertical spacing in pixels between ``layer_id.bottom`` and ``reference_id.top``.
        align : str, default="left"
            Cross-axis horizontal alignment (``"left"``, ``"center"``, or ``"right"``).

        Returns
        -------
        Rect
            Updated bounding ``Rect`` of ``layer_id``.

        Raises
        ------
        LayerNotFoundError
            Raised when ``layer_id`` or ``reference_id`` does not exist.
        """
        layer = self.get_layer(layer_id)
        ref = self.get_layer(reference_id)
        new_rect = place_rect_above(layer.bounds, ref.bounds, gap=gap, align=align)
        layer.x = new_rect.x
        layer.y = new_rect.y
        return new_rect

    def place_right_of(
        self,
        layer_id: str,
        reference_id: str,
        *,
        gap: float = 16.0,
        align: str = "top",
    ) -> Rect:
        """Position ``layer_id`` directly to the right of ``reference_id`` separated by ``gap``.

        Parameters
        ----------
        layer_id : str
            Identifier of the layer to move.
        reference_id : str
            Identifier of the anchor reference layer on the left.
        gap : float, default=16.0
            Horizontal spacing in pixels between ``reference_id.right`` and ``layer_id.left``.
        align : str, default="top"
            Cross-axis vertical alignment (``"top"``, ``"center"``, or ``"bottom"``).

        Returns
        -------
        Rect
            Updated bounding ``Rect`` of ``layer_id``.

        Raises
        ------
        LayerNotFoundError
            Raised when ``layer_id`` or ``reference_id`` does not exist.
        """
        layer = self.get_layer(layer_id)
        ref = self.get_layer(reference_id)
        new_rect = place_rect_right_of(layer.bounds, ref.bounds, gap=gap, align=align)
        layer.x = new_rect.x
        layer.y = new_rect.y
        return new_rect

    def place_left_of(
        self,
        layer_id: str,
        reference_id: str,
        *,
        gap: float = 16.0,
        align: str = "top",
    ) -> Rect:
        """Position ``layer_id`` directly to the left of ``reference_id`` separated by ``gap``.

        Parameters
        ----------
        layer_id : str
            Identifier of the layer to move.
        reference_id : str
            Identifier of the anchor reference layer on the right.
        gap : float, default=16.0
            Horizontal spacing in pixels between ``layer_id.right`` and ``reference_id.left``.
        align : str, default="top"
            Cross-axis vertical alignment (``"top"``, ``"center"``, or ``"bottom"``).

        Returns
        -------
        Rect
            Updated bounding ``Rect`` of ``layer_id``.

        Raises
        ------
        LayerNotFoundError
            Raised when ``layer_id`` or ``reference_id`` does not exist.
        """
        layer = self.get_layer(layer_id)
        ref = self.get_layer(reference_id)
        new_rect = place_rect_left_of(layer.bounds, ref.bounds, gap=gap, align=align)
        layer.x = new_rect.x
        layer.y = new_rect.y
        return new_rect

    def assert_within_bounds(self, padding: float = 0.0) -> None:
        """Verify that every visible layer fits inside the canvas inset by ``padding``.

        Parameters
        ----------
        padding : float, default=0.0
            Minimum required inward clearance from all four canvas edges in pixels.

        Raises
        ------
        SpatialBoundsError
            Raised with per-edge pixel overflow deltas if any visible layer overflows.
        """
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
        """Verify that candidate layers have zero pairwise bounding-box intersections.

        Parameters
        ----------
        layer_ids : list[str] or None, default=None
            Explicit subset of layer IDs to test; defaults to all visible layers.
        only_text : bool, default=False
            Restrict overlap checking solely to ``TextLayer`` instances when ``True``.

        Raises
        ------
        LayerOverlapError
            Raised naming colliding layer IDs, overlap ``Rect``, and remediation calls.
        """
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
        """Verify that a ``TextLayer`` satisfies WCAG relative luminance contrast.

        Parameters
        ----------
        layer_id : str
            Identifier of the ``TextLayer`` to audit against underlying composited pixels.
        min_ratio : float, default=4.5
            Minimum acceptable WCAG contrast ratio (``4.5`` for AA normal text).

        Returns
        -------
        float
            Measured WCAG contrast ratio in ``[1.0, 21.0]``.

        Raises
        ------
        LayerNotFoundError
            Raised when ``layer_id`` does not exist.
        TypeError
            Raised when ``layer_id`` is not a ``TextLayer``.
        ContrastError
            Raised when measured contrast falls below ``min_ratio``.
        """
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

    def render_image(self) -> Image.Image:
        """Render the current canvas scene graph into an RGBA ``PIL.Image.Image``.

        Returns
        -------
        Image.Image
            Composited in-memory RGBA Pillow image.
        """
        return CanvasRenderer.render_image(self._width, self._height, self._background, self.layers)

    def render_array(self) -> NDArray[np.uint8]:
        """Render the current canvas scene graph into an ``(H, W, 4)`` RGBA NumPy array.

        Returns
        -------
        NDArray[np.uint8]
            Composited ``uint8`` RGBA pixel array.
        """
        return CanvasRenderer.render_array(self._width, self._height, self._background, self.layers)

    def export_png(self, path: str | Path) -> Path:
        """Render and save the canvas as a lossless PNG file on disk.

        Parameters
        ----------
        path : str or Path
            Destination filesystem path for the PNG output.

        Returns
        -------
        Path
            Resolved ``Path`` to the written PNG file.
        """
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        image = self.render_image()
        image.save(out_path, format="PNG")
        return out_path.resolve()

    def inspect_state(self) -> dict[str, Any]:
        """Return a complete JSON-serializable snapshot of canvas dimensions and layers.

        Returns
        -------
        dict[str, Any]
            Structured scene-graph dictionary suitable for LLM inspection and IPC sync.
        """
        return {
            "id": self._id,
            "kind": "canvas",
            "version": self._graph.version,
            "width": self._width,
            "height": self._height,
            "background": self._background,
            "strict_bounds": self._strict_bounds,
            "layer_count": len(self._graph.state),
            "layers": [layer.to_dict() for layer in self.layers],
        }


__all__ = ["Canvas"]
