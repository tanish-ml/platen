"""Layer compositing blend modes, drop shadows, color parsing, and tonal adjustments."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter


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

    def __post_init__(self) -> None:
        """Validate drop-shadow blur radius and opacity bounds."""
        if self.blur_radius < 0.0:
            raise ValueError(f"blur_radius must be >= 0.0, got {self.blur_radius}.")
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError(f"opacity must be in [0.0, 1.0], got {self.opacity}.")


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


__all__ = [
    "BlendMode",
    "ColorAdjustment",
    "DropShadow",
    "apply_color_adjustment",
    "apply_opacity",
    "build_drop_shadow",
    "parse_hex_color",
]
