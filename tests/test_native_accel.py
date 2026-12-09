"""Tests for the Phase 23 Rust/NumPy native accelerator kernels and parity guarantees."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import openstudio
from openstudio.core.accel import (
    ALL_BLEND_MODES,
    _apply_tone_lut_numpy,
    _blend_buffers_numpy,
    _box_blur_rgba_numpy,
    _evaluate_bezier_cubic_numpy,
    _polygon_area_and_bounds_numpy,
    accel_backend,
    apply_tone_lut,
    blend_buffers,
    box_blur_rgba,
    evaluate_bezier_cubic,
    polygon_area_and_bounds,
)


def test_accel_backend_and_rust_crate_present() -> None:
    """Verify accel_backend() reports rust/numpy and rust_core crate files exist."""
    backend = accel_backend()
    assert backend in {"rust", "numpy"}
    assert openstudio.accel_backend() == backend
    repo_root = Path(__file__).resolve().parents[1]
    assert (repo_root / "rust_core" / "Cargo.toml").is_file()
    assert (repo_root / "rust_core" / "src" / "lib.rs").is_file()


def test_blend_buffers_all_16_modes_parity() -> None:
    """Verify all 16 Photoshop blend modes match the pure-NumPy reference within +-1 uint8."""
    rng = np.random.default_rng(42)
    base = rng.integers(0, 256, size=(16, 16, 4), dtype=np.uint8)
    top = rng.integers(0, 256, size=(16, 16, 4), dtype=np.uint8)
    for mode in sorted(ALL_BLEND_MODES):
        out = blend_buffers(base, top, mode, opacity=0.85)
        ref = _blend_buffers_numpy(base, top, mode, opacity=0.85)
        assert out.shape == (16, 16, 4)
        assert out.dtype == np.uint8
        assert np.allclose(out.astype(np.int16), ref.astype(np.int16), atol=1)


def test_tone_lut_box_blur_bezier_and_polygon_parity() -> None:
    """Verify LUT, linear-time box blur, cubic Bezier, and polygon bounds kernels."""
    rgba = np.zeros((20, 20, 4), dtype=np.uint8)
    rgba[6:14, 6:14] = [100, 150, 200, 255]

    lut_r = np.arange(255, -1, -1, dtype=np.uint8)
    lut_g = np.arange(256, dtype=np.uint8)
    lut_b = np.clip(np.arange(256, dtype=np.int16) // 2, 0, 255).astype(np.uint8)

    lut_out = apply_tone_lut(rgba, lut_r, lut_g, lut_b)
    lut_ref = _apply_tone_lut_numpy(rgba, lut_r, lut_g, lut_b)
    assert np.array_equal(lut_out, lut_ref)
    assert tuple(lut_out[8, 8]) == (155, 150, 100, 255)

    blur_out = box_blur_rgba(rgba, radius=2)
    blur_ref = _box_blur_rgba_numpy(rgba, radius=2)
    assert np.allclose(blur_out.astype(np.int16), blur_ref.astype(np.int16), atol=1)
    assert 0 < int(blur_out[5, 8, 3]) < 255

    pts = evaluate_bezier_cubic((0.0, 0.0), (10.0, 50.0), (40.0, 50.0), (50.0, 0.0), segments=16)
    pts_ref = _evaluate_bezier_cubic_numpy(
        (0.0, 0.0), (10.0, 50.0), (40.0, 50.0), (50.0, 0.0), segments=16
    )
    assert len(pts) == 17
    assert np.allclose(pts, pts_ref, atol=1e-6)
    assert pts[0] == pytest.approx((0.0, 0.0))
    assert pts[-1] == pytest.approx((50.0, 0.0))

    square = [(10.0, 20.0), (50.0, 20.0), (50.0, 80.0), (10.0, 80.0)]
    res = polygon_area_and_bounds(square)
    ref = _polygon_area_and_bounds_numpy(square)
    assert res == pytest.approx(ref)
    assert res == pytest.approx((2400.0, 10.0, 20.0, 50.0, 80.0))
