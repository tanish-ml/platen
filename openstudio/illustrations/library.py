"""Twenty-two offline, multi-layered parametric SVG hero illustrations harmonized to ``Style``."""

from __future__ import annotations

import difflib
import math
from collections.abc import Callable
from typing import Literal

import numpy as np

from openstudio.styles.core import Style

DetailLevel = Literal["low", "medium", "high"]
FrameMode = Literal["none", "card"]
_Builder = Callable[[int, int, str, str, str, str, str, int, int, int], str]


def _detail_factor(detail: str) -> int:
    d = detail.strip().lower()
    if d == "low":
        return 1
    if d == "high":
        return 3
    return 2


def _svg_doc(w: int, h: int, defs: str, body: str) -> str:
    defs_block = f"<defs>{defs}</defs>" if defs else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" fill="none">{defs_block}{body}</svg>'
    )


# ---------------------------------------------------------------------------
# Science & Tech (8)
# ---------------------------------------------------------------------------


def _black_hole_lensing(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx, cy = w * 0.5, h * 0.52
    r = min(w, h) * 0.16
    rng = np.random.default_rng(seed + v)
    defs = (
        f'<radialGradient id="bh_glow_{seed}" cx="50%" cy="50%" r="50%">'
        f'<stop offset="0%" stop-color="{acc}" stop-opacity="0.72"/>'
        f'<stop offset="55%" stop-color="{acc2}" stop-opacity="0.22"/>'
        f'<stop offset="100%" stop-color="{acc}" stop-opacity="0"/>'
        "</radialGradient>"
    )
    parts: list[str] = []
    # Starfield backdrop
    for _ in range(18 * det):
        sx, sy = float(rng.uniform(10, w - 10)), float(rng.uniform(10, h - 10))
        sr = float(rng.uniform(0.7, 2.0))
        parts.append(
            f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr:.1f}" fill="{txt}" opacity="0.5"/>'
        )
    # Gravitational lensing arcs & glow
    parts.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 2.8:.1f}" fill="url(#bh_glow_{seed})"/>'
    )
    for k in range(1, 3 + det):
        rx, ry = r * (1.25 + k * 0.35), r * (0.42 + k * 0.12)
        op = max(0.18, 0.85 - k * 0.14)
        parts.append(
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" '
            f'transform="rotate({-14 + v * 6} {cx:.1f} {cy:.1f})" '
            f'stroke="{acc if k % 2 else acc2}" stroke-width="{2.2 - k * 0.25:.1f}" '
            f'opacity="{op:.2f}"/>'
        )
    # Photon ring + event horizon
    parts.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 1.18:.1f}" stroke="{acc}" '
        'stroke-width="2.4" opacity="0.9"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="#020617" stroke="{sub}" '
        'stroke-width="1.2"/>'
    )
    # Technical callout ticks
    parts.append(
        f'<line x1="{cx + r * 1.3:.1f}" y1="{cy - r * 1.1:.1f}" x2="{w - 28:.1f}" '
        f'y2="{cy - r * 1.4:.1f}" '
        f'stroke="{sub}" stroke-width="1.1" stroke-dasharray="4 3"/>'
        f'<text x="{w - 28:.1f}" y="{cy - r * 1.48:.1f}" text-anchor="end" fill="{txt}" '
        f'font-family="JetBrains Mono, monospace" font-size="10">R_s = 2GM/c^2</text>'
    )
    return _svg_doc(w, h, defs, "".join(parts))


def _orbital_trajectory(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx, cy = w * 0.48, h * 0.52
    rmax = min(w, h) * 0.42
    rng = np.random.default_rng(seed + v)
    parts: list[str] = [
        f'<line x1="20" y1="{cy:.1f}" x2="{w - 20}" y2="{cy:.1f}" stroke="{sub}" '
        'stroke-width="1" stroke-dasharray="4 6"/>',
        f'<line x1="{cx:.1f}" y1="20" x2="{cx:.1f}" y2="{h - 20}" stroke="{sub}" '
        'stroke-width="1" stroke-dasharray="4 6"/>',
    ]
    for idx in range(2 + det):
        rx = rmax * (0.35 + idx * 0.18)
        ry = rx * (0.58 + (idx % 2) * 0.18)
        ang = -18 + idx * 14 + v * 5
        parts.append(
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" '
            f'transform="rotate({ang} {cx:.1f} {cy:.1f})" stroke="{acc if idx == 1 else sub}" '
            f'stroke-width="{2.0 if idx == 1 else 1.2}" '
            f'stroke-dasharray="{"8 5" if idx % 2 else ""}"/>'
        )
        t = float(rng.uniform(0.2, math.tau - 0.2))
        px = cx + rx * math.cos(t)
        py = cy + ry * math.sin(t)
        parts.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5.5" fill="{acc2 if idx % 2 else acc}"/>'
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="11" stroke="{acc}" stroke-width="1" '
            'opacity="0.45"/>'
        )
    parts.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rmax * 0.16:.1f}" fill="{surf}" '
        f'stroke="{acc}" stroke-width="2.2"/>'
        f'<text x="24" y="28" fill="{txt}" font-family="JetBrains Mono, monospace" '
        'font-size="10">APOAPSIS // DELTA-V</text>'
    )
    return _svg_doc(w, h, "", "".join(parts))


def _axial_turbine_cutaway(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cy = h * 0.52
    x0, x1 = w * 0.12, w * 0.88
    stages = 4 + det
    parts: list[str] = [
        # Outer shroud cutaway
        f'<path d="M{x0:.1f} {cy - h * 0.28:.1f} L{x0 + (x1 - x0) * 0.35:.1f} {cy - h * 0.18:.1f} '
        f"L{x1:.1f} {cy - h * 0.22:.1f} L{x1:.1f} {cy + h * 0.22:.1f} "
        f'L{x0 + (x1 - x0) * 0.35:.1f} {cy + h * 0.18:.1f} L{x0:.1f} {cy + h * 0.28:.1f} Z" '
        f'fill="{surf}" fill-opacity="0.55" stroke="{sub}" stroke-width="2"/>',
        # Central rotor shaft
        f'<rect x="{x0 + 18:.1f}" y="{cy - 10:.1f}" width="{(x1 - x0) - 36:.1f}" height="20" '
        f'rx="6" fill="{acc2}" fill-opacity="0.35" stroke="{acc}" stroke-width="1.8"/>',
    ]
    for s in range(stages):
        sx = x0 + 36 + (s / max(1, stages - 1)) * (x1 - x0 - 72)
        bh = h * (0.24 - 0.08 * math.sin(s / max(1, stages - 1) * math.pi))
        col = acc if s % 2 == 0 else txt
        parts.append(
            f'<rect x="{sx - 5:.1f}" y="{cy - bh:.1f}" width="10" height="{bh - 12:.1f}" '
            f'rx="3" fill="{col}" fill-opacity="0.72" stroke="{sub}" stroke-width="1"/>'
            f'<rect x="{sx - 5:.1f}" y="{cy + 12:.1f}" width="10" height="{bh - 12:.1f}" '
            f'rx="3" fill="{col}" fill-opacity="0.48" stroke="{sub}" stroke-width="1"/>'
        )
    parts.append(
        f'<line x1="{x0 - 16:.1f}" y1="{cy:.1f}" x2="{x1 + 16:.1f}" y2="{cy:.1f}" '
        f'stroke="{acc}" stroke-width="1.2" stroke-dasharray="6 4"/>'
        f'<text x="{x0:.1f}" y="28" fill="{txt}" font-family="JetBrains Mono, monospace" '
        'font-size="10">'
        f"AXIAL COMPRESSOR // {stages}-STAGE</text>"
    )
    return _svg_doc(w, h, "", "".join(parts))


def _neural_topology(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    layers = [3, 4 + det, 4 + det, 3]
    rng = np.random.default_rng(seed + v)
    coords: list[list[tuple[float, float]]] = []
    for li, count in enumerate(layers):
        lx = w * (0.14 + 0.72 * (li / max(1, len(layers) - 1)))
        col_pts = [(lx, h * (0.18 + 0.64 * (ni / max(1, count - 1)))) for ni in range(count)]
        coords.append(col_pts)
    parts: list[str] = []
    for li in range(len(coords) - 1):
        for x1, y1 in coords[li]:
            for x2, y2 in coords[li + 1]:
                wt = float(rng.uniform(0.15, 0.95))
                parts.append(
                    f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                    f'stroke="{acc if wt > 0.72 else sub}" stroke-width="{0.7 + wt * 1.4:.1f}" '
                    f'opacity="{0.2 + wt * 0.55:.2f}"/>'
                )
    for li, col_pts in enumerate(coords):
        for nx, ny in col_pts:
            fill_c = acc if li in (0, len(coords) - 1) else surf
            parts.append(
                f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="9" fill="{fill_c}" '
                f'stroke="{acc2}" stroke-width="2"/>'
            )
    parts.append(
        f'<text x="22" y="{h - 14}" fill="{txt}" font-family="JetBrains Mono, monospace" '
        'font-size="10">'
        f"TRANSFORMER TOPOLOGY // {sum(layers)} NODES</text>"
    )
    return _svg_doc(w, h, "", "".join(parts))


def _isometric_datacenter(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    parts: list[str] = []
    cols = 2 + det
    cx, base_y = w * 0.5, h * 0.74
    dx, dy = min(w, h) * 0.14, min(w, h) * 0.08
    for r in range(2):
        for c in range(cols):
            ox = cx + (c - r - (cols - 2) * 0.5) * dx
            oy = base_y + (c + r - 1) * dy * 0.85
            rh = min(w, h) * (0.28 + ((c + r + v) % 3) * 0.05)
            # Isometric rack faces
            parts.append(
                f'<polygon points="{ox:.1f},{oy:.1f} {ox + dx * 0.45:.1f},{oy - dy * 0.45:.1f} '
                f'{ox + dx * 0.45:.1f},{oy - dy * 0.45 - rh:.1f} {ox:.1f},{oy - rh:.1f}" '
                f'fill="{surf}" stroke="{sub}" stroke-width="1.4"/>'
                f'<polygon points="{ox:.1f},{oy:.1f} {ox - dx * 0.45:.1f},{oy - dy * 0.45:.1f} '
                f'{ox - dx * 0.45:.1f},{oy - dy * 0.45 - rh:.1f} {ox:.1f},{oy - rh:.1f}" '
                f'fill="{surf}" fill-opacity="0.72" stroke="{sub}" stroke-width="1.4"/>'
                f'<polygon points="{ox:.1f},{oy - rh:.1f} '
                f"{ox + dx * 0.45:.1f},{oy - dy * 0.45 - rh:.1f} "
                f"{ox:.1f},{oy - dy * 0.9 - rh:.1f} "
                f'{ox - dx * 0.45:.1f},{oy - dy * 0.45 - rh:.1f}" '
                f'fill="{acc if (c + r) % 2 == 0 else acc2}" fill-opacity="0.45" '
                f'stroke="{acc}" stroke-width="1.2"/>'
            )
    return _svg_doc(w, h, "", "".join(parts))


def _signal_oscilloscope(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    pad = 28.0
    gw, gh = w - 2 * pad, h - 2 * pad
    parts: list[str] = [
        f'<rect x="{pad:.1f}" y="{pad:.1f}" width="{gw:.1f}" height="{gh:.1f}" rx="12" '
        f'fill="{surf}" fill-opacity="0.65" stroke="{sub}" stroke-width="1.8"/>'
    ]
    for i in range(1, 8):
        gx = pad + gw * i / 8.0
        parts.append(
            f'<line x1="{gx:.1f}" y1="{pad:.1f}" x2="{gx:.1f}" y2="{pad + gh:.1f}" '
            f'stroke="{sub}" opacity="0.35"/>'
        )
    for j in range(1, 6):
        gy = pad + gh * j / 6.0
        parts.append(
            f'<line x1="{pad:.1f}" y1="{gy:.1f}" x2="{pad + gw:.1f}" y2="{gy:.1f}" '
            f'stroke="{sub}" opacity="0.35"/>'
        )
    for ch in range(1 + det // 2):
        pts: list[str] = []
        freq = 2.5 + ch * 1.4 + (v % 3) * 0.4
        amp = gh * (0.28 - ch * 0.08)
        for s in range(96):
            frac = s / 95.0
            px = pad + frac * gw
            py = (
                pad
                + gh * 0.5
                - amp
                * math.sin(frac * math.tau * freq + seed * 0.3)
                * math.exp(-abs(frac - 0.5) * 1.4)
            )
            pts.append(f"{px:.1f},{py:.1f}")
        parts.append(
            f'<polyline points="{" ".join(pts)}" stroke="{acc if ch == 0 else acc2}" '
            f'stroke-width="{2.6 - ch * 0.6:.1f}"/>'
        )
    parts.append(
        f'<text x="{pad + 12:.1f}" y="{pad + 20:.1f}" fill="{txt}" font-family="JetBrains '
        'Mono, monospace" font-size="10">CH1 2.4GHz // TRIG LOCK</text>'
    )
    return _svg_doc(w, h, "", "".join(parts))


def _microchip_die(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    side = min(w, h) * 0.62
    x0, y0 = (w - side) * 0.5, (h - side) * 0.5
    parts: list[str] = [
        f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{side:.1f}" height="{side:.1f}" rx="14" '
        f'fill="{surf}" stroke="{acc}" stroke-width="2.2"/>'
    ]
    pins = 5 + det * 2
    for i in range(pins):
        frac = (i + 0.5) / pins
        px = x0 + frac * side
        py = y0 + frac * side
        parts.append(
            f'<line x1="{px:.1f}" y1="{y0 - 18:.1f}" x2="{px:.1f}" y2="{y0:.1f}" '
            f'stroke="{sub}" stroke-width="2"/>'
            f'<line x1="{px:.1f}" y1="{y0 + side:.1f}" x2="{px:.1f}" '
            f'y2="{y0 + side + 18:.1f}" stroke="{sub}" stroke-width="2"/>'
            f'<line x1="{x0 - 18:.1f}" y1="{py:.1f}" x2="{x0:.1f}" y2="{py:.1f}" '
            f'stroke="{sub}" stroke-width="2"/>'
            f'<line x1="{x0 + side:.1f}" y1="{py:.1f}" x2="{x0 + side + 18:.1f}" '
            f'y2="{py:.1f}" stroke="{sub}" stroke-width="2"/>'
        )
    grid = 2 + det
    pad_in = side * 0.14
    cell = (side - 2 * pad_in) / grid
    for r in range(grid):
        for c in range(grid):
            fill_c = acc if (r + c + v) % 3 == 0 else acc2
            parts.append(
                f'<rect x="{x0 + pad_in + c * cell + 3:.1f}" y="{y0 + pad_in + r * cell + 3:.1f}" '
                f'width="{cell - 6:.1f}" height="{cell - 6:.1f}" rx="4" '
                f'fill="{fill_c}" fill-opacity="0.32" stroke="{fill_c}" stroke-width="1.2"/>'
            )
    return _svg_doc(w, h, "", "".join(parts))


def _quantum_bloch_sphere(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx, cy = w * 0.5, h * 0.5
    r = min(w, h) * 0.36
    ang = math.radians(38 + (seed + v * 17) % 40)
    vx, vy = cx + r * 0.72 * math.sin(ang), cy - r * 0.72 * math.cos(ang)
    parts: list[str] = [
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{surf}" '
        f'fill-opacity="0.4" stroke="{sub}" stroke-width="1.8"/>',
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r:.1f}" ry="{r * 0.32:.1f}" '
        f'stroke="{sub}" stroke-width="1.4" stroke-dasharray="6 4"/>',
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r * 0.36:.1f}" ry="{r:.1f}" '
        f'stroke="{sub}" stroke-width="1.2" opacity="0.6"/>',
        f'<line x1="{cx:.1f}" y1="{cy - r - 14:.1f}" x2="{cx:.1f}" y2="{cy + r + 14:.1f}" '
        f'stroke="{sub}" stroke-width="1.2"/>',
        f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{vx:.1f}" y2="{vy:.1f}" stroke="{acc}" '
        'stroke-width="3"/>',
        f'<circle cx="{vx:.1f}" cy="{vy:.1f}" r="6" fill="{acc2}" stroke="{txt}" '
        'stroke-width="1.5"/>',
        f'<text x="{cx + 8:.1f}" y="{cy - r - 6:.1f}" fill="{txt}" font-family="JetBrains '
        'Mono, monospace" font-size="11">|0&gt;</text>',
        f'<text x="{cx + 8:.1f}" y="{cy + r + 14:.1f}" fill="{txt}" '
        'font-family="JetBrains Mono, monospace" font-size="11">|1&gt;</text>',
    ]
    return _svg_doc(w, h, "", "".join(parts))


# ---------------------------------------------------------------------------
# Editorial & Print (8)
# ---------------------------------------------------------------------------


def _brutalist_monolith(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    parts: list[str] = [
        f'<rect x="{w * 0.14:.1f}" y="{h * 0.12:.1f}" width="{w * 0.42:.1f}" '
        f'height="{h * 0.78:.1f}" fill="{surf}" stroke="{txt}" stroke-width="3"/>',
        f'<polygon points="{w * 0.56:.1f},{h * 0.12:.1f} {w * 0.76:.1f},{h * 0.22:.1f} '
        f'{w * 0.76:.1f},{h * 0.90:.1f} {w * 0.56:.1f},{h * 0.90:.1f}" fill="{acc}" '
        f'fill-opacity="0.82" stroke="{txt}" stroke-width="2.5"/>',
    ]
    for i in range(3 + det):
        wy = h * (0.20 + i * 0.12)
        parts.append(
            f'<rect x="{w * 0.20:.1f}" y="{wy:.1f}" width="{w * 0.28:.1f}" '
            f'height="{h * 0.045:.1f}" fill="{txt}" opacity="0.85"/>'
        )
    parts.append(
        f'<line x1="{w * 0.08:.1f}" y1="{h * 0.90:.1f}" x2="{w * 0.92:.1f}" '
        f'y2="{h * 0.90:.1f}" stroke="{txt}" stroke-width="4"/>'
    )
    return _svg_doc(w, h, "", "".join(parts))


def _bauhaus_composition(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    r = min(w, h) * 0.26
    parts: list[str] = [
        f'<rect x="{w * 0.12:.1f}" y="{h * 0.14:.1f}" width="{w * 0.34:.1f}" '
        f'height="{h * 0.72:.1f}" fill="{surf}" stroke="{sub}" stroke-width="2"/>',
        f'<circle cx="{w * 0.58:.1f}" cy="{h * 0.42:.1f}" r="{r:.1f}" fill="{acc}" '
        'fill-opacity="0.88"/>',
        f'<polygon points="{w * 0.24:.1f},{h * 0.84:.1f} {w * 0.52:.1f},{h * 0.34:.1f} '
        f'{w * 0.80:.1f},{h * 0.84:.1f}" fill="{acc2}" fill-opacity="0.72"/>',
        f'<line x1="{w * 0.10:.1f}" y1="{h * 0.62:.1f}" x2="{w * 0.90:.1f}" '
        f'y2="{h * 0.62:.1f}" stroke="{txt}" stroke-width="3.5"/>',
    ]
    return _svg_doc(w, h, "", "".join(parts))


def _art_deco_archway(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx = w * 0.5
    parts: list[str] = []
    for k in range(3 + det):
        inset = 18 + k * 20
        aw = max(40.0, w - 2 * inset)
        parts.append(
            f'<path d="M{cx - aw / 2:.1f} {h - 20:.1f} V{inset + aw / 2:.1f} '
            f"A{aw / 2:.1f} {aw / 2:.1f} 0 0 1 {cx + aw / 2:.1f} {inset + aw / 2:.1f} "
            f'V{h - 20:.1f}" stroke="{acc if k % 2 == 0 else acc2}" '
            f'stroke-width="{2.6 - k * 0.25:.1f}"/>'
        )
    # Sunburst rays
    for a in range(-60, 61, 15):
        rad = math.radians(a - 90)
        parts.append(
            f'<line x1="{cx:.1f}" y1="{h * 0.48:.1f}" '
            f'x2="{cx + min(w, h) * 0.38 * math.cos(rad):.1f}" '
            f'y2="{h * 0.48 + min(w, h) * 0.38 * math.sin(rad):.1f}" '
            f'stroke="{acc}" stroke-width="1.2" opacity="0.65"/>'
        )
    return _svg_doc(w, h, "", "".join(parts))


def _botanical_still_life(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx = w * 0.5
    halo_r = min(w, h) * 0.32
    parts: list[str] = [
        # Soft risograph sun/moon disc behind botanical stems (frameless by default)
        f'<circle cx="{cx + w * 0.04:.1f}" cy="{h * 0.44:.1f}" r="{halo_r:.1f}" '
        f'fill="{acc2}" fill-opacity="0.16"/>',
        f'<circle cx="{cx + w * 0.04:.1f}" cy="{h * 0.44:.1f}" r="{halo_r * 0.72:.1f}" '
        f'stroke="{acc2}" stroke-width="0.9" stroke-dasharray="3 4" opacity="0.5"/>',
    ]

    def _leaf(lx: float, ly: float, angle_deg: float, length: float, fill_col: str) -> str:
        rad = math.radians(angle_deg)
        ca, sa = math.cos(rad), math.sin(rad)
        tx, ty = lx + length * ca, ly + length * sa
        nx, ny = -sa * length * 0.28, ca * length * 0.28
        mx, my = lx + length * 0.46 * ca, ly + length * 0.46 * sa
        return (
            f'<path d="M{lx:.1f} {ly:.1f} '
            f"Q{mx + nx:.1f} {my + ny:.1f} {tx:.1f} {ty:.1f} "
            f'Q{mx - nx:.1f} {my - ny:.1f} {lx:.1f} {ly:.1f} Z" '
            f'fill="{fill_col}" fill-opacity="0.62" stroke="{txt}" stroke-width="1.05"/>'
            f'<line x1="{lx:.1f}" y1="{ly:.1f}" x2="{lx + length * 0.78 * ca:.1f}" '
            f'y2="{ly + length * 0.78 * sa:.1f}" stroke="{txt}" stroke-width="0.7" opacity="0.55"/>'
        )

    # Primary arching stem + two delicate secondary branches
    base_y = h * 0.87
    parts.append(
        f'<path d="M{cx - w * 0.04:.1f} {base_y:.1f} '
        f"C{cx - w * 0.10:.1f} {h * 0.62:.1f} {cx + w * 0.09:.1f} {h * 0.42:.1f} "
        f'{cx + w * 0.02:.1f} {h * 0.16:.1f}" '
        f'stroke="{txt}" stroke-width="1.9" stroke-linecap="round"/>'
    )
    parts.append(
        f'<path d="M{cx - w * 0.05:.1f} {h * 0.72:.1f} '
        f"C{cx - w * 0.18:.1f} {h * 0.58:.1f} {cx - w * 0.22:.1f} {h * 0.42:.1f} "
        f'{cx - w * 0.16:.1f} {h * 0.28:.1f}" '
        f'stroke="{txt}" stroke-width="1.35" stroke-linecap="round" opacity="0.88"/>'
    )
    parts.append(
        f'<path d="M{cx + w * 0.02:.1f} {h * 0.56:.1f} '
        f"C{cx + w * 0.16:.1f} {h * 0.48:.1f} {cx + w * 0.23:.1f} {h * 0.36:.1f} "
        f'{cx + w * 0.20:.1f} {h * 0.24:.1f}" '
        f'stroke="{txt}" stroke-width="1.25" stroke-linecap="round" opacity="0.88"/>'
    )

    # Paired leaves along primary stem
    n_pairs = 4 + det
    for i in range(n_pairs):
        t = 0.18 + 0.68 * (i / max(1, n_pairs - 1))
        sy = base_y - (base_y - h * 0.18) * t
        sx = cx + math.sin(t * math.pi * 1.35 + (seed % 5) * 0.15) * w * 0.045
        sz = min(w, h) * (0.14 - 0.055 * t)
        col_l = acc if i % 2 == 0 else acc2
        col_r = acc2 if i % 2 == 0 else acc
        parts.append(_leaf(sx, sy, -142 + i * 4, sz, col_l))
        parts.append(_leaf(sx, sy - 4, -38 - i * 4, sz * 0.92, col_r))

    # Secondary branch leaves & delicate terminal buds
    for bx, by, ang, sz, col in (
        (cx - w * 0.14, h * 0.46, -155, min(w, h) * 0.11, acc),
        (cx - w * 0.17, h * 0.36, -118, min(w, h) * 0.095, acc2),
        (cx + w * 0.14, h * 0.44, -22, min(w, h) * 0.105, acc),
        (cx + w * 0.19, h * 0.33, -55, min(w, h) * 0.09, acc2),
    ):
        parts.append(_leaf(bx, by, ang, sz, col))
    for bud_x, bud_y, br in (
        (cx + w * 0.02, h * 0.155, 4.2),
        (cx - w * 0.16, h * 0.275, 3.6),
        (cx + w * 0.20, h * 0.235, 3.4),
    ):
        parts.append(
            f'<circle cx="{bud_x:.1f}" cy="{bud_y:.1f}" r="{br:.1f}" '
            f'fill="{acc}" stroke="{txt}" stroke-width="1.0"/>'
        )
    # Subtle archival specimen baseline
    parts.append(
        f'<line x1="{w * 0.24:.1f}" y1="{base_y:.1f}" x2="{w * 0.76:.1f}" y2="{base_y:.1f}" '
        f'stroke="{sub}" stroke-width="1.0" opacity="0.7"/>'
    )
    return _svg_doc(w, h, "", "".join(parts))


def _vinyl_turntable(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx, cy = w * 0.44, h * 0.52
    r = min(w, h) * 0.36
    parts: list[str] = [
        f'<rect x="{w * 0.08:.1f}" y="{h * 0.12:.1f}" width="{w * 0.84:.1f}" '
        f'height="{h * 0.76:.1f}" rx="18" fill="{surf}" stroke="{sub}" stroke-width="2"/>',
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="#0F172A" stroke="{sub}" '
        'stroke-width="2"/>',
    ]
    for k in range(1, 3 + det):
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * (0.38 + k * 0.11):.1f}" '
            f'stroke="{txt}" stroke-width="0.9" opacity="0.24"/>'
        )
    parts.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.30:.1f}" fill="{acc}"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5" fill="#0F172A"/>'
        # Tonearm
        f'<circle cx="{w * 0.80:.1f}" cy="{h * 0.26:.1f}" r="14" fill="{acc2}" '
        f'stroke="{txt}" stroke-width="1.8"/>'
        f'<line x1="{w * 0.80:.1f}" y1="{h * 0.26:.1f}" x2="{cx + r * 0.58:.1f}" '
        f'y2="{cy + r * 0.36:.1f}" stroke="{txt}" stroke-width="4" '
        'stroke-linecap="round"/>'
    )
    return _svg_doc(w, h, "", "".join(parts))


def _craft_coffee_emblem(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx, cy = w * 0.5, h * 0.52
    r = min(w, h) * 0.38
    parts: list[str] = [
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{surf}" stroke="{acc}" '
        'stroke-width="3"/>',
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.86:.1f}" stroke="{sub}" '
        'stroke-width="1.4" stroke-dasharray="5 4"/>',
        # Cup silhouette
        f'<path d="M{cx - r * 0.38:.1f} {cy - r * 0.08:.1f} H{cx + r * 0.34:.1f} '
        f"V{cy + r * 0.22:.1f} A{r * 0.36:.1f} {r * 0.32:.1f} 0 0 1 {cx - r * 0.38:.1f} "
        f'{cy + r * 0.22:.1f} Z" '
        f'fill="{acc}" stroke="{txt}" stroke-width="2"/>',
        f'<path d="M{cx + r * 0.34:.1f} {cy:.1f} H{cx + r * 0.48:.1f} A12 12 0 0 1 '
        f'{cx + r * 0.34:.1f} {cy + r * 0.24:.1f}" stroke="{txt}" stroke-width="2.5"/>',
    ]
    for s in (-1, 0, 1):
        sx = cx + s * 16
        parts.append(
            f'<path d="M{sx:.1f} {cy - r * 0.16:.1f} Q{sx - 8:.1f} {cy - r * 0.32:.1f} '
            f'{sx + 4:.1f} {cy - r * 0.46:.1f}" '
            f'stroke="{acc2}" stroke-width="2.2" stroke-linecap="round"/>'
        )
    return _svg_doc(w, h, "", "".join(parts))


def _world_meridian_globe(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx, cy = w * 0.5, h * 0.5
    r = min(w, h) * 0.38
    parts: list[str] = [
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{surf}" '
        f'fill-opacity="0.45" stroke="{acc}" stroke-width="2.2"/>'
    ]
    for f in (0.28, 0.58, 0.84):
        parts.append(
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r * f:.1f}" ry="{r:.1f}" '
            f'stroke="{sub}" stroke-width="1.2"/>'
        )
    for k in range(-2, 3):
        yy = cy + k * r * 0.32
        half = math.sqrt(max(0.0, r * r - (yy - cy) ** 2))
        parts.append(
            f'<line x1="{cx - half:.1f}" y1="{yy:.1f}" x2="{cx + half:.1f}" y2="{yy:.1f}" '
            f'stroke="{sub}" stroke-width="1.1"/>'
        )
    parts.append(
        f'<path d="M{cx - r * 0.65:.1f} {cy + r * 0.15:.1f} Q{cx:.1f} {cy - r * 0.55:.1f} '
        f'{cx + r * 0.68:.1f} {cy - r * 0.12:.1f}" '
        f'stroke="{acc2}" stroke-width="2.6" stroke-dasharray="6 3"/>'
    )
    return _svg_doc(w, h, "", "".join(parts))


def _editorial_architecture(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    parts: list[str] = [
        f'<path d="M{w * 0.16:.1f} {h * 0.88:.1f} V{h * 0.30:.1f} L{w * 0.50:.1f} {h * 0.16:.1f} '
        f'L{w * 0.84:.1f} {h * 0.30:.1f} V{h * 0.88:.1f}" fill="{surf}" '
        f'fill-opacity="0.55" stroke="{txt}" stroke-width="2.2"/>',
    ]
    cols = 4 + det
    for i in range(cols):
        cx = w * (0.24 + 0.52 * i / max(1, cols - 1))
        parts.append(
            f'<rect x="{cx - 7:.1f}" y="{h * 0.36:.1f}" width="14" '
            f'height="{h * 0.52:.1f}" fill="{acc if i % 2 == 0 else acc2}" '
            f'fill-opacity="0.55" stroke="{txt}" stroke-width="1.2"/>'
        )
    return _svg_doc(w, h, "", "".join(parts))


# ---------------------------------------------------------------------------
# Expressive & Motion (6)
# ---------------------------------------------------------------------------


def _synthwave_horizon(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx, hy = w * 0.5, h * 0.58
    sr = min(w, h) * 0.25
    defs = (
        f'<linearGradient id="sw_sky_{seed}" x1="0%" y1="0%" x2="0%" y2="100%">'
        f'<stop offset="0%" stop-color="{surf}" stop-opacity="0.05"/>'
        f'<stop offset="52%" stop-color="{acc2}" stop-opacity="0.24"/>'
        f'<stop offset="100%" stop-color="{acc}" stop-opacity="0.42"/>'
        "</linearGradient>"
        f'<linearGradient id="sw_sun_{seed}" x1="0%" y1="0%" x2="0%" y2="100%">'
        '<stop offset="0%" stop-color="#FDE047"/>'
        f'<stop offset="42%" stop-color="{acc}"/>'
        '<stop offset="76%" stop-color="#F43F5E"/>'
        f'<stop offset="100%" stop-color="{acc2}"/>'
        "</linearGradient>"
        f'<linearGradient id="sw_mtn_{seed}" x1="0%" y1="0%" x2="0%" y2="100%">'
        f'<stop offset="0%" stop-color="{acc2}" stop-opacity="0.75"/>'
        f'<stop offset="100%" stop-color="{surf}" stop-opacity="0.96"/>'
        "</linearGradient>"
    )
    parts: list[str] = [
        # Sunset sky glow band above horizon
        f'<rect x="0" y="0" width="{w}" height="{hy:.1f}" fill="url(#sw_sky_{seed})"/>',
    ]
    # Crisp starfield in upper sky
    for i in range(10 + det * 4):
        sx = ((i * 97 + seed * 31) % 94 + 3) / 100.0 * w
        sy = ((i * 53 + seed * 17) % 36 + 4) / 100.0 * h
        parts.append(
            f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{1.0 + (i % 2) * 0.6:.1f}" '
            f'fill="{txt}" opacity="{0.35 + (i % 3) * 0.2:.2f}"/>'
        )
    # Multi-stop sunset sun disc + progressive horizon scanline slices
    sun_cy = hy - sr * 0.34
    parts.append(
        f'<circle cx="{cx:.1f}" cy="{sun_cy:.1f}" r="{sr * 1.18:.1f}" '
        f'fill="{acc}" fill-opacity="0.14"/>'
        f'<circle cx="{cx:.1f}" cy="{sun_cy:.1f}" r="{sr:.1f}" fill="url(#sw_sun_{seed})"/>'
    )
    for s in range(5):
        sy = hy - sr * 0.04 - s * (sr * 0.14)
        parts.append(
            f'<line x1="{cx - sr:.1f}" y1="{sy:.1f}" x2="{cx + sr:.1f}" y2="{sy:.1f}" '
            f'stroke="{surf}" stroke-width="{2.0 + (4 - s) * 0.9:.1f}"/>'
        )
    # Far + near low-poly faceted mountain ridge silhouettes behind the horizon
    far_pts = [
        (0.0, hy),
        (w * 0.10, hy - h * 0.12),
        (w * 0.22, hy - h * 0.06),
        (w * 0.34, hy - h * 0.18),
        (w * 0.46, hy - h * 0.05),
        (w * 0.58, hy - h * 0.09),
        (w * 0.72, hy - h * 0.17),
        (w * 0.86, hy - h * 0.08),
        (w * 0.94, hy - h * 0.13),
        (float(w), hy),
    ]
    far_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in far_pts)
    parts.append(
        f'<polygon points="{far_str}" fill="{surf}" fill-opacity="0.72" '
        f'stroke="{acc2}" stroke-width="1.1" opacity="0.85"/>'
    )
    near_peaks = [
        (0.0, hy, w * 0.14, hy - h * 0.15, w * 0.28, hy),
        (w * 0.18, hy, w * 0.32, hy - h * 0.11, w * 0.44, hy),
        (w * 0.56, hy, w * 0.70, hy - h * 0.13, w * 0.84, hy),
        (w * 0.74, hy, w * 0.88, hy - h * 0.16, float(w), hy),
    ]
    for x0, y0, xp, yp, x1, y1 in near_peaks:
        parts.append(
            f'<polygon points="{x0:.1f},{y0:.1f} {xp:.1f},{yp:.1f} {x1:.1f},{y1:.1f}" '
            f'fill="url(#sw_mtn_{seed})" stroke="{acc}" stroke-width="1.25"/>'
            f'<polygon points="{xp:.1f},{yp:.1f} {x1:.1f},{y1:.1f} {(xp + x1) * 0.5:.1f},{y1:.1f}" '
            f'fill="{surf}" fill-opacity="0.45"/>'
        )
    # Perspective neon grid floor
    parts.append(
        f'<line x1="0" y1="{hy:.1f}" x2="{w}" y2="{hy:.1f}" stroke="{acc}" stroke-width="2.4"/>'
    )
    for k in range(1, 6 + det):
        gy = hy + (h - hy) * ((k / (6 + det)) ** 1.65)
        parts.append(
            f'<line x1="0" y1="{gy:.1f}" x2="{w}" y2="{gy:.1f}" stroke="{acc2}" '
            f'stroke-width="1.15" opacity="{0.35 + 0.45 * (k / (6 + det)):.2f}"/>'
        )
    for k in range(-5, 6):
        parts.append(
            f'<line x1="{cx + k * 24:.1f}" y1="{hy:.1f}" x2="{cx + k * 145:.1f}" y2="{h}" '
            f'stroke="{acc}" stroke-width="1.1" opacity="0.58"/>'
        )
    return _svg_doc(w, h, defs, "".join(parts))


def _y2k_chrome_star(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx, cy = w * 0.5, h * 0.5
    r = min(w, h) * 0.38
    pts: list[str] = []
    spikes = 8
    for i in range(spikes * 2):
        ang = i * math.pi / spikes
        rad = r if i % 2 == 0 else r * 0.22
        pts.append(f"{cx + rad * math.cos(ang):.1f},{cy + rad * math.sin(ang):.1f}")
    parts: list[str] = [
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r * 1.15:.1f}" ry="{r * 0.34:.1f}" '
        f'transform="rotate(-22 {cx:.1f} {cy:.1f})" stroke="{acc2}" stroke-width="2.2"/>',
        f'<polygon points="{" ".join(pts)}" fill="{acc}" fill-opacity="0.88" '
        f'stroke="{txt}" stroke-width="2"/>',
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.14:.1f}" fill="{surf}" '
        f'stroke="{txt}" stroke-width="1.6"/>',
    ]
    return _svg_doc(w, h, "", "".join(parts))


def _topographic_terrain(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    parts: list[str] = []
    rings = 6 + det * 2
    cx, cy = w * (0.46 + (v % 3) * 0.04), h * 0.52
    for k in range(1, rings + 1):
        frac = k / rings
        pts: list[str] = []
        for s in range(48):
            ang = s / 48.0 * math.tau
            wobble = 1.0 + 0.16 * math.sin(3 * ang + seed) + 0.09 * math.cos(5 * ang - k * 0.4)
            rx = w * 0.42 * frac * wobble
            ry = h * 0.38 * frac * wobble
            pts.append(f"{cx + rx * math.cos(ang):.1f},{cy + ry * math.sin(ang):.1f}")
        parts.append(
            f'<polygon points="{" ".join(pts)}" stroke="{acc if k % 3 == 0 else sub}" '
            f'stroke-width="{1.8 if k % 3 == 0 else 1.0}" opacity="{0.35 + 0.55 * frac:.2f}"/>'
        )
    return _svg_doc(w, h, "", "".join(parts))


def _parametric_ribbons(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    parts: list[str] = []
    n_lines = 8 + det * 3
    for i in range(n_lines):
        phase = i * 0.22 + seed * 0.1
        pts: list[str] = []
        for s in range(40):
            frac = s / 39.0
            px = 16 + frac * (w - 32)
            py = (
                h * 0.5
                + h * 0.28 * math.sin(frac * math.tau * 1.4 + phase)
                + (i - n_lines / 2) * 5.0
            )
            pts.append(f"{px:.1f},{py:.1f}")
        col = acc if i % 2 == 0 else acc2
        parts.append(
            f'<polyline points="{" ".join(pts)}" stroke="{col}" stroke-width="1.6" '
            f'opacity="{0.35 + 0.5 * (i / n_lines):.2f}"/>'
        )
    return _svg_doc(w, h, "", "".join(parts))


def _kinetic_grid_tunnel(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx, cy = w * 0.5, h * 0.5
    parts: list[str] = []
    frames = 6 + det * 2
    for i in range(1, frames + 1):
        frac = (i / frames) ** 1.35
        rw, rh = w * 0.88 * frac, h * 0.84 * frac
        parts.append(
            f'<rect x="{cx - rw / 2:.1f}" y="{cy - rh / 2:.1f}" width="{rw:.1f}" height="{rh:.1f}" '
            f'stroke="{acc if i % 2 else acc2}" stroke-width="{1.0 + frac * 1.5:.1f}" '
            f'opacity="{0.25 + 0.7 * frac:.2f}"/>'
        )
    for sx, sy in ((0, 0), (w, 0), (0, h), (w, h)):
        parts.append(
            f'<line x1="{sx}" y1="{sy}" x2="{cx:.1f}" y2="{cy:.1f}" stroke="{sub}" '
            'stroke-width="1.1" opacity="0.5"/>'
        )
    return _svg_doc(w, h, "", "".join(parts))


def _geometric_prism(
    w: int, h: int, acc: str, acc2: str, sub: str, surf: str, txt: str, seed: int, det: int, v: int
) -> str:
    cx, cy = w * 0.5, h * 0.54
    s = min(w, h) * 0.34
    top = (cx, cy - s)
    left = (cx - s * 0.92, cy + s * 0.72)
    right = (cx + s * 0.92, cy + s * 0.72)
    parts: list[str] = [
        # Incoming white/accent beam
        f'<line x1="16" y1="{cy + s * 0.18:.1f}" x2="{cx - s * 0.36:.1f}" '
        f'y2="{cy - s * 0.04:.1f}" stroke="{txt}" stroke-width="3.2"/>',
        # Dispersed spectrum rays
        f'<line x1="{cx + s * 0.32:.1f}" y1="{cy - s * 0.08:.1f}" x2="{w - 16}" '
        f'y2="{cy - s * 0.34:.1f}" stroke="{acc}" stroke-width="3.2"/>',
        f'<line x1="{cx + s * 0.36:.1f}" y1="{cy:.1f}" x2="{w - 16}" '
        f'y2="{cy + s * 0.02:.1f}" stroke="{acc2}" stroke-width="3.2"/>',
        f'<line x1="{cx + s * 0.40:.1f}" y1="{cy + s * 0.08:.1f}" x2="{w - 16}" '
        f'y2="{cy + s * 0.36:.1f}" stroke="{txt}" stroke-width="2.6" opacity="0.75"/>',
        # Prism glass body
        f'<polygon points="{top[0]:.1f},{top[1]:.1f} {left[0]:.1f},{left[1]:.1f} '
        f'{right[0]:.1f},{right[1]:.1f}" '
        f'fill="{surf}" fill-opacity="0.72" stroke="{acc}" stroke-width="2.6"/>',
        f'<line x1="{top[0]:.1f}" y1="{top[1]:.1f}" x2="{cx:.1f}" y2="{left[1]:.1f}" '
        f'stroke="{sub}" stroke-width="1.2" opacity="0.6"/>',
    ]
    return _svg_doc(w, h, "", "".join(parts))


ILLUSTRATION_CATALOG: dict[str, _Builder] = {
    # Science & Tech (8)
    "black_hole_lensing": _black_hole_lensing,
    "orbital_trajectory": _orbital_trajectory,
    "axial_turbine_cutaway": _axial_turbine_cutaway,
    "neural_topology": _neural_topology,
    "isometric_datacenter": _isometric_datacenter,
    "signal_oscilloscope": _signal_oscilloscope,
    "microchip_die": _microchip_die,
    "quantum_bloch_sphere": _quantum_bloch_sphere,
    # Editorial & Print (8)
    "brutalist_monolith": _brutalist_monolith,
    "bauhaus_composition": _bauhaus_composition,
    "art_deco_archway": _art_deco_archway,
    "botanical_still_life": _botanical_still_life,
    "vinyl_turntable": _vinyl_turntable,
    "craft_coffee_emblem": _craft_coffee_emblem,
    "world_meridian_globe": _world_meridian_globe,
    "editorial_architecture": _editorial_architecture,
    # Expressive & Motion (6)
    "synthwave_horizon": _synthwave_horizon,
    "y2k_chrome_star": _y2k_chrome_star,
    "topographic_terrain": _topographic_terrain,
    "parametric_ribbons": _parametric_ribbons,
    "kinetic_grid_tunnel": _kinetic_grid_tunnel,
    "geometric_prism": _geometric_prism,
}


def list_illustrations() -> list[str]:
    """Return sorted names of all 22 bundled parametric SVG hero illustrations."""
    return sorted(ILLUSTRATION_CATALOG.keys())


def is_known_illustration(kind: str) -> bool:
    """Return ``True`` if ``kind`` matches a built-in parametric hero illustration."""
    return kind.strip().lower().replace("-", "_") in ILLUSTRATION_CATALOG


def suggest_illustrations(kind: str, *, n: int = 3) -> list[str]:
    """Return up to ``n`` closest built-in illustration names for an unknown slug."""
    slug = kind.strip().lower().replace("-", "_")
    matches = difflib.get_close_matches(slug, ILLUSTRATION_CATALOG.keys(), n=n, cutoff=0.3)
    for fallback in ("orbital_trajectory", "brutalist_monolith", "geometric_prism"):
        if len(matches) >= n:
            break
        if fallback not in matches:
            matches.append(fallback)
    return matches[:n]


def render_illustration_svg(
    kind: str,
    *,
    width: int = 480,
    height: int = 360,
    style: Style | str | None = None,
    seed: int = 42,
    detail: DetailLevel = "medium",
    variant: int = 0,
    accent: str | None = None,
    frame: FrameMode = "none",
) -> str | None:
    """Render a parametric multi-layered SVG hero illustration harmonized to ``style``.

    By default ``frame="none"`` renders frameless transparent SVG artwork with no
    outer card border ``<rect>`` so illustrations composite cleanly onto any surface.
    Pass ``frame="card"`` to add an archival double-hairline card frame.
    """
    slug = kind.strip().lower().replace("-", "_")
    builder = ILLUSTRATION_CATALOG.get(slug)
    if builder is None:
        return None
    st = style if isinstance(style, Style) else Style.get(style or "MidnightPro")
    acc = accent or st.palette.accent_bright
    acc2 = st.palette.accent
    sub = st.palette.border_subtle
    surf = st.palette.surface
    txt = st.palette.text_primary
    iw = max(64, int(width))
    ih = max(64, int(height))
    svg = builder(
        iw,
        ih,
        acc,
        acc2,
        sub,
        surf,
        txt,
        int(seed),
        _detail_factor(detail),
        int(variant),
    )
    if frame == "card":
        pad_x = iw * 0.04
        pad_y = ih * 0.04
        card_svg = (
            f'<rect data-os-illustration-frame="card" x="{pad_x:.1f}" y="{pad_y:.1f}" '
            f'width="{iw - 2 * pad_x:.1f}" height="{ih - 2 * pad_y:.1f}" rx="10" '
            f'fill="{surf}" fill-opacity="0.35" stroke="{sub}" stroke-width="1.2"/>'
        )
        if "</defs>" in svg:
            svg = svg.replace("</defs>", f"</defs>{card_svg}", 1)
        else:
            svg = svg.replace('fill="none">', f'fill="none">{card_svg}', 1)
    return svg


__all__ = [
    "ILLUSTRATION_CATALOG",
    "DetailLevel",
    "FrameMode",
    "is_known_illustration",
    "list_illustrations",
    "render_illustration_svg",
    "suggest_illustrations",
]
