"""Headless 2D vector/raster ``Canvas`` project API with anchoring and spatial assertions."""

from __future__ import annotations

import base64
import copy
import io
import json
import math
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from platen.canvas import creative as _creative
from platen.canvas.adjustments import AdjustmentSpec
from platen.canvas.effects import (
    BlendMode,
    ColorAdjustment,
    DropShadow,
    FillSpec,
    LayerFilter,
    LayerStyle,
    LinearGradient,
    RadialGradient,
    deserialize_fill,
    extract_palette_from_image,
    parse_hex_color,
    serialize_fill,
)
from platen.canvas.heuristics import evaluate_layout_heuristics
from platen.canvas.html_block import HtmlBlock
from platen.canvas.latex_block import LatexBlock
from platen.canvas.layers import (
    AdjustmentLayer,
    ArrowHead,
    GroupLayer,
    ImageLayer,
    Layer,
    PathLayer,
    RichTextLayer,
    ShapeLayer,
    TextLayer,
    TextOnPathLayer,
    TextSpan,
)
from platen.canvas.layout_containers import FlexContainer
from platen.canvas.math_art import (
    SafeMathExpr,
    compute_voronoi_cells,
    expand_lsystem,
    extract_marching_squares_segments,
    lsystem_to_polylines,
)
from platen.canvas.renderer import (
    CanvasRenderer,
    _contrast_ratio,
    _load_source_image,
    layout_rich_text,
)
from platen.canvas.smart_design import compute_collage_rects
from platen.canvas.vector import VectorPath
from platen.core.errors import (
    CanvasOcclusionError,
    ContrastError,
    InvalidAssetError,
    InvalidTransactionError,
    LayerNotFoundError,
    LayerOverlapError,
    OpenStudioError,
    SparseLayoutError,
    SpatialBoundsError,
)
from platen.core.fonts import FontRegistry, FontStyle
from platen.core.geometry import (
    Anchor,
    Padding,
    Rect,
    align_rect,
    place_rect_above,
    place_rect_below,
    place_rect_left_of,
    place_rect_right_of,
)
from platen.core.graph import StateDiff, TransactionRecord, VersionedStateGraph
from platen.core.ipc import ViewportEvent
from platen.core.session import Session
from platen.core.theme import BrandTheme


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
        if source.ndim < 2 or source.size == 0:
            raise InvalidAssetError(
                f"Expected non-empty 2D or 3D image array, got shape {source.shape}.",
                remediation="Pass a non-empty (H, W, 3) or (H, W, 4) uint8 NumPy array.",
                details={"source": f"ndarray{tuple(source.shape)}"},
            )
        return (float(source.shape[1]), float(source.shape[0]))
    path = Path(source)
    if not path.is_file():
        raise InvalidAssetError(
            f"Image asset file not found: {str(path)!r}.",
            remediation="Verify the path exists inside workspace/ or pass a PIL.Image / ndarray.",
            details={"source": str(path)},
        )
    try:
        with Image.open(path) as img:
            return (float(img.width), float(img.height))
    except Exception as exc:  # noqa: BLE001
        raise InvalidAssetError(
            f"Corrupt or unsupported image asset {str(path)!r}: {exc}",
            remediation="Provide a valid PNG, JPEG, or WebP image file.",
            details={"source": str(path), "reason": str(exc)},
        ) from exc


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
        strict_layout: bool = False,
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
        self._strict_layout: bool = strict_layout
        self._graph: VersionedStateGraph[dict[str, Layer]] = VersionedStateGraph(
            {},
            clone_fn=_clone_layer_map,
        )
        self._flex_containers: dict[str, FlexContainer] = {}
        self._html_blocks: dict[str, HtmlBlock] = {}
        self._deferred_html_blocks: dict[str, HtmlBlock] = {}
        if session is not None:
            session.register(self)

    def _materialize_html_blocks(self, *, pool: Any = None, backend: Any = None) -> None:
        """Rasterize any deferred ``HtmlBlock`` layers on demand before render/audit/export."""
        if not self._deferred_html_blocks:
            return
        pending = list(self._deferred_html_blocks.items())
        for layer_id, block in pending:
            self._deferred_html_blocks.pop(layer_id, None)
            layer = self._graph.state.get(layer_id)
            if isinstance(layer, ImageLayer):
                layer.source = block.render_image(pool=pool, backend=backend)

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
                self.assert_no_full_occlusion()
            if forbid_text_overlap:
                self.assert_no_overlaps(only_text=True)
            if self._strict_layout:
                self.assert_layout_density()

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
        layer_style: LayerStyle | None = None,
        clip_to: str | None = None,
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
            layer_style=layer_style,
            clip_to=clip_to,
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
        auto_contrast_pill: bool = False,
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        layer_filter: LayerFilter | None = None,
        layer_style: LayerStyle | None = None,
        clip_to: str | None = None,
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
        resolved_w = (
            max(float(measured_w), float(max_width))
            if max_width is not None and text_align in {"center", "right"}
            else float(measured_w)
        )
        layer = TextLayer(
            id=layer_id,
            x=float(x),
            y=float(y),
            width=resolved_w,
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
            auto_contrast_pill=bool(auto_contrast_pill),
            layer_style=layer_style,
            clip_to=clip_to,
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
        layer_style: LayerStyle | None = None,
        clip_to: str | None = None,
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
            layer_style=layer_style,
            clip_to=clip_to,
        )
        self._register_layer(layer)
        return layer

    def add_vector_path(
        self,
        path: VectorPath,
        *,
        closed: bool | None = None,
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
        """Add a precision ``VectorPath`` (cubic/quadratic Beziers, arcs, booleans) to the canvas.

        Parameters
        ----------
        path : VectorPath
            Constructed ``VectorPath`` geometry.
        closed : bool or None, default=None
            Whether the path is closed; inferred from trailing ``Z`` command when ``None``.
        fill : FillSpec or None, default=None
            Optional solid color, gradient, or pattern fill for closed paths.
        stroke : str or None, default="#38BDF8"
            Optional hex stroke color.
        stroke_width : float, default=3.0
            Stroke thickness in pixels.
        dash_pattern : Sequence[float] or None, default=None
            Optional alternating dash/gap pattern in pixels.
        arrow : ArrowHead or None, default=None
            Optional endpoint arrowhead configuration.
        opacity : float, default=1.0
            Layer opacity multiplier in ``[0.0, 1.0]``.
        blend_mode : BlendMode or str, default=BlendMode.NORMAL
            Layer compositing blend mode.
        shadow : DropShadow or None, default=None
            Optional drop shadow.
        z_index : int or None, default=None
            Explicit stacking order; defaults to top of stack.
        id : str or None, default=None
            Optional deterministic layer ID.

        Returns
        -------
        PathLayer
            Newly created and registered ``PathLayer`` backed by ``path``.

        Examples
        --------
        >>> vp = VectorPath.circle(200, 200, 80)
        >>> layer = canvas.add_vector_path(vp, fill="#38BDF8", id="badge")
        """
        rect = path.bounds()
        is_closed = (
            closed
            if closed is not None
            else (any(cmd[0] == "Z" for cmd in path.commands) or fill is not None)
        )
        layer = PathLayer(
            id=id if id is not None else f"vpath_{uuid4().hex[:8]}",
            x=rect.x,
            y=rect.y,
            width=max(1.0, rect.width),
            height=max(1.0, rect.height),
            opacity=float(opacity),
            blend_mode=BlendMode(str(blend_mode)),
            shadow=shadow,
            z_index=self._next_z_index() if z_index is None else int(z_index),
            vector_path=path,
            closed=is_closed,
            fill=fill,
            stroke=stroke,
            stroke_width=float(stroke_width),
            dash_pattern=tuple(float(d) for d in dash_pattern) if dash_pattern else None,
            arrow=arrow,
        )
        self._register_layer(layer)
        return layer

    def add_text_on_path(
        self,
        text: str,
        path: VectorPath,
        *,
        font_family: str = "sans",
        font_style: FontStyle | str = FontStyle.REGULAR,
        font_size: int = 24,
        color: str = "#F8FAFC",
        start_offset: float = 0.0,
        letter_spacing: float = 0.0,
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        z_index: int | None = None,
        id: str | None = None,
    ) -> TextOnPathLayer:
        """Render typographic glyphs rotated tangentially along a ``VectorPath``.

        Parameters
        ----------
        text : str
            UTF-8 string to place along the path.
        path : VectorPath
            Guide ``VectorPath`` curve.
        font_family : str, default="sans"
            Logical font family resolved via ``FontRegistry``.
        font_style : FontStyle or str, default=FontStyle.REGULAR
            Font weight and posture variant.
        font_size : int, default=24
            Font size in pixels.
        color : str, default="#F8FAFC"
            Hex foreground text color.
        start_offset : float, default=0.0
            Arc-length offset in pixels before the first glyph.
        letter_spacing : float, default=0.0
            Extra tracking in pixels between consecutive glyphs.
        opacity : float, default=1.0
            Layer opacity multiplier in ``[0.0, 1.0]``.
        blend_mode : BlendMode or str, default=BlendMode.NORMAL
            Layer compositing blend mode.
        shadow : DropShadow or None, default=None
            Optional drop shadow.
        z_index : int or None, default=None
            Explicit stacking order; defaults to top of stack.
        id : str or None, default=None
            Optional deterministic layer ID.

        Returns
        -------
        TextOnPathLayer
            Newly created and registered ``TextOnPathLayer``.

        Examples
        --------
        >>> arc = VectorPath().move_to(100, 300).quad_to(300, 100, 500, 300)
        >>> layer = canvas.add_text_on_path("OPENSTUDIO", arc, font_size=28)
        """
        rect = path.bounds()
        resolved_style = (
            font_style if isinstance(font_style, FontStyle) else FontStyle(str(font_style))
        )
        layer = TextOnPathLayer(
            id=id if id is not None else f"text_path_{uuid4().hex[:8]}",
            x=rect.x,
            y=rect.y,
            width=max(1.0, rect.width),
            height=max(1.0, rect.height),
            opacity=float(opacity),
            blend_mode=BlendMode(str(blend_mode)),
            shadow=shadow,
            z_index=self._next_z_index() if z_index is None else int(z_index),
            text=text,
            path=path,
            font_family=font_family,
            font_style=resolved_style,
            font_size=int(font_size),
            color=color,
            start_offset=float(start_offset),
            letter_spacing=float(letter_spacing),
        )
        self._register_layer(layer)
        return layer

    def add_parametric_curve(
        self,
        x_expr: str,
        y_expr: str,
        *,
        t_min: float = 0.0,
        t_max: float = 6.283185307179586,
        samples: int = 500,
        scale: float = 200.0,
        center: tuple[float, float] | None = None,
        params: dict[str, float] | None = None,
        stroke: str | None = "#38BDF8",
        stroke_width: float = 2.5,
        closed: bool = False,
        fill: FillSpec | None = None,
        opacity: float = 1.0,
        id: str | None = None,
    ) -> PathLayer:
        """Plot a pure-math parametric curve ``(x(t), y(t))`` onto the canvas.

        Uses ``SafeMathExpr`` (AST-whitelisted, zero ``eval``) to evaluate expressions
        over ``t in [t_min, t_max]``.

        Parameters
        ----------
        x_expr : str
            Mathematical expression for horizontal coordinate ``x(t)`` (e.g. ``"sin(3*t)"``).
        y_expr : str
            Mathematical expression for vertical coordinate ``y(t)`` (e.g. ``"sin(4*t)"``).
        t_min : float, default=0.0
            Start parameter value.
        t_max : float, default=2*pi
            End parameter value.
        samples : int, default=500
            Number of curve samples (must be ``>= 2``).
        scale : float, default=200.0
            Pixel scale factor multiplying evaluated ``(x, y)``.
        center : tuple[float, float] or None, default=None
            Canvas center ``(cx, cy)``; defaults to canvas center.
        params : dict[str, float] or None, default=None
            Optional extra named constants accessible inside the expressions.
        stroke : str or None, default="#38BDF8"
            Hex stroke color.
        stroke_width : float, default=2.5
            Stroke width in pixels.
        closed : bool, default=False
            Close the curve into a polygon.
        fill : FillSpec or None, default=None
            Optional interior fill when ``closed=True``.
        opacity : float, default=1.0
            Layer opacity in ``[0.0, 1.0]``.
        id : str or None, default=None
            Optional deterministic layer ID.

        Returns
        -------
        PathLayer
            Registered ``PathLayer`` containing the sampled parametric curve.

        Examples
        --------
        >>> layer = canvas.add_parametric_curve("sin(3*t)", "sin(4*t)", scale=180.0)
        """
        n = max(2, int(samples))
        cx, cy = center if center is not None else (self._width / 2.0, self._height / 2.0)
        ts = np.linspace(float(t_min), float(t_max), num=n, dtype=np.float64)
        extra = dict(params or {})
        xs = SafeMathExpr(x_expr).evaluate_array(t=ts, **extra)
        ys = SafeMathExpr(y_expr).evaluate_array(t=ts, **extra)
        pts = [(cx + float(x) * scale, cy - float(y) * scale) for x, y in zip(xs, ys, strict=True)]
        vp = VectorPath.from_polygon(pts, closed=closed)
        return self.add_vector_path(
            vp,
            closed=closed,
            fill=fill,
            stroke=stroke,
            stroke_width=stroke_width,
            opacity=opacity,
            id=id if id is not None else f"param_{uuid4().hex[:8]}",
        )

    def add_polar_curve(
        self,
        r_expr: str,
        *,
        theta_min: float = 0.0,
        theta_max: float = 6.283185307179586,
        samples: int = 500,
        scale: float = 200.0,
        center: tuple[float, float] | None = None,
        params: dict[str, float] | None = None,
        stroke: str | None = "#A855F7",
        stroke_width: float = 2.5,
        closed: bool = False,
        fill: FillSpec | None = None,
        opacity: float = 1.0,
        id: str | None = None,
    ) -> PathLayer:
        """Plot a pure-math polar curve ``r(theta)`` onto the canvas.

        Parameters
        ----------
        r_expr : str
            Mathematical expression in ``theta`` (or ``t``), e.g. ``"cos(5*theta)"``.
        theta_min : float, default=0.0
            Start angle in radians.
        theta_max : float, default=2*pi
            End angle in radians.
        samples : int, default=500
            Number of angular samples.
        scale : float, default=200.0
            Pixel radius scale factor.
        center : tuple[float, float] or None, default=None
            Canvas center ``(cx, cy)``; defaults to canvas center.
        params : dict[str, float] or None, default=None
            Optional extra named constants accessible inside ``r_expr``.
        stroke : str or None, default="#A855F7"
            Hex stroke color.
        stroke_width : float, default=2.5
            Stroke width in pixels.
        closed : bool, default=False
            Close the curve into a polygon.
        fill : FillSpec or None, default=None
            Optional interior fill when ``closed=True``.
        opacity : float, default=1.0
            Layer opacity in ``[0.0, 1.0]``.
        id : str or None, default=None
            Optional deterministic layer ID.

        Returns
        -------
        PathLayer
            Registered ``PathLayer`` containing the polar curve.

        Examples
        --------
        >>> layer = canvas.add_polar_curve("cos(5*theta)", scale=180.0)
        """
        n = max(2, int(samples))
        cx, cy = center if center is not None else (self._width / 2.0, self._height / 2.0)
        thetas = np.linspace(float(theta_min), float(theta_max), num=n, dtype=np.float64)
        extra = dict(params or {})
        rs = SafeMathExpr(r_expr).evaluate_array(theta=thetas, t=thetas, **extra)
        pts = [
            (cx + float(r * math.cos(th)) * scale, cy - float(r * math.sin(th)) * scale)
            for r, th in zip(rs, thetas, strict=True)
        ]
        vp = VectorPath.from_polygon(pts, closed=closed)
        return self.add_vector_path(
            vp,
            closed=closed,
            fill=fill,
            stroke=stroke,
            stroke_width=stroke_width,
            opacity=opacity,
            id=id if id is not None else f"polar_{uuid4().hex[:8]}",
        )

    def add_implicit_contour(
        self,
        fn_expr: str,
        *,
        x_bounds: tuple[float, float] = (-2.0, 2.0),
        y_bounds: tuple[float, float] = (-2.0, 2.0),
        resolution: int = 120,
        levels: Sequence[float] = (0.0,),
        bounds: Rect | None = None,
        params: dict[str, float] | None = None,
        stroke: str = "#22C55E",
        stroke_width: float = 2.0,
        opacity: float = 1.0,
        id: str | None = None,
    ) -> list[PathLayer]:
        """Extract and draw Marching Squares level-set contours of ``f(x, y) = level``.

        Parameters
        ----------
        fn_expr : str
            Implicit equation expression in ``x`` and ``y`` (e.g. ``"x**2 + y**2 - 1"``).
        x_bounds : tuple[float, float], default=(-2.0, 2.0)
            Mathematical domain along the X axis.
        y_bounds : tuple[float, float], default=(-2.0, 2.0)
            Mathematical domain along the Y axis.
        resolution : int, default=120
            Grid sampling resolution per axis.
        levels : Sequence[float], default=(0.0,)
            Iso-contour threshold values to extract.
        bounds : Rect or None, default=None
            Target canvas rectangle; defaults to a centered 80% region of the canvas.
        params : dict[str, float] or None, default=None
            Optional extra named constants accessible inside ``fn_expr``.
        stroke : str, default="#22C55E"
            Hex stroke color.
        stroke_width : float, default=2.0
            Stroke width in pixels.
        opacity : float, default=1.0
            Layer opacity in ``[0.0, 1.0]``.
        id : str or None, default=None
            Base ID prefix for generated contour layers.

        Returns
        -------
        list[PathLayer]
            List of registered ``PathLayer`` objects (one per iso-level with segments).

        Examples
        --------
        >>> layers = canvas.add_implicit_contour("x**2 + y**2 - 1", levels=[0.0])
        """
        target = (
            bounds
            if bounds is not None
            else Rect(
                x=self._width * 0.1,
                y=self._height * 0.1,
                width=self._width * 0.8,
                height=self._height * 0.8,
            )
        )
        res = max(8, int(resolution))
        xs = np.linspace(float(x_bounds[0]), float(x_bounds[1]), num=res, dtype=np.float64)
        ys = np.linspace(float(y_bounds[0]), float(y_bounds[1]), num=res, dtype=np.float64)
        gx, gy = np.meshgrid(xs, ys)
        extra = dict(params or {})
        field_vals = SafeMathExpr(fn_expr).evaluate_array(x=gx, y=gy, **extra)

        x_span = max(1e-9, float(x_bounds[1]) - float(x_bounds[0]))
        y_span = max(1e-9, float(y_bounds[1]) - float(y_bounds[0]))

        def _map_pt(mx: float, my: float) -> tuple[float, float]:
            px = target.x + ((mx - x_bounds[0]) / x_span) * target.width
            py = target.bottom - ((my - y_bounds[0]) / y_span) * target.height
            return (px, py)

        base_id = id if id is not None else f"contour_{uuid4().hex[:8]}"
        created: list[PathLayer] = []
        for idx, level in enumerate(levels):
            segs = extract_marching_squares_segments(field_vals, xs, ys, level=float(level))
            if not segs:
                continue
            vp = VectorPath()
            for p0, p1 in segs:
                c0 = _map_pt(p0[0], p0[1])
                c1 = _map_pt(p1[0], p1[1])
                vp.move_to(c0[0], c0[1]).line_to(c1[0], c1[1])
            created.append(
                self.add_vector_path(
                    vp,
                    closed=False,
                    fill=None,
                    stroke=stroke,
                    stroke_width=stroke_width,
                    opacity=opacity,
                    id=f"{base_id}_{idx}",
                )
            )
        return created

    def add_lsystem(
        self,
        axiom: str,
        rules: dict[str, str],
        *,
        iterations: int = 4,
        angle_deg: float = 25.0,
        step: float = 12.0,
        start: tuple[float, float] | None = None,
        initial_angle_deg: float = -90.0,
        stroke: str = "#22C55E",
        stroke_width: float = 2.0,
        opacity: float = 1.0,
        id: str | None = None,
    ) -> list[PathLayer]:
        """Generate and draw an L-system fractal or botanical structure on the canvas.

        Parameters
        ----------
        axiom : str
            Initial grammar string (e.g. ``"F"`` or ``"X"``).
        rules : dict[str, str]
            Production rewrite rules mapping symbols to replacement strings.
        iterations : int, default=4
            Number of parallel grammar rewrites.
        angle_deg : float, default=25.0
            Turn angle in degrees for ``+`` and ``-`` commands.
        step : float, default=12.0
            Forward draw step length in pixels.
        start : tuple[float, float] or None, default=None
            Starting ``(x, y)`` turtle coordinate; defaults to bottom-center of canvas.
        initial_angle_deg : float, default=-90.0
            Initial turtle heading in degrees (``-90.0`` points straight up).
        stroke : str, default="#22C55E"
            Hex stroke color.
        stroke_width : float, default=2.0
            Stroke width in pixels.
        opacity : float, default=1.0
            Layer opacity in ``[0.0, 1.0]``.
        id : str or None, default=None
            Base ID prefix for generated branch path layers.

        Returns
        -------
        list[PathLayer]
            Registered ``PathLayer`` polylines produced by the L-system turtle.

        Examples
        --------
        >>> layers = canvas.add_lsystem("F", {"F": "F[+F]F[-F]F"}, iterations=3)
        """
        origin = start if start is not None else (self._width / 2.0, self._height * 0.85)
        instructions = expand_lsystem(axiom, rules, iterations=iterations)
        polylines = lsystem_to_polylines(
            instructions,
            start=origin,
            angle_deg=angle_deg,
            step=step,
            initial_angle_deg=initial_angle_deg,
        )
        base_id = id if id is not None else f"lsys_{uuid4().hex[:8]}"
        created: list[PathLayer] = []
        for idx, poly in enumerate(polylines):
            vp = VectorPath.from_polygon(poly, closed=False)
            created.append(
                self.add_vector_path(
                    vp,
                    closed=False,
                    fill=None,
                    stroke=stroke,
                    stroke_width=stroke_width,
                    opacity=opacity,
                    id=f"{base_id}_{idx}",
                )
            )
        return created

    def add_voronoi(
        self,
        points: Sequence[tuple[float, float]] | int,
        *,
        palette: Sequence[str] = ("#0EA5E9", "#6366F1", "#A855F7", "#EC4899", "#14B8A6"),
        bounds: Rect | None = None,
        seed: int = 42,
        stroke: str | None = "#0F172A",
        stroke_width: float = 2.0,
        opacity: float = 1.0,
        id: str | None = None,
    ) -> list[PathLayer]:
        """Generate a deterministic Voronoi stained-glass / low-poly tessellation.

        Parameters
        ----------
        points : Sequence[tuple[float, float]] or int
            Explicit seed coordinates or integer count of deterministic pseudo-random sites.
        palette : Sequence[str], optional
            Ordered hex colors cycled across Voronoi cells.
        bounds : Rect or None, default=None
            Clipping rectangle for the tessellation; defaults to full canvas bounds.
        seed : int, default=42
            Deterministic PRNG seed used when ``points`` is an integer.
        stroke : str or None, default="#0F172A"
            Optional cell border hex stroke color.
        stroke_width : float, default=2.0
            Cell border stroke width in pixels.
        opacity : float, default=1.0
            Layer opacity in ``[0.0, 1.0]``.
        id : str or None, default=None
            Base ID prefix for generated cell layers.

        Returns
        -------
        list[PathLayer]
            Registered closed ``PathLayer`` polygons for each Voronoi cell.

        Examples
        --------
        >>> cells = canvas.add_voronoi(18, palette=["#38BDF8", "#6366F1", "#1E293B"], seed=7)
        """
        target = (
            bounds
            if bounds is not None
            else Rect(x=0.0, y=0.0, width=float(self._width), height=float(self._height))
        )
        if not palette:
            raise ValueError("add_voronoi requires a non-empty palette.")
        if isinstance(points, int):
            count = max(1, int(points))
            rng = np.random.default_rng(int(seed))
            xs = rng.uniform(target.left, target.right, size=count)
            ys = rng.uniform(target.top, target.bottom, size=count)
            seeds: list[tuple[float, float]] = [
                (float(x), float(y)) for x, y in zip(xs, ys, strict=True)
            ]
        else:
            seeds = [(float(px), float(py)) for px, py in points]
        cells = compute_voronoi_cells(seeds, target)
        base_id = id if id is not None else f"voronoi_{uuid4().hex[:8]}"
        created: list[PathLayer] = []
        for idx, poly in enumerate(cells):
            vp = VectorPath.from_polygon(poly, closed=True)
            fill_col = palette[idx % len(palette)]
            created.append(
                self.add_vector_path(
                    vp,
                    closed=True,
                    fill=fill_col,
                    stroke=stroke,
                    stroke_width=stroke_width,
                    opacity=opacity,
                    id=f"{base_id}_{idx}",
                )
            )
        return created

    def add_adjustment_layer(
        self,
        adjustment_spec: AdjustmentSpec,
        *,
        clip_to_layer_id: str | None = None,
        opacity: float = 1.0,
        z_index: int | None = None,
        id: str | None = None,
    ) -> AdjustmentLayer:
        """Add a non-destructive Photoshop-style ``AdjustmentLayer`` to the canvas stack.

        Parameters
        ----------
        adjustment_spec : AdjustmentSpec
            Adjustment operation (``CurvesAdjustment``, ``LevelsAdjustment``,
            ``HSLAdjustment``, or ``GradientMapAdjustment``).
        clip_to_layer_id : str or None, default=None
            When ``None``, adjusts all layers below it in z-order. When set to a
            sibling layer ID, applies exclusively to that target layer.
        opacity : float, default=1.0
            Adjustment blend strength in ``[0.0, 1.0]``.
        z_index : int or None, default=None
            Explicit stacking order; defaults to top of stack.
        id : str or None, default=None
            Optional deterministic layer ID.

        Returns
        -------
        AdjustmentLayer
            Registered ``AdjustmentLayer``.

        Examples
        --------
        >>> adj = canvas.add_adjustment_layer(
        ...     GradientMapAdjustment("#0F172A", "#38BDF8"), opacity=0.75
        ... )
        """
        if clip_to_layer_id is not None:
            self.get_layer(clip_to_layer_id)
        layer = AdjustmentLayer(
            id=id if id is not None else f"adjust_{uuid4().hex[:8]}",
            x=0.0,
            y=0.0,
            width=float(self._width),
            height=float(self._height),
            opacity=float(opacity),
            z_index=self._next_z_index() if z_index is None else int(z_index),
            adjustment_spec=adjustment_spec,
            clip_to_layer_id=clip_to_layer_id,
        )
        self._register_layer(layer)
        return layer

    def add_collage_grid(
        self,
        images: Sequence[Image.Image | NDArray[np.uint8] | Path | str],
        *,
        layout: str = "hero_left",
        bounds: Rect | None = None,
        gap: float = 12.0,
        corner_radius: float = 12.0,
        focal_point: tuple[float, float] = (0.5, 0.5),
        shadow: DropShadow | None = None,
        id: str | None = None,
    ) -> list[ImageLayer]:
        """Arrange multiple images into a Canva-style multi-photo collage grid.

        Parameters
        ----------
        images : Sequence[Image.Image | NDArray[np.uint8] | Path | str]
            Ordered image sources to populate the collage slots.
        layout : str, default="hero_left"
            Collage preset (``"hero_left"``, ``"triptych"``, ``"bento_4"``, or ``"magazine"``).
        bounds : Rect or None, default=None
            Outer bounding rectangle; defaults to a 48px-inset canvas frame.
        gap : float, default=12.0
            Gutter spacing in pixels between photo slots.
        corner_radius : float, default=12.0
            Rounded corner clipping radius applied to each photo frame.
        focal_point : tuple[float, float], default=(0.5, 0.5)
            Normalized ``"cover"`` crop focal point applied to all slots.
        shadow : DropShadow or None, default=None
            Optional drop shadow on each collage frame.
        id : str or None, default=None
            Base ID prefix for generated ``ImageLayer`` frames.

        Returns
        -------
        list[ImageLayer]
            Ordered list of registered ``ImageLayer`` frames.

        Examples
        --------
        >>> frames = canvas.add_collage_grid([img1, img2, img3], layout="hero_left")
        """
        target = (
            bounds
            if bounds is not None
            else Rect(
                x=48.0,
                y=48.0,
                width=max(1.0, float(self._width) - 96.0),
                height=max(1.0, float(self._height) - 96.0),
            )
        )
        rects = compute_collage_rects(len(images), layout, target, gap=gap)
        base_id = id if id is not None else f"collage_{uuid4().hex[:8]}"
        created: list[ImageLayer] = []
        for idx, (src, slot) in enumerate(zip(images, rects, strict=True)):
            created.append(
                self.add_image(
                    src,
                    x=slot.x,
                    y=slot.y,
                    width=slot.width,
                    height=slot.height,
                    fit="cover",
                    corner_radius=corner_radius,
                    focal_point=focal_point,
                    shadow=shadow,
                    id=f"{base_id}_{idx}",
                )
            )
        return created

    def add_mesh_background(
        self,
        mesh: _creative.MeshGradient,
        *,
        id: str | None = None,
    ) -> ImageLayer:
        """Render a ``MeshGradient`` color field as a full-canvas background layer at ``z_index=0``.

        Parameters
        ----------
        mesh : MeshGradient
            Multi-point color-field gradient specification.
        id : str or None, default=None
            Optional deterministic layer ID.

        Returns
        -------
        ImageLayer
            Registered background ``ImageLayer`` at the bottom of the layer stack.
        """
        img = _creative.render_mesh_gradient(self._width, self._height, mesh)
        min_z = min((layer.z_index for layer in self.layers), default=1)
        return self.add_image(
            img,
            x=0.0,
            y=0.0,
            width=float(self._width),
            height=float(self._height),
            fit="fill",
            z_index=min(0, min_z - 1),
            id=id if id is not None else f"mesh_bg_{uuid4().hex[:8]}",
        )

    def add_image_frame(
        self,
        source: Image.Image | NDArray[np.uint8] | Path | str,
        *,
        x: float = 0.0,
        y: float = 0.0,
        width: float = 400.0,
        height: float = 300.0,
        fit: str = "cover",
        clip_shape: str = "rounded",
        corner_radius: float = 16.0,
        scrim: str | None = None,
        scrim_color: str = "#0F172A",
        scrim_opacity: float = 0.72,
        focal_point: tuple[float, float] = (0.5, 0.5),
        shadow: DropShadow | None = None,
        id: str | None = None,
    ) -> ImageLayer:
        """Add an aspect-ratio-safe clipped ``ImageFrame`` with optional WCAG contrast scrim."""
        return _creative.add_image_frame(
            self,
            source,
            x=x,
            y=y,
            width=width,
            height=height,
            fit=fit,
            clip_shape=clip_shape,
            corner_radius=corner_radius,
            scrim=scrim,
            scrim_color=scrim_color,
            scrim_opacity=scrim_opacity,
            focal_point=focal_point,
            shadow=shadow,
            id=id,
        )

    def add_sticker(
        self,
        kind: str = "star",
        *,
        x: float = 0.0,
        y: float = 0.0,
        size: float = 96.0,
        fill: str = "#F59E0B",
        stroke: str | None = None,
        stroke_width: float = 0.0,
        die_cut: bool = True,
        die_cut_width: float = 6.0,
        die_cut_color: str = "#FFFFFF",
        shadow: DropShadow | None = None,
        id: str | None = None,
    ) -> PathLayer:
        """Add a recolorable vector sticker/stamp with optional white die-cut outline."""
        return _creative.add_sticker(
            self,
            kind,
            x=x,
            y=y,
            size=size,
            fill=fill,
            stroke=stroke,
            stroke_width=stroke_width,
            die_cut=die_cut,
            die_cut_width=die_cut_width,
            die_cut_color=die_cut_color,
            shadow=shadow,
            id=id,
        )

    def add_surface_shader(
        self,
        shader: _creative.SurfaceShader,
        *,
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        id: str | None = None,
    ) -> ImageLayer:
        """Add a procedural surface overlay shader (grain, scanlines, halftone, ASCII grid)."""
        return _creative.add_surface_shader(
            self,
            shader,
            opacity=opacity,
            blend_mode=blend_mode,
            id=id,
        )

    def add_jitter_path(
        self,
        points: Sequence[tuple[float, float]],
        *,
        jitter: float = 0.4,
        step: float = 14.0,
        seed: int = 42,
        closed: bool = False,
        fill: FillSpec | None = None,
        stroke: str | None = "#0F172A",
        stroke_width: float = 3.0,
        id: str | None = None,
    ) -> PathLayer:
        """Draw a hand-drawn jittered/wobbly vector path (Rubberhose / Doodle style)."""
        pts = _creative.jitter_polyline(points, jitter=jitter, step=step, seed=seed)
        vp = VectorPath.from_polygon(pts, closed=closed)
        return self.add_vector_path(
            vp,
            closed=closed,
            fill=fill,
            stroke=stroke,
            stroke_width=stroke_width,
            id=id if id is not None else f"jitter_{uuid4().hex[:8]}",
        )

    def add_pill(
        self,
        text: str,
        *,
        x: float = 0.0,
        y: float = 0.0,
        bg_color: str = "#1E293B",
        text_color: str = "#38BDF8",
        border_color: str | None = "#38BDF8",
        font_family: str = "mono",
        font_style: FontStyle | str = FontStyle.BOLD,
        font_size: int = 16,
        padding_x: float = 20.0,
        padding_y: float = 10.0,
        id: str | None = None,
    ) -> GroupLayer:
        """Add a self-centering pill badge widget with automatic container sizing."""
        return _creative.add_pill(
            self,
            text,
            x=x,
            y=y,
            bg_color=bg_color,
            text_color=text_color,
            border_color=border_color,
            font_family=font_family,
            font_style=font_style,
            font_size=font_size,
            padding_x=padding_x,
            padding_y=padding_y,
            id=id,
        )

    def add_cta_button(
        self,
        label: str,
        *,
        x: float = 0.0,
        y: float = 0.0,
        bg_color: str = "#38BDF8",
        text_color: str = "#0F172A",
        font_size: int = 22,
        padding_x: float = 32.0,
        padding_y: float = 16.0,
        corner_radius: float = 12.0,
        shadow: DropShadow | None = None,
        id: str | None = None,
    ) -> GroupLayer:
        """Add a self-centering CTA button widget with automatic text centering."""
        return _creative.add_cta_button(
            self,
            label,
            x=x,
            y=y,
            bg_color=bg_color,
            text_color=text_color,
            font_size=font_size,
            padding_x=padding_x,
            padding_y=padding_y,
            corner_radius=corner_radius,
            shadow=shadow,
            id=id,
        )

    def add_header_block(
        self,
        title: str,
        *,
        eyebrow: str | None = None,
        subtitle: str | None = None,
        x: float = 0.0,
        y: float = 0.0,
        max_width: float = 800.0,
        align: str = "center",
        eyebrow_color: str = "#38BDF8",
        title_color: str = "#F8FAFC",
        subtitle_color: str = "#CBD5E1",
        title_size: int = 56,
        subtitle_size: int = 24,
        id: str | None = None,
    ) -> GroupLayer:
        """Add a stacked eyebrow + headline + subtitle header block."""
        return _creative.add_header_block(
            self,
            title,
            eyebrow=eyebrow,
            subtitle=subtitle,
            x=x,
            y=y,
            max_width=max_width,
            align=align,
            eyebrow_color=eyebrow_color,
            title_color=title_color,
            subtitle_color=subtitle_color,
            title_size=title_size,
            subtitle_size=subtitle_size,
            id=id,
        )

    def add_kpi_card(
        self,
        label: str,
        value: str,
        *,
        delta: str | None = None,
        x: float = 0.0,
        y: float = 0.0,
        width: float = 280.0,
        height: float = 148.0,
        bg_color: str = "#1E293B",
        border_color: str = "#334155",
        label_color: str = "#94A3B8",
        value_color: str = "#F8FAFC",
        delta_color: str = "#22C55E",
        corner_radius: float = 16.0,
        id: str | None = None,
    ) -> GroupLayer:
        """Add a structured KPI metric card widget with automatic internal spacing."""
        return _creative.add_kpi_card(
            self,
            label,
            value,
            delta=delta,
            x=x,
            y=y,
            width=width,
            height=height,
            bg_color=bg_color,
            border_color=border_color,
            label_color=label_color,
            value_color=value_color,
            delta_color=delta_color,
            corner_radius=corner_radius,
            id=id,
        )

    def vstack(
        self,
        layer_ids: Sequence[str],
        *,
        x: float | None = None,
        y: float | None = None,
        gap: float = 16.0,
        align: str = "left",
    ) -> list[str]:
        """Arrange ``layer_ids`` vertically with uniform ``gap`` and cross-axis ``align``."""
        return _creative.vstack(self, layer_ids, x=x, y=y, gap=gap, align=align)

    def hstack(
        self,
        layer_ids: Sequence[str],
        *,
        x: float | None = None,
        y: float | None = None,
        gap: float = 16.0,
        align: str = "top",
    ) -> list[str]:
        """Arrange ``layer_ids`` horizontally with uniform ``gap`` and cross-axis ``align``."""
        return _creative.hstack(self, layer_ids, x=x, y=y, gap=gap, align=align)

    def grid_layout(
        self,
        layer_ids: Sequence[str],
        *,
        columns: int = 2,
        x: float = 0.0,
        y: float = 0.0,
        gap_x: float = 16.0,
        gap_y: float = 16.0,
    ) -> list[str]:
        """Arrange ``layer_ids`` in a deterministic row-major grid of ``columns`` columns."""
        return _creative.grid_layout(
            self, layer_ids, columns=columns, x=x, y=y, gap_x=gap_x, gap_y=gap_y
        )

    def add_html_block(
        self,
        markup: str,
        *,
        x: float = 0.0,
        y: float = 0.0,
        width: int = 800,
        height: int = 450,
        style: Any = None,
        css_vars: dict[str, str] | None = None,
        audit_dom: bool = True,
        defer: bool = True,
        backend: Any = "auto",
        id: str | None = None,
    ) -> ImageLayer:
        """Mount a sandboxed, ``RenderCache``-backed ``HtmlBlock`` onto the RGBA backplane.

        When ``defer=True`` (the default), rasterization is deferred until
        ``render_image()``, ``export_png()``, ``auto_fix()``, or ``render_batch()`` so
        building multi-canvas suites stays instantaneous while enforcing ``PL-E601``
        sandbox validation immediately.
        """
        from platen.canvas.browser_pool import GLOBAL_BROWSER_POOL

        block = HtmlBlock(
            markup=markup,
            width=int(width),
            height=int(height),
            style=style,
            css_vars=dict(css_vars or {}),
            audit_dom=audit_dom,
            backend=backend,
        )
        # Always enforce PL-E601 sandbox validation eagerly on add_html_block().
        GLOBAL_BROWSER_POOL.policy.validate_html_markup(markup)
        layer_id = id if id is not None else f"html_{uuid4().hex[:8]}"
        if defer:
            placeholder = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
            layer = self.add_image(
                placeholder,
                x=x,
                y=y,
                width=float(width),
                height=float(height),
                fit="fill",
                id=layer_id,
            )
            self._html_blocks[layer_id] = block
            self._deferred_html_blocks[layer_id] = block
            return layer
        img = block.render_image()
        layer = self.add_image(
            img,
            x=x,
            y=y,
            width=float(width),
            height=float(height),
            fit="fill",
            id=layer_id,
        )
        self._html_blocks[layer_id] = block
        return layer

    def add_latex_block(
        self,
        tex: str,
        *,
        x: float = 0.0,
        y: float = 0.0,
        width: float | None = None,
        height: float | None = None,
        font_size: int = 36,
        color: str | None = None,
        style: Any = None,
        id: str | None = None,
    ) -> ImageLayer:
        """Mount a sandboxed, offline-safe ``LatexBlock`` onto the RGBA backplane."""
        block = LatexBlock(tex=tex, font_size=int(font_size), color=color, style=style)
        img = block.render_image()
        target_w = float(img.width)
        target_h = float(img.height)
        fit_mode = "fill"
        if width is not None and height is not None:
            target_w = float(width)
            target_h = float(height)
            fit_mode = "contain"
        elif width is not None:
            target_w = float(width)
            target_h = max(1.0, target_w * (img.height / max(1, img.width)))
        elif height is not None:
            target_h = float(height)
            target_w = max(1.0, target_h * (img.width / max(1, img.height)))
        return self.add_image(
            img,
            x=x,
            y=y,
            width=target_w,
            height=target_h,
            fit=fit_mode,
            id=id if id is not None else f"latex_{uuid4().hex[:8]}",
        )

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

        if (
            isinstance(layer, TextLayer)
            and any(
                k in changes
                for k in (
                    "text",
                    "font_family",
                    "font_style",
                    "font_size",
                    "max_width",
                    "width",
                    "line_height",
                )
            )
        ) or (
            isinstance(layer, RichTextLayer)
            and any(
                k in changes
                for k in ("spans", "font_family", "font_size", "max_width", "width", "line_height")
            )
        ):
            self._sync_text_bounds(
                layer,
                treat_width_as_max=("width" in changes and "max_width" not in changes),
            )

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
        self._html_blocks.pop(layer_id, None)
        self._deferred_html_blocks.pop(layer_id, None)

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

    def _sync_text_bounds(self, layer: Layer, *, treat_width_as_max: bool = False) -> None:
        """Recompute exact wrapped pixel dimensions for ``TextLayer`` and ``RichTextLayer``."""
        if isinstance(layer, TextLayer):
            effective_max_w = layer.max_width
            if treat_width_as_max and effective_max_w is None and layer.width > 0.0:
                effective_max_w = layer.width
                layer.max_width = effective_max_w
            lines, measured_w, measured_h = FontRegistry.wrap_and_measure_text(
                layer.text,
                family=layer.font_family,
                style=layer.font_style,
                font_size=float(layer.font_size),
                max_width=effective_max_w,
                line_height=layer.line_height,
            )
            pil_w = max(
                (
                    FontRegistry.measure_pil_text_width(
                        ln,
                        family=layer.font_family,
                        style=layer.font_style,
                        font_size=float(layer.font_size),
                    )
                    for ln in lines
                ),
                default=0.0,
            )
            true_w = max(float(measured_w), float(pil_w))
            layer.width = (
                max(true_w, float(effective_max_w))
                if effective_max_w is not None and layer.text_align in {"center", "right"}
                else true_w
            )
            layer.height = float(measured_h)
        elif isinstance(layer, RichTextLayer):
            effective_max_w = layer.max_width
            if treat_width_as_max and effective_max_w is None and layer.width > 0.0:
                effective_max_w = layer.width
                layer.max_width = effective_max_w
            _, measured_w, measured_h = layout_rich_text(
                layer.spans,
                font_family=layer.font_family,
                font_size=layer.font_size,
                default_color=layer.color,
                max_width=effective_max_w,
                line_height=layer.line_height,
            )
            layer.width = max(1.0, float(measured_w))
            layer.height = max(1.0, float(measured_h))

    def assert_within_bounds(self, padding: float = 0.0) -> None:
        """Verify that every visible layer fits inside the canvas inset by ``padding``."""
        safe_bounds = self.bounds.inset(padding)
        for layer in self.layers:
            if not layer.visible or isinstance(layer, AdjustmentLayer):
                continue
            self._sync_text_bounds(layer)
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

    def assert_no_full_occlusion(self, *, coverage_threshold: float = 0.85) -> None:
        """Verify no opaque layer covering >= ``coverage_threshold`` occludes layers below.

        Parameters
        ----------
        coverage_threshold : float, default=0.85
            Fraction of total canvas area (``0.0..1.0``) above which an opaque normal-blend
            layer is treated as a full-canvas background occluder.

        Raises
        ------
        CanvasOcclusionError
            Raised (``PL-E006 [CanvasOcclusion]``) when a full-canvas opaque layer sits above
            visible sibling layers in z-order and hides them.
        """
        canvas_area = max(1.0, self.bounds.area)
        visible_layers = [
            layer
            for layer in self.layers
            if layer.visible and not isinstance(layer, (GroupLayer, AdjustmentLayer))
        ]
        if len(visible_layers) > 1 and self._deferred_html_blocks:
            self._materialize_html_blocks()
        for idx, occluder in enumerate(visible_layers):
            if occluder.opacity < 0.85 or occluder.blend_mode != BlendMode.NORMAL:
                continue
            if occluder.clip_to is not None:
                continue
            if isinstance(occluder, ShapeLayer) and (
                occluder.fill is None or occluder.clip_shape is not None
            ):
                continue
            if isinstance(occluder, ImageLayer):
                src_img = _load_source_image(occluder.source).convert("RGBA")
                alpha_arr = np.asarray(src_img.getchannel("A"), dtype=np.float32) * float(
                    occluder.opacity
                )
                opaque_fraction = float(np.mean(alpha_arr >= 216.0))
                if opaque_fraction < coverage_threshold:
                    continue
            inter_canvas = occluder.bounds.intersection(self.bounds)
            if inter_canvas is None:
                continue
            coverage = inter_canvas.area / canvas_area
            if coverage < coverage_threshold:
                continue
            occluded_ids: list[str] = []
            for lower in visible_layers[:idx]:
                if lower.z_index >= occluder.z_index:
                    continue
                inter = lower.bounds.intersection(occluder.bounds)
                if (
                    inter is not None
                    and lower.bounds.area > 0.0
                    and inter.area / lower.bounds.area >= 0.90
                ):
                    occluded_ids.append(lower.id)
            if occluded_ids:
                min_z = min(layer.z_index for layer in visible_layers)
                raise CanvasOcclusionError(
                    f"Layer {occluder.id!r} covers {coverage * 100.0:.1f}% of the canvas "
                    f"at z_index={occluder.z_index} and fully occludes {len(occluded_ids)} "
                    f"underlying layer(s): {occluded_ids}.",
                    remediation=(
                        f"Send the background layer to the bottom of the stack with "
                        f"canvas.reorder_layer({occluder.id!r}, {min(0, min_z - 1)}) "
                        "or pass z_index=0 when creating it."
                    ),
                    details={
                        "occluder_id": occluder.id,
                        "coverage_ratio": round(coverage, 4),
                        "occluded_layer_ids": occluded_ids,
                        "occluder_z_index": occluder.z_index,
                    },
                )

    def assert_stroke_contrast(self, layer_id: str, *, min_ratio: float = 3.0) -> float:
        """Verify that a ``ShapeLayer`` or ``PathLayer`` stroke meets WCAG 2.1 non-text contrast.

        Parameters
        ----------
        layer_id : str
            Identifier of the target ``ShapeLayer`` or ``PathLayer``.
        min_ratio : float, default=3.0
            Minimum WCAG 2.1 non-text contrast ratio (``>= 3.0:1``).

        Returns
        -------
        float
            Measured contrast ratio in ``[1.0, 21.0]``.

        Raises
        ------
        ContrastError
            Raised (``PL-E003 [LowContrast]``) when stroke contrast falls below ``min_ratio``.
        """
        layer = self.get_layer(layer_id)
        if not isinstance(layer, (ShapeLayer, PathLayer)) or layer.stroke is None:
            raise TypeError(
                f"assert_stroke_contrast requires a ShapeLayer/PathLayer with stroke, "
                f"got {type(layer).__name__} ({layer_id!r})."
            )
        ordered = self.layers
        target_pos = ordered.index(layer)
        underneath = ordered[:target_pos]
        backdrop = CanvasRenderer.render_array(
            self._width, self._height, self._background, underneath
        )
        h, w = backdrop.shape[:2]
        b = layer.bounds
        x0 = max(0, min(w - 1, round(b.x)))
        y0 = max(0, min(h - 1, round(b.y)))
        x1 = max(x0 + 1, min(w, int(np.ceil(b.right))))
        y1 = max(y0 + 1, min(h, int(np.ceil(b.bottom))))
        mean_rgb = backdrop[y0:y1, x0:x1, :3].mean(axis=(0, 1))
        bg_rgb = (int(round(mean_rgb[0])), int(round(mean_rgb[1])), int(round(mean_rgb[2])))
        st_r, st_g, st_b, _ = parse_hex_color(layer.stroke)
        ratio = _contrast_ratio(
            (float(st_r), float(st_g), float(st_b)),
            (float(bg_rgb[0]), float(bg_rgb[1]), float(bg_rgb[2])),
        )
        if ratio < min_ratio:
            recommended = CanvasRenderer.recommended_text_color(bg_rgb)
            bg_hex = f"#{bg_rgb[0]:02X}{bg_rgb[1]:02X}{bg_rgb[2]:02X}"
            raise ContrastError(
                f"{type(layer).__name__} {layer_id!r} stroke contrast {ratio:.2f}:1 is below "
                f"minimum {min_ratio:.2f}:1 (stroke={layer.stroke}, bg={bg_hex}).",
                remediation=(
                    f"Update stroke with canvas.update_layer({layer_id!r}, stroke={recommended!r})."
                ),
                details={
                    "layer_id": layer_id,
                    "measured_ratio": round(ratio, 3),
                    "min_ratio": min_ratio,
                    "stroke_color": layer.stroke,
                    "background_color": bg_hex,
                    "recommended_color": recommended,
                },
            )
        return ratio

    def assert_layout_density(self, *, min_coverage: float = 0.15) -> float:
        """Verify foreground content occupies at least ``min_coverage`` of the canvas area.

        Parameters
        ----------
        min_coverage : float, default=0.15
            Minimum union coverage fraction (``0.0..1.0``) required for foreground layers.

        Returns
        -------
        float
            Measured foreground coverage fraction in ``[0.0, 1.0]``.

        Raises
        ------
        SparseLayoutError
            Raised (``PL-E007 [SparseLayout]``) when coverage is below ``min_coverage``.
        """
        canvas_area = max(1.0, self.bounds.area)
        fg_layers = [
            layer
            for layer in self.layers
            if layer.visible
            and not isinstance(layer, (GroupLayer, AdjustmentLayer))
            and (layer.bounds.area / canvas_area) < 0.85
        ]
        # Compute exact union area on a 64x64 coverage grid (zero double-counting).
        grid_n = 64
        covered = np.zeros((grid_n, grid_n), dtype=bool)
        for layer in fg_layers:
            inter = layer.bounds.intersection(self.bounds)
            if inter is None or inter.area <= 0.0:
                continue
            gx0 = max(0, min(grid_n, int((inter.left / self._width) * grid_n)))
            gx1 = max(gx0 + 1, min(grid_n, int(np.ceil((inter.right / self._width) * grid_n))))
            gy0 = max(0, min(grid_n, int((inter.top / self._height) * grid_n)))
            gy1 = max(gy0 + 1, min(grid_n, int(np.ceil((inter.bottom / self._height) * grid_n))))
            covered[gy0:gy1, gx0:gx1] = True

        ratio = float(covered.mean())
        if ratio < min_coverage:
            raise SparseLayoutError(
                f"Canvas {self._id!r} foreground coverage {ratio * 100.0:.1f}% is below "
                f"minimum {min_coverage * 100.0:.1f}% (dead-space layout).",
                remediation=(
                    "Increase headline/card scale, add visual focal elements (charts, frames, "
                    "KPI cards), or disable strict_layout=False for minimalist wireframes."
                ),
                details={
                    "canvas_id": self._id,
                    "coverage_ratio": round(ratio, 4),
                    "min_coverage": min_coverage,
                    "foreground_layer_count": len(fg_layers),
                },
            )
        return ratio

    def audit_proportions(self) -> dict[str, Any]:
        """Run zero-latency visual balance, margin rhythm, and typographic hierarchy heuristics.

        Returns
        -------
        dict[str, Any]
            Structured proportion report containing ``score`` (``0..100``), ``balance``,
            ``margins``, ``typography_ratio``, and ``warnings``.
        """
        return evaluate_layout_heuristics(self).to_dict()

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
            candidates = [
                layer
                for layer in self.layers
                if layer.visible and not isinstance(layer, (GroupLayer, AdjustmentLayer))
            ]
        if only_text:
            candidates = [
                layer for layer in candidates if isinstance(layer, (TextLayer, RichTextLayer))
            ]

        for layer in candidates:
            self._sync_text_bounds(layer)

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
        """Verify that a text, equation, or group layer meets WCAG contrast over its backdrop."""
        self._materialize_html_blocks()
        layer = self.get_layer(layer_id)
        if isinstance(layer, GroupLayer):
            ratios: list[float] = []
            for cid in layer.children:
                child = self._graph.state.get(cid)
                if isinstance(child, (TextLayer, RichTextLayer)):
                    ratios.append(self.assert_contrast(cid, min_ratio=min_ratio))
            if not ratios:
                raise TypeError(
                    f"GroupLayer {layer_id!r} contains no TextLayer/RichTextLayer children."
                )
            return min(ratios)

        if not isinstance(layer, (TextLayer, RichTextLayer, ImageLayer)):
            raise TypeError(
                f"assert_contrast requires a TextLayer, RichTextLayer, ImageLayer, or GroupLayer, "
                f"got {type(layer).__name__} ({layer_id!r})."
            )

        ordered = self.layers
        target_pos = ordered.index(layer)
        underneath = ordered[:target_pos]
        backdrop = CanvasRenderer.render_array(
            self._width, self._height, self._background, underneath
        )

        if isinstance(layer, TextLayer):
            fg_hex = layer.color
            fg_r, fg_g, fg_b, _ = parse_hex_color(fg_hex)
            fg_rgb = (float(fg_r), float(fg_g), float(fg_b))
        elif isinstance(layer, RichTextLayer):
            fg_hex = layer.spans[0].color or layer.color if layer.spans else layer.color
            fg_r, fg_g, fg_b, _ = parse_hex_color(fg_hex)
            fg_rgb = (float(fg_r), float(fg_g), float(fg_b))
        else:
            sampled_fg = CanvasRenderer.sample_image_foreground_rgb(layer)
            if sampled_fg is None:
                return 21.0
            fg_rgb = (float(sampled_fg[0]), float(sampled_fg[1]), float(sampled_fg[2]))
            fg_hex = f"#{sampled_fg[0]:02X}{sampled_fg[1]:02X}{sampled_fg[2]:02X}"

        bg_rgb, ratio = CanvasRenderer.sample_worst_backdrop_rgb(layer.bounds, fg_rgb, backdrop)
        if ratio < min_ratio:
            recommended = CanvasRenderer.recommended_text_color(bg_rgb)
            bg_hex = f"#{bg_rgb[0]:02X}{bg_rgb[1]:02X}{bg_rgb[2]:02X}"
            raise ContrastError(
                f"{type(layer).__name__} {layer_id!r} contrast ratio {ratio:.2f}:1 is below "
                f"minimum {min_ratio:.2f}:1 (fg={fg_hex}, bg={bg_hex}).",
                remediation=(
                    f"Update color with canvas.update_layer({layer_id!r}, color={recommended!r}) "
                    f"or place a dark scrim/surface behind it for WCAG contrast."
                ),
                details={
                    "layer_id": layer_id,
                    "measured_ratio": round(ratio, 3),
                    "min_ratio": min_ratio,
                    "foreground_color": fg_hex,
                    "background_color": bg_hex,
                    "recommended_color": recommended,
                },
            )
        return ratio

    def assert_all_contrast(self, *, min_ratio: float = 4.5) -> dict[str, float]:
        """Verify WCAG contrast on every visible text layer against actual composited pixels."""
        ratios: dict[str, float] = {}
        for layer in self.layers:
            if not layer.visible or layer.opacity <= 0.0:
                continue
            if isinstance(layer, (TextLayer, RichTextLayer)):
                ratios[layer.id] = self.assert_contrast(layer.id, min_ratio=min_ratio)
        return ratios

    def auto_fix(self, *, max_passes: int = 3, padding: float = 16.0) -> Any:
        """Transactionally self-heal ``PL-E001``..``PL-E003`` violations and return a ``FixLog``."""
        self._materialize_html_blocks()
        from platen.compiler.autofix import auto_fix_canvas

        return auto_fix_canvas(self, max_passes=max_passes, padding=padding)

    def assert_glyphs_supported(self) -> None:
        """Assert that every text layer glyph exists in its active font.

        Raises
        ------
        UnsupportedGlyphError
            Raised (``PL-E005``) with missing characters, ASCII fallbacks, and remediation.
        """
        for layer in self.layers:
            if not layer.visible or isinstance(layer, AdjustmentLayer):
                continue
            if isinstance(layer, TextLayer):
                FontRegistry.assert_text_glyphs(
                    layer.text,
                    family=layer.font_family,
                    style=layer.font_style,
                    layer_id=layer.id,
                )
            elif isinstance(layer, RichTextLayer):
                for span in layer.spans:
                    FontRegistry.assert_text_glyphs(
                        span.text,
                        family=layer.font_family,
                        style=span.resolved_style(),
                        layer_id=layer.id,
                    )
            elif isinstance(layer, TextOnPathLayer):
                FontRegistry.assert_text_glyphs(
                    layer.text,
                    family=layer.font_family,
                    style=layer.font_style,
                    layer_id=layer.id,
                )

    def render_image(self) -> Image.Image:
        """Render the current canvas scene graph into an RGBA ``PIL.Image.Image``."""
        self._materialize_html_blocks()
        return CanvasRenderer.render_image(self._width, self._height, self._background, self.layers)

    def render_array(self) -> NDArray[np.uint8]:
        """Render the current canvas scene graph into an ``(H, W, 4)`` RGBA NumPy array."""
        self._materialize_html_blocks()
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
        self._materialize_html_blocks()
        svg_text = CanvasRenderer.render_svg_string(
            self._width, self._height, self._background, self.layers
        )
        out_path.write_text(svg_text, encoding="utf-8")
        return out_path.resolve()

    def to_project_dict(self) -> dict[str, Any]:
        """Serialize the complete canvas into a portable ``.osproj`` dictionary."""
        self._materialize_html_blocks()
        return {
            "format": "platen.osproj",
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
