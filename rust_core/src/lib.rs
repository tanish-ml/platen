//! OpenStudio native Rust pixel-compositing and geometry accelerator (`openstudio._native`).
//!
//! Built with PyO3 + Rayon + rust-numpy. When compiled via `maturin develop --release`,
//! `openstudio.core.accel` automatically routes hot pixel loops here while keeping a
//! numerically identical pure-NumPy fallback when wheels are unavailable.

use numpy::{PyArray3, PyReadonlyArray1, PyReadonlyArray3, ToPyArray};
use pyo3::prelude::*;
use rayon::prelude::*;

#[inline]
fn rgb_to_hsl(r: f32, g: f32, b: f32) -> (f32, f32, f32) {
    let max_c = r.max(g).max(b);
    let min_c = r.min(g).min(b);
    let l = 0.5 * (max_c + min_c);
    let d = max_c - min_c;
    if d < 1e-6 {
        return (0.0, 0.0, l);
    }
    let s = if l > 0.5 {
        d / (2.0 - max_c - min_c).max(1e-6)
    } else {
        d / (max_c + min_c).max(1e-6)
    };
    let h = if (max_c - r).abs() < 1e-6 {
        ((g - b) / d + if g < b { 6.0 } else { 0.0 }) / 6.0
    } else if (max_c - g).abs() < 1e-6 {
        ((b - r) / d + 2.0) / 6.0
    } else {
        ((r - g) / d + 4.0) / 6.0
    };
    (h.rem_euclid(1.0), s.clamp(0.0, 1.0), l.clamp(0.0, 1.0))
}

#[inline]
fn hue_to_rgb(p: f32, q: f32, mut t: f32) -> f32 {
    if t < 0.0 {
        t += 1.0;
    }
    if t > 1.0 {
        t -= 1.0;
    }
    if t < 1.0 / 6.0 {
        p + (q - p) * 6.0 * t
    } else if t < 0.5 {
        q
    } else if t < 2.0 / 3.0 {
        p + (q - p) * (2.0 / 3.0 - t) * 6.0
    } else {
        p
    }
}

#[inline]
fn hsl_to_rgb(h: f32, s: f32, l: f32) -> (f32, f32, f32) {
    if s < 1e-6 {
        return (l, l, l);
    }
    let q = if l < 0.5 {
        l * (1.0 + s)
    } else {
        l + s - l * s
    };
    let p = 2.0 * l - q;
    (
        hue_to_rgb(p, q, h + 1.0 / 3.0),
        hue_to_rgb(p, q, h),
        hue_to_rgb(p, q, h - 1.0 / 3.0),
    )
}

#[inline]
fn blend_channel(d: f32, s: f32, mode: &str) -> f32 {
    match mode {
        "normal" => s,
        "multiply" => d * s,
        "screen" => 1.0 - (1.0 - d) * (1.0 - s),
        "overlay" => {
            if d < 0.5 {
                2.0 * d * s
            } else {
                1.0 - 2.0 * (1.0 - d) * (1.0 - s)
            }
        }
        "soft_light" => {
            if s <= 0.5 {
                d - (1.0 - 2.0 * s) * d * (1.0 - d)
            } else {
                d + (2.0 * s - 1.0) * (d.clamp(0.0, 1.0).sqrt() - d)
            }
        }
        "hard_light" => {
            if s < 0.5 {
                2.0 * d * s
            } else {
                1.0 - 2.0 * (1.0 - d) * (1.0 - s)
            }
        }
        "difference" => (d - s).abs(),
        "darken" => d.min(s),
        "lighten" => d.max(s),
        "color_burn" => {
            if s <= 1e-6 {
                0.0
            } else {
                (1.0 - (1.0 - d) / s).clamp(0.0, 1.0)
            }
        }
        "color_dodge" => {
            if s >= 1.0 - 1e-6 {
                1.0
            } else {
                (d / (1.0 - s)).clamp(0.0, 1.0)
            }
        }
        "vivid_light" => {
            if s <= 0.5 {
                let s2 = 2.0 * s;
                if s2 <= 1e-6 {
                    0.0
                } else {
                    (1.0 - (1.0 - d) / s2).clamp(0.0, 1.0)
                }
            } else {
                let s2 = 2.0 * (s - 0.5);
                if s2 >= 1.0 - 1e-6 {
                    1.0
                } else {
                    (d / (1.0 - s2)).clamp(0.0, 1.0)
                }
            }
        }
        "exclusion" => d + s - 2.0 * d * s,
        _ => s,
    }
}

/// Composite `top_rgba` onto `base_rgba` across all 16 Photoshop blend modes using Rayon.
#[pyfunction]
fn blend_buffers<'py>(
    py: Python<'py>,
    base_rgba: PyReadonlyArray3<'py, u8>,
    top_rgba: PyReadonlyArray3<'py, u8>,
    mode: &str,
    opacity: f32,
) -> PyResult<Bound<'py, PyArray3<u8>>> {
    let base = base_rgba.as_array();
    let top = top_rgba.as_array();
    let shape = base.shape();
    let (h, w, c) = (shape[0], shape[1], shape[2]);
    let base_slice = base.as_slice().unwrap();
    let top_slice = top.as_slice().unwrap();
    let mut out = vec![0u8; h * w * c];
    let op = opacity.clamp(0.0, 1.0);
    let is_hsl = matches!(mode, "hue" | "saturation" | "color" | "luminosity");

    out.par_chunks_exact_mut(4)
        .enumerate()
        .for_each(|(idx, dst_px)| {
            let off = idx * 4;
            let dr = base_slice[off] as f32 / 255.0;
            let dg = base_slice[off + 1] as f32 / 255.0;
            let db = base_slice[off + 2] as f32 / 255.0;
            let da = base_slice[off + 3] as f32 / 255.0;

            let sr = top_slice[off] as f32 / 255.0;
            let sg = top_slice[off + 1] as f32 / 255.0;
            let sb = top_slice[off + 2] as f32 / 255.0;
            let sa = (top_slice[off + 3] as f32 / 255.0) * op;

            let (br, bg, bb) = if is_hsl {
                let (dh, ds, dl) = rgb_to_hsl(dr, dg, db);
                let (sh, ss, sl) = rgb_to_hsl(sr, sg, sb);
                match mode {
                    "hue" => hsl_to_rgb(sh, ds, dl),
                    "saturation" => hsl_to_rgb(dh, ss, dl),
                    "color" => hsl_to_rgb(sh, ss, dl),
                    _ => hsl_to_rgb(dh, ds, sl),
                }
            } else {
                (
                    blend_channel(dr, sr, mode),
                    blend_channel(dg, sg, mode),
                    blend_channel(db, sb, mode),
                )
            };

            let out_a = sa + da * (1.0 - sa);
            if out_a > 1e-6 {
                let mr = (1.0 - da) * sr + da * br;
                let mg = (1.0 - da) * sg + da * bg;
                let mb = (1.0 - da) * sb + da * bb;
                let or = (sa * mr + da * (1.0 - sa) * dr) / out_a;
                let og = (sa * mg + da * (1.0 - sa) * dg) / out_a;
                let ob = (sa * mb + da * (1.0 - sa) * db) / out_a;
                dst_px[0] = (or * 255.0).round().clamp(0.0, 255.0) as u8;
                dst_px[1] = (og * 255.0).round().clamp(0.0, 255.0) as u8;
                dst_px[2] = (ob * 255.0).round().clamp(0.0, 255.0) as u8;
                dst_px[3] = (out_a * 255.0).round().clamp(0.0, 255.0) as u8;
            }
        });

    let arr = numpy::ndarray::Array3::from_shape_vec((h, w, c), out).unwrap();
    Ok(arr.to_pyarray_bound(py))
}

/// Apply 256-entry RGB tone lookup tables to an `(H, W, 4)` RGBA buffer.
#[pyfunction]
fn apply_tone_lut<'py>(
    py: Python<'py>,
    rgba: PyReadonlyArray3<'py, u8>,
    lut_r: PyReadonlyArray1<'py, u8>,
    lut_g: PyReadonlyArray1<'py, u8>,
    lut_b: PyReadonlyArray1<'py, u8>,
) -> PyResult<Bound<'py, PyArray3<u8>>> {
    let arr = rgba.as_array();
    let shape = arr.shape();
    let (h, w, c) = (shape[0], shape[1], shape[2]);
    let src = arr.as_slice().unwrap();
    let lr = lut_r.as_slice()?;
    let lg = lut_g.as_slice()?;
    let lb = lut_b.as_slice()?;
    let mut out = vec![0u8; h * w * c];

    out.par_chunks_exact_mut(4)
        .enumerate()
        .for_each(|(idx, dst)| {
            let off = idx * 4;
            dst[0] = lr[src[off] as usize];
            dst[1] = lg[src[off + 1] as usize];
            dst[2] = lb[src[off + 2] as usize];
            dst[3] = src[off + 3];
        });

    let out_arr = numpy::ndarray::Array3::from_shape_vec((h, w, c), out).unwrap();
    Ok(out_arr.to_pyarray_bound(py))
}

/// Separable linear-time sliding-window box blur on an `(H, W, 4)` RGBA buffer.
#[pyfunction]
fn box_blur_rgba<'py>(
    py: Python<'py>,
    rgba: PyReadonlyArray3<'py, u8>,
    radius: usize,
) -> PyResult<Bound<'py, PyArray3<u8>>> {
    let arr = rgba.as_array();
    let shape = arr.shape();
    let (h, w, c) = (shape[0], shape[1], shape[2]);
    if radius == 0 || h == 0 || w == 0 {
        return Ok(arr.to_owned().to_pyarray_bound(py));
    }
    let src = arr.as_slice().unwrap();
    let mut horiz = vec![0.0f32; h * w * 4];
    let win = (2 * radius + 1) as f32;

    for y in 0..h {
        let mut acc = [0.0f32; 4];
        for dx in -(radius as isize)..=(radius as isize) {
            let sx = dx.clamp(0, (w - 1) as isize) as usize;
            let off = (y * w + sx) * 4;
            for ch in 0..4 {
                acc[ch] += src[off + ch] as f32;
            }
        }
        for x in 0..w {
            let dst = (y * w + x) * 4;
            for ch in 0..4 {
                horiz[dst + ch] = acc[ch] / win;
            }
            let rem_x = (x as isize - radius as isize).clamp(0, (w - 1) as isize) as usize;
            let add_x = (x as isize + radius as isize + 1).clamp(0, (w - 1) as isize) as usize;
            let r_off = (y * w + rem_x) * 4;
            let a_off = (y * w + add_x) * 4;
            for ch in 0..4 {
                acc[ch] += src[a_off + ch] as f32 - src[r_off + ch] as f32;
            }
        }
    }

    let mut out = vec![0u8; h * w * 4];
    for x in 0..w {
        let mut acc = [0.0f32; 4];
        for dy in -(radius as isize)..=(radius as isize) {
            let sy = dy.clamp(0, (h - 1) as isize) as usize;
            let off = (sy * w + x) * 4;
            for ch in 0..4 {
                acc[ch] += horiz[off + ch];
            }
        }
        for y in 0..h {
            let dst = (y * w + x) * 4;
            for ch in 0..4 {
                out[dst + ch] = (acc[ch] / win).round().clamp(0.0, 255.0) as u8;
            }
            let rem_y = (y as isize - radius as isize).clamp(0, (h - 1) as isize) as usize;
            let add_y = (y as isize + radius as isize + 1).clamp(0, (h - 1) as isize) as usize;
            let r_off = (rem_y * w + x) * 4;
            let a_off = (add_y * w + x) * 4;
            for ch in 0..4 {
                acc[ch] += horiz[a_off + ch] - horiz[r_off + ch];
            }
        }
    }

    let out_arr = numpy::ndarray::Array3::from_shape_vec((h, w, c), out).unwrap();
    Ok(out_arr.to_pyarray_bound(py))
}

/// Evaluate a cubic Bezier curve into `segments + 1` points.
#[pyfunction]
fn evaluate_bezier_cubic(
    p0: (f64, f64),
    p1: (f64, f64),
    p2: (f64, f64),
    p3: (f64, f64),
    segments: usize,
) -> Vec<(f64, f64)> {
    let n = segments.max(1);
    let mut pts = Vec::with_capacity(n + 1);
    for i in 0..=n {
        let t = i as f64 / n as f64;
        let mt = 1.0 - t;
        let mt2 = mt * mt;
        let t2 = t * t;
        let x = mt2 * mt * p0.0 + 3.0 * mt2 * t * p1.0 + 3.0 * mt * t2 * p2.0 + t2 * t * p3.0;
        let y = mt2 * mt * p0.1 + 3.0 * mt2 * t * p1.1 + 3.0 * mt * t2 * p2.1 + t2 * t * p3.1;
        pts.push((x, y));
    }
    pts
}

/// Compute unsigned shoelace area and `(min_x, min_y, max_x, max_y)` bounds of a 2D polygon.
#[pyfunction]
fn polygon_area_and_bounds(points: Vec<(f64, f64)>) -> (f64, f64, f64, f64, f64) {
    if points.is_empty() {
        return (0.0, 0.0, 0.0, 0.0, 0.0);
    }
    let mut min_x = f64::INFINITY;
    let mut min_y = f64::INFINITY;
    let mut max_x = f64::NEG_INFINITY;
    let mut max_y = f64::NEG_INFINITY;
    let mut area2 = 0.0f64;
    let n = points.len();
    for i in 0..n {
        let (x0, y0) = points[i];
        let (x1, y1) = points[(i + 1) % n];
        min_x = min_x.min(x0);
        min_y = min_y.min(y0);
        max_x = max_x.max(x0);
        max_y = max_y.max(y0);
        area2 += x0 * y1 - x1 * y0;
    }
    (0.5 * area2.abs(), min_x, min_y, max_x, max_y)
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(blend_buffers, m)?)?;
    m.add_function(wrap_pyfunction!(apply_tone_lut, m)?)?;
    m.add_function(wrap_pyfunction!(box_blur_rgba, m)?)?;
    m.add_function(wrap_pyfunction!(evaluate_bezier_cubic, m)?)?;
    m.add_function(wrap_pyfunction!(polygon_area_and_bounds, m)?)?;
    Ok(())
}
