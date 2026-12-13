"""Thirty-six offline, pure-SVG parametric editorial motifs harmonized to ``Style`` tokens."""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from openstudio.styles.core import Style

MotifBuilder = Callable[[int, int, str, str, str, int], str]


def _svg_wrap(w: int, h: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" fill="none">{body}</svg>'
    )


def _registration_marks(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    m = min(w, h) * 0.12
    r = max(6.0, m * 0.35)
    pts = [(m, m), (w - m, m), (m, h - m), (w - m, h - m)]
    parts = [
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" stroke="{acc}" stroke-width="1.5"/>'
        f'<line x1="{x - r * 1.6:.1f}" y1="{y:.1f}" x2="{x + r * 1.6:.1f}" y2="{y:.1f}" '
        f'stroke="{sub}" stroke-width="1.2"/>'
        f'<line x1="{x:.1f}" y1="{y - r * 1.6:.1f}" x2="{x:.1f}" y2="{y + r * 1.6:.1f}" '
        f'stroke="{sub}" stroke-width="1.2"/>'
        for x, y in pts
    ]
    return _svg_wrap(w, h, "".join(parts))


def _crop_brackets(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    m = min(w, h) * 0.1
    arm = min(w, h) * 0.18
    return _svg_wrap(
        w,
        h,
        f'<path d="M{m} {m + arm} V{m} H{m + arm} M{w - m - arm} {m} H{w - m} V{m + arm} '
        f"M{m} {h - m - arm} V{h - m} H{m + arm} "
        f'M{w - m - arm} {h - m} H{w - m} V{h - m - arm}" '
        f'stroke="{acc}" stroke-width="2.5"/>'
        f'<rect x="{m * 1.8:.1f}" y="{m * 1.8:.1f}" width="{w - m * 3.6:.1f}" '
        f'height="{h - m * 3.6:.1f}" stroke="{sub}" stroke-width="1" stroke-dasharray="4 6"/>',
    )


def _coordinate_hairlines(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy = w / 2.0, h / 2.0
    parts = [
        f'<line x1="0" y1="{cy:.1f}" x2="{w}" y2="{cy:.1f}" stroke="{sub}" stroke-width="1.2"/>',
        f'<line x1="{cx:.1f}" y1="0" x2="{cx:.1f}" y2="{h}" stroke="{sub}" stroke-width="1.2"/>',
    ]
    step = max(16.0, min(w, h) / 10.0)
    for k in range(-4, 5):
        tx = cx + k * step
        ty = cy + k * step
        parts.append(
            f'<line x1="{tx:.1f}" y1="{cy - 5:.1f}" x2="{tx:.1f}" y2="{cy + 5:.1f}" '
            f'stroke="{acc}" stroke-width="1.4"/>'
            f'<line x1="{cx - 5:.1f}" y1="{ty:.1f}" x2="{cx + 5:.1f}" y2="{ty:.1f}" '
            f'stroke="{acc}" stroke-width="1.4"/>'
        )
    return _svg_wrap(w, h, "".join(parts))


def _orbital_arcs(w: int, h: int, acc: str, sub: str, _txt: str, seed: int) -> str:
    cx, cy = w / 2.0, h / 2.0
    rmax = min(w, h) * 0.44
    rng = np.random.default_rng(seed)
    parts: list[str] = []
    for idx, frac in enumerate((0.32, 0.56, 0.78, 0.96)):
        r = rmax * frac
        dash = ' stroke-dasharray="10 7"' if idx % 2 else ""
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" '
            f'stroke="{acc if idx in (1, 3) else sub}" stroke-width="1.6"{dash}/>'
        )
        ang = float(rng.uniform(0.0, math.tau))
        parts.append(
            f'<circle cx="{cx + r * math.cos(ang):.1f}" cy="{cy + r * math.sin(ang):.1f}" '
            f'r="4.5" fill="{acc}"/>'
        )
    return _svg_wrap(w, h, "".join(parts))


def _ecliptic_tracks(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy = w / 2.0, h / 2.0
    rx, ry = w * 0.42, h * 0.22
    parts = [
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" '
        f'transform="rotate({ang} {cx:.1f} {cy:.1f})" stroke="{acc if i == 0 else sub}" '
        f'stroke-width="{2.0 if i == 0 else 1.2}"/>'
        for i, ang in enumerate((-28, 0, 28, 62))
    ]
    parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" fill="{acc}"/>')
    return _svg_wrap(w, h, "".join(parts))


def _brutalist_frame(w: int, h: int, acc: str, _sub: str, txt: str, _seed: int) -> str:
    m = min(w, h) * 0.1
    rw, rh = w - 2.4 * m, h - 2.4 * m
    return _svg_wrap(
        w,
        h,
        f'<rect x="{m + 10:.1f}" y="{m + 10:.1f}" width="{rw:.1f}" height="{rh:.1f}" fill="{txt}"/>'
        f'<rect x="{m:.1f}" y="{m:.1f}" width="{rw:.1f}" height="{rh:.1f}" '
        f'fill="{acc}" stroke="{txt}" stroke-width="3.5"/>',
    )


def _waveform_divider(w: int, h: int, acc: str, sub: str, _txt: str, seed: int) -> str:
    cy = h / 2.0
    amp = h * 0.34
    freq = 3.0 + (seed % 3)
    pts = []
    for x in np.linspace(8.0, w - 8.0, 96):
        t = x / max(1.0, w)
        y = cy + amp * math.sin(t * math.tau * freq) * math.sin(t * math.pi)
        pts.append(f"{x:.1f},{y:.1f}")
    return _svg_wrap(
        w,
        h,
        f'<line x1="8" y1="{cy:.1f}" x2="{w - 8}" y2="{cy:.1f}" stroke="{sub}" stroke-width="1"/>'
        f'<polyline points="{" ".join(pts)}" stroke="{acc}" stroke-width="2.4"/>',
    )


def _halftone_badge(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy = w / 2.0, h / 2.0
    rmax = min(w, h) * 0.44
    parts: list[str] = []
    step = max(10.0, rmax / 5.5)
    for gx in np.arange(cx - rmax, cx + rmax + 1, step):
        for gy in np.arange(cy - rmax, cy + rmax + 1, step):
            d = math.hypot(gx - cx, gy - cy)
            if d <= rmax:
                rad = max(1.0, (1.0 - d / rmax) * (step * 0.42))
                col = acc if d < rmax * 0.55 else sub
                parts.append(f'<circle cx="{gx:.1f}" cy="{gy:.1f}" r="{rad:.1f}" fill="{col}"/>')
    return _svg_wrap(w, h, "".join(parts))


def _isometric_grid(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    step = max(20.0, min(w, h) / 7.0)
    parts: list[str] = []
    for k in range(-12, 18):
        x0 = k * step
        parts.append(
            f'<line x1="{x0:.1f}" y1="0" x2="{x0 + h * 0.58:.1f}" y2="{h}" '
            f'stroke="{sub}" stroke-width="1"/>'
            f'<line x1="{x0:.1f}" y1="0" x2="{x0 - h * 0.58:.1f}" y2="{h}" '
            f'stroke="{sub}" stroke-width="1"/>'
        )
    parts.append(
        f'<polygon points="{w * 0.5:.1f},{h * 0.22:.1f} {w * 0.72:.1f},{h * 0.36:.1f} '
        f'{w * 0.5:.1f},{h * 0.50:.1f} {w * 0.28:.1f},{h * 0.36:.1f}" '
        f'stroke="{acc}" stroke-width="2.2"/>'
    )
    return _svg_wrap(w, h, "".join(parts))


def _sunburst_dial(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy = w / 2.0, h / 2.0
    r0, r1 = min(w, h) * 0.14, min(w, h) * 0.45
    parts = [
        f'<line x1="{cx + r0 * math.cos(a):.1f}" y1="{cy + r0 * math.sin(a):.1f}" '
        f'x2="{cx + (r1 if i % 2 == 0 else r1 * 0.72) * math.cos(a):.1f}" '
        f'y2="{cy + (r1 if i % 2 == 0 else r1 * 0.72) * math.sin(a):.1f}" '
        f'stroke="{acc if i % 4 == 0 else sub}" stroke-width="{2.2 if i % 4 == 0 else 1.2}"/>'
        for i in range(24)
        for a in (i * math.tau / 24.0,)
    ]
    parts.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r0:.1f}" stroke="{acc}" stroke-width="2"/>'
    )
    return _svg_wrap(w, h, "".join(parts))


def _radar_rings(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy = w / 2.0, h / 2.0
    rmax = min(w, h) * 0.44
    parts = [
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rmax * f:.1f}" '
        f'stroke="{sub}" stroke-width="1.2"/>'
        for f in (0.25, 0.5, 0.75, 1.0)
    ]
    parts.append(
        f'<path d="M{cx:.1f} {cy:.1f} L{cx + rmax:.1f} {cy:.1f} '
        f'A{rmax:.1f} {rmax:.1f} 0 0 0 {cx + rmax * 0.7:.1f} {cy - rmax * 0.7:.1f} Z" '
        f'fill="{acc}" opacity="0.28"/>'
    )
    return _svg_wrap(w, h, "".join(parts))


def _compass_ticks(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy = w / 2.0, h / 2.0
    r = min(w, h) * 0.42
    parts = [f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" stroke="{sub}" stroke-width="1.2"/>']
    for deg in range(0, 360, 10):
        a = math.radians(deg)
        inner = r - (14.0 if deg % 90 == 0 else (9.0 if deg % 30 == 0 else 5.0))
        sw = 2.2 if deg % 90 == 0 else 1.1
        parts.append(
            f'<line x1="{cx + inner * math.cos(a):.1f}" y1="{cy + inner * math.sin(a):.1f}" '
            f'x2="{cx + r * math.cos(a):.1f}" y2="{cy + r * math.sin(a):.1f}" '
            f'stroke="{acc if deg % 90 == 0 else sub}" stroke-width="{sw}"/>'
        )
    return _svg_wrap(w, h, "".join(parts))


def _risograph_stamp(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy, r = w / 2.0, h / 2.0, min(w, h) * 0.40
    return _svg_wrap(
        w,
        h,
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" stroke="{acc}" stroke-width="3" '
        'stroke-dasharray="14 4 6 3"/>'
        f'<circle cx="{cx + 3:.1f}" cy="{cy + 2:.1f}" r="{r * 0.82:.1f}" stroke="{sub}" '
        'stroke-width="1.8" stroke-dasharray="6 4"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.25:.1f}" fill="{acc}" opacity="0.7"/>',
    )


def _swiss_cross(w: int, h: int, acc: str, _sub: str, _txt: str, _seed: int) -> str:
    s = min(w, h) * 0.72
    arm = s / 3.0
    ox, oy = (w - s) / 2.0, (h - s) / 2.0
    return _svg_wrap(
        w,
        h,
        f'<rect x="{ox + arm:.1f}" y="{oy:.1f}" width="{arm:.1f}" height="{s:.1f}" fill="{acc}"/>'
        f'<rect x="{ox:.1f}" y="{oy + arm:.1f}" width="{s:.1f}" height="{arm:.1f}" fill="{acc}"/>',
    )


def _bauhaus_triad(w: int, h: int, acc: str, sub: str, txt: str, _seed: int) -> str:
    s = min(w, h)
    return _svg_wrap(
        w,
        h,
        f'<circle cx="{w * 0.34:.1f}" cy="{h * 0.44:.1f}" r="{s * 0.24:.1f}" fill="{acc}"/>'
        f'<rect x="{w * 0.48:.1f}" y="{h * 0.46:.1f}" width="{s * 0.34:.1f}" '
        f'height="{s * 0.34:.1f}" stroke="{txt}" stroke-width="3"/>'
        f'<polygon points="{w * 0.50:.1f},{h * 0.14:.1f} {w * 0.82:.1f},{h * 0.64:.1f} '
        f'{w * 0.22:.1f},{h * 0.64:.1f}" stroke="{sub}" stroke-width="2.5"/>',
    )


def _deco_fan(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy = w / 2.0, h * 0.88
    rmax = min(w * 0.46, h * 0.78)
    parts = [
        f'<path d="M{cx - r:.1f} {cy:.1f} A{r:.1f} {r:.1f} 0 0 1 {cx + r:.1f} {cy:.1f}" '
        f'stroke="{acc if i % 2 == 0 else sub}" stroke-width="1.8"/>'
        for i, f in enumerate((0.25, 0.45, 0.65, 0.85, 1.0))
        for r in (rmax * f,)
    ]
    for deg in range(180, 361, 20):
        a = math.radians(deg)
        parts.append(
            f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{cx + rmax * math.cos(a):.1f}" '
            f'y2="{cy + rmax * math.sin(a):.1f}" stroke="{sub}" stroke-width="1"/>'
        )
    return _svg_wrap(w, h, "".join(parts))


def _deco_chevrons(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    parts = [
        f'<polyline points="{w * 0.1:.1f},{y + 28:.1f} {w * 0.5:.1f},{y:.1f} '
        f'{w * 0.9:.1f},{y + 28:.1f}" stroke="{acc if i % 2 == 0 else sub}" stroke-width="2.4"/>'
        for i, y in enumerate(np.linspace(h * 0.12, h * 0.76, 6))
    ]
    return _svg_wrap(w, h, "".join(parts))


def _polar_rose(w: int, h: int, acc: str, _sub: str, _txt: str, seed: int) -> str:
    cx, cy, r = w / 2.0, h / 2.0, min(w, h) * 0.42
    k = 3 + (seed % 4)
    pts = [
        f"{cx + r * math.cos(k * t) * math.cos(t):.1f},{cy + r * math.cos(k * t) * math.sin(t):.1f}"
        for t in np.linspace(0.0, math.tau, 240)
    ]
    return _svg_wrap(w, h, f'<polyline points="{" ".join(pts)}" stroke="{acc}" stroke-width="2"/>')


def _lissajous_knot(w: int, h: int, acc: str, sub: str, _txt: str, seed: int) -> str:
    cx, cy = w / 2.0, h / 2.0
    rx, ry = w * 0.42, h * 0.42
    a, b = 3, 2 + (seed % 3)
    pts = [
        f"{cx + rx * math.sin(a * t + 0.6):.1f},{cy + ry * math.sin(b * t):.1f}"
        for t in np.linspace(0.0, math.tau, 260)
    ]
    return _svg_wrap(
        w,
        h,
        f'<rect x="{w * 0.08:.1f}" y="{h * 0.08:.1f}" width="{w * 0.84:.1f}" '
        f'height="{h * 0.84:.1f}" stroke="{sub}" stroke-width="1"/>'
        f'<polyline points="{" ".join(pts)}" stroke="{acc}" stroke-width="2.2"/>',
    )


def _fibonacci_spiral(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy = w * 0.56, h * 0.52
    scale = min(w, h) * 0.012
    pts = [
        f"{cx + scale * math.exp(0.18 * t) * math.cos(t):.1f},"
        f"{cy + scale * math.exp(0.18 * t) * math.sin(t):.1f}"
        for t in np.linspace(0.0, 4.4 * math.pi, 200)
    ]
    return _svg_wrap(
        w,
        h,
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="{sub}"/>'
        f'<polyline points="{" ".join(pts)}" stroke="{acc}" stroke-width="2.2"/>',
    )


def _dot_matrix(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cols, rows = 9, 9
    parts = [
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{2.8 if (i + j) % 4 == 0 else 1.6}" '
        f'fill="{acc if (i + j) % 4 == 0 else sub}"/>'
        for i, x in enumerate(np.linspace(w * 0.1, w * 0.9, cols))
        for j, y in enumerate(np.linspace(h * 0.1, h * 0.9, rows))
    ]
    return _svg_wrap(w, h, "".join(parts))


def _diagonal_hatch(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    step = max(14.0, min(w, h) / 10.0)
    parts = [
        f'<line x1="{k:.1f}" y1="0" x2="{k - h:.1f}" y2="{h}" '
        f'stroke="{acc if i % 4 == 0 else sub}" stroke-width="{1.8 if i % 4 == 0 else 1.0}"/>'
        for i, k in enumerate(np.arange(0.0, w + h, step))
    ]
    return _svg_wrap(w, h, "".join(parts))


def _chevron_band(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    parts = [
        f'<polyline points="{x:.1f},{h * 0.22:.1f} {x + 18:.1f},{h * 0.5:.1f} '
        f'{x:.1f},{h * 0.78:.1f}" stroke="{acc if i % 2 == 0 else sub}" stroke-width="2.6"/>'
        for i, x in enumerate(np.linspace(w * 0.08, w * 0.84, 8))
    ]
    return _svg_wrap(w, h, "".join(parts))


def _barcode_strip(w: int, h: int, acc: str, _sub: str, txt: str, seed: int) -> str:
    rng = np.random.default_rng(seed)
    x = w * 0.08
    parts: list[str] = []
    idx = 0
    while x < w * 0.90:
        bw = float(rng.choice([2.0, 4.0, 7.0]))
        gap = float(rng.choice([3.0, 5.0]))
        parts.append(
            f'<rect x="{x:.1f}" y="{h * 0.18:.1f}" width="{bw:.1f}" '
            f'height="{h * 0.64:.1f}" fill="{acc if idx % 5 == 0 else txt}"/>'
        )
        x += bw + gap
        idx += 1
    return _svg_wrap(w, h, "".join(parts))


def _circuit_traces(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    parts: list[str] = []
    for i, frac in enumerate((0.22, 0.42, 0.62, 0.80)):
        y = h * frac
        mid = w * (0.3 + 0.14 * i)
        parts.append(
            f'<polyline points="{w * 0.08:.1f},{y:.1f} {mid:.1f},{y:.1f} '
            f'{mid + 24:.1f},{y - 18:.1f} {w * 0.90:.1f},{y - 18:.1f}" '
            f'stroke="{acc if i % 2 == 0 else sub}" stroke-width="1.8"/>'
            f'<circle cx="{w * 0.90:.1f}" cy="{y - 18:.1f}" r="4" fill="{acc}"/>'
        )
    return _svg_wrap(w, h, "".join(parts))


def _constellation_net(w: int, h: int, acc: str, sub: str, _txt: str, seed: int) -> str:
    rng = np.random.default_rng(seed)
    pts = [
        (float(rng.uniform(w * 0.12, w * 0.88)), float(rng.uniform(h * 0.12, h * 0.88)))
        for _ in range(10)
    ]
    parts: list[str] = []
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            if math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]) < min(w, h) * 0.42:
                parts.append(
                    f'<line x1="{pts[i][0]:.1f}" y1="{pts[i][1]:.1f}" '
                    f'x2="{pts[j][0]:.1f}" y2="{pts[j][1]:.1f}" stroke="{sub}" stroke-width="1.1"/>'
                )
    for x, y in pts:
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{acc}"/>')
    return _svg_wrap(w, h, "".join(parts))


def _horizon_grid(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    hy = h * 0.36
    parts = [f'<line x1="0" y1="{hy:.1f}" x2="{w}" y2="{hy:.1f}" stroke="{acc}" stroke-width="2"/>']
    for k in range(1, 7):
        y = hy + (h - hy) * ((k / 6.0) ** 1.7)
        parts.append(
            f'<line x1="0" y1="{y:.1f}" x2="{w}" y2="{y:.1f}" stroke="{sub}" stroke-width="1.2"/>'
        )
    for x in np.linspace(-w * 0.3, w * 1.3, 11):
        parts.append(
            f'<line x1="{w * 0.5:.1f}" y1="{hy:.1f}" x2="{x:.1f}" y2="{h}" '
            f'stroke="{sub}" stroke-width="1"/>'
        )
    return _svg_wrap(w, h, "".join(parts))


def _prism_facets(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy = w * 0.5, h * 0.5
    p1 = f"{cx:.1f},{h * 0.12:.1f}"
    p2 = f"{w * 0.84:.1f},{h * 0.78:.1f}"
    p3 = f"{w * 0.16:.1f},{h * 0.78:.1f}"
    return _svg_wrap(
        w,
        h,
        f'<polygon points="{p1} {p2} {p3}" stroke="{acc}" stroke-width="2.4"/>'
        f'<line x1="{cx:.1f}" y1="{h * 0.12:.1f}" x2="{cx:.1f}" y2="{cy:.1f}" '
        f'stroke="{sub}" stroke-width="1.5"/>'
        f'<line x1="{w * 0.16:.1f}" y1="{h * 0.78:.1f}" x2="{cx:.1f}" y2="{cy:.1f}" '
        f'stroke="{sub}" stroke-width="1.5"/>'
        f'<line x1="{w * 0.84:.1f}" y1="{h * 0.78:.1f}" x2="{cx:.1f}" y2="{cy:.1f}" '
        f'stroke="{sub}" stroke-width="1.5"/>',
    )


def _arch_portal(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    r = min(w * 0.34, h * 0.34)
    cx = w * 0.5
    return _svg_wrap(
        w,
        h,
        f'<path d="M{cx - r:.1f} {h * 0.88:.1f} V{h * 0.44:.1f} '
        f'A{r:.1f} {r:.1f} 0 0 1 {cx + r:.1f} {h * 0.44:.1f} V{h * 0.88:.1f} Z" '
        f'stroke="{acc}" stroke-width="2.8"/>'
        f'<path d="M{cx - r * 0.7:.1f} {h * 0.88:.1f} V{h * 0.46:.1f} '
        f'A{r * 0.7:.1f} {r * 0.7:.1f} 0 0 1 {cx + r * 0.7:.1f} {h * 0.46:.1f} V{h * 0.88:.1f}" '
        f'stroke="{sub}" stroke-width="1.4"/>',
    )


def _stepped_monolith(w: int, h: int, acc: str, _sub: str, txt: str, _seed: int) -> str:
    r1 = (
        f'<rect x="{w * 0.14:.1f}" y="{h * 0.66:.1f}" '
        f'width="{w * 0.72:.1f}" height="{h * 0.22:.1f}" fill="{txt}"/>'
    )
    r2 = (
        f'<rect x="{w * 0.24:.1f}" y="{h * 0.42:.1f}" '
        f'width="{w * 0.52:.1f}" height="{h * 0.24:.1f}" fill="{acc}"/>'
    )
    r3 = (
        f'<rect x="{w * 0.36:.1f}" y="{h * 0.16:.1f}" '
        f'width="{w * 0.28:.1f}" height="{h * 0.26:.1f}" fill="{txt}"/>'
    )
    return _svg_wrap(w, h, r1 + r2 + r3)


def _frequency_bars(w: int, h: int, acc: str, sub: str, _txt: str, seed: int) -> str:
    rng = np.random.default_rng(seed)
    n = 14
    bw = (w * 0.82) / n * 0.62
    parts = []
    for i, x in enumerate(np.linspace(w * 0.09, w * 0.88 - bw, n)):
        bh = float(rng.uniform(h * 0.16, h * 0.78))
        y = (h - bh) / 2.0
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="2" '
            f'fill="{acc if i % 3 == 0 else sub}"/>'
        )
    return _svg_wrap(w, h, "".join(parts))


def _seismograph_line(w: int, h: int, acc: str, sub: str, _txt: str, seed: int) -> str:
    rng = np.random.default_rng(seed)
    cy = h / 2.0
    xs = np.linspace(8.0, w - 8.0, 64)
    pts = []
    for x in xs:
        env = math.exp(-(((x - w * 0.5) / (w * 0.22)) ** 2))
        y = cy + float(rng.uniform(-1.0, 1.0)) * h * 0.36 * env
        pts.append(f"{x:.1f},{y:.1f}")
    return _svg_wrap(
        w,
        h,
        f'<line x1="8" y1="{cy:.1f}" x2="{w - 8}" y2="{cy:.1f}" stroke="{sub}" stroke-width="1"/>'
        f'<polyline points="{" ".join(pts)}" stroke="{acc}" stroke-width="2.2"/>',
    )


def _botanical_frond(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx = w * 0.5
    parts = [
        f'<path d="M{cx:.1f} {h * 0.92:.1f} Q{cx - w * 0.06:.1f} {h * 0.5:.1f} '
        f'{cx + w * 0.04:.1f} {h * 0.10:.1f}" stroke="{acc}" stroke-width="2.2"/>'
    ]
    for i in range(1, 8):
        frac = i / 8.0
        y = h * (0.86 - frac * 0.68)
        span = w * (0.34 * (1.0 - frac * 0.55))
        parts.append(
            f'<path d="M{cx:.1f} {y:.1f} Q{cx - span * 0.6:.1f} {y - 16:.1f} '
            f'{cx - span:.1f} {y - 26:.1f}" stroke="{acc}" stroke-width="1.6"/>'
            f'<path d="M{cx:.1f} {y:.1f} Q{cx + span * 0.6:.1f} {y - 16:.1f} '
            f'{cx + span:.1f} {y - 26:.1f}" stroke="{sub}" stroke-width="1.6"/>'
        )
    return _svg_wrap(w, h, "".join(parts))


def _zen_ripples(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy = w * 0.5, h * 0.5
    parts = [
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{w * 0.44 * f:.1f}" '
        f'ry="{h * 0.30 * f:.1f}" stroke="{acc if i % 2 == 0 else sub}" stroke-width="1.5"/>'
        for i, f in enumerate((0.2, 0.36, 0.52, 0.68, 0.84, 1.0))
    ]
    return _svg_wrap(w, h, "".join(parts))


def _target_reticle(w: int, h: int, acc: str, sub: str, _txt: str, _seed: int) -> str:
    cx, cy, r = w / 2.0, h / 2.0, min(w, h) * 0.36
    lines = [
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" stroke="{acc}" stroke-width="1.8"/>',
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.45:.1f}" '
        f'stroke="{sub}" stroke-width="1.2"/>',
        f'<line x1="{cx - r * 1.3:.1f}" y1="{cy:.1f}" x2="{cx - r * 0.6:.1f}" '
        f'y2="{cy:.1f}" stroke="{acc}" stroke-width="1.8"/>',
        f'<line x1="{cx + r * 0.6:.1f}" y1="{cy:.1f}" x2="{cx + r * 1.3:.1f}" '
        f'y2="{cy:.1f}" stroke="{acc}" stroke-width="1.8"/>',
        f'<line x1="{cx:.1f}" y1="{cy - r * 1.3:.1f}" x2="{cx:.1f}" '
        f'y2="{cy - r * 0.6:.1f}" stroke="{acc}" stroke-width="1.8"/>',
        f'<line x1="{cx:.1f}" y1="{cy + r * 0.6:.1f}" x2="{cx:.1f}" '
        f'y2="{cy + r * 1.3:.1f}" stroke="{acc}" stroke-width="1.8"/>',
    ]
    return _svg_wrap(w, h, "".join(lines))


def _modular_blocks(w: int, h: int, acc: str, sub: str, txt: str, _seed: int) -> str:
    rects = [
        f'<rect x="{w * 0.08:.1f}" y="{h * 0.08:.1f}" '
        f'width="{w * 0.48:.1f}" height="{h * 0.52:.1f}" fill="{acc}"/>',
        f'<rect x="{w * 0.60:.1f}" y="{h * 0.08:.1f}" '
        f'width="{w * 0.32:.1f}" height="{h * 0.32:.1f}" stroke="{txt}" stroke-width="2.5"/>',
        f'<rect x="{w * 0.60:.1f}" y="{h * 0.44:.1f}" '
        f'width="{w * 0.32:.1f}" height="{h * 0.48:.1f}" fill="{sub}"/>',
        f'<rect x="{w * 0.08:.1f}" y="{h * 0.64:.1f}" '
        f'width="{w * 0.48:.1f}" height="{h * 0.28:.1f}" stroke="{txt}" stroke-width="2.5"/>',
    ]
    return _svg_wrap(w, h, "".join(rects))


PARAMETRIC_MOTIFS: dict[str, MotifBuilder] = {
    "registration_marks": _registration_marks,
    "crop_brackets": _crop_brackets,
    "coordinate_hairlines": _coordinate_hairlines,
    "orbital_arcs": _orbital_arcs,
    "ecliptic_tracks": _ecliptic_tracks,
    "brutalist_frame": _brutalist_frame,
    "waveform_divider": _waveform_divider,
    "halftone_badge": _halftone_badge,
    "isometric_grid": _isometric_grid,
    "sunburst_dial": _sunburst_dial,
    "radar_rings": _radar_rings,
    "compass_ticks": _compass_ticks,
    "risograph_stamp": _risograph_stamp,
    "swiss_cross": _swiss_cross,
    "bauhaus_triad": _bauhaus_triad,
    "deco_fan": _deco_fan,
    "deco_chevrons": _deco_chevrons,
    "polar_rose": _polar_rose,
    "lissajous_knot": _lissajous_knot,
    "fibonacci_spiral": _fibonacci_spiral,
    "dot_matrix": _dot_matrix,
    "diagonal_hatch": _diagonal_hatch,
    "chevron_band": _chevron_band,
    "barcode_strip": _barcode_strip,
    "circuit_traces": _circuit_traces,
    "constellation_net": _constellation_net,
    "horizon_grid": _horizon_grid,
    "prism_facets": _prism_facets,
    "arch_portal": _arch_portal,
    "stepped_monolith": _stepped_monolith,
    "frequency_bars": _frequency_bars,
    "seismograph_line": _seismograph_line,
    "botanical_frond": _botanical_frond,
    "zen_ripples": _zen_ripples,
    "target_reticle": _target_reticle,
    "modular_blocks": _modular_blocks,
}


def list_motifs() -> list[str]:
    """Return sorted slugs of all 36 curated offline parametric editorial SVG motifs."""
    return sorted(PARAMETRIC_MOTIFS)


def render_parametric_motif(
    kind: str,
    *,
    width: int = 240,
    height: int = 240,
    style: Style | str | None = None,
    color: str | None = None,
    seed: int = 42,
) -> str | None:
    """Render a parametric editorial SVG motif harmonized to ``style``, or ``None`` if unknown."""
    builder = PARAMETRIC_MOTIFS.get(kind.strip().lower())
    if builder is None:
        return None
    st = style if isinstance(style, Style) else Style.get(style or "MidnightPro")
    acc = color or st.palette.accent_bright
    return builder(
        max(16, int(width)),
        max(16, int(height)),
        acc,
        st.palette.border_subtle,
        st.palette.text_primary,
        int(seed),
    )


__all__ = ["PARAMETRIC_MOTIFS", "list_motifs", "render_parametric_motif"]
