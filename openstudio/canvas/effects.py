"""Layer compositing blend modes, gradients, drop shadows, filters, and color adjustments."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter


class BlendMode(StrEnum):
    """Enumerate all 16 supported Photoshop-compatible 2D compositing blend modes."""

    NORMAL = "normal"
    DARKEN = "darken"
    MULTIPLY = "multiply"
    COLOR_BURN = "color_burn"
    LIGHTEN = "lighten"
    SCREEN = "screen"
    COLOR_DODGE = "color_dodge"
    OVERLAY = "overlay"
    SOFT_LIGHT = "soft_light"
    HARD_LIGHT = "hard_light"
    VIVID_LIGHT = "vivid_light"
    DIFFERENCE = "difference"
    EXCLUSION = "exclusion"
    HUE = "hue"
    SATURATION = "saturation"
    COLOR = "color"
    LUMINOSITY = "luminosity"


@dataclass(frozen=True, slots=True)
class LinearGradient:
    """Specify a two-stop linear gradient fill oriented at ``angle`` degrees.

    Parameters
    ----------
    start_color : str
        Starting hex color string at ``t = 0.0``.
    end_color : str
        Ending hex color string at ``t = 1.0``.
    angle : float, default=0.0
        Gradient direction angle in degrees (``0.0`` = left-to-right, ``90.0`` = top-to-bottom).
    """

    start_color: str
    end_color: str
    angle: float = 0.0

    def __post_init__(self) -> None:
        """Validate gradient stop hex color strings."""
        parse_hex_color(self.start_color)
        parse_hex_color(self.end_color)

    def to_dict(self) -> dict[str, Any]:
        """Serialize linear gradient definition into a JSON-compatible dictionary."""
        return {
            "type": "linear_gradient",
            "start_color": self.start_color,
            "end_color": self.end_color,
            "angle": self.angle,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LinearGradient:
        """Reconstruct a ``LinearGradient`` from a serialized dictionary."""
        return cls(
            start_color=str(data["start_color"]),
            end_color=str(data["end_color"]),
            angle=float(data.get("angle", 0.0)),
        )


@dataclass(frozen=True, slots=True)
class RadialGradient:
    """Specify a two-stop centered radial gradient fill.

    Parameters
    ----------
    inner_color : str
        Center hex color string at radius ``0.0``.
    outer_color : str
        Outer edge hex color string at radius ``1.0``.
    """

    inner_color: str
    outer_color: str

    def __post_init__(self) -> None:
        """Validate gradient stop hex color strings."""
        parse_hex_color(self.inner_color)
        parse_hex_color(self.outer_color)

    def to_dict(self) -> dict[str, Any]:
        """Serialize radial gradient definition into a JSON-compatible dictionary."""
        return {
            "type": "radial_gradient",
            "inner_color": self.inner_color,
            "outer_color": self.outer_color,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RadialGradient:
        """Reconstruct a ``RadialGradient`` from a serialized dictionary."""
        return cls(
            inner_color=str(data["inner_color"]),
            outer_color=str(data["outer_color"]),
        )


@dataclass(frozen=True, slots=True)
class ConicGradient:
    """Specify a sweeping angular (conic) gradient around ``center``.

    Parameters
    ----------
    colors : tuple[str, ...], default=("#38BDF8", "#A855F7", "#22C55E", "#38BDF8")
        Ordered hex color stops distributed evenly around 360 degrees.
    center : tuple[float, float], default=(0.5, 0.5)
        Normalized gradient center ``(cx, cy)`` in ``[0.0, 1.0]``.
    start_angle : float, default=0.0
        Starting angle in degrees (``0.0`` points right / +X).
    """

    colors: tuple[str, ...] = ("#38BDF8", "#A855F7", "#22C55E", "#38BDF8")
    center: tuple[float, float] = (0.5, 0.5)
    start_angle: float = 0.0

    def __post_init__(self) -> None:
        """Validate at least two color stops and valid hex values."""
        if len(self.colors) < 2:
            raise ValueError("ConicGradient requires at least 2 color stops.")
        for col in self.colors:
            parse_hex_color(col)

    def to_dict(self) -> dict[str, Any]:
        """Serialize conic gradient parameters into a JSON-compatible dictionary."""
        return {
            "type": "conic_gradient",
            "colors": list(self.colors),
            "center": [self.center[0], self.center[1]],
            "start_angle": self.start_angle,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ConicGradient:
        """Reconstruct a ``ConicGradient`` from a serialized dictionary."""
        center_raw = data.get("center", [0.5, 0.5])
        return cls(
            colors=tuple(str(c) for c in data["colors"]),
            center=(float(center_raw[0]), float(center_raw[1])),
            start_angle=float(data.get("start_angle", 0.0)),
        )


@dataclass(frozen=True, slots=True)
class PatternFill:
    """Specify a procedural repeating geometric pattern fill.

    Parameters
    ----------
    kind : str, default="dots"
        Pattern generator (``"dots"``, ``"grid"``, ``"hatch"``, or ``"waves"``).
    fg_color : str, default="#38BDF8"
        Foreground pattern ink hex color.
    bg_color : str, default="#0F172A"
        Background base hex color.
    scale : float, default=16.0
        Tile pitch in pixels (must be ``>= 4.0``).
    """

    kind: str = "dots"
    fg_color: str = "#38BDF8"
    bg_color: str = "#0F172A"
    scale: float = 16.0

    def __post_init__(self) -> None:
        """Validate pattern kind, colors, and scale."""
        if self.kind not in {"dots", "grid", "hatch", "waves"}:
            raise ValueError(
                f"PatternFill kind must be 'dots', 'grid', 'hatch', or 'waves', got {self.kind!r}."
            )
        if self.scale < 4.0:
            raise ValueError(f"PatternFill scale must be >= 4.0, got {self.scale}.")
        parse_hex_color(self.fg_color)
        parse_hex_color(self.bg_color)

    def to_dict(self) -> dict[str, Any]:
        """Serialize pattern fill configuration into a JSON-compatible dictionary."""
        return {
            "type": "pattern_fill",
            "kind": self.kind,
            "fg_color": self.fg_color,
            "bg_color": self.bg_color,
            "scale": self.scale,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PatternFill:
        """Reconstruct a ``PatternFill`` from a serialized dictionary."""
        return cls(
            kind=str(data.get("kind", "dots")),
            fg_color=str(data.get("fg_color", "#38BDF8")),
            bg_color=str(data.get("bg_color", "#0F172A")),
            scale=float(data.get("scale", 16.0)),
        )


FillSpec = str | LinearGradient | RadialGradient | ConicGradient | PatternFill


def serialize_fill(fill: FillSpec | None) -> str | dict[str, Any] | None:
    """Serialize a solid hex string, gradient, or pattern fill into JSON-compatible data."""
    if isinstance(fill, (LinearGradient, RadialGradient, ConicGradient, PatternFill)):
        return fill.to_dict()
    return fill


def deserialize_fill(data: str | dict[str, Any] | None) -> FillSpec | None:
    """Deserialize a hex string, gradient, or pattern dictionary back into a ``FillSpec``."""
    if data is None or isinstance(data, str):
        return data
    kind = data.get("type")
    if kind == "linear_gradient":
        return LinearGradient.from_dict(data)
    if kind == "radial_gradient":
        return RadialGradient.from_dict(data)
    if kind == "conic_gradient":
        return ConicGradient.from_dict(data)
    if kind == "pattern_fill":
        return PatternFill.from_dict(data)
    raise ValueError(f"Unsupported serialized fill type {kind!r}.")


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

    def __post_init__(self) -> None:
        """Validate drop-shadow blur radius and opacity bounds."""
        if self.blur_radius < 0.0:
            raise ValueError(f"blur_radius must be >= 0.0, got {self.blur_radius}.")
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError(f"opacity must be in [0.0, 1.0], got {self.opacity}.")


@dataclass(frozen=True, slots=True)
class OuterGlow:
    """Specify a luminous outer glow halo rendered behind a layer.

    Parameters
    ----------
    radius : float, default=12.0
        Glow blur radius in pixels.
    color : str, default="#38BDF8"
        Hex color of the glow.
    opacity : float, default=0.7
        Glow alpha multiplier in ``[0.0, 1.0]``.
    """

    radius: float = 12.0
    color: str = "#38BDF8"
    opacity: float = 0.7

    def __post_init__(self) -> None:
        """Validate glow radius, color, and opacity."""
        if self.radius < 0.0:
            raise ValueError(f"OuterGlow radius must be >= 0.0, got {self.radius}.")
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError(f"OuterGlow opacity must be in [0.0, 1.0], got {self.opacity}.")
        parse_hex_color(self.color)


@dataclass(frozen=True, slots=True)
class InnerShadow:
    """Specify an inset shadow cast inside a layer's alpha silhouette.

    Parameters
    ----------
    offset_x : float, default=0.0
        Horizontal shadow shift inside the silhouette.
    offset_y : float, default=4.0
        Vertical shadow shift inside the silhouette.
    blur_radius : float, default=8.0
        Gaussian blur radius in pixels.
    color : str, default="#000000"
        Shadow hex color.
    opacity : float, default=0.4
        Shadow alpha multiplier in ``[0.0, 1.0]``.
    """

    offset_x: float = 0.0
    offset_y: float = 4.0
    blur_radius: float = 8.0
    color: str = "#000000"
    opacity: float = 0.4

    def __post_init__(self) -> None:
        """Validate inner shadow parameters."""
        if self.blur_radius < 0.0:
            raise ValueError(f"InnerShadow blur_radius must be >= 0.0, got {self.blur_radius}.")
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError(f"InnerShadow opacity must be in [0.0, 1.0], got {self.opacity}.")
        parse_hex_color(self.color)


@dataclass(frozen=True, slots=True)
class StrokeOutline:
    """Specify a crisp sticker / typography outer contour around a layer silhouette.

    Parameters
    ----------
    width : float, default=4.0
        Outline expansion width in pixels.
    color : str, default="#FFFFFF"
        Outline hex color.
    opacity : float, default=1.0
        Outline alpha multiplier in ``[0.0, 1.0]``.
    """

    width: float = 4.0
    color: str = "#FFFFFF"
    opacity: float = 1.0

    def __post_init__(self) -> None:
        """Validate stroke outline parameters."""
        if self.width <= 0.0:
            raise ValueError(f"StrokeOutline width must be > 0.0, got {self.width}.")
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError(f"StrokeOutline opacity must be in [0.0, 1.0], got {self.opacity}.")
        parse_hex_color(self.color)


@dataclass(frozen=True, slots=True)
class LayerStyle:
    """Bundle Photoshop-style non-destructive layer effects onto any ``Layer``.

    Parameters
    ----------
    drop_shadow : DropShadow or None, default=None
        Optional drop shadow cast behind the layer.
    inner_shadow : InnerShadow or None, default=None
        Optional inset shadow clipped inside the layer's alpha silhouette.
    outer_glow : OuterGlow or None, default=None
        Optional neon / luminous halo behind the layer.
    stroke_outline : StrokeOutline or None, default=None
        Optional sticker / typography outer outline around the layer silhouette.
    """

    drop_shadow: DropShadow | None = None
    inner_shadow: InnerShadow | None = None
    outer_glow: OuterGlow | None = None
    stroke_outline: StrokeOutline | None = None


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

    @property
    def is_identity(self) -> bool:
        """Return ``True`` when all enhancement factors are neutral ``1.0``."""
        return (
            self.brightness == 1.0
            and self.contrast == 1.0
            and self.saturation == 1.0
            and self.sharpness == 1.0
        )


@dataclass(frozen=True, slots=True)
class LayerFilter:
    """Specify non-destructive raster spatial filters for a canvas layer.

    Parameters
    ----------
    gaussian_blur : float, default=0.0
        Gaussian blur radius in pixels (``0.0`` disables blur).
    sharpen : float, default=0.0
        Unsharp mask / sharpen intensity in ``[0.0, 5.0]`` (``0.0`` disables sharpening).
    vignette : float, default=0.0
        Edge darkening strength in ``[0.0, 1.0]`` (``0.0`` disables vignette).
    """

    gaussian_blur: float = 0.0
    sharpen: float = 0.0
    vignette: float = 0.0

    def __post_init__(self) -> None:
        """Validate filter parameter ranges."""
        if self.gaussian_blur < 0.0:
            raise ValueError(f"gaussian_blur must be >= 0.0, got {self.gaussian_blur}.")
        if self.sharpen < 0.0:
            raise ValueError(f"sharpen must be >= 0.0, got {self.sharpen}.")
        if not 0.0 <= self.vignette <= 1.0:
            raise ValueError(f"vignette must be in [0.0, 1.0], got {self.vignette}.")

    @property
    def is_identity(self) -> bool:
        """Return ``True`` when all filter strengths are zero."""
        return self.gaussian_blur == 0.0 and self.sharpen == 0.0 and self.vignette == 0.0


def parse_hex_color(color: str) -> tuple[int, int, int, int]:
    """Parse a hex color string into an ``(R, G, B, A)`` tuple in ``0..255``.

    Parameters
    ----------
    color : str
        Hex color formatted as ``#RGB``, ``#RGBA``, ``#RRGGBB``, or ``#RRGGBBAA``.

    Returns
    -------
    tuple[int, int, int, int]
        Four-channel RGBA integer tuple.

    Raises
    ------
    ValueError
        Raised when ``color`` is not a valid hex color string.
    """
    raw = color.strip()
    if not raw.startswith("#"):
        raise ValueError(f"Expected hex color starting with '#', got {color!r}.")
    digits = raw[1:]
    if len(digits) in (3, 4):
        digits = "".join(ch * 2 for ch in digits)
    if len(digits) == 6:
        digits = f"{digits}FF"
    if len(digits) != 8:
        raise ValueError(f"Invalid hex color {color!r}; expected 3, 4, 6, or 8 hex digits.")
    try:
        r = int(digits[0:2], 16)
        g = int(digits[2:4], 16)
        b = int(digits[4:6], 16)
        a = int(digits[6:8], 16)
    except ValueError as exc:
        raise ValueError(f"Invalid hex color {color!r}.") from exc
    return (r, g, b, a)


def render_gradient_image(
    width: int,
    height: int,
    gradient: LinearGradient | RadialGradient,
) -> Image.Image:
    """Rasterize a ``LinearGradient`` or ``RadialGradient`` into an RGBA Pillow image.

    Parameters
    ----------
    width : int
        Target image width in pixels.
    height : int
        Target image height in pixels.
    gradient : LinearGradient or RadialGradient
        Gradient fill definition.

    Returns
    -------
    Image.Image
        Rendered RGBA gradient image of size ``(width, height)``.
    """
    w = max(1, int(width))
    h = max(1, int(height))
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)
    grid_x, grid_y = np.meshgrid(xs, ys)

    if isinstance(gradient, LinearGradient):
        rad = math.radians(gradient.angle)
        dx = math.cos(rad)
        dy = math.sin(rad)
        proj = (grid_x - 0.5) * dx + (grid_y - 0.5) * dy
        span = abs(dx) + abs(dy)
        t = np.clip(proj / max(span, 1e-6) + 0.5, 0.0, 1.0)
        c0 = np.array(parse_hex_color(gradient.start_color), dtype=np.float32)
        c1 = np.array(parse_hex_color(gradient.end_color), dtype=np.float32)
    else:
        dist = np.sqrt(((grid_x - 0.5) * 2.0) ** 2 + ((grid_y - 0.5) * 2.0) ** 2)
        t = np.clip(dist / math.sqrt(2.0), 0.0, 1.0)
        c0 = np.array(parse_hex_color(gradient.inner_color), dtype=np.float32)
        c1 = np.array(parse_hex_color(gradient.outer_color), dtype=np.float32)

    rgba = c0[None, None, :] * (1.0 - t[:, :, None]) + c1[None, None, :] * t[:, :, None]
    return Image.fromarray(np.clip(np.round(rgba), 0, 255).astype(np.uint8), mode="RGBA")


def render_conic_gradient(width: int, height: int, grad: ConicGradient) -> Image.Image:
    """Render a ``ConicGradient`` into a ``(width, height)`` RGBA Pillow image."""
    w = max(1, int(width))
    h = max(1, int(height))
    xs = np.linspace(0.0, 1.0, num=w, dtype=np.float32) - float(grad.center[0])
    ys = np.linspace(0.0, 1.0, num=h, dtype=np.float32) - float(grad.center[1])
    gx, gy = np.meshgrid(xs, ys)
    angles = np.degrees(np.arctan2(gy, gx)) - float(grad.start_angle)
    t = np.mod(angles, 360.0) / 360.0

    stops = np.array([parse_hex_color(c) for c in grad.colors], dtype=np.float32)
    n_seg = len(stops) - 1
    scaled = t * float(n_seg)
    idx0 = np.clip(np.floor(scaled).astype(np.int32), 0, n_seg - 1)
    idx1 = idx0 + 1
    frac = (scaled - idx0)[:, :, None]
    rgba = stops[idx0] * (1.0 - frac) + stops[idx1] * frac
    return Image.fromarray(np.clip(np.round(rgba), 0, 255).astype(np.uint8), mode="RGBA")


def render_pattern_fill(width: int, height: int, pat: PatternFill) -> Image.Image:
    """Render a repeating ``PatternFill`` into a ``(width, height)`` RGBA Pillow image."""
    w = max(1, int(width))
    h = max(1, int(height))
    step = max(4, round(pat.scale))
    fg = parse_hex_color(pat.fg_color)
    bg = parse_hex_color(pat.bg_color)
    img = Image.new("RGBA", (w, h), bg)
    draw = ImageDraw.Draw(img)

    if pat.kind == "dots":
        r = max(1, round(step * 0.2))
        for y in range(step // 2, h + step, step):
            for x in range(step // 2, w + step, step):
                draw.ellipse([x - r, y - r, x + r, y + r], fill=fg)
    elif pat.kind == "grid":
        for x in range(0, w, step):
            draw.line([(x, 0), (x, h)], fill=fg, width=1)
        for y in range(0, h, step):
            draw.line([(0, y), (w, y)], fill=fg, width=1)
    elif pat.kind == "hatch":
        for offset in range(-h, w + h, step):
            draw.line([(offset, 0), (offset + h, h)], fill=fg, width=2)
    elif pat.kind == "waves":
        amp = max(2.0, step * 0.28)
        freq = (2.0 * math.pi) / max(8.0, float(step) * 2.0)
        for y0 in range(step // 2, h + step, step):
            pts = [(float(x), y0 + amp * math.sin(x * freq)) for x in range(0, w + 4, 4)]
            if len(pts) >= 2:
                draw.line(pts, fill=fg, width=2)
    return img


def render_fill_image(width: int, height: int, fill: Any) -> Image.Image:
    """Render any ``FillSpec`` (solid hex, linear/radial/conic/mesh gradient, or pattern)."""
    if isinstance(fill, (LinearGradient, RadialGradient)):
        return render_gradient_image(width, height, fill)
    if isinstance(fill, ConicGradient):
        return render_conic_gradient(width, height, fill)
    if isinstance(fill, PatternFill):
        return render_pattern_fill(width, height, fill)
    if type(fill).__name__ == "MeshGradient":
        from openstudio.canvas.creative import render_mesh_gradient

        return render_mesh_gradient(width, height, fill)
    return Image.new("RGBA", (max(1, int(width)), max(1, int(height))), parse_hex_color(fill))


def apply_color_adjustment(image: Image.Image, adjustment: ColorAdjustment) -> Image.Image:
    """Apply non-destructive tonal adjustments to an RGBA Pillow image.

    Parameters
    ----------
    image : Image.Image
        Source RGBA image.
    adjustment : ColorAdjustment
        Tonal enhancement factors to apply to RGB channels while preserving alpha.

    Returns
    -------
    Image.Image
        Adjusted RGBA image.
    """
    if adjustment.is_identity:
        return image
    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    rgb = rgba.convert("RGB")
    if adjustment.brightness != 1.0:
        rgb = ImageEnhance.Brightness(rgb).enhance(adjustment.brightness)
    if adjustment.contrast != 1.0:
        rgb = ImageEnhance.Contrast(rgb).enhance(adjustment.contrast)
    if adjustment.saturation != 1.0:
        rgb = ImageEnhance.Color(rgb).enhance(adjustment.saturation)
    if adjustment.sharpness != 1.0:
        rgb = ImageEnhance.Sharpness(rgb).enhance(adjustment.sharpness)
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def apply_layer_filter(image: Image.Image, layer_filter: LayerFilter) -> Image.Image:
    """Apply Gaussian blur, sharpening, and radial vignette filters to an RGBA image.

    Parameters
    ----------
    image : Image.Image
        Source RGBA image.
    layer_filter : LayerFilter
        Non-destructive filter parameters.

    Returns
    -------
    Image.Image
        Filtered RGBA image.
    """
    if layer_filter.is_identity:
        return image
    out = image.convert("RGBA")
    if layer_filter.gaussian_blur > 0.0:
        out = out.filter(ImageFilter.GaussianBlur(radius=layer_filter.gaussian_blur))
    if layer_filter.sharpen > 0.0:
        alpha = out.getchannel("A")
        rgb = ImageEnhance.Sharpness(out.convert("RGB")).enhance(1.0 + layer_filter.sharpen)
        out = rgb.convert("RGBA")
        out.putalpha(alpha)
    if layer_filter.vignette > 0.0:
        arr = np.array(out, dtype=np.float32)
        h, w = arr.shape[:2]
        xs = np.linspace(-1.0, 1.0, w, dtype=np.float32)
        ys = np.linspace(-1.0, 1.0, h, dtype=np.float32)
        gx, gy = np.meshgrid(xs, ys)
        r2 = np.clip(gx * gx + gy * gy, 0.0, 2.0) / 2.0
        factor = 1.0 - layer_filter.vignette * r2
        arr[:, :, :3] *= factor[:, :, None]
        out = Image.fromarray(np.clip(np.round(arr), 0, 255).astype(np.uint8), mode="RGBA")
    return out


def apply_opacity(image: Image.Image, opacity: float) -> Image.Image:
    """Scale the alpha channel of an RGBA image by ``opacity``.

    Parameters
    ----------
    image : Image.Image
        Source RGBA image.
    opacity : float
        Opacity multiplier clamped to ``[0.0, 1.0]``.

    Returns
    -------
    Image.Image
        RGBA image with scaled alpha channel.
    """
    if opacity >= 1.0:
        return image
    rgba = image.convert("RGBA")
    if opacity <= 0.0:
        return Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    arr = np.array(rgba, dtype=np.uint8)
    arr[:, :, 3] = np.clip(np.round(arr[:, :, 3].astype(np.float32) * opacity), 0, 255).astype(
        np.uint8
    )
    return Image.fromarray(arr, mode="RGBA")


def build_drop_shadow(layer_image: Image.Image, shadow: DropShadow) -> tuple[Image.Image, int]:
    """Generate a blurred RGBA drop-shadow patch from a rasterized layer's alpha mask.

    Parameters
    ----------
    layer_image : Image.Image
        Rasterized RGBA layer patch.
    shadow : DropShadow
        Drop-shadow offset, blur radius, color, and opacity configuration.

    Returns
    -------
    tuple[Image.Image, int]
        ``(shadow_image, pad)`` where ``pad`` is the uniform pixel margin added
        around ``layer_image`` to accommodate the Gaussian blur kernel.
    """
    pad = int(np.ceil(shadow.blur_radius * 2.5)) + 2
    width, height = layer_image.size
    out_w = width + 2 * pad
    out_h = height + 2 * pad
    alpha = layer_image.convert("RGBA").getchannel("A")
    padded_alpha = Image.new("L", (out_w, out_h), 0)
    padded_alpha.paste(alpha, (pad, pad))
    if shadow.blur_radius >= 12.0 and out_w >= 32 and out_h >= 32:
        small = padded_alpha.resize((out_w // 4, out_h // 4), Image.Resampling.BILINEAR)
        small = small.filter(ImageFilter.GaussianBlur(radius=shadow.blur_radius / 4.0))
        padded_alpha = small.resize((out_w, out_h), Image.Resampling.BILINEAR)
    elif shadow.blur_radius >= 4.0 and out_w >= 16 and out_h >= 16:
        small = padded_alpha.resize((out_w // 2, out_h // 2), Image.Resampling.BILINEAR)
        small = small.filter(ImageFilter.GaussianBlur(radius=shadow.blur_radius / 2.0))
        padded_alpha = small.resize((out_w, out_h), Image.Resampling.BILINEAR)
    elif shadow.blur_radius > 0.0:
        padded_alpha = padded_alpha.filter(ImageFilter.GaussianBlur(radius=shadow.blur_radius))

    r, g, b, a = parse_hex_color(shadow.color)
    effective_opacity = (a / 255.0) * shadow.opacity
    if effective_opacity < 1.0:
        padded_alpha = padded_alpha.point(lambda p: round(p * effective_opacity))
    shadow_img = Image.new("RGBA", (out_w, out_h), (r, g, b, 0))
    shadow_img.putalpha(padded_alpha)
    return shadow_img, pad


def build_outer_glow(layer_image: Image.Image, glow: OuterGlow) -> tuple[Image.Image, int]:
    """Generate a luminous blurred RGBA outer glow halo from ``layer_image``'s alpha mask."""
    return build_drop_shadow(
        layer_image,
        DropShadow(
            offset_x=0.0,
            offset_y=0.0,
            blur_radius=glow.radius,
            color=glow.color,
            opacity=glow.opacity,
        ),
    )


def apply_inner_shadow(layer_image: Image.Image, shadow: InnerShadow) -> Image.Image:
    """Composite an inset shadow clipped inside ``layer_image``'s alpha channel."""
    rgba = layer_image.convert("RGBA")
    w, h = rgba.size
    alpha = rgba.getchannel("A")
    inv_alpha = alpha.point(lambda p: 255 - p)
    shifted = Image.new("L", (w, h), 255)
    shifted.paste(inv_alpha, (round(shadow.offset_x), round(shadow.offset_y)))
    if shadow.blur_radius > 0.0:
        shifted = shifted.filter(ImageFilter.GaussianBlur(radius=shadow.blur_radius))

    alpha_arr = np.array(alpha, dtype=np.float32) / 255.0
    sh_arr = np.array(shifted, dtype=np.float32) / 255.0
    r, g, b, a = parse_hex_color(shadow.color)
    eff = (a / 255.0) * shadow.opacity
    mask = np.clip(alpha_arr * sh_arr * eff, 0.0, 1.0)

    out = np.array(rgba, dtype=np.float32)
    out[:, :, 0] = out[:, :, 0] * (1.0 - mask) + r * mask
    out[:, :, 1] = out[:, :, 1] * (1.0 - mask) + g * mask
    out[:, :, 2] = out[:, :, 2] * (1.0 - mask) + b * mask
    return Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8), mode="RGBA")


def build_stroke_outline(
    layer_image: Image.Image, outline: StrokeOutline
) -> tuple[Image.Image, int]:
    """Generate a crisp expanded outer stroke contour behind ``layer_image``."""
    radius = max(1, int(math.ceil(outline.width)))
    pad = radius + 2
    w, h = layer_image.size
    out_w = w + 2 * pad
    out_h = h + 2 * pad
    alpha = layer_image.convert("RGBA").getchannel("A")
    padded = Image.new("L", (out_w, out_h), 0)
    padded.paste(alpha, (pad, pad))
    # Dilate alpha via Pillow MaxFilter (odd kernel size).
    ksize = max(3, radius * 2 + 1)
    if ksize % 2 == 0:
        ksize += 1
    dilated = padded.filter(ImageFilter.MaxFilter(size=ksize))
    r, g, b, a = parse_hex_color(outline.color)
    eff = (a / 255.0) * outline.opacity
    if eff < 1.0:
        dilated = dilated.point(lambda p: round(p * eff))
    stroke_img = Image.new("RGBA", (out_w, out_h), (r, g, b, 0))
    stroke_img.putalpha(dilated)
    return stroke_img, pad


def _srgb_luminance(rgb: NDArray[np.float32]) -> float:
    """Compute WCAG relative luminance for an RGB triplet in ``[0, 255]``."""
    lin = []
    for ch in rgb:
        c = max(0.0, min(1.0, float(ch) / 255.0))
        lin.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def extract_palette_from_image(
    image: Image.Image,
    *,
    num_colors: int = 5,
    iterations: int = 10,
) -> list[str]:
    """Extract a deterministic WCAG-luminance-sorted hex color palette from ``image``.

    Uses deterministic quantile-initialized NumPy k-means clustering over opaque pixels
    downsampled to at most 64x64 for fast, reproducible color extraction.

    Parameters
    ----------
    image : PIL.Image.Image
        Source Pillow image.
    num_colors : int, default=5
        Number of representative hex colors to extract (``>= 1``).
    iterations : int, default=10
        Maximum k-means refinement iterations.

    Returns
    -------
    list[str]
        List of ``#RRGGBB`` hex color strings sorted from darkest to lightest by WCAG luminance.
    """
    if num_colors <= 0:
        raise ValueError(f"num_colors must be >= 1, got {num_colors}.")

    thumb = image.convert("RGBA").copy()
    thumb.thumbnail((64, 64), Image.Resampling.BILINEAR)
    arr = np.array(thumb, dtype=np.float32).reshape(-1, 4)
    opaque = arr[arr[:, 3] >= 16.0][:, :3]
    if opaque.shape[0] == 0:
        return ["#000000"] * num_colors

    # Sort pixels deterministically by perceived brightness for quantile seeding.
    luma_order = np.argsort(0.2126 * opaque[:, 0] + 0.7152 * opaque[:, 1] + 0.0722 * opaque[:, 2])
    sorted_px = opaque[luma_order]
    n_px = sorted_px.shape[0]
    k = min(num_colors, n_px)
    seed_indices = np.linspace(0, n_px - 1, num=k, dtype=int)
    centroids = sorted_px[seed_indices].copy()

    for _ in range(max(1, iterations)):
        dists = np.sum((opaque[:, None, :] - centroids[None, :, :]) ** 2, axis=2)
        labels = np.argmin(dists, axis=1)
        new_centroids = centroids.copy()
        for ci in range(k):
            members = opaque[labels == ci]
            if members.shape[0] > 0:
                new_centroids[ci] = np.mean(members, axis=0)
        if np.allclose(new_centroids, centroids, atol=0.5):
            centroids = new_centroids
            break
        centroids = new_centroids

    ordered = sorted(centroids, key=_srgb_luminance)
    hex_colors = [
        f"#{int(np.clip(round(float(c[0])), 0, 255)):02X}"
        f"{int(np.clip(round(float(c[1])), 0, 255)):02X}"
        f"{int(np.clip(round(float(c[2])), 0, 255)):02X}"
        for c in ordered
    ]
    while len(hex_colors) < num_colors:
        hex_colors.append(hex_colors[-1])
    return hex_colors


__all__ = [
    "BlendMode",
    "ColorAdjustment",
    "ConicGradient",
    "DropShadow",
    "FillSpec",
    "InnerShadow",
    "LayerFilter",
    "LayerStyle",
    "LinearGradient",
    "OuterGlow",
    "PatternFill",
    "RadialGradient",
    "StrokeOutline",
    "apply_color_adjustment",
    "apply_inner_shadow",
    "apply_layer_filter",
    "apply_opacity",
    "build_drop_shadow",
    "build_outer_glow",
    "build_stroke_outline",
    "deserialize_fill",
    "extract_palette_from_image",
    "parse_hex_color",
    "render_conic_gradient",
    "render_fill_image",
    "render_gradient_image",
    "render_pattern_fill",
    "serialize_fill",
]
