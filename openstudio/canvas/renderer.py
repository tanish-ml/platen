"""Deterministic Pillow + NumPy 2D layer compositor and WCAG contrast analyzer."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from openstudio.canvas.effects import (
    BlendMode,
    FillSpec,
    LinearGradient,
    RadialGradient,
    apply_color_adjustment,
    apply_layer_filter,
    apply_opacity,
    build_drop_shadow,
    parse_hex_color,
    render_gradient_image,
)
from openstudio.canvas.layers import ImageLayer, Layer, ShapeLayer, TextLayer
from openstudio.core.fonts import FontRegistry


def _srgb_relative_luminance(rgb: tuple[float, float, float]) -> float:
    """Compute WCAG 2.1 relative luminance for an sRGB triple in ``0..255``."""

    def linearize(channel_255: float) -> float:
        c = max(0.0, min(1.0, channel_255 / 255.0))
        if c <= 0.03928:
            return c / 12.92
        return float(((c + 0.055) / 1.055) ** 2.4)

    return 0.2126 * linearize(rgb[0]) + 0.7152 * linearize(rgb[1]) + 0.0722 * linearize(rgb[2])


def _contrast_ratio(rgb_a: tuple[float, float, float], rgb_b: tuple[float, float, float]) -> float:
    """Compute WCAG 2.1 contrast ratio between two sRGB colors."""
    lum_a = _srgb_relative_luminance(rgb_a)
    lum_b = _srgb_relative_luminance(rgb_b)
    return (max(lum_a, lum_b) + 0.05) / (min(lum_a, lum_b) + 0.05)


def _load_source_image(source: Image.Image | NDArray[np.uint8] | Path | str) -> Image.Image:
    """Normalize an ``ImageLayer.source`` into an RGBA Pillow image."""
    if isinstance(source, Image.Image):
        return source.convert("RGBA")
    if isinstance(source, np.ndarray):
        return Image.fromarray(source).convert("RGBA")
    with Image.open(Path(source)) as opened:
        return opened.convert("RGBA")


def _fit_image(image: Image.Image, target_w: int, target_h: int, fit: str) -> Image.Image:
    """Resize an RGBA image into ``(target_w, target_h)`` according to ``fit``."""
    if target_w <= 0 or target_h <= 0:
        return Image.new("RGBA", (max(1, target_w), max(1, target_h)), (0, 0, 0, 0))
    if fit == "fill":
        return image.resize((target_w, target_h), Image.Resampling.LANCZOS)

    src_w, src_h = image.size
    if src_w <= 0 or src_h <= 0:
        return Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))

    scale_x = target_w / src_w
    scale_y = target_h / src_h
    if fit == "contain":
        scale = min(scale_x, scale_y)
        new_w = max(1, round(src_w * scale))
        new_h = max(1, round(src_h * scale))
        resized = image.resize((new_w, new_h), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
        canvas.paste(resized, ((target_w - new_w) // 2, (target_h - new_h) // 2))
        return canvas

    scale = max(scale_x, scale_y)
    new_w = max(1, round(src_w * scale))
    new_h = max(1, round(src_h * scale))
    resized = image.resize((new_w, new_h), Image.Resampling.LANCZOS)
    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    return resized.crop((left, top, left + target_w, top + target_h))


def _apply_clip_mask(
    image: Image.Image,
    *,
    corner_radius: float = 0.0,
    clip_shape: str | None = None,
) -> Image.Image:
    """Apply rounded-rectangle or circular/elliptical alpha clipping mask to an RGBA image."""
    if corner_radius <= 0.0 and clip_shape is None:
        return image
    rgba = image.convert("RGBA")
    w, h = rgba.size
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)

    if clip_shape == "circle":
        side = min(w, h)
        x0 = (w - side) // 2
        y0 = (h - side) // 2
        draw.ellipse([(x0, y0), (x0 + side - 1, y0 + side - 1)], fill=255)
    elif clip_shape == "ellipse":
        draw.ellipse([(0, 0), (w - 1, h - 1)], fill=255)
    else:
        radius = min(corner_radius if corner_radius > 0.0 else min(w, h) * 0.15, w / 2.0, h / 2.0)
        draw.rounded_rectangle([(0, 0), (w - 1, h - 1)], radius=radius, fill=255)

    existing_alpha = np.array(rgba.getchannel("A"), dtype=np.float32)
    mask_arr = np.array(mask, dtype=np.float32) / 255.0
    combined = np.clip(np.round(existing_alpha * mask_arr), 0, 255).astype(np.uint8)
    rgba.putalpha(Image.fromarray(combined, mode="L"))
    return rgba


def _rasterize_shape(layer: ShapeLayer) -> tuple[Image.Image, int, int]:
    """Rasterize a ``ShapeLayer`` (solid or gradient fill) into a local RGBA patch."""
    stroke_pad = int(np.ceil(layer.stroke_width)) if layer.stroke and layer.stroke_width > 0 else 0
    w = max(1, int(np.ceil(layer.width))) + 2 * stroke_pad
    h = max(1, int(np.ceil(layer.height))) + 2 * stroke_pad
    ox = round(layer.x) - stroke_pad
    oy = round(layer.y) - stroke_pad

    patch = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(patch)

    is_gradient = isinstance(layer.fill, (LinearGradient, RadialGradient))
    solid_fill = parse_hex_color(layer.fill) if isinstance(layer.fill, str) else None
    mask_fill = (255, 255, 255, 255) if is_gradient else solid_fill
    stroke_rgba = parse_hex_color(layer.stroke) if layer.stroke is not None else None
    stroke_w = max(0, round(layer.stroke_width)) if stroke_rgba is not None else 0

    x0, y0 = stroke_pad, stroke_pad
    x1 = stroke_pad + max(0, int(np.ceil(layer.width)) - 1)
    y1 = stroke_pad + max(0, int(np.ceil(layer.height)) - 1)
    kind = layer.shape_kind.lower()

    if kind in {"rect", "rounded_rect"}:
        if layer.corner_radius > 0.0:
            radius = min(layer.corner_radius, layer.width / 2.0, layer.height / 2.0)
            draw.rounded_rectangle(
                [(x0, y0), (x1, y1)],
                radius=radius,
                fill=mask_fill,
                outline=None if is_gradient else stroke_rgba,
                width=0 if is_gradient else stroke_w,
            )
        else:
            draw.rectangle(
                [(x0, y0), (x1, y1)],
                fill=mask_fill,
                outline=None if is_gradient else stroke_rgba,
                width=0 if is_gradient else stroke_w,
            )
    elif kind in {"ellipse", "circle"}:
        draw.ellipse(
            [(x0, y0), (x1, y1)],
            fill=mask_fill,
            outline=None if is_gradient else stroke_rgba,
            width=0 if is_gradient else stroke_w,
        )
    elif kind == "polygon":
        pts: list[tuple[float, float]] = (
            [(float(px - ox), float(py - oy)) for px, py in layer.points]
            if layer.points
            else [(float(x0), float(y1)), ((x0 + x1) / 2.0, float(y0)), (float(x1), float(y1))]
        )
        draw.polygon(
            pts,
            fill=mask_fill,
            outline=None if is_gradient else stroke_rgba,
            width=0 if is_gradient else stroke_w,
        )
    elif kind == "line":
        line_pts: list[tuple[float, float]] = (
            [(float(px - ox), float(py - oy)) for px, py in layer.points]
            if layer.points
            else [(float(x0), float(y0)), (float(x1), float(y1))]
        )
        line_color = stroke_rgba if stroke_rgba is not None else solid_fill
        line_w = max(1, stroke_w) if line_color is not None else 1
        if line_color is not None:
            draw.line(line_pts, fill=line_color, width=line_w)
    else:
        raise ValueError(f"Unsupported shape_kind {layer.shape_kind!r}.")

    if is_gradient and isinstance(layer.fill, (LinearGradient, RadialGradient)):
        grad_img = render_gradient_image(w, h, layer.fill)
        grad_alpha = np.array(grad_img.getchannel("A"), dtype=np.float32) / 255.0
        shape_alpha = np.array(patch.getchannel("A"), dtype=np.float32)
        grad_img.putalpha(
            Image.fromarray(np.clip(np.round(shape_alpha * grad_alpha), 0, 255).astype(np.uint8))
        )
        patch = grad_img
        if stroke_rgba is not None and stroke_w > 0:
            stroke_draw = ImageDraw.Draw(patch)
            if kind in {"rect", "rounded_rect"} and layer.corner_radius > 0.0:
                radius = min(layer.corner_radius, layer.width / 2.0, layer.height / 2.0)
                stroke_draw.rounded_rectangle(
                    [(x0, y0), (x1, y1)], radius=radius, outline=stroke_rgba, width=stroke_w
                )
            elif kind in {"rect", "rounded_rect"}:
                stroke_draw.rectangle([(x0, y0), (x1, y1)], outline=stroke_rgba, width=stroke_w)
            elif kind in {"ellipse", "circle"}:
                stroke_draw.ellipse([(x0, y0), (x1, y1)], outline=stroke_rgba, width=stroke_w)

    if layer.clip_shape is not None:
        patch = _apply_clip_mask(patch, clip_shape=layer.clip_shape)
    return patch, ox, oy


def _rasterize_text(layer: TextLayer) -> tuple[Image.Image, int, int]:
    """Rasterize a ``TextLayer`` into a local RGBA patch and origin ``(ox, oy)``."""
    lines, measured_w, measured_h = FontRegistry.wrap_and_measure_text(
        layer.text,
        family=layer.font_family,
        style=layer.font_style,
        font_size=float(layer.font_size),
        max_width=layer.max_width,
        line_height=layer.line_height,
    )
    box_w = max(1, int(np.ceil(max(layer.width, measured_w)))) + 4
    box_h = max(1, int(np.ceil(max(layer.height, measured_h)))) + 4
    patch = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(patch)
    pil_font = FontRegistry.get_pil_font(
        family=layer.font_family,
        style=layer.font_style,
        font_size=layer.font_size,
    )
    fill_rgba = parse_hex_color(layer.color)
    step_y = float(layer.font_size) * layer.line_height
    align_width = max(layer.width, measured_w)

    cursor_y = 0.0
    for line in lines:
        if line:
            line_w = FontRegistry.measure_text(
                line,
                family=layer.font_family,
                style=layer.font_style,
                font_size=float(layer.font_size),
            )[0]
            if layer.text_align == "center":
                line_x = max(0.0, (align_width - line_w) / 2.0)
            elif layer.text_align == "right":
                line_x = max(0.0, align_width - line_w)
            else:
                line_x = 0.0
            draw.text((line_x, cursor_y), line, font=pil_font, fill=fill_rgba)
        cursor_y += step_y

    return patch, round(layer.x), round(layer.y)


def _rasterize_image(layer: ImageLayer) -> tuple[Image.Image, int, int]:
    """Rasterize an ``ImageLayer`` into a local RGBA patch and origin ``(ox, oy)``."""
    loaded = _load_source_image(layer.source)
    target_w = max(1, int(np.ceil(layer.width)))
    target_h = max(1, int(np.ceil(layer.height)))
    fitted = _fit_image(loaded, target_w, target_h, layer.fit)
    if layer.corner_radius > 0.0 or layer.clip_shape is not None:
        fitted = _apply_clip_mask(
            fitted, corner_radius=layer.corner_radius, clip_shape=layer.clip_shape
        )
    return fitted, round(layer.x), round(layer.y)


def _apply_transform(
    patch: Image.Image,
    ox: int,
    oy: int,
    *,
    scale: float,
    rotation: float,
) -> tuple[Image.Image, int, int]:
    """Scale and rotate a rasterized patch around its center point."""
    if scale == 1.0 and rotation == 0.0:
        return patch, ox, oy
    cx = ox + patch.width / 2.0
    cy = oy + patch.height / 2.0
    transformed = patch
    if scale != 1.0:
        new_w = max(1, round(transformed.width * scale))
        new_h = max(1, round(transformed.height * scale))
        transformed = transformed.resize((new_w, new_h), Image.Resampling.LANCZOS)
    if rotation != 0.0:
        transformed = transformed.rotate(
            -rotation,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )
    new_ox = round(cx - transformed.width / 2.0)
    new_oy = round(cy - transformed.height / 2.0)
    return transformed, new_ox, new_oy


def _composite_patch_onto_image(
    canvas_img: Image.Image,
    patch: Image.Image,
    origin_x: int,
    origin_y: int,
    mode: BlendMode,
) -> None:
    """Composite a local RGBA patch directly onto the intersecting region of ``canvas_img``."""
    canvas_w, canvas_h = canvas_img.size
    patch_w, patch_h = patch.size

    dst_x0 = max(0, origin_x)
    dst_y0 = max(0, origin_y)
    dst_x1 = min(canvas_w, origin_x + patch_w)
    dst_y1 = min(canvas_h, origin_y + patch_h)
    if dst_x0 >= dst_x1 or dst_y0 >= dst_y1:
        return

    src_x0 = dst_x0 - origin_x
    src_y0 = dst_y0 - origin_y
    src_x1 = src_x0 + (dst_x1 - dst_x0)
    src_y1 = src_y0 + (dst_y1 - dst_y0)

    if mode == BlendMode.NORMAL:
        canvas_img.alpha_composite(
            patch, dest=(dst_x0, dst_y0), source=(src_x0, src_y0, src_x1, src_y1)
        )
        return

    backdrop_crop = canvas_img.crop((dst_x0, dst_y0, dst_x1, dst_y1))
    patch_crop = patch.crop((src_x0, src_y0, src_x1, src_y1))
    blended = CanvasRenderer.blend_rgba(
        np.array(backdrop_crop, dtype=np.uint8),
        np.array(patch_crop, dtype=np.uint8),
        mode,
    )
    canvas_img.paste(Image.fromarray(blended, mode="RGBA"), (dst_x0, dst_y0))


class CanvasRenderer:
    """Composite ordered 2D ``Layer`` stacks into RGBA Pillow images and NumPy arrays."""

    @classmethod
    def render_image(
        cls,
        width: int,
        height: int,
        background: FillSpec,
        layers: Sequence[Layer],
    ) -> Image.Image:
        """Composite visible layers sorted by ``z_index`` into an RGBA ``PIL.Image.Image``.

        Parameters
        ----------
        width : int
            Output canvas width in pixels.
        height : int
            Output canvas height in pixels.
        background : FillSpec
            Canvas background hex color string, ``LinearGradient``, or ``RadialGradient``.
        layers : Sequence[Layer]
            Scene-graph layers to render.

        Returns
        -------
        Image.Image
            Composited RGBA Pillow image.
        """
        if isinstance(background, (LinearGradient, RadialGradient)):
            canvas_img = render_gradient_image(width, height, background)
        else:
            canvas_img = Image.new("RGBA", (width, height), parse_hex_color(background))

        ordered = sorted(
            (layer for layer in layers if layer.visible and layer.opacity > 0.0),
            key=lambda layer: layer.z_index,
        )

        for layer in ordered:
            if isinstance(layer, ShapeLayer):
                patch, ox, oy = _rasterize_shape(layer)
            elif isinstance(layer, TextLayer):
                patch, ox, oy = _rasterize_text(layer)
            elif isinstance(layer, ImageLayer):
                patch, ox, oy = _rasterize_image(layer)
            else:
                continue

            if layer.adjustment is not None and not layer.adjustment.is_identity:
                patch = apply_color_adjustment(patch, layer.adjustment)
            if layer.layer_filter is not None and not layer.layer_filter.is_identity:
                patch = apply_layer_filter(patch, layer.layer_filter)
            if layer.opacity < 1.0:
                patch = apply_opacity(patch, layer.opacity)

            patch, ox, oy = _apply_transform(
                patch, ox, oy, scale=layer.scale, rotation=layer.rotation
            )

            if layer.shadow is not None:
                shadow_patch, pad = build_drop_shadow(patch, layer.shadow)
                shadow_ox = ox - pad + round(layer.shadow.offset_x)
                shadow_oy = oy - pad + round(layer.shadow.offset_y)
                _composite_patch_onto_image(
                    canvas_img, shadow_patch, shadow_ox, shadow_oy, BlendMode.NORMAL
                )

            _composite_patch_onto_image(canvas_img, patch, ox, oy, layer.blend_mode)

        return canvas_img

    @classmethod
    def render_array(
        cls,
        width: int,
        height: int,
        background: FillSpec,
        layers: Sequence[Layer],
    ) -> NDArray[np.uint8]:
        """Composite visible layers into an ``(H, W, 4)`` RGBA ``uint8`` NumPy array.

        Parameters
        ----------
        width : int
            Output canvas width in pixels.
        height : int
            Output canvas height in pixels.
        background : FillSpec
            Canvas background hex color string or gradient.
        layers : Sequence[Layer]
            Scene-graph layers to render.

        Returns
        -------
        NDArray[np.uint8]
            Composited ``(height, width, 4)`` RGBA array.
        """
        return np.array(cls.render_image(width, height, background, layers), dtype=np.uint8)

    @classmethod
    def blend_rgba(
        cls,
        backdrop: NDArray[np.uint8],
        source: NDArray[np.uint8],
        mode: BlendMode,
    ) -> NDArray[np.uint8]:
        """Blend an RGBA ``source`` patch onto ``backdrop`` using vectorized NumPy math.

        Parameters
        ----------
        backdrop : NDArray[np.uint8]
            Destination ``(H, W, 4)`` RGBA pixel buffer.
        source : NDArray[np.uint8]
            Foreground ``(H, W, 4)`` RGBA pixel buffer.
        mode : BlendMode
            Selected blend formula (``normal``, ``multiply``, ``screen``, or ``overlay``).

        Returns
        -------
        NDArray[np.uint8]
            Composited ``(H, W, 4)`` RGBA pixel buffer.
        """
        src = source.astype(np.float32) / 255.0
        dst = backdrop.astype(np.float32) / 255.0

        src_rgb = src[:, :, :3]
        src_a = src[:, :, 3:4]
        dst_rgb = dst[:, :, :3]
        dst_a = dst[:, :, 3:4]

        if mode == BlendMode.NORMAL:
            blended = src_rgb
        elif mode == BlendMode.MULTIPLY:
            blended = dst_rgb * src_rgb
        elif mode == BlendMode.SCREEN:
            blended = 1.0 - (1.0 - dst_rgb) * (1.0 - src_rgb)
        elif mode == BlendMode.OVERLAY:
            blended = np.where(
                dst_rgb < 0.5,
                2.0 * dst_rgb * src_rgb,
                1.0 - 2.0 * (1.0 - dst_rgb) * (1.0 - src_rgb),
            )
        else:
            raise ValueError(f"Unsupported BlendMode: {mode!r}")

        out_a = src_a + dst_a * (1.0 - src_a)
        mixed_src = (1.0 - dst_a) * src_rgb + dst_a * blended
        safe_a = np.where(out_a > 1e-6, out_a, 1.0)
        out_rgb = np.where(
            out_a > 1e-6,
            (src_a * mixed_src + dst_a * (1.0 - src_a) * dst_rgb) / safe_a,
            0.0,
        )

        out = np.empty_like(backdrop)
        out[:, :, :3] = np.clip(np.round(out_rgb * 255.0), 0, 255).astype(np.uint8)
        out[:, :, 3:4] = np.clip(np.round(out_a * 255.0), 0, 255).astype(np.uint8)
        return out

    @classmethod
    def sample_backdrop_rgb(
        cls,
        text_layer: TextLayer,
        backdrop: NDArray[np.uint8],
    ) -> tuple[int, int, int]:
        """Sample the mean RGB backdrop color directly behind ``text_layer``.

        Parameters
        ----------
        text_layer : TextLayer
            Foreground text layer whose bounding box defines the sample region.
        backdrop : NDArray[np.uint8]
            Composited ``(H, W, 4)`` RGBA backdrop excluding ``text_layer``.

        Returns
        -------
        tuple[int, int, int]
            Mean ``(R, G, B)`` integer triple behind ``text_layer``.
        """
        h, w = backdrop.shape[:2]
        bounds = text_layer.bounds
        x0 = max(0, min(w - 1, round(bounds.x)))
        y0 = max(0, min(h - 1, round(bounds.y)))
        x1 = max(x0 + 1, min(w, int(np.ceil(bounds.right))))
        y1 = max(y0 + 1, min(h, int(np.ceil(bounds.bottom))))
        region = backdrop[y0:y1, x0:x1, :3]
        mean_rgb = region.mean(axis=(0, 1))
        return (int(round(mean_rgb[0])), int(round(mean_rgb[1])), int(round(mean_rgb[2])))

    @classmethod
    def recommended_text_color(cls, backdrop_rgb: tuple[int, int, int]) -> str:
        """Return ``"#FFFFFF"`` or ``"#0F172A"``, whichever yields higher WCAG contrast."""
        bg = (float(backdrop_rgb[0]), float(backdrop_rgb[1]), float(backdrop_rgb[2]))
        white_ratio = _contrast_ratio((255.0, 255.0, 255.0), bg)
        dark_ratio = _contrast_ratio((15.0, 23.0, 42.0), bg)
        return "#FFFFFF" if white_ratio >= dark_ratio else "#0F172A"

    @classmethod
    def measure_contrast_ratio(
        cls,
        text_layer: TextLayer,
        backdrop: NDArray[np.uint8],
    ) -> float:
        """Compute WCAG 2.1 relative luminance contrast of ``text_layer`` over ``backdrop``.

        Parameters
        ----------
        text_layer : TextLayer
            Foreground text layer under evaluation.
        backdrop : NDArray[np.uint8]
            Rendered RGBA canvas backdrop excluding ``text_layer``.

        Returns
        -------
        float
            WCAG contrast ratio in ``[1.0, 21.0]``.
        """
        fg_r, fg_g, fg_b, _ = parse_hex_color(text_layer.color)
        bg_r, bg_g, bg_b = cls.sample_backdrop_rgb(text_layer, backdrop)
        return _contrast_ratio((float(fg_r), float(fg_g), float(fg_b)), (bg_r, bg_g, bg_b))


__all__ = ["CanvasRenderer"]
