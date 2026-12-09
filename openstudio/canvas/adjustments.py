"""Non-destructive Photoshop-style tone curves, levels, HSL, and gradient map adjustments."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from openstudio.canvas.effects import parse_hex_color
from openstudio.core.accel import apply_tone_lut


def _monotone_cubic_lut(points: tuple[tuple[int, int], ...] | None) -> NDArray[np.uint8]:
    """Build a 256-entry uint8 LUT from control points via Fritsch-Carlson monotone cubic spline."""
    if not points or len(points) < 2:
        return np.arange(256, dtype=np.uint8)
    pts = sorted(
        ((max(0, min(255, int(x))), max(0, min(255, int(y)))) for x, y in points),
        key=lambda p: p[0],
    )
    # Deduplicate identical X coordinates keeping the last value.
    dedup: list[tuple[float, float]] = []
    for x, y in pts:
        if dedup and dedup[-1][0] == float(x):
            dedup[-1] = (float(x), float(y))
        else:
            dedup.append((float(x), float(y)))
    if len(dedup) < 2:
        return np.arange(256, dtype=np.uint8)

    xs = np.array([p[0] for p in dedup], dtype=np.float64)
    ys = np.array([p[1] for p in dedup], dtype=np.float64)
    n = len(xs)
    h = np.diff(xs)
    d = np.diff(ys) / np.maximum(h, 1e-6)

    m = np.zeros(n, dtype=np.float64)
    m[0] = d[0]
    m[-1] = d[-1]
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0.0:
            m[i] = 0.5 * (d[i - 1] + d[i])
        else:
            m[i] = 0.0

    # Enforce Fritsch-Carlson monotonicity to prevent overshoot.
    for i in range(n - 1):
        if abs(d[i]) < 1e-9:
            m[i] = 0.0
            m[i + 1] = 0.0
        else:
            a = m[i] / d[i]
            b = m[i + 1] / d[i]
            sq = a * a + b * b
            if sq > 9.0:
                tau = 3.0 / np.sqrt(sq)
                m[i] = tau * a * d[i]
                m[i + 1] = tau * b * d[i]

    grid = np.arange(256, dtype=np.float64)
    out = np.empty(256, dtype=np.float64)
    for k, xv in enumerate(grid):
        if xv <= xs[0]:
            out[k] = ys[0]
        elif xv >= xs[-1]:
            out[k] = ys[-1]
        else:
            idx = int(np.searchsorted(xs, xv) - 1)
            idx = max(0, min(n - 2, idx))
            dx = xs[idx + 1] - xs[idx]
            t = (xv - xs[idx]) / max(dx, 1e-6)
            t2 = t * t
            t3 = t2 * t
            h00 = 2.0 * t3 - 3.0 * t2 + 1.0
            h10 = t3 - 2.0 * t2 + t
            h01 = -2.0 * t3 + 3.0 * t2
            h11 = t3 - t2
            out[k] = h00 * ys[idx] + h10 * dx * m[idx] + h01 * ys[idx + 1] + h11 * dx * m[idx + 1]

    return np.clip(np.round(out), 0, 255).astype(np.uint8)


@dataclass(frozen=True, slots=True)
class CurvesAdjustment:
    """Non-destructive RGB and per-channel monotone cubic spline tone curves.

    Parameters
    ----------
    rgb_points : tuple[tuple[int, int], ...] or None, default=None
        Master RGB curve control points ``((in, out), ...)`` in ``0..255``.
    r_points : tuple[tuple[int, int], ...] or None, default=None
        Red channel curve control points in ``0..255``.
    g_points : tuple[tuple[int, int], ...] or None, default=None
        Green channel curve control points in ``0..255``.
    b_points : tuple[tuple[int, int], ...] or None, default=None
        Blue channel curve control points in ``0..255``.
    """

    rgb_points: tuple[tuple[int, int], ...] | None = None
    r_points: tuple[tuple[int, int], ...] | None = None
    g_points: tuple[tuple[int, int], ...] | None = None
    b_points: tuple[tuple[int, int], ...] | None = None

    def build_luts(self) -> tuple[NDArray[np.uint8], NDArray[np.uint8], NDArray[np.uint8]]:
        """Compile master and per-channel curves into three 256-entry ``uint8`` LUTs."""
        master = _monotone_cubic_lut(self.rgb_points)
        lut_r = _monotone_cubic_lut(self.r_points)[master]
        lut_g = _monotone_cubic_lut(self.g_points)[master]
        lut_b = _monotone_cubic_lut(self.b_points)[master]
        return lut_r, lut_g, lut_b

    def to_dict(self) -> dict[str, Any]:
        """Serialize curves control points into a JSON-compatible dictionary."""
        return {
            "type": "curves",
            "rgb_points": [list(p) for p in self.rgb_points] if self.rgb_points else None,
            "r_points": [list(p) for p in self.r_points] if self.r_points else None,
            "g_points": [list(p) for p in self.g_points] if self.g_points else None,
            "b_points": [list(p) for p in self.b_points] if self.b_points else None,
        }


@dataclass(frozen=True, slots=True)
class LevelsAdjustment:
    """Non-destructive black-point, midtone gamma, and white-point levels adjustment.

    Parameters
    ----------
    black_point : int, default=0
        Input black level in ``0..254`` mapped to ``0``.
    gamma : float, default=1.0
        Midtone gamma exponent (``> 0``; ``> 1.0`` brightens midtones, ``< 1.0`` darkens).
    white_point : int, default=255
        Input white level in ``1..255`` mapped to ``255``.
    """

    black_point: int = 0
    gamma: float = 1.0
    white_point: int = 255

    def __post_init__(self) -> None:
        """Validate levels bounds and gamma."""
        if not (0 <= self.black_point < self.white_point <= 255):
            raise ValueError(
                f"Require 0 <= black_point < white_point <= 255, "
                f"got ({self.black_point}, {self.white_point})."
            )
        if self.gamma <= 0.0:
            raise ValueError(f"gamma must be > 0.0, got {self.gamma}.")

    def build_lut(self) -> NDArray[np.uint8]:
        """Compile levels parameters into a 256-entry ``uint8`` LUT."""
        vals = np.arange(256, dtype=np.float64)
        span = float(self.white_point - self.black_point)
        norm = np.clip((vals - float(self.black_point)) / span, 0.0, 1.0)
        mapped = np.power(norm, 1.0 / float(self.gamma)) * 255.0
        return np.clip(np.round(mapped), 0, 255).astype(np.uint8)

    def to_dict(self) -> dict[str, Any]:
        """Serialize levels parameters into a JSON-compatible dictionary."""
        return {
            "type": "levels",
            "black_point": self.black_point,
            "gamma": self.gamma,
            "white_point": self.white_point,
        }


@dataclass(frozen=True, slots=True)
class HSLAdjustment:
    """Non-destructive Hue, Saturation, and Lightness color adjustment.

    Parameters
    ----------
    hue_shift_deg : float, default=0.0
        Hue rotation in degrees (``-180.0..180.0``).
    saturation : float, default=1.0
        Saturation multiplier (``0.0`` = grayscale, ``1.0`` = unchanged, ``> 1.0`` boosts).
    lightness : float, default=0.0
        Additive lightness offset in ``[-1.0, 1.0]``.
    """

    hue_shift_deg: float = 0.0
    saturation: float = 1.0
    lightness: float = 0.0

    def __post_init__(self) -> None:
        """Validate saturation and lightness ranges."""
        if self.saturation < 0.0:
            raise ValueError(f"saturation must be >= 0.0, got {self.saturation}.")
        if not -1.0 <= self.lightness <= 1.0:
            raise ValueError(f"lightness must be in [-1.0, 1.0], got {self.lightness}.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize HSL adjustment parameters into a JSON-compatible dictionary."""
        return {
            "type": "hsl",
            "hue_shift_deg": self.hue_shift_deg,
            "saturation": self.saturation,
            "lightness": self.lightness,
        }


@dataclass(frozen=True, slots=True)
class GradientMapAdjustment:
    """Non-destructive duotone / poster gradient-map luminance remapping.

    Parameters
    ----------
    shadow_color : str, default="#0F172A"
        Hex color mapped to pure shadows (luminance ``0.0``).
    highlight_color : str, default="#38BDF8"
        Hex color mapped to pure highlights (luminance ``1.0``).
    """

    shadow_color: str = "#0F172A"
    highlight_color: str = "#38BDF8"

    def __post_init__(self) -> None:
        """Validate hex colors."""
        parse_hex_color(self.shadow_color)
        parse_hex_color(self.highlight_color)

    def to_dict(self) -> dict[str, Any]:
        """Serialize gradient map parameters into a JSON-compatible dictionary."""
        return {
            "type": "gradient_map",
            "shadow_color": self.shadow_color,
            "highlight_color": self.highlight_color,
        }


AdjustmentSpec = CurvesAdjustment | LevelsAdjustment | HSLAdjustment | GradientMapAdjustment


def _apply_hsl_numpy(rgba: NDArray[np.uint8], spec: HSLAdjustment) -> NDArray[np.uint8]:
    """Apply vectorized RGB->HSL->RGB shift while preserving alpha."""
    rgb = rgba[:, :, :3].astype(np.float32) / 255.0
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    lum = 0.5 * (cmax + cmin)
    sat = np.where(delta > 1e-6, delta / np.maximum(1.0 - np.abs(2.0 * lum - 1.0), 1e-6), 0.0)

    hue = np.zeros_like(lum)
    mask_r = (delta > 1e-6) & (cmax == r)
    mask_g = (delta > 1e-6) & (cmax == g) & (~mask_r)
    mask_b = (delta > 1e-6) & (~mask_r) & (~mask_g)
    hue[mask_r] = np.mod((g[mask_r] - b[mask_r]) / delta[mask_r], 6.0) / 6.0
    hue[mask_g] = ((b[mask_g] - r[mask_g]) / delta[mask_g] + 2.0) / 6.0
    hue[mask_b] = ((r[mask_b] - g[mask_b]) / delta[mask_b] + 4.0) / 6.0

    hue = np.mod(hue + float(spec.hue_shift_deg) / 360.0, 1.0)
    sat = np.clip(sat * float(spec.saturation), 0.0, 1.0)
    lum = np.clip(lum + float(spec.lightness), 0.0, 1.0)

    c = (1.0 - np.abs(2.0 * lum - 1.0)) * sat
    x = c * (1.0 - np.abs(np.mod(hue * 6.0, 2.0) - 1.0))
    m = lum - 0.5 * c
    sector = np.floor(hue * 6.0).astype(np.int32) % 6

    out_r = np.choose(sector, [c, x, 0.0, 0.0, x, c]) + m
    out_g = np.choose(sector, [x, c, c, x, 0.0, 0.0]) + m
    out_b = np.choose(sector, [0.0, 0.0, x, c, c, x]) + m

    out = rgba.copy()
    out[:, :, 0] = np.clip(np.round(out_r * 255.0), 0, 255).astype(np.uint8)
    out[:, :, 1] = np.clip(np.round(out_g * 255.0), 0, 255).astype(np.uint8)
    out[:, :, 2] = np.clip(np.round(out_b * 255.0), 0, 255).astype(np.uint8)
    return out


def apply_adjustment_spec(
    rgba: NDArray[np.uint8],
    spec: AdjustmentSpec,
    *,
    opacity: float = 1.0,
) -> NDArray[np.uint8]:
    """Apply a non-destructive ``AdjustmentSpec`` to an ``(H, W, 4)`` RGBA array.

    Parameters
    ----------
    rgba : NDArray[np.uint8]
        Input ``(H, W, 4)`` RGBA uint8 image buffer.
    spec : AdjustmentSpec
        Adjustment operation (curves, levels, HSL, or gradient map).
    opacity : float, default=1.0
        Blend strength in ``[0.0, 1.0]`` mixing adjusted output with original pixels.

    Returns
    -------
    NDArray[np.uint8]
        Adjusted ``(H, W, 4)`` RGBA uint8 image buffer.
    """
    op = max(0.0, min(1.0, float(opacity)))
    if op <= 0.0:
        return rgba.copy()

    if isinstance(spec, CurvesAdjustment):
        lut_r, lut_g, lut_b = spec.build_luts()
        adjusted = apply_tone_lut(rgba, lut_r, lut_g, lut_b)
    elif isinstance(spec, LevelsAdjustment):
        lut = spec.build_lut()
        adjusted = apply_tone_lut(rgba, lut, lut, lut)
    elif isinstance(spec, HSLAdjustment):
        adjusted = _apply_hsl_numpy(rgba, spec)
    else:
        c0 = np.array(parse_hex_color(spec.shadow_color)[:3], dtype=np.float32)
        c1 = np.array(parse_hex_color(spec.highlight_color)[:3], dtype=np.float32)
        lum = (
            0.2126 * rgba[:, :, 0].astype(np.float32)
            + 0.7152 * rgba[:, :, 1].astype(np.float32)
            + 0.0722 * rgba[:, :, 2].astype(np.float32)
        ) / 255.0
        mapped = c0[None, None, :] * (1.0 - lum[:, :, None]) + c1[None, None, :] * lum[:, :, None]
        adjusted = rgba.copy()
        adjusted[:, :, :3] = np.clip(np.round(mapped), 0, 255).astype(np.uint8)

    if op >= 1.0:
        return adjusted
    mixed = (
        rgba[:, :, :3].astype(np.float32) * (1.0 - op) + adjusted[:, :, :3].astype(np.float32) * op
    )
    out = rgba.copy()
    out[:, :, :3] = np.clip(np.round(mixed), 0, 255).astype(np.uint8)
    return out


__all__ = [
    "AdjustmentSpec",
    "CurvesAdjustment",
    "GradientMapAdjustment",
    "HSLAdjustment",
    "LevelsAdjustment",
    "apply_adjustment_spec",
]
