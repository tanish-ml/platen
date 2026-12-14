"""Deterministic Pillow + NumPy 2D layer compositor and WCAG contrast analyzer."""

from __future__ import annotations

import base64
import hashlib
import io
import math
from collections.abc import Sequence
from html import escape as xml_escape
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from openstudio.canvas.adjustments import apply_adjustment_spec
from openstudio.canvas.effects import (
    BlendMode,
    ConicGradient,
    FillSpec,
    LinearGradient,
    PatternFill,
    RadialGradient,
    apply_color_adjustment,
    apply_inner_shadow,
    apply_layer_filter,
    apply_opacity,
    build_drop_shadow,
    build_outer_glow,
    build_stroke_outline,
    parse_hex_color,
    render_fill_image,
)
from openstudio.canvas.layers import (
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
from openstudio.core.accel import blend_buffers as _accel_blend_buffers
from openstudio.core.cache import GLOBAL_RENDER_CACHE, RenderCache, compute_content_key
from openstudio.core.errors import InvalidAssetError
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.core.geometry import Rect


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
        if source.ndim < 2 or source.size == 0:
            raise InvalidAssetError(
                f"Invalid NumPy image array with shape {source.shape}.",
                remediation="Pass a non-empty 2D (H, W) or 3D (H, W, 3|4) uint8 NumPy array.",
                details={"source": f"ndarray{tuple(source.shape)}"},
            )
        return Image.fromarray(source).convert("RGBA")
    path = Path(source)
    if not path.is_file():
        raise InvalidAssetError(
            f"Image asset file not found: {str(path)!r}.",
            remediation="Verify the file exists inside workspace/ or pass a PIL.Image / ndarray.",
            details={"source": str(path)},
        )
    try:
        with Image.open(path) as opened:
            return opened.convert("RGBA")
    except Exception as exc:  # noqa: BLE001
        raise InvalidAssetError(
            f"Corrupt or unsupported image asset {str(path)!r}: {exc}",
            remediation="Provide a valid PNG, JPEG, or WebP image file.",
            details={"source": str(path), "reason": str(exc)},
        ) from exc


def _fit_image(
    image: Image.Image,
    target_w: int,
    target_h: int,
    fit: str,
    *,
    focal_point: tuple[float, float] = (0.5, 0.5),
) -> Image.Image:
    """Resize an RGBA image into ``(target_w, target_h)`` according to ``fit`` & ``focal_point``."""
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
    fx, fy = focal_point
    max_left = max(0, new_w - target_w)
    max_top = max(0, new_h - target_h)
    left = max(0, min(max_left, round(fx * new_w - target_w / 2.0)))
    top = max(0, min(max_top, round(fy * new_h - target_h / 2.0)))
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

    is_gradient = isinstance(
        layer.fill, (LinearGradient, RadialGradient, ConicGradient, PatternFill)
    )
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

    if is_gradient and isinstance(
        layer.fill, (LinearGradient, RadialGradient, ConicGradient, PatternFill)
    ):
        grad_img = render_fill_image(w, h, layer.fill)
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
    FontRegistry.assert_text_glyphs(
        layer.text,
        family=layer.font_family,
        style=layer.font_style,
        layer_id=layer.id,
    )
    effective_max_w = layer.max_width
    if effective_max_w is None and layer.width > 0.0:
        single_w, _ = FontRegistry.measure_text(
            layer.text.replace("\n", " "),
            family=layer.font_family,
            style=layer.font_style,
            font_size=float(layer.font_size),
        )
        if single_w > layer.width + 1.0:
            effective_max_w = layer.width
    lines, measured_w, measured_h = FontRegistry.wrap_and_measure_text(
        layer.text,
        family=layer.font_family,
        style=layer.font_style,
        font_size=float(layer.font_size),
        max_width=effective_max_w,
        line_height=layer.line_height,
    )
    pil_line_w = max(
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
    align_width = (
        max(layer.width, effective_max_w, measured_w, pil_line_w)
        if effective_max_w is not None and layer.text_align in {"center", "right"}
        else max(layer.width, measured_w, pil_line_w)
    )
    box_w = max(1, int(np.ceil(align_width))) + 4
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
    if layer.crop_rect is not None:
        cr = layer.crop_rect
        x0 = max(0, min(loaded.width - 1, round(cr.left)))
        y0 = max(0, min(loaded.height - 1, round(cr.top)))
        x1 = max(x0 + 1, min(loaded.width, round(cr.right)))
        y1 = max(y0 + 1, min(loaded.height, round(cr.bottom)))
        loaded = loaded.crop((x0, y0, x1, y1))
    target_w = max(1, int(np.ceil(layer.width)))
    target_h = max(1, int(np.ceil(layer.height)))
    fitted = _fit_image(loaded, target_w, target_h, layer.fit, focal_point=layer.focal_point)
    if layer.corner_radius > 0.0 or layer.clip_shape is not None:
        fitted = _apply_clip_mask(
            fitted, corner_radius=layer.corner_radius, clip_shape=layer.clip_shape
        )
    return fitted, round(layer.x), round(layer.y)


def layout_rich_text(
    spans: Sequence[TextSpan],
    *,
    font_family: str,
    font_size: int,
    default_color: str,
    max_width: float | None,
    line_height: float,
) -> tuple[list[list[tuple[str, str, FontStyle, bool, str | None, float]]], float, float]:
    """Word-wrap mixed-style ``TextSpan`` runs into measured lines.

    Returns
    -------
    tuple[list[list[tuple[str, str, FontStyle, bool, str | None, float]]], float, float]
        ``(lines, total_width, total_height)`` where each line is a list of
        ``(token_text, hex_color, font_style, underline, highlight_bg, pixel_width)``.
    """
    lines: list[list[tuple[str, str, FontStyle, bool, str | None, float]]] = [[]]
    line_widths: list[float] = [0.0]

    for span in spans:
        col = span.color if span.color is not None else default_color
        style = span.resolved_style()
        paragraphs = span.text.split("\n")
        for p_idx, part in enumerate(paragraphs):
            if p_idx > 0:
                lines.append([])
                line_widths.append(0.0)
            if not part:
                continue
            # Split into word + trailing space tokens so spacing is preserved faithfully.
            tokens: list[str] = []
            buf = ""
            for ch in part:
                buf += ch
                if ch == " ":
                    tokens.append(buf)
                    buf = ""
            if buf:
                tokens.append(buf)

            for token in tokens:
                tw = FontRegistry.measure_text(
                    token, family=font_family, style=style, font_size=float(font_size)
                )[0]
                if max_width is not None and lines[-1] and line_widths[-1] + tw > max_width + 1e-3:
                    lines.append([])
                    line_widths.append(0.0)
                lines[-1].append((token, col, style, span.underline, span.highlight_bg, tw))
                line_widths[-1] += tw

    total_w = max(line_widths, default=0.0)
    step = float(font_size) * line_height
    total_h = max(float(font_size), float(len(lines)) * step)
    return lines, total_w, total_h


def _rasterize_rich_text(layer: RichTextLayer) -> tuple[Image.Image, int, int]:
    """Rasterize a ``RichTextLayer`` with mixed styles, underlines, and highlight pills."""
    for span in layer.spans:
        FontRegistry.assert_text_glyphs(
            span.text,
            family=layer.font_family,
            style=span.resolved_style(),
            layer_id=layer.id,
        )
    lines, measured_w, measured_h = layout_rich_text(
        layer.spans,
        font_family=layer.font_family,
        font_size=layer.font_size,
        default_color=layer.color,
        max_width=layer.max_width,
        line_height=layer.line_height,
    )
    box_w = max(1, int(np.ceil(max(layer.width, measured_w)))) + 8
    box_h = max(1, int(np.ceil(max(layer.height, measured_h)))) + 8
    patch = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(patch)
    step = float(layer.font_size) * layer.line_height

    for line_idx, runs in enumerate(lines):
        line_w = sum(r[5] for r in runs)
        if layer.text_align == "center":
            cursor_x = max(0.0, (layer.width - line_w) / 2.0)
        elif layer.text_align == "right":
            cursor_x = max(0.0, layer.width - line_w)
        else:
            cursor_x = 0.0
        cursor_y = float(line_idx) * step

        for token, col_hex, style, underline, hl_bg, tw in runs:
            if hl_bg is not None and token.strip():
                pad = max(2, round(layer.font_size * 0.12))
                draw.rounded_rectangle(
                    [
                        round(cursor_x) - pad,
                        round(cursor_y) - 1,
                        round(cursor_x + tw) + pad,
                        round(cursor_y + layer.font_size * 1.12),
                    ],
                    radius=max(3, round(layer.font_size * 0.18)),
                    fill=parse_hex_color(hl_bg),
                )
            font = FontRegistry.get_pil_font(layer.font_family, style, layer.font_size)
            rgba = parse_hex_color(col_hex)
            draw.text((round(cursor_x), round(cursor_y)), token, font=font, fill=rgba)
            if underline and token.strip():
                uy = round(cursor_y + layer.font_size * 1.04)
                draw.line(
                    [(round(cursor_x), uy), (round(cursor_x + tw), uy)],
                    fill=rgba,
                    width=max(1, round(layer.font_size * 0.06)),
                )
            cursor_x += tw

    return patch, round(layer.x), round(layer.y)


def _sample_path_polyline(
    layer: PathLayer, samples_per_curve: int = 24
) -> list[tuple[float, float]]:
    """Expand ``PathLayer`` vector path, points, and quadratic Beziers into a dense polyline."""
    if layer.vector_path is not None:
        pts = layer.vector_path.sample_points(segments_per_curve=samples_per_curve)
        if layer.closed and len(pts) >= 3 and pts[-1] != pts[0]:
            pts.append(pts[0])
        return pts
    pts = list(layer.points)
    for p0, ctrl, p1 in layer.bezier_segments:
        for i in range(samples_per_curve + 1):
            t = i / float(samples_per_curve)
            mt = 1.0 - t
            px = mt * mt * p0[0] + 2.0 * mt * t * ctrl[0] + t * t * p1[0]
            py = mt * mt * p0[1] + 2.0 * mt * t * ctrl[1] + t * t * p1[1]
            if not pts or (abs(pts[-1][0] - px) > 1e-4 or abs(pts[-1][1] - py) > 1e-4):
                pts.append((px, py))
    if layer.closed and len(pts) >= 3:
        pts.append(pts[0])
    return pts


def _draw_dashed_polyline(
    draw: ImageDraw.ImageDraw,
    pts: Sequence[tuple[float, float]],
    color: tuple[int, int, int, int],
    width: int,
    dash_pattern: Sequence[float],
) -> None:
    """Stroke a polyline using alternating dash and gap lengths in pixels."""
    pattern = [max(1.0, float(d)) for d in dash_pattern]
    if not pattern or len(pts) < 2:
        return
    pat_idx = 0
    draw_on = True
    rem = pattern[0]

    for seg_idx in range(len(pts) - 1):
        x0, y0 = pts[seg_idx]
        x1, y1 = pts[seg_idx + 1]
        dx = x1 - x0
        dy = y1 - y0
        seg_len = math.hypot(dx, dy)
        if seg_len < 1e-6:
            continue
        ux, uy = dx / seg_len, dy / seg_len
        dist = 0.0
        while dist < seg_len - 1e-6:
            step = min(rem, seg_len - dist)
            nx0, ny0 = x0 + ux * dist, y0 + uy * dist
            nx1, ny1 = x0 + ux * (dist + step), y0 + uy * (dist + step)
            if draw_on:
                draw.line([(nx0, ny0), (nx1, ny1)], fill=color, width=width)
            dist += step
            rem -= step
            if rem <= 1e-6:
                pat_idx = (pat_idx + 1) % len(pattern)
                draw_on = not draw_on
                rem = pattern[pat_idx]


def _arrow_triangle(
    tip: tuple[float, float],
    prev: tuple[float, float],
    size: float,
) -> list[tuple[float, float]]:
    """Compute triangle vertices for an arrowhead pointing from ``prev`` to ``tip``."""
    dx = tip[0] - prev[0]
    dy = tip[1] - prev[1]
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return [tip, tip, tip]
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    base_x = tip[0] - ux * size
    base_y = tip[1] - uy * size
    half_w = size * 0.45
    return [
        tip,
        (base_x + px * half_w, base_y + py * half_w),
        (base_x - px * half_w, base_y - py * half_w),
    ]


def _rasterize_path(layer: PathLayer) -> tuple[Image.Image, int, int]:
    """Rasterize a ``PathLayer`` (polyline, Beziers, closed fill, dashes, arrowheads)."""
    pts = _sample_path_polyline(layer)
    arrow_pad = int(math.ceil(layer.arrow.size)) if layer.arrow is not None else 0
    pad = int(math.ceil(max(2.0, layer.stroke_width))) + arrow_pad + 2
    ox = round(layer.x) - pad
    oy = round(layer.y) - pad
    w = max(1, int(math.ceil(layer.width))) + 2 * pad
    h = max(1, int(math.ceil(layer.height))) + 2 * pad

    patch = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(patch)
    local_pts = [(px - ox, py - oy) for px, py in pts]

    if layer.closed and layer.fill is not None and len(local_pts) >= 3:
        if isinstance(layer.fill, (LinearGradient, RadialGradient, ConicGradient, PatternFill)):
            mask = Image.new("L", (w, h), 0)
            ImageDraw.Draw(mask).polygon(local_pts, fill=255)
            grad = render_fill_image(w, h, layer.fill)
            grad.putalpha(mask)
            patch.alpha_composite(grad)
        else:
            draw.polygon(local_pts, fill=parse_hex_color(layer.fill))

    if layer.stroke is not None and layer.stroke_width > 0.0 and len(local_pts) >= 2:
        stroke_rgba = parse_hex_color(layer.stroke)
        sw = max(1, round(layer.stroke_width))
        if layer.dash_pattern:
            _draw_dashed_polyline(draw, local_pts, stroke_rgba, sw, layer.dash_pattern)
        else:
            draw.line(local_pts, fill=stroke_rgba, width=sw, joint="curve")

        if layer.arrow is not None and len(local_pts) >= 2:
            arr: ArrowHead = layer.arrow
            if arr.at_end:
                tri = _arrow_triangle(local_pts[-1], local_pts[-2], arr.size)
                if arr.kind == "triangle":
                    draw.polygon(tri, fill=stroke_rgba)
                else:
                    draw.line([tri[1], tri[0], tri[2]], fill=stroke_rgba, width=sw)
            if arr.at_start:
                tri = _arrow_triangle(local_pts[0], local_pts[1], arr.size)
                if arr.kind == "triangle":
                    draw.polygon(tri, fill=stroke_rgba)
                else:
                    draw.line([tri[1], tri[0], tri[2]], fill=stroke_rgba, width=sw)

    return patch, ox, oy


def _rasterize_text_on_path(layer: TextOnPathLayer) -> tuple[Image.Image, int, int]:
    """Rasterize glyphs of ``layer.text`` rotated tangentially along ``layer.path``."""
    FontRegistry.assert_text_glyphs(
        layer.text,
        family=layer.font_family,
        style=layer.font_style,
        layer_id=layer.id,
    )
    pts = layer.path.sample_points(segments_per_curve=32)
    pad = max(12, int(math.ceil(layer.font_size * 1.5)))
    ox = round(layer.x) - pad
    oy = round(layer.y) - pad
    w = max(1, int(math.ceil(layer.width))) + 2 * pad
    h = max(1, int(math.ceil(layer.height))) + 2 * pad
    patch = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if len(pts) < 2 or not layer.text:
        return patch, ox, oy

    # Precompute cumulative arc lengths along the sampled polyline.
    cum_len: list[float] = [0.0]
    for i in range(1, len(pts)):
        dx = pts[i][0] - pts[i - 1][0]
        dy = pts[i][1] - pts[i - 1][1]
        cum_len.append(cum_len[-1] + math.hypot(dx, dy))
    total_len = cum_len[-1]
    if total_len < 1e-3:
        return patch, ox, oy

    font = FontRegistry.get_pil_font(layer.font_family, layer.font_style, layer.font_size)
    color_rgba = parse_hex_color(layer.color)

    def _point_and_angle(dist: float) -> tuple[float, float, float]:
        d = max(0.0, min(total_len, dist))
        idx = 0
        while idx + 1 < len(cum_len) - 1 and cum_len[idx + 1] < d:
            idx += 1
        seg_start = cum_len[idx]
        seg_end = cum_len[idx + 1]
        seg_len = max(1e-6, seg_end - seg_start)
        t = (d - seg_start) / seg_len
        x0, y0 = pts[idx]
        x1, y1 = pts[idx + 1]
        px = x0 + (x1 - x0) * t
        py = y0 + (y1 - y0) * t
        angle_deg = math.degrees(math.atan2(y1 - y0, x1 - x0))
        return px, py, angle_deg

    cursor = max(0.0, float(layer.start_offset))
    for ch in layer.text:
        adv, ch_h = FontRegistry.measure_text(
            ch, family=layer.font_family, style=layer.font_style, font_size=float(layer.font_size)
        )
        adv = max(4.0, adv)
        mid_dist = cursor + adv * 0.5
        if mid_dist > total_len:
            break
        px, py, angle_deg = _point_and_angle(mid_dist)
        if ch.strip():
            gw = max(8, int(math.ceil(adv)) + 8)
            gh = max(8, int(math.ceil(max(ch_h, float(layer.font_size)))) + 8)
            glyph_img = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
            gdraw = ImageDraw.Draw(glyph_img)
            gdraw.text((4, 2), ch, font=font, fill=color_rgba)
            rotated = glyph_img.rotate(-angle_deg, resample=Image.Resampling.BICUBIC, expand=True)
            dest_x = round(px - ox - rotated.width / 2.0)
            dest_y = round(py - oy - rotated.height / 2.0)
            _composite_patch_onto_image(patch, rotated, dest_x, dest_y, BlendMode.NORMAL)
        cursor += adv + float(layer.letter_spacing)

    return patch, ox, oy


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
        *,
        cache: RenderCache | None = GLOBAL_RENDER_CACHE,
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
        canvas_img = render_fill_image(width, height, background)

        # Compute inherited visibility & opacity from any parent GroupLayer.
        hidden_ids: set[str] = set()
        opacity_mult: dict[str, float] = {}
        clipped_adjustments: dict[str, list[AdjustmentLayer]] = {}
        for layer in layers:
            if isinstance(layer, GroupLayer):
                for cid in layer.children:
                    if not layer.visible:
                        hidden_ids.add(cid)
                    opacity_mult[cid] = opacity_mult.get(cid, 1.0) * layer.opacity

        ordered = sorted(
            (
                layer
                for layer in layers
                if not isinstance(layer, GroupLayer)
                and layer.visible
                and layer.id not in hidden_ids
                and layer.opacity * opacity_mult.get(layer.id, 1.0) > 0.0
            ),
            key=lambda layer: layer.z_index,
        )

        for layer in ordered:
            if isinstance(layer, AdjustmentLayer) and layer.clip_to_layer_id is not None:
                clipped_adjustments.setdefault(layer.clip_to_layer_id, []).append(layer)

        layer_alpha_masks: dict[str, tuple[Image.Image, int, int]] = {}

        def _rasterize_base_layer(target_layer: Layer) -> tuple[Image.Image, int, int] | None:
            if isinstance(target_layer, ShapeLayer):
                return _rasterize_shape(target_layer)
            if isinstance(target_layer, TextLayer):
                return _rasterize_text(target_layer)
            if isinstance(target_layer, RichTextLayer):
                return _rasterize_rich_text(target_layer)
            if isinstance(target_layer, PathLayer):
                return _rasterize_path(target_layer)
            if isinstance(target_layer, TextOnPathLayer):
                return _rasterize_text_on_path(target_layer)
            if isinstance(target_layer, ImageLayer):
                return _rasterize_image(target_layer)
            return None

        def _apply_clipping_mask(patch: Image.Image, ox: int, oy: int, mask_id: str) -> Image.Image:
            mask_entry = layer_alpha_masks.get(mask_id)
            if mask_entry is None:
                target_l = next((item for item in layers if item.id == mask_id), None)
                if target_l is None:
                    return patch
                base = _rasterize_base_layer(target_l)
                if base is None:
                    return patch
                m_patch, m_ox, m_oy = _apply_transform(
                    base[0], base[1], base[2], scale=target_l.scale, rotation=target_l.rotation
                )
                mask_entry = (m_patch.getchannel("A"), m_ox, m_oy)
                layer_alpha_masks[mask_id] = mask_entry
            mask_alpha, m_ox, m_oy = mask_entry
            pw, ph = patch.size
            aligned = Image.new("L", (pw, ph), 0)
            aligned.paste(mask_alpha, (m_ox - ox, m_oy - oy))
            out = patch.convert("RGBA")
            p_arr = np.array(out.getchannel("A"), dtype=np.float32)
            m_arr = np.array(aligned, dtype=np.float32) / 255.0
            out.putalpha(
                Image.fromarray(np.clip(np.round(p_arr * m_arr), 0, 255).astype(np.uint8), mode="L")
            )
            return out

        for layer in ordered:
            eff_opacity = layer.opacity * opacity_mult.get(layer.id, 1.0)
            if isinstance(layer, AdjustmentLayer):
                if layer.clip_to_layer_id is None:
                    arr = np.array(canvas_img, dtype=np.uint8)
                    adjusted = apply_adjustment_spec(
                        arr, layer.adjustment_spec, opacity=eff_opacity
                    )
                    canvas_img = Image.fromarray(adjusted, mode="RGBA")
                continue

            clipped_for_layer = clipped_adjustments.get(layer.id, [])
            use_cache = (
                cache is not None
                and not clipped_for_layer
                and layer.clip_to is None
                and layer.layer_style is None
                and not (isinstance(layer, TextLayer) and layer.auto_contrast_pill)
            )
            cache_key: str | None = None
            cached_entry: tuple[Image.Image, int, int, Image.Image | None, int] | None = None
            if use_cache and cache is not None:
                key_payload: dict[str, object] = {
                    "layer": layer.to_dict(),
                    "eff_opacity": round(eff_opacity, 5),
                }
                if isinstance(layer, ImageLayer):
                    src = layer.source
                    if isinstance(src, Image.Image):
                        key_payload["src_hash"] = hashlib.blake2b(
                            src.tobytes(), digest_size=16
                        ).hexdigest()
                        key_payload["src_meta"] = (src.mode, src.size)
                    elif isinstance(src, np.ndarray):
                        key_payload["src_hash"] = hashlib.blake2b(
                            np.ascontiguousarray(src).tobytes(), digest_size=16
                        ).hexdigest()
                        key_payload["src_meta"] = (str(src.dtype), tuple(src.shape))
                    else:
                        p = Path(src)
                        st = p.stat() if p.exists() else None
                        key_payload["src_hash"] = (
                            f"{p.resolve()}:{st.st_mtime_ns}:{st.st_size}"
                            if st is not None
                            else str(src)
                        )
                cache_key = compute_content_key(key_payload)
                cached_entry = cache.get(cache_key)

            glow_patch: Image.Image | None = None
            glow_pad = 0
            outline_patch: Image.Image | None = None
            outline_pad = 0
            active_shadow = layer.shadow or (
                layer.layer_style.drop_shadow if layer.layer_style is not None else None
            )

            if cached_entry is not None:
                patch, ox, oy, shadow_patch, pad = cached_entry
            else:
                base_res = _rasterize_base_layer(layer)
                if base_res is None:
                    continue
                patch, ox, oy = base_res

                if layer.adjustment is not None and not layer.adjustment.is_identity:
                    patch = apply_color_adjustment(patch, layer.adjustment)
                if layer.layer_filter is not None and not layer.layer_filter.is_identity:
                    patch = apply_layer_filter(patch, layer.layer_filter)
                for adj_layer in clipped_for_layer:
                    adj_op = adj_layer.opacity * opacity_mult.get(adj_layer.id, 1.0)
                    arr = np.array(patch, dtype=np.uint8)
                    patch = Image.fromarray(
                        apply_adjustment_spec(arr, adj_layer.adjustment_spec, opacity=adj_op),
                        mode="RGBA",
                    )
                if layer.layer_style is not None and layer.layer_style.inner_shadow is not None:
                    patch = apply_inner_shadow(patch, layer.layer_style.inner_shadow)
                if eff_opacity < 1.0:
                    patch = apply_opacity(patch, eff_opacity)

                patch, ox, oy = _apply_transform(
                    patch, ox, oy, scale=layer.scale, rotation=layer.rotation
                )

                if layer.clip_to is not None:
                    patch = _apply_clipping_mask(patch, ox, oy, layer.clip_to)

                shadow_patch = None
                pad = 0
                if active_shadow is not None:
                    shadow_patch, pad = build_drop_shadow(patch, active_shadow)
                if layer.layer_style is not None and layer.layer_style.outer_glow is not None:
                    glow_patch, glow_pad = build_outer_glow(patch, layer.layer_style.outer_glow)
                if layer.layer_style is not None and layer.layer_style.stroke_outline is not None:
                    outline_patch, outline_pad = build_stroke_outline(
                        patch, layer.layer_style.stroke_outline
                    )

                if use_cache and cache is not None and cache_key is not None:
                    cache.put(cache_key, (patch, ox, oy, shadow_patch, pad))

            layer_alpha_masks[layer.id] = (patch.getchannel("A"), ox, oy)

            if isinstance(layer, TextLayer) and layer.auto_contrast_pill:
                backdrop_arr = np.array(canvas_img, dtype=np.uint8)
                ratio = cls.measure_contrast_ratio(layer, backdrop_arr)
                if ratio < 4.5:
                    fg_r, fg_g, fg_b, _ = parse_hex_color(layer.color)
                    fg_lum = _srgb_relative_luminance((float(fg_r), float(fg_g), float(fg_b)))
                    pill_rgba = (15, 23, 42, 224) if fg_lum >= 0.35 else (255, 255, 255, 232)
                    pad_x = max(10, round(layer.font_size * 0.4))
                    pad_y = max(6, round(layer.font_size * 0.25))
                    pw = patch.width + 2 * pad_x
                    ph = patch.height + 2 * pad_y
                    pill_img = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                    pdraw = ImageDraw.Draw(pill_img)
                    rad = min(14.0, ph / 2.0)
                    pdraw.rounded_rectangle([(0, 0), (pw - 1, ph - 1)], radius=rad, fill=pill_rgba)
                    _composite_patch_onto_image(
                        canvas_img, pill_img, ox - pad_x, oy - pad_y, BlendMode.NORMAL
                    )

            if shadow_patch is not None and active_shadow is not None:
                shadow_ox = ox - pad + round(active_shadow.offset_x)
                shadow_oy = oy - pad + round(active_shadow.offset_y)
                _composite_patch_onto_image(
                    canvas_img, shadow_patch, shadow_ox, shadow_oy, BlendMode.NORMAL
                )
            if glow_patch is not None:
                _composite_patch_onto_image(
                    canvas_img, glow_patch, ox - glow_pad, oy - glow_pad, BlendMode.NORMAL
                )
            if outline_patch is not None:
                _composite_patch_onto_image(
                    canvas_img, outline_patch, ox - outline_pad, oy - outline_pad, BlendMode.NORMAL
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
        """Blend an RGBA ``source`` patch onto ``backdrop`` via ``openstudio.core.accel``."""
        return _accel_blend_buffers(backdrop, source, str(mode), opacity=1.0)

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
    def sample_worst_backdrop_rgb(
        cls,
        bounds: Rect,
        fg_rgb: tuple[float, float, float],
        backdrop: NDArray[np.uint8],
    ) -> tuple[tuple[int, int, int], float]:
        """Sample local composited backdrop pixels and return ``(worst_bg_rgb, min_ratio)``.

        Evaluates both the full bounding box and a 3x3 sub-grid of local patches so a bright
        gradient hotspot behind part of a text or equation layer cannot hide behind dark corners.
        """
        h, w = backdrop.shape[:2]
        x0 = max(0, min(w - 1, round(bounds.x)))
        y0 = max(0, min(h - 1, round(bounds.y)))
        x1 = max(x0 + 1, min(w, int(np.ceil(bounds.right))))
        y1 = max(y0 + 1, min(h, int(np.ceil(bounds.bottom))))
        region = backdrop[y0:y1, x0:x1, :3]

        candidates: list[NDArray[np.uint8]] = [region]
        rh, rw = region.shape[:2]
        if rw >= 18 and rh >= 12:
            xs = [0, rw // 3, (2 * rw) // 3, rw]
            ys = [0, rh // 3, (2 * rh) // 3, rh]
            for iy in range(3):
                for ix in range(3):
                    sub = region[ys[iy] : ys[iy + 1], xs[ix] : xs[ix + 1]]
                    if sub.size > 0:
                        candidates.append(sub)

        worst_rgb: tuple[int, int, int] = (0, 0, 0)
        worst_ratio = 22.0
        for patch in candidates:
            mean_rgb = patch.mean(axis=(0, 1))
            rgb = (int(round(mean_rgb[0])), int(round(mean_rgb[1])), int(round(mean_rgb[2])))
            ratio = _contrast_ratio(fg_rgb, (float(rgb[0]), float(rgb[1]), float(rgb[2])))
            if ratio < worst_ratio:
                worst_ratio = ratio
                worst_rgb = rgb
        return worst_rgb, worst_ratio

    @classmethod
    def sample_image_foreground_rgb(cls, image_layer: ImageLayer) -> tuple[int, int, int] | None:
        """Estimate the ink foreground RGB of a transparent-background ``ImageLayer``."""
        try:
            src = _load_source_image(image_layer.source)
        except Exception:  # noqa: BLE001
            return None
        arr = np.array(src, dtype=np.uint8)
        if arr.ndim != 3 or arr.shape[2] < 4:
            return None
        mask = arr[:, :, 3] >= 128
        if not np.any(mask):
            return None
        fg = arr[mask, :3].mean(axis=0)
        return (int(round(fg[0])), int(round(fg[1])), int(round(fg[2])))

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
            Worst-case local WCAG contrast ratio in ``[1.0, 21.0]``.
        """
        fg_r, fg_g, fg_b, _ = parse_hex_color(text_layer.color)
        _, ratio = cls.sample_worst_backdrop_rgb(
            text_layer.bounds, (float(fg_r), float(fg_g), float(fg_b)), backdrop
        )
        return ratio

    @classmethod
    def render_svg_string(
        cls,
        width: int,
        height: int,
        background: FillSpec,
        layers: Sequence[Layer],
    ) -> str:
        """Render the canvas scene graph into a standards-compliant SVG XML string.

        Parameters
        ----------
        width : int
            Canvas width in pixels.
        height : int
            Canvas height in pixels.
        background : FillSpec
            Solid hex color or gradient background.
        layers : Sequence[Layer]
            Ordered scene-graph layers.

        Returns
        -------
        str
            UTF-8 SVG XML document string.
        """
        defs: list[str] = []
        body: list[str] = []
        grad_counter = 0

        def _register_fill(fill: FillSpec | None) -> str:
            nonlocal grad_counter
            if fill is None:
                return "none"
            if isinstance(fill, str):
                return xml_escape(fill)
            grad_counter += 1
            gid = f"grad_{grad_counter}"
            if isinstance(fill, LinearGradient):
                rad = math.radians(fill.angle)
                x1 = 50.0 - 50.0 * math.cos(rad)
                y1 = 50.0 - 50.0 * math.sin(rad)
                x2 = 50.0 + 50.0 * math.cos(rad)
                y2 = 50.0 + 50.0 * math.sin(rad)
                defs.append(
                    f'    <linearGradient id="{gid}" x1="{x1:.1f}%" y1="{y1:.1f}%" '
                    f'x2="{x2:.1f}%" y2="{y2:.1f}%">'
                    f'<stop offset="0%" stop-color="{xml_escape(fill.start_color)}"/>'
                    f'<stop offset="100%" stop-color="{xml_escape(fill.end_color)}"/>'
                    "</linearGradient>"
                )
            elif isinstance(fill, RadialGradient):
                defs.append(
                    f'    <radialGradient id="{gid}" cx="50%" cy="50%" r="50%">'
                    f'<stop offset="0%" stop-color="{xml_escape(fill.inner_color)}"/>'
                    f'<stop offset="100%" stop-color="{xml_escape(fill.outer_color)}"/>'
                    "</radialGradient>"
                )
            elif isinstance(fill, ConicGradient):
                # SVG 1.1 lacks native conicGradient; embed a rasterized pattern tile.
                tile = render_fill_image(128, 128, fill)
                buf = io.BytesIO()
                tile.save(buf, format="PNG")
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                defs.append(
                    f'    <pattern id="{gid}" width="1" height="1" '
                    f'patternContentUnits="objectBoundingBox">'
                    f'<image width="1" height="1" preserveAspectRatio="none" '
                    f'href="data:image/png;base64,{b64}"/></pattern>'
                )
            else:
                tile_s = max(8, round(fill.scale * 2))
                tile = render_fill_image(tile_s, tile_s, fill)
                buf = io.BytesIO()
                tile.save(buf, format="PNG")
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                defs.append(
                    f'    <pattern id="{gid}" width="{tile_s}" height="{tile_s}" '
                    f'patternUnits="userSpaceOnUse">'
                    f'<image width="{tile_s}" height="{tile_s}" '
                    f'href="data:image/png;base64,{b64}"/></pattern>'
                )
            return f"url(#{gid})"

        bg_fill = _register_fill(background)
        body.append(f'  <rect x="0" y="0" width="{width}" height="{height}" fill="{bg_fill}"/>')

        hidden_ids: set[str] = set()
        opacity_mult: dict[str, float] = {}
        for layer in layers:
            if isinstance(layer, GroupLayer):
                for cid in layer.children:
                    if not layer.visible:
                        hidden_ids.add(cid)
                    opacity_mult[cid] = opacity_mult.get(cid, 1.0) * layer.opacity

        ordered = sorted(
            (
                layer
                for layer in layers
                if not isinstance(layer, GroupLayer)
                and layer.visible
                and layer.id not in hidden_ids
            ),
            key=lambda layer: layer.z_index,
        )

        for layer in ordered:
            eff_opacity = layer.opacity * opacity_mult.get(layer.id, 1.0)
            cx = layer.x + layer.width / 2.0
            cy = layer.y + layer.height / 2.0
            xform_parts: list[str] = []
            if layer.rotation != 0.0:
                xform_parts.append(f"rotate({layer.rotation:.2f} {cx:.2f} {cy:.2f})")
            if layer.scale != 1.0:
                xform_parts.append(
                    f"translate({cx:.2f} {cy:.2f}) scale({layer.scale:.4f}) "
                    f"translate({-cx:.2f} {-cy:.2f})"
                )
            xform_attr = f' transform="{" ".join(xform_parts)}"' if xform_parts else ""
            op_attr = f' opacity="{eff_opacity:.3f}"' if eff_opacity < 1.0 else ""

            if isinstance(layer, ShapeLayer):
                fill_attr = _register_fill(layer.fill)
                stroke_attr = (
                    f' stroke="{xml_escape(layer.stroke)}" stroke-width="{layer.stroke_width:.2f}"'
                    if layer.stroke and layer.stroke_width > 0.0
                    else ""
                )
                kind = layer.shape_kind.lower()
                if kind in {"rect", "rounded_rect"}:
                    rx = f' rx="{layer.corner_radius:.2f}"' if layer.corner_radius > 0.0 else ""
                    body.append(
                        f'  <rect id="{xml_escape(layer.id)}" x="{layer.x:.2f}" y="{layer.y:.2f}" '
                        f'width="{layer.width:.2f}" height="{layer.height:.2f}"{rx} '
                        f'fill="{fill_attr}"{stroke_attr}{op_attr}{xform_attr}/>'
                    )
                elif kind in {"ellipse", "circle"}:
                    body.append(
                        f'  <ellipse id="{xml_escape(layer.id)}" cx="{cx:.2f}" cy="{cy:.2f}" '
                        f'rx="{layer.width / 2.0:.2f}" ry="{layer.height / 2.0:.2f}" '
                        f'fill="{fill_attr}"{stroke_attr}{op_attr}{xform_attr}/>'
                    )
                elif kind == "polygon" and layer.points:
                    pts_str = " ".join(f"{px:.2f},{py:.2f}" for px, py in layer.points)
                    body.append(
                        f'  <polygon id="{xml_escape(layer.id)}" points="{pts_str}" '
                        f'fill="{fill_attr}"{stroke_attr}{op_attr}{xform_attr}/>'
                    )
                elif kind == "line" and layer.points and len(layer.points) >= 2:
                    p0, p1 = layer.points[0], layer.points[-1]
                    lcol = xml_escape(
                        layer.stroke or (layer.fill if isinstance(layer.fill, str) else "#000000")
                    )
                    body.append(
                        f'  <line id="{xml_escape(layer.id)}" x1="{p0[0]:.2f}" y1="{p0[1]:.2f}" '
                        f'x2="{p1[0]:.2f}" y2="{p1[1]:.2f}" stroke="{lcol}" '
                        f'stroke-width="{max(1.0, layer.stroke_width):.2f}"{op_attr}{xform_attr}/>'
                    )
            elif isinstance(layer, TextLayer):
                lines, _, _ = FontRegistry.wrap_and_measure_text(
                    layer.text,
                    family=layer.font_family,
                    style=layer.font_style,
                    font_size=float(layer.font_size),
                    max_width=layer.max_width,
                    line_height=layer.line_height,
                )
                font_fam = {"sans": "sans-serif", "serif": "serif", "mono": "monospace"}.get(
                    layer.font_family, "sans-serif"
                )
                weight = "bold" if "bold" in str(layer.font_style) else "normal"
                style = "italic" if "italic" in str(layer.font_style) else "normal"
                step = float(layer.font_size) * layer.line_height
                base_y = layer.y + layer.font_size * 0.85
                tspans = "".join(
                    f'<tspan x="{layer.x:.2f}" y="{base_y + i * step:.2f}">'
                    f"{xml_escape(line)}</tspan>"
                    for i, line in enumerate(lines)
                )
                body.append(
                    f'  <text id="{xml_escape(layer.id)}" font-family="{font_fam}" '
                    f'font-size="{layer.font_size}" font-weight="{weight}" font-style="{style}" '
                    f'fill="{xml_escape(layer.color)}"{op_attr}{xform_attr}>{tspans}</text>'
                )
            elif isinstance(layer, RichTextLayer):
                rich_lines, _, _ = layout_rich_text(
                    layer.spans,
                    font_family=layer.font_family,
                    font_size=layer.font_size,
                    default_color=layer.color,
                    max_width=layer.max_width,
                    line_height=layer.line_height,
                )
                font_fam = {"sans": "sans-serif", "serif": "serif", "mono": "monospace"}.get(
                    layer.font_family, "sans-serif"
                )
                step = float(layer.font_size) * layer.line_height
                base_y = layer.y + layer.font_size * 0.85
                tspan_parts: list[str] = []
                for li, runs in enumerate(rich_lines):
                    cx_run = layer.x
                    for token, col_hex, st, underline, _, tw in runs:
                        wt = "bold" if "bold" in str(st) else "normal"
                        it = "italic" if "italic" in str(st) else "normal"
                        deco = ' text-decoration="underline"' if underline else ""
                        tspan_parts.append(
                            f'<tspan x="{cx_run:.2f}" y="{base_y + li * step:.2f}" '
                            f'fill="{xml_escape(col_hex)}" font-weight="{wt}" '
                            f'font-style="{it}"{deco}>{xml_escape(token)}</tspan>'
                        )
                        cx_run += tw
                body.append(
                    f'  <text id="{xml_escape(layer.id)}" font-family="{font_fam}" '
                    f'font-size="{layer.font_size}"{op_attr}{xform_attr}>'
                    f"{''.join(tspan_parts)}</text>"
                )
            elif isinstance(layer, PathLayer):
                if layer.vector_path is not None:
                    d_str = layer.vector_path.to_svg_d()
                    if layer.closed and d_str and not d_str.endswith("Z"):
                        d_str = f"{d_str} Z"
                else:
                    d_cmds: list[str] = []
                    if layer.points:
                        d_cmds.append(f"M {layer.points[0][0]:.2f} {layer.points[0][1]:.2f}")
                        for px, py in layer.points[1:]:
                            d_cmds.append(f"L {px:.2f} {py:.2f}")
                    for p0, ctrl, p1 in layer.bezier_segments:
                        if not d_cmds:
                            d_cmds.append(f"M {p0[0]:.2f} {p0[1]:.2f}")
                        else:
                            d_cmds.append(f"L {p0[0]:.2f} {p0[1]:.2f}")
                        d_cmds.append(f"Q {ctrl[0]:.2f} {ctrl[1]:.2f} {p1[0]:.2f} {p1[1]:.2f}")
                    if layer.closed and d_cmds:
                        d_cmds.append("Z")
                    d_str = " ".join(d_cmds)
                fill_attr = _register_fill(layer.fill) if layer.closed else "none"
                stroke_attr = (
                    f' stroke="{xml_escape(layer.stroke)}" stroke-width="{layer.stroke_width:.2f}"'
                    if layer.stroke and layer.stroke_width > 0.0
                    else ""
                )
                dash_attr = (
                    f' stroke-dasharray="{" ".join(f"{d:.1f}" for d in layer.dash_pattern)}"'
                    if layer.dash_pattern
                    else ""
                )
                body.append(
                    f'  <path id="{xml_escape(layer.id)}" d="{d_str}" '
                    f'fill="{fill_attr}"{stroke_attr}{dash_attr}{op_attr}{xform_attr}/>'
                )
                if layer.arrow is not None and layer.stroke is not None:
                    sampled = _sample_path_polyline(layer)
                    if len(sampled) >= 2:
                        if layer.arrow.at_end:
                            tri = _arrow_triangle(sampled[-1], sampled[-2], layer.arrow.size)
                            pts_s = " ".join(f"{x:.2f},{y:.2f}" for x, y in tri)
                            body.append(
                                f'  <polygon points="{pts_s}" fill="{xml_escape(layer.stroke)}"'
                                f"{op_attr}/>"
                            )
                        if layer.arrow.at_start:
                            tri = _arrow_triangle(sampled[0], sampled[1], layer.arrow.size)
                            pts_s = " ".join(f"{x:.2f},{y:.2f}" for x, y in tri)
                            body.append(
                                f'  <polygon points="{pts_s}" fill="{xml_escape(layer.stroke)}"'
                                f"{op_attr}/>"
                            )
            elif isinstance(layer, TextOnPathLayer):
                grad_counter += 1
                pid = f"tp_{grad_counter}"
                defs.append(f'    <path id="{pid}" d="{layer.path.to_svg_d()}"/>')
                font_fam = {"sans": "sans-serif", "serif": "serif", "mono": "monospace"}.get(
                    layer.font_family, "sans-serif"
                )
                weight = "bold" if "bold" in str(layer.font_style) else "normal"
                style_s = "italic" if "italic" in str(layer.font_style) else "normal"
                offset_attr = (
                    f' startOffset="{layer.start_offset:.1f}"' if layer.start_offset > 0.0 else ""
                )
                body.append(
                    f'  <text id="{xml_escape(layer.id)}" font-family="{font_fam}" '
                    f'font-size="{layer.font_size}" font-weight="{weight}" '
                    f'font-style="{style_s}" fill="{xml_escape(layer.color)}"'
                    f"{op_attr}{xform_attr}>"
                    f'<textPath href="#{pid}"{offset_attr}>'
                    f"{xml_escape(layer.text)}</textPath></text>"
                )
            elif isinstance(layer, ImageLayer):
                patch, ox, oy = _rasterize_image(layer)
                buf = io.BytesIO()
                patch.save(buf, format="PNG")
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                body.append(
                    f'  <image id="{xml_escape(layer.id)}" x="{ox}" y="{oy}" '
                    f'width="{patch.width}" height="{patch.height}" '
                    f'href="data:image/png;base64,{b64}"{op_attr}{xform_attr}/>'
                )

        defs_block = ["  <defs>", *defs, "  </defs>"] if defs else []
        svg_lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">',
            *defs_block,
            *body,
            "</svg>",
        ]
        return "\n".join(svg_lines) + "\n"


__all__ = ["CanvasRenderer", "layout_rich_text"]
