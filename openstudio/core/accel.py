"""Accelerated pixel-compositing and geometry kernels with automatic Rust/NumPy dispatch."""

from __future__ import annotations

import importlib
from collections.abc import Sequence
from typing import Any

import numpy as np
from numpy.typing import NDArray

_NATIVE_MOD: Any | None = None
try:
    _NATIVE_MOD = importlib.import_module("openstudio._native")
except Exception:  # noqa: BLE001
    _NATIVE_MOD = None

ALL_BLEND_MODES: frozenset[str] = frozenset(
    {
        "normal",
        "multiply",
        "screen",
        "overlay",
        "soft_light",
        "hard_light",
        "difference",
        "darken",
        "color_burn",
        "lighten",
        "color_dodge",
        "vivid_light",
        "exclusion",
        "hue",
        "saturation",
        "color",
        "luminosity",
    }
)


def accel_backend() -> str:
    """Return the active pixel/geometry acceleration backend (``"rust"`` or ``"numpy"``)."""
    return "rust" if _NATIVE_MOD is not None else "numpy"


def _rgb_to_hsl_vec(
    rgb: NDArray[np.float32],
) -> tuple[NDArray[np.float32], NDArray[np.float32], NDArray[np.float32]]:
    """Vectorized RGB ``(H, W, 3)`` in ``[0, 1]`` to ``(H, S, L)`` channels."""
    r = rgb[:, :, 0]
    g = rgb[:, :, 1]
    b = rgb[:, :, 2]
    max_c = np.maximum(np.maximum(r, g), b)
    min_c = np.minimum(np.minimum(r, g), b)
    luma = 0.5 * (max_c + min_c)
    d = max_c - min_c
    safe_d = np.where(d > 1e-6, d, 1.0)

    denom_hi = np.maximum(2.0 - max_c - min_c, 1e-6)
    denom_lo = np.maximum(max_c + min_c, 1e-6)
    sat = np.where(d > 1e-6, np.where(luma > 0.5, d / denom_hi, d / denom_lo), 0.0)

    h_r = ((g - b) / safe_d + np.where(g < b, 6.0, 0.0)) / 6.0
    h_g = ((b - r) / safe_d + 2.0) / 6.0
    h_b = ((r - g) / safe_d + 4.0) / 6.0
    hue = np.where(
        d <= 1e-6,
        0.0,
        np.where(
            np.abs(max_c - r) < 1e-6,
            h_r,
            np.where(np.abs(max_c - g) < 1e-6, h_g, h_b),
        ),
    )
    return (
        np.mod(hue, 1.0).astype(np.float32),
        np.clip(sat, 0.0, 1.0).astype(np.float32),
        np.clip(luma, 0.0, 1.0).astype(np.float32),
    )


def _hsl_to_rgb_vec(
    hue: NDArray[np.float32],
    sat: NDArray[np.float32],
    luma: NDArray[np.float32],
) -> NDArray[np.float32]:
    """Vectorized ``(H, S, L)`` in ``[0, 1]`` to RGB ``(H, W, 3)``."""
    q = np.where(luma < 0.5, luma * (1.0 + sat), luma + sat - luma * sat)
    p = 2.0 * luma - q

    def _ch(offset: float) -> NDArray[np.float32]:
        t = np.mod(hue + offset, 1.0)
        return np.where(
            t < 1.0 / 6.0,
            p + (q - p) * 6.0 * t,
            np.where(
                t < 0.5,
                q,
                np.where(t < 2.0 / 3.0, p + (q - p) * (2.0 / 3.0 - t) * 6.0, p),
            ),
        ).astype(np.float32)

    r = np.where(sat < 1e-6, luma, _ch(1.0 / 3.0))
    g = np.where(sat < 1e-6, luma, _ch(0.0))
    b = np.where(sat < 1e-6, luma, _ch(-1.0 / 3.0))
    return np.stack([r, g, b], axis=-1).astype(np.float32)


def _blend_buffers_numpy(
    base_rgba: NDArray[np.uint8],
    top_rgba: NDArray[np.uint8],
    mode: str,
    opacity: float = 1.0,
) -> NDArray[np.uint8]:
    """Pure-NumPy implementation of ``blend_buffers`` supporting all 16 Photoshop blend modes."""
    key = mode.strip().lower()
    if key not in ALL_BLEND_MODES:
        raise ValueError(f"Unsupported blend mode: {mode!r}.")

    dst = base_rgba.astype(np.float32) / 255.0
    src = top_rgba.astype(np.float32) / 255.0
    dst_rgb = dst[:, :, :3]
    dst_a = dst[:, :, 3:4]
    src_rgb = src[:, :, :3]
    src_a = src[:, :, 3:4] * float(max(0.0, min(1.0, opacity)))

    if key == "normal":
        blended = src_rgb
    elif key == "multiply":
        blended = dst_rgb * src_rgb
    elif key == "screen":
        blended = 1.0 - (1.0 - dst_rgb) * (1.0 - src_rgb)
    elif key == "overlay":
        blended = np.where(
            dst_rgb < 0.5,
            2.0 * dst_rgb * src_rgb,
            1.0 - 2.0 * (1.0 - dst_rgb) * (1.0 - src_rgb),
        )
    elif key == "soft_light":
        blended = np.where(
            src_rgb <= 0.5,
            dst_rgb - (1.0 - 2.0 * src_rgb) * dst_rgb * (1.0 - dst_rgb),
            dst_rgb + (2.0 * src_rgb - 1.0) * (np.sqrt(np.clip(dst_rgb, 0.0, 1.0)) - dst_rgb),
        )
    elif key == "hard_light":
        blended = np.where(
            src_rgb < 0.5,
            2.0 * dst_rgb * src_rgb,
            1.0 - 2.0 * (1.0 - dst_rgb) * (1.0 - src_rgb),
        )
    elif key == "difference":
        blended = np.abs(dst_rgb - src_rgb)
    elif key == "darken":
        blended = np.minimum(dst_rgb, src_rgb)
    elif key == "lighten":
        blended = np.maximum(dst_rgb, src_rgb)
    elif key == "color_burn":
        blended = np.where(
            src_rgb <= 1e-6,
            0.0,
            np.clip(1.0 - (1.0 - dst_rgb) / np.maximum(src_rgb, 1e-6), 0.0, 1.0),
        )
    elif key == "color_dodge":
        blended = np.where(
            src_rgb >= 1.0 - 1e-6,
            1.0,
            np.clip(dst_rgb / np.maximum(1.0 - src_rgb, 1e-6), 0.0, 1.0),
        )
    elif key == "vivid_light":
        s_lo = np.maximum(2.0 * src_rgb, 1e-6)
        s_hi = np.maximum(1.0 - 2.0 * (src_rgb - 0.5), 1e-6)
        burn = np.where(src_rgb <= 1e-6, 0.0, np.clip(1.0 - (1.0 - dst_rgb) / s_lo, 0.0, 1.0))
        dodge = np.where(src_rgb >= 1.0 - 1e-6, 1.0, np.clip(dst_rgb / s_hi, 0.0, 1.0))
        blended = np.where(src_rgb <= 0.5, burn, dodge)
    elif key == "exclusion":
        blended = dst_rgb + src_rgb - 2.0 * dst_rgb * src_rgb
    else:
        dh, ds, dl = _rgb_to_hsl_vec(dst_rgb)
        sh, ss, sl = _rgb_to_hsl_vec(src_rgb)
        if key == "hue":
            blended = _hsl_to_rgb_vec(sh, ds, dl)
        elif key == "saturation":
            blended = _hsl_to_rgb_vec(dh, ss, dl)
        elif key == "color":
            blended = _hsl_to_rgb_vec(sh, ss, dl)
        else:
            blended = _hsl_to_rgb_vec(dh, ds, sl)

    out_a = src_a + dst_a * (1.0 - src_a)
    mixed_src = (1.0 - dst_a) * src_rgb + dst_a * blended
    safe_a = np.where(out_a > 1e-6, out_a, 1.0)
    out_rgb = np.where(
        out_a > 1e-6,
        (src_a * mixed_src + dst_a * (1.0 - src_a) * dst_rgb) / safe_a,
        0.0,
    )

    out = np.empty_like(base_rgba)
    out[:, :, :3] = np.clip(np.round(out_rgb * 255.0), 0, 255).astype(np.uint8)
    out[:, :, 3:4] = np.clip(np.round(out_a * 255.0), 0, 255).astype(np.uint8)
    return out


def blend_buffers(
    base_rgba: NDArray[np.uint8],
    top_rgba: NDArray[np.uint8],
    mode: str,
    opacity: float = 1.0,
) -> NDArray[np.uint8]:
    """Composite ``top_rgba`` onto ``base_rgba`` using Rust native code or NumPy fallback."""
    if _NATIVE_MOD is not None:
        res: NDArray[np.uint8] = _NATIVE_MOD.blend_buffers(
            np.ascontiguousarray(base_rgba, dtype=np.uint8),
            np.ascontiguousarray(top_rgba, dtype=np.uint8),
            str(mode).strip().lower(),
            float(opacity),
        )
        return res
    return _blend_buffers_numpy(base_rgba, top_rgba, mode, opacity=opacity)


def _apply_tone_lut_numpy(
    rgba: NDArray[np.uint8],
    lut_r: NDArray[np.uint8],
    lut_g: NDArray[np.uint8],
    lut_b: NDArray[np.uint8],
) -> NDArray[np.uint8]:
    """Pure-NumPy 256-entry RGB tone curve lookup."""
    out = rgba.copy()
    out[:, :, 0] = lut_r[rgba[:, :, 0]]
    out[:, :, 1] = lut_g[rgba[:, :, 1]]
    out[:, :, 2] = lut_b[rgba[:, :, 2]]
    return out


def apply_tone_lut(
    rgba: NDArray[np.uint8],
    lut_r: NDArray[np.uint8],
    lut_g: NDArray[np.uint8],
    lut_b: NDArray[np.uint8],
) -> NDArray[np.uint8]:
    """Apply 256-entry RGB tone lookup tables to an ``(H, W, 4)`` RGBA array."""
    if _NATIVE_MOD is not None:
        res: NDArray[np.uint8] = _NATIVE_MOD.apply_tone_lut(
            np.ascontiguousarray(rgba, dtype=np.uint8),
            np.ascontiguousarray(lut_r, dtype=np.uint8),
            np.ascontiguousarray(lut_g, dtype=np.uint8),
            np.ascontiguousarray(lut_b, dtype=np.uint8),
        )
        return res
    return _apply_tone_lut_numpy(rgba, lut_r, lut_g, lut_b)


def _box_blur_rgba_numpy(rgba: NDArray[np.uint8], radius: int) -> NDArray[np.uint8]:
    """Pure-NumPy separable linear-time cumulative-sum box blur on ``(H, W, 4)`` RGBA."""
    r = max(0, int(radius))
    if r == 0 or rgba.shape[0] == 0 or rgba.shape[1] == 0:
        return rgba.copy()
    win = float(2 * r + 1)

    # Horizontal pass using edge padding + prefix sums (O(H*W))
    padded_x = np.pad(rgba.astype(np.float32), ((0, 0), (r, r), (0, 0)), mode="edge")
    cs_x = np.concatenate(
        [np.zeros((rgba.shape[0], 1, 4), dtype=np.float32), np.cumsum(padded_x, axis=1)],
        axis=1,
    )
    horiz = (cs_x[:, 2 * r + 1 :, :] - cs_x[:, : -(2 * r + 1), :]) / win

    # Vertical pass
    padded_y = np.pad(horiz, ((r, r), (0, 0), (0, 0)), mode="edge")
    cs_y = np.concatenate(
        [np.zeros((1, rgba.shape[1], 4), dtype=np.float32), np.cumsum(padded_y, axis=0)],
        axis=0,
    )
    vert = (cs_y[2 * r + 1 :, :, :] - cs_y[: -(2 * r + 1), :, :]) / win
    out: NDArray[np.uint8] = np.clip(np.round(vert), 0, 255).astype(np.uint8)
    return out


def box_blur_rgba(rgba: NDArray[np.uint8], radius: int) -> NDArray[np.uint8]:
    """Apply a separable linear-time box blur of ``radius`` pixels to an RGBA buffer."""
    if _NATIVE_MOD is not None:
        res: NDArray[np.uint8] = _NATIVE_MOD.box_blur_rgba(
            np.ascontiguousarray(rgba, dtype=np.uint8),
            max(0, int(radius)),
        )
        return res
    return _box_blur_rgba_numpy(rgba, radius)


def _evaluate_bezier_cubic_numpy(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    segments: int = 32,
) -> list[tuple[float, float]]:
    """Pure-NumPy cubic Bezier evaluator returning ``segments + 1`` sample points."""
    n = max(1, int(segments))
    t = np.linspace(0.0, 1.0, num=n + 1, dtype=np.float64)
    mt = 1.0 - t
    w0 = mt * mt * mt
    w1 = 3.0 * mt * mt * t
    w2 = 3.0 * mt * t * t
    w3 = t * t * t
    xs = w0 * p0[0] + w1 * p1[0] + w2 * p2[0] + w3 * p3[0]
    ys = w0 * p0[1] + w1 * p1[1] + w2 * p2[1] + w3 * p3[1]
    return [(float(x), float(y)) for x, y in zip(xs, ys, strict=True)]


def evaluate_bezier_cubic(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    segments: int = 32,
) -> list[tuple[float, float]]:
    """Evaluate a cubic Bezier curve into ``segments + 1`` ``(x, y)`` coordinates."""
    if _NATIVE_MOD is not None:
        raw = _NATIVE_MOD.evaluate_bezier_cubic(p0, p1, p2, p3, max(1, int(segments)))
        return [(float(x), float(y)) for x, y in raw]
    return _evaluate_bezier_cubic_numpy(p0, p1, p2, p3, segments=segments)


def _polygon_area_and_bounds_numpy(
    points: Sequence[tuple[float, float]],
) -> tuple[float, float, float, float, float]:
    """Pure-NumPy shoelace area and ``(min_x, min_y, max_x, max_y)`` bounds."""
    if not points:
        return (0.0, 0.0, 0.0, 0.0, 0.0)
    arr = np.asarray(points, dtype=np.float64)
    xs = arr[:, 0]
    ys = arr[:, 1]
    area = 0.5 * abs(float(np.dot(xs, np.roll(ys, -1)) - np.dot(ys, np.roll(xs, -1))))
    return (area, float(np.min(xs)), float(np.min(ys)), float(np.max(xs)), float(np.max(ys)))


def polygon_area_and_bounds(
    points: Sequence[tuple[float, float]],
) -> tuple[float, float, float, float, float]:
    """Compute unsigned polygon area and ``(min_x, min_y, max_x, max_y)`` bounding box."""
    if _NATIVE_MOD is not None:
        area, min_x, min_y, max_x, max_y = _NATIVE_MOD.polygon_area_and_bounds(
            [(float(x), float(y)) for x, y in points]
        )
        return (float(area), float(min_x), float(min_y), float(max_x), float(max_y))
    return _polygon_area_and_bounds_numpy(points)


__all__ = [
    "ALL_BLEND_MODES",
    "accel_backend",
    "apply_tone_lut",
    "blend_buffers",
    "box_blur_rgba",
    "evaluate_bezier_cubic",
    "polygon_area_and_bounds",
]
