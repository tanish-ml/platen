"""Lean native design primitives, surface shaders, jitter strokes, and self-centering widgets."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from openstudio.canvas.effects import (
    BlendMode,
    DropShadow,
    LayerStyle,
    StrokeOutline,
    parse_hex_color,
)
from openstudio.canvas.layers import GroupLayer, ImageLayer, PathLayer
from openstudio.canvas.renderer import _fit_image, _load_source_image
from openstudio.canvas.vector import VectorPath
from openstudio.core.fonts import FontRegistry, FontStyle

if TYPE_CHECKING:
    from openstudio.canvas.project import Canvas


def _hex_luminance(hex_color: str) -> float:
    """Compute WCAG 2.1 relative luminance for a hex RGB string in ``[0.0, 1.0]``."""
    r, g, b, _ = parse_hex_color(hex_color)

    def _lin(ch: int) -> float:
        c = ch / 255.0
        return c / 12.92 if c <= 0.03928 else float(((c + 0.055) / 1.055) ** 2.4)

    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def clamp_dark_luminance(hex_color: str, *, max_luminance: float = 0.075) -> str:
    """Clamp a hex color's WCAG luminance to ``<= max_luminance`` while preserving hue."""
    if _hex_luminance(hex_color) <= max_luminance:
        return hex_color
    r, g, b, _ = parse_hex_color(hex_color)
    lo, hi = 0.0, 1.0
    best = (0, 0, 0)
    for _ in range(18):
        mid = (lo + hi) / 2.0
        cand = (int(round(r * mid)), int(round(g * mid)), int(round(b * mid)))
        cand_hex = f"#{cand[0]:02X}{cand[1]:02X}{cand[2]:02X}"
        if _hex_luminance(cand_hex) <= max_luminance:
            best = cand
            lo = mid
        else:
            hi = mid
    return f"#{best[0]:02X}{best[1]:02X}{best[2]:02X}"


@dataclass(frozen=True, slots=True)
class MeshGradient:
    """Specify a multi-point smooth color-field gradient with ambient radial glows.

    Parameters
    ----------
    points : tuple[tuple[float, float, str], ...]
        Control anchors ``(norm_x, norm_y, hex_color)`` where coordinates are in ``[0.0, 1.0]``.
    base_color : str, default="#0F172A"
        Ambient base hex color blended with the control anchors.
    power : float, default=2.2
        Inverse-distance falloff exponent controlling color-field smoothness.
    """

    points: tuple[tuple[float, float, str], ...] = (
        (0.15, 0.2, "#38BDF8"),
        (0.85, 0.25, "#A855F7"),
        (0.5, 0.85, "#0EA5E9"),
    )
    base_color: str = "#0F172A"
    power: float = 2.2

    def __post_init__(self) -> None:
        """Validate control anchor colors and falloff exponent."""
        if not self.points:
            raise ValueError("MeshGradient requires at least 1 control point.")
        parse_hex_color(self.base_color)
        for _, _, col in self.points:
            parse_hex_color(col)
        if self.power <= 0.0:
            raise ValueError(f"MeshGradient power must be > 0.0, got {self.power}.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize mesh gradient definition into a JSON-compatible dictionary."""
        return {
            "type": "mesh_gradient",
            "points": [[x, y, c] for x, y, c in self.points],
            "base_color": self.base_color,
            "power": self.power,
        }

    @classmethod
    def from_style(cls, style: Any, *, power: float = 2.2) -> MeshGradient:
        """Build a contrast-safe ``MeshGradient`` from a ``Style`` or preset name.

        For dark-mode palettes (``bg_primary`` luminance < 0.18), clamps all background anchor
        colors to ``L <= 0.075`` so ``text_primary`` (>= 7.0:1) and ``text_secondary`` (>= 4.5:1)
        remain legible over every pixel of the gradient.
        """
        from openstudio.styles.core import Style as _Style

        st = style if isinstance(style, _Style) else _Style.get(str(style))
        p = st.palette
        is_dark = _hex_luminance(p.bg_primary) < 0.18
        if is_dark:
            a1 = clamp_dark_luminance(p.accent_bright, max_luminance=0.075)
            a2 = clamp_dark_luminance(p.accent, max_luminance=0.065)
            a3 = clamp_dark_luminance(p.surface, max_luminance=0.060)
            base = clamp_dark_luminance(p.bg_primary, max_luminance=0.045)
        else:
            a1, a2, a3, base = p.bg_elevated, p.surface, p.bg_primary, p.bg_primary
        return cls(
            points=((0.15, 0.2, a1), (0.85, 0.25, a2), (0.5, 0.85, a3)),
            base_color=base,
            power=power,
        )


def render_mesh_gradient(width: int, height: int, mesh: MeshGradient) -> Image.Image:
    """Rasterize a ``MeshGradient`` into a smooth ``(width, height)`` RGBA Pillow image."""
    w = max(1, int(width))
    h = max(1, int(height))
    # Compute at at most 256px max dimension for fast smooth fields, then upscale bilinearly.
    scale = min(1.0, 256.0 / float(max(w, h)))
    sw = max(8, round(w * scale))
    sh = max(8, round(h * scale))
    xs = np.linspace(0.0, 1.0, num=sw, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, num=sh, dtype=np.float32)
    gx, gy = np.meshgrid(xs, ys)

    base_rgb = np.array(parse_hex_color(mesh.base_color)[:3], dtype=np.float32)
    accum = base_rgb[None, None, :] * 0.35
    weight_sum = np.full((sh, sw, 1), 0.35, dtype=np.float32)

    for px, py, hex_col in mesh.points:
        col = np.array(parse_hex_color(hex_col)[:3], dtype=np.float32)
        d2 = (gx - float(px)) ** 2 + (gy - float(py)) ** 2 + np.float32(0.04)
        w_map = (1.0 / np.power(d2, np.float32(mesh.power * 0.5))).astype(np.float32)[:, :, None]
        accum = accum + col[None, None, :] * w_map
        weight_sum = weight_sum + w_map

    rgb = np.clip(np.round(accum / weight_sum), 0, 255).astype(np.uint8)
    alpha = np.full((sh, sw, 1), 255, dtype=np.uint8)
    small = Image.fromarray(np.concatenate([rgb, alpha], axis=-1), mode="RGBA")
    return small if (sw == w and sh == h) else small.resize((w, h), Image.Resampling.BILINEAR)


@dataclass(frozen=True, slots=True)
class SurfaceShader:
    """Configure a lightweight procedural surface overlay shader.

    Parameters
    ----------
    kind : str, default="grain"
        Shader type: ``"grain"``, ``"scanlines"``, ``"halftone"``, or ``"ascii_grid"``.
    intensity : float, default=0.22
        Effect opacity / contrast strength in ``[0.0, 1.0]``.
    color : str, default="#FFFFFF"
        Ink tint hex color for scanlines, halftone dots, or ASCII characters.
    scale : float, default=8.0
        Pattern spacing in pixels (``>= 2.0``).
    seed : int, default=42
        Deterministic PRNG seed for film grain / ASCII sampling.
    """

    kind: str = "grain"
    intensity: float = 0.22
    color: str = "#FFFFFF"
    scale: float = 8.0
    seed: int = 42

    def __post_init__(self) -> None:
        """Validate shader kind, intensity, color, and scale."""
        if self.kind not in {"grain", "scanlines", "halftone", "ascii_grid"}:
            raise ValueError(
                f"SurfaceShader kind must be 'grain', 'scanlines', 'halftone', or 'ascii_grid', "
                f"got {self.kind!r}."
            )
        if not 0.0 <= self.intensity <= 1.0:
            raise ValueError(f"SurfaceShader intensity must be in [0.0, 1.0], got {self.intensity}")
        if self.scale < 2.0:
            raise ValueError(f"SurfaceShader scale must be >= 2.0, got {self.scale}.")
        parse_hex_color(self.color)

    def to_dict(self) -> dict[str, Any]:
        """Serialize shader uniforms into a JSON-compatible dictionary."""
        return {
            "kind": self.kind,
            "intensity": self.intensity,
            "color": self.color,
            "scale": self.scale,
            "seed": self.seed,
        }


def render_surface_shader(width: int, height: int, shader: SurfaceShader) -> Image.Image:
    """Render a procedural transparent RGBA ``SurfaceShader`` overlay."""
    w = max(1, int(width))
    h = max(1, int(height))
    r, g, b, _ = parse_hex_color(shader.color)
    alpha_max = int(round(255.0 * shader.intensity))

    if shader.kind == "grain":
        rng = np.random.default_rng(shader.seed)
        noise = rng.integers(0, 256, size=(h, w), dtype=np.uint8)
        arr = np.zeros((h, w, 4), dtype=np.uint8)
        arr[:, :, 0] = noise
        arr[:, :, 1] = noise
        arr[:, :, 2] = noise
        arr[:, :, 3] = np.clip(
            np.round((noise.astype(np.float32) / 255.0) * alpha_max), 0, 255
        ).astype(np.uint8)
        return Image.fromarray(arr, mode="RGBA")

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    step = max(2, round(shader.scale))
    ink = (r, g, b, alpha_max)

    if shader.kind == "scanlines":
        for y in range(0, h, step):
            draw.line([(0, y), (w, y)], fill=ink, width=max(1, step // 3))
    elif shader.kind == "halftone":
        rad = max(1, round(step * 0.25))
        for row_idx, y in enumerate(range(step // 2, h + step, step)):
            x_off = (step // 2) if (row_idx % 2 == 1) else 0
            for x in range(x_off, w + step, step):
                draw.ellipse([x - rad, y - rad, x + rad, y + rad], fill=ink)
    elif shader.kind == "ascii_grid":
        glyphs = ".:+-=*#"
        font = FontRegistry.get_pil_font("mono", FontStyle.REGULAR, max(8, step))
        rng = np.random.default_rng(shader.seed)
        cell = max(10, round(step * 1.4))
        for y in range(0, h, cell):
            for x in range(0, w, cell):
                ch = glyphs[int(rng.integers(0, len(glyphs)))]
                draw.text((x, y), ch, font=font, fill=ink)
    return img


def jitter_polyline(
    points: Sequence[tuple[float, float]],
    *,
    jitter: float = 0.4,
    step: float = 14.0,
    seed: int = 42,
) -> list[tuple[float, float]]:
    """Subdivide ``points`` and apply deterministic hand-drawn perpendicular wobble.

    Parameters
    ----------
    points : Sequence[tuple[float, float]]
        Input polyline vertices.
    jitter : float, default=0.4
        Wobble amplitude factor (``0.0`` = straight, ``0.4`` = Rubberhose/Doodle sketch).
    step : float, default=14.0
        Subdivision segment length in pixels.
    seed : int, default=42
        Deterministic PRNG seed.

    Returns
    -------
    list[tuple[float, float]]
        Jittered polyline coordinates.
    """
    if len(points) < 2 or jitter <= 0.0:
        return list(points)
    rng = np.random.default_rng(seed)
    amp = float(jitter) * 6.0
    out: list[tuple[float, float]] = [points[0]]
    for i in range(len(points) - 1):
        x0, y0 = points[i]
        x1, y1 = points[i + 1]
        dx = x1 - x0
        dy = y1 - y0
        length = math.hypot(dx, dy)
        if length < 1e-4:
            continue
        nx, ny = -dy / length, dx / length
        n_sub = max(1, int(math.ceil(length / max(4.0, step))))
        for k in range(1, n_sub + 1):
            t = k / float(n_sub)
            px = x0 + dx * t
            py = y0 + dy * t
            if k < n_sub:
                disp = float(rng.uniform(-amp, amp))
                px += nx * disp
                py += ny * disp
            out.append((px, py))
    return out


def _build_frame_image(
    source: Image.Image | NDArray[np.uint8] | Path | str,
    width: int,
    height: int,
    *,
    fit: str = "cover",
    clip_shape: str = "rounded",
    corner_radius: float = 16.0,
    scrim: str | None = None,
    scrim_color: str = "#0F172A",
    scrim_opacity: float = 0.72,
    focal_point: tuple[float, float] = (0.5, 0.5),
) -> Image.Image:
    """Build an aspect-ratio-safe clipped ``ImageFrame`` with optional contrast scrim."""
    raw = _load_source_image(source)
    fitted = _fit_image(raw, width, height, fit, focal_point=focal_point)

    if scrim in {"bottom", "full"}:
        sr, sg, sb, _ = parse_hex_color(scrim_color)
        overlay = np.zeros((height, width, 4), dtype=np.uint8)
        overlay[:, :, 0] = sr
        overlay[:, :, 1] = sg
        overlay[:, :, 2] = sb
        if scrim == "full":
            overlay[:, :, 3] = int(round(255.0 * max(0.0, min(1.0, scrim_opacity))))
        else:
            ys = np.linspace(0.0, 1.0, num=height, dtype=np.float32)
            ramp = np.clip((ys - 0.28) / 0.62, 0.0, 1.0) ** 1.15
            alpha_col = np.clip(np.round(ramp * 255.0 * scrim_opacity), 0, 255).astype(np.uint8)
            overlay[:, :, 3] = alpha_col[:, None]
        fitted.alpha_composite(Image.fromarray(overlay, mode="RGBA"))

    mask = Image.new("L", (width, height), 0)
    mdraw = ImageDraw.Draw(mask)
    if clip_shape == "circle":
        side = min(width, height)
        x0, y0 = (width - side) // 2, (height - side) // 2
        mdraw.ellipse([(x0, y0), (x0 + side - 1, y0 + side - 1)], fill=255)
    elif clip_shape == "pill":
        mdraw.rounded_rectangle(
            [(0, 0), (width - 1, height - 1)], radius=min(width, height) / 2.0, fill=255
        )
    elif clip_shape == "hexagon":
        cx, cy = width / 2.0, height / 2.0
        rx, ry = width / 2.0, height / 2.0
        pts = [
            (
                cx + rx * math.cos(math.radians(60 * k - 30)),
                cy + ry * math.sin(math.radians(60 * k - 30)),
            )
            for k in range(6)
        ]
        mdraw.polygon(pts, fill=255)
    elif clip_shape == "diamond":
        pts = [
            (width / 2.0, 0.0),
            (float(width - 1), height / 2.0),
            (width / 2.0, float(height - 1)),
            (0.0, height / 2.0),
        ]
        mdraw.polygon(pts, fill=255)
    else:
        rad = min(corner_radius, width / 2.0, height / 2.0)
        mdraw.rounded_rectangle([(0, 0), (width - 1, height - 1)], radius=rad, fill=255)

    existing_a = np.array(fitted.getchannel("A"), dtype=np.float32)
    mask_a = np.array(mask, dtype=np.float32) / 255.0
    fitted.putalpha(
        Image.fromarray(np.clip(np.round(existing_a * mask_a), 0, 255).astype(np.uint8))
    )
    return fitted


def _sticker_polygon(kind: str, x: float, y: float, size: float) -> list[tuple[float, float]]:
    """Generate normalized polygon vertices for built-in vector stickers."""
    cx, cy = x + size / 2.0, y + size / 2.0
    r = size / 2.0
    if kind == "star":
        pts: list[tuple[float, float]] = []
        for i in range(10):
            rad = r if i % 2 == 0 else r * 0.45
            ang = math.radians(i * 36.0 - 90.0)
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        return pts
    if kind == "sparkle":
        pts = []
        for i in range(8):
            rad = r if i % 2 == 0 else r * 0.28
            ang = math.radians(i * 45.0 - 90.0)
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        return pts
    if kind == "bolt":
        return [
            (x + size * 0.58, y + size * 0.05),
            (x + size * 0.22, y + size * 0.54),
            (x + size * 0.48, y + size * 0.54),
            (x + size * 0.38, y + size * 0.95),
            (x + size * 0.78, y + size * 0.44),
            (x + size * 0.52, y + size * 0.44),
        ]
    if kind == "seal":
        pts = []
        for i in range(24):
            rad = r if i % 2 == 0 else r * 0.86
            ang = math.radians(i * 15.0)
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        return pts
    # Default: diamond badge
    return [(cx, y), (x + size, cy), (cx, y + size), (x, cy)]


def add_image_frame(
    canvas: Canvas,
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
    """Mount an aspect-ratio-safe clipped ``ImageFrame`` with optional WCAG contrast scrim."""
    w = max(1, round(width))
    h = max(1, round(height))
    framed = _build_frame_image(
        source,
        w,
        h,
        fit=fit,
        clip_shape=clip_shape,
        corner_radius=corner_radius,
        scrim=scrim,
        scrim_color=scrim_color,
        scrim_opacity=scrim_opacity,
        focal_point=focal_point,
    )
    return canvas.add_image(
        framed,
        x=x,
        y=y,
        width=float(w),
        height=float(h),
        fit="fill",
        shadow=shadow,
        id=id if id is not None else f"frame_{uuid4().hex[:8]}",
    )


def add_sticker(
    canvas: Canvas,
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
    """Add a recolorable vector sticker/stamp with optional white die-cut outline and shadow."""
    pts = _sticker_polygon(kind, x, y, size)
    vp = VectorPath.from_polygon(pts, closed=True)
    style = LayerStyle(
        drop_shadow=shadow
        or DropShadow(offset_x=0.0, offset_y=6.0, blur_radius=12.0, opacity=0.35),
        stroke_outline=(
            StrokeOutline(width=die_cut_width, color=die_cut_color, opacity=1.0)
            if die_cut
            else None
        ),
    )
    layer = canvas.add_vector_path(
        vp,
        closed=True,
        fill=fill,
        stroke=stroke,
        stroke_width=stroke_width,
        id=id if id is not None else f"sticker_{uuid4().hex[:8]}",
    )
    layer.layer_style = style
    return layer


def add_surface_shader(
    canvas: Canvas,
    shader: SurfaceShader,
    *,
    opacity: float = 1.0,
    blend_mode: BlendMode | str = BlendMode.NORMAL,
    id: str | None = None,
) -> ImageLayer:
    """Add a full-canvas procedural ``SurfaceShader`` overlay (grain/scanlines/halftone/ASCII)."""
    img = render_surface_shader(canvas.width, canvas.height, shader)
    return canvas.add_image(
        img,
        x=0.0,
        y=0.0,
        width=float(canvas.width),
        height=float(canvas.height),
        fit="fill",
        opacity=opacity,
        blend_mode=blend_mode,
        id=id if id is not None else f"shader_{shader.kind}_{uuid4().hex[:6]}",
    )


def add_pill(
    canvas: Canvas,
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
    """Create a self-centering pill badge widget with automatic container sizing."""
    base_id = id if id is not None else f"pill_{uuid4().hex[:8]}"
    exact_text_w = FontRegistry.measure_pil_text_width(
        text, family=font_family, style=font_style, font_size=float(font_size)
    )
    lbl = canvas.add_text(
        text,
        x=x + padding_x,
        y=y + padding_y,
        font_family=font_family,
        font_style=font_style,
        font_size=font_size,
        color=text_color,
        id=f"{base_id}_text",
    )
    lbl.width = max(lbl.width, float(math.ceil(exact_text_w)))
    safety_x = max(8.0, float(font_size) * 0.4)
    pill_w = lbl.width + 2.0 * padding_x + safety_x
    pill_h = lbl.height + 2.0 * padding_y
    bg = canvas.add_shape(
        "rect",
        x=x,
        y=y,
        width=pill_w,
        height=pill_h,
        fill=bg_color,
        stroke=border_color,
        stroke_width=1.5 if border_color else 0.0,
        corner_radius=pill_h / 2.0,
        z_index=max(0, lbl.z_index - 1),
        id=f"{base_id}_bg",
    )
    # Re-center label dead-center inside pill background.
    lbl.x = bg.x + (bg.width - lbl.width) / 2.0
    lbl.y = bg.y + (bg.height - lbl.height) / 2.0
    lbl.z_index = bg.z_index + 1
    return canvas.group_layers([bg.id, lbl.id], id=base_id)


def add_cta_button(
    canvas: Canvas,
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
    """Create a self-centering CTA button widget with automatic text centering."""
    base_id = id if id is not None else f"cta_{uuid4().hex[:8]}"
    txt = canvas.add_text(
        label,
        x=x + padding_x,
        y=y + padding_y,
        font_family="sans",
        font_style=FontStyle.BOLD,
        font_size=font_size,
        color=text_color,
        id=f"{base_id}_label",
    )
    btn_w = txt.width + 2.0 * padding_x
    btn_h = txt.height + 2.0 * padding_y
    bg = canvas.add_shape(
        "rect",
        x=x,
        y=y,
        width=btn_w,
        height=btn_h,
        fill=bg_color,
        corner_radius=corner_radius,
        shadow=shadow or DropShadow(offset_x=0.0, offset_y=8.0, blur_radius=18.0, opacity=0.3),
        z_index=max(0, txt.z_index - 1),
        id=f"{base_id}_bg",
    )
    txt.x = bg.x + (bg.width - txt.width) / 2.0
    txt.y = bg.y + (bg.height - txt.height) / 2.0
    txt.z_index = bg.z_index + 1
    return canvas.group_layers([bg.id, txt.id], id=base_id)


def add_header_block(
    canvas: Canvas,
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
    """Create a stacked eyebrow + headline + subtitle header group."""
    base_id = id if id is not None else f"header_{uuid4().hex[:8]}"
    children: list[str] = []
    cursor_y = y

    if eyebrow:
        eb = canvas.add_text(
            eyebrow,
            x=x,
            y=cursor_y,
            font_family="mono",
            font_style=FontStyle.BOLD,
            font_size=16,
            color=eyebrow_color,
            max_width=max_width,
            text_align=align,
            id=f"{base_id}_eyebrow",
        )
        children.append(eb.id)
        cursor_y = eb.bounds.bottom + 14.0

    ttl = canvas.add_text(
        title,
        x=x,
        y=cursor_y,
        font_family="sans",
        font_style=FontStyle.BOLD,
        font_size=title_size,
        color=title_color,
        max_width=max_width,
        line_height=1.18,
        text_align=align,
        id=f"{base_id}_title",
    )
    children.append(ttl.id)
    cursor_y = ttl.bounds.bottom + 16.0

    if subtitle:
        sub = canvas.add_text(
            subtitle,
            x=x,
            y=cursor_y,
            font_family="sans",
            font_style=FontStyle.REGULAR,
            font_size=subtitle_size,
            color=subtitle_color,
            max_width=max_width,
            line_height=1.35,
            text_align=align,
            id=f"{base_id}_subtitle",
        )
        children.append(sub.id)

    return canvas.group_layers(children, id=base_id)


def add_kpi_card(
    canvas: Canvas,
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
    """Create a structured KPI metric card widget with automatic internal spacing."""
    base_id = id if id is not None else f"kpi_{uuid4().hex[:8]}"
    pad = 20.0
    card = canvas.add_shape(
        "rect",
        x=x,
        y=y,
        width=width,
        height=height,
        fill=bg_color,
        stroke=border_color,
        stroke_width=1.5,
        corner_radius=corner_radius,
        id=f"{base_id}_bg",
    )
    lbl = canvas.add_text(
        label,
        x=x + pad,
        y=y + pad,
        font_family="mono",
        font_style=FontStyle.MEDIUM,
        font_size=15,
        color=label_color,
        max_width=width - 2.0 * pad,
        id=f"{base_id}_label",
    )
    val = canvas.add_text(
        value,
        x=x + pad,
        y=lbl.bounds.bottom + 10.0,
        font_family="sans",
        font_style=FontStyle.BOLD,
        font_size=40,
        color=value_color,
        max_width=width - 2.0 * pad,
        id=f"{base_id}_value",
    )
    ids = [card.id, lbl.id, val.id]
    if delta:
        d_txt = canvas.add_text(
            delta,
            x=x + pad,
            y=val.bounds.bottom + 8.0,
            font_family="mono",
            font_style=FontStyle.BOLD,
            font_size=15,
            color=delta_color,
            max_width=width - 2.0 * pad,
            id=f"{base_id}_delta",
        )
        ids.append(d_txt.id)
    return canvas.group_layers(ids, id=base_id)


def vstack(
    canvas: Canvas,
    layer_ids: Sequence[str],
    *,
    x: float | None = None,
    y: float | None = None,
    gap: float = 16.0,
    align: str = "left",
) -> list[str]:
    """Arrange ``layer_ids`` vertically with uniform ``gap`` and cross-axis ``align``."""
    if not layer_ids:
        return []
    layers = [canvas.get_layer(lid) for lid in layer_ids]
    anchor_x = x if x is not None else layers[0].bounds.left
    cursor_y = y if y is not None else layers[0].bounds.top
    max_w = max(layer.bounds.width for layer in layers)
    for layer in layers:
        b = layer.bounds
        if align == "center":
            nx = anchor_x + (max_w - b.width) / 2.0
        elif align == "right":
            nx = anchor_x + (max_w - b.width)
        else:
            nx = anchor_x
        canvas.update_layer(layer.id, x=layer.x + (nx - b.left), y=layer.y + (cursor_y - b.top))
        cursor_y += b.height + gap
    return list(layer_ids)


def hstack(
    canvas: Canvas,
    layer_ids: Sequence[str],
    *,
    x: float | None = None,
    y: float | None = None,
    gap: float = 16.0,
    align: str = "top",
) -> list[str]:
    """Arrange ``layer_ids`` horizontally with uniform ``gap`` and cross-axis ``align``."""
    if not layer_ids:
        return []
    layers = [canvas.get_layer(lid) for lid in layer_ids]
    cursor_x = x if x is not None else layers[0].bounds.left
    anchor_y = y if y is not None else layers[0].bounds.top
    max_h = max(layer.bounds.height for layer in layers)
    for layer in layers:
        b = layer.bounds
        if align == "center":
            ny = anchor_y + (max_h - b.height) / 2.0
        elif align == "bottom":
            ny = anchor_y + (max_h - b.height)
        else:
            ny = anchor_y
        canvas.update_layer(layer.id, x=layer.x + (cursor_x - b.left), y=layer.y + (ny - b.top))
        cursor_x += b.width + gap
    return list(layer_ids)


def grid_layout(
    canvas: Canvas,
    layer_ids: Sequence[str],
    *,
    columns: int = 2,
    x: float = 0.0,
    y: float = 0.0,
    gap_x: float = 16.0,
    gap_y: float = 16.0,
) -> list[str]:
    """Arrange ``layer_ids`` in a deterministic row-major grid of ``columns`` columns."""
    if not layer_ids:
        return []
    cols = max(1, int(columns))
    layers = [canvas.get_layer(lid) for lid in layer_ids]
    col_w = max(layer.bounds.width for layer in layers)
    row_h = max(layer.bounds.height for layer in layers)
    for idx, layer in enumerate(layers):
        r = idx // cols
        c = idx % cols
        b = layer.bounds
        nx = x + c * (col_w + gap_x)
        ny = y + r * (row_h + gap_y)
        canvas.update_layer(layer.id, x=layer.x + (nx - b.left), y=layer.y + (ny - b.top))
    return list(layer_ids)


__all__ = [
    "MeshGradient",
    "SurfaceShader",
    "add_cta_button",
    "add_header_block",
    "add_image_frame",
    "add_kpi_card",
    "add_pill",
    "add_sticker",
    "add_surface_shader",
    "grid_layout",
    "hstack",
    "jitter_polyline",
    "render_mesh_gradient",
    "render_surface_shader",
    "vstack",
]
