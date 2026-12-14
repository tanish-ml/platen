"""Vector-native SVG chart compiler, greedy label dodging, dual Y-axis, bands, and ``FacetGrid``."""

from __future__ import annotations

import html as html_lib
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from PIL import Image

from openstudio.charts.core import _compute_y_domain, _fmt_tick, _resolve_style, _series_palette
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.styles.core import Style


def _esc(s: Any) -> str:
    return html_lib.escape(str(s))


def dodge_label_positions(
    ys: Sequence[float],
    *,
    min_gap: float = 16.0,
    y_min: float = 12.0,
    y_max: float = 400.0,
    iterations: int = 12,
) -> list[float]:
    """Deterministically separate colliding vertical label Y-positions within ``[y_min, y_max]``.

    Parameters
    ----------
    ys : Sequence[float]
        Desired Y coordinates of direct series labels or callout annotations.
    min_gap : float, default=16.0
        Minimum vertical center-to-center pixel spacing between adjacent labels.
    y_min : float, default=12.0
        Upper clamp boundary (minimum Y coordinate).
    y_max : float, default=400.0
        Lower clamp boundary (maximum Y coordinate).
    iterations : int, default=12
        Relaxation passes ensuring clean separation without oscillation.

    Returns
    -------
    list[float]
        Dodged Y coordinates in the original input order.
    """
    if len(ys) <= 1:
        return [max(y_min, min(y_max, float(y))) for y in ys]

    order = sorted(range(len(ys)), key=lambda i: float(ys[i]))
    pos = [max(y_min, min(y_max, float(ys[i]))) for i in order]

    for _ in range(iterations):
        moved = False
        for k in range(len(pos) - 1):
            gap = pos[k + 1] - pos[k]
            if gap < min_gap:
                push = (min_gap - gap) * 0.52
                pos[k] = max(y_min, pos[k] - push)
                pos[k + 1] = min(y_max, pos[k + 1] + push)
                moved = True
        # Final clamp pass from top and bottom
        for k in range(1, len(pos)):
            if pos[k] < pos[k - 1] + min_gap:
                pos[k] = min(y_max, pos[k - 1] + min_gap)
        for k in range(len(pos) - 2, -1, -1):
            if pos[k] > pos[k + 1] - min_gap:
                pos[k] = max(y_min, pos[k + 1] - min_gap)
        if not moved:
            break

    out = [0.0] * len(ys)
    for rank, orig_idx in enumerate(order):
        out[orig_idx] = round(pos[rank], 2)
    return out


def compute_header_and_legend_layout(
    *,
    width: int,
    pad_l: float,
    pad_r: float,
    title: str | None,
    series_names: Sequence[str],
    show_legend: bool,
) -> tuple[float, float, bool]:
    """Compute ``(pad_t, legend_y, legend_stacked)`` preventing title-vs-legend collisions."""
    if not title and not show_legend:
        return 28.0, 18.0, False
    if not show_legend:
        return 62.0, 18.0, False
    if not title:
        return 56.0, 18.0, False

    title_w = FontRegistry.measure_pil_text_width(
        title, family="sans", style=FontStyle.BOLD, font_size=21.0
    )
    legend_w = 0.0
    for name in series_names:
        tw = FontRegistry.measure_pil_text_width(name[:18], family="mono", font_size=11.0)
        legend_w += 10.0 + 7.0 + tw + 18.0 + 8.0
    avail = max(80.0, float(width) - pad_l - pad_r)
    if title_w + legend_w + 24.0 > avail:
        return 90.0, 48.0, True
    return 66.0, 18.0, False


def _svg_legend_pills(
    series_names: Sequence[str],
    palette: Sequence[str],
    st: Style,
    *,
    width: int,
    pad_l: float,
    pad_r: float,
    y: float,
    left_aligned: bool,
) -> str:
    parts: list[str] = []
    pills: list[tuple[str, str, float]] = []
    for name, col in zip(series_names, palette, strict=False):
        lbl = name[:18]
        tw = FontRegistry.measure_pil_text_width(lbl, family="mono", font_size=11.0)
        pills.append((lbl, col, 10.0 + 7.0 + tw + 18.0))

    if left_aligned:
        cx = pad_l
        for lbl, col, pw in pills:
            parts.append(
                f'<rect x="{cx:.1f}" y="{y:.1f}" width="{pw:.1f}" height="22" rx="11" '
                f'fill="{st.palette.surface}" stroke="{st.palette.border_subtle}" '
                f'stroke-width="1"/>'
                f'<circle cx="{cx + 12:.1f}" cy="{y + 11:.1f}" r="4.5" fill="{col}"/>'
                f'<text x="{cx + 22:.1f}" y="{y + 14.5:.1f}" '
                f'font-family="JetBrains Mono, monospace" font-size="11" '
                f'fill="{st.palette.text_primary}">{_esc(lbl)}</text>'
            )
            cx += pw + 8.0
    else:
        cursor_r = float(width) - pad_r
        for lbl, col, pw in reversed(pills):
            px = max(pad_l, cursor_r - pw)
            parts.append(
                f'<rect x="{px:.1f}" y="{y:.1f}" width="{pw:.1f}" height="22" rx="11" '
                f'fill="{st.palette.surface}" stroke="{st.palette.border_subtle}" '
                f'stroke-width="1"/>'
                f'<circle cx="{px + 12:.1f}" cy="{y + 11:.1f}" r="4.5" fill="{col}"/>'
                f'<text x="{px + 22:.1f}" y="{y + 14.5:.1f}" '
                f'font-family="JetBrains Mono, monospace" font-size="11" '
                f'fill="{st.palette.text_primary}">{_esc(lbl)}</text>'
            )
            cursor_r = px - 8.0
    return "".join(parts)


def render_line_chart_svg(chart: Any) -> str:
    """Compile a ``LineChart`` or ``AreaChart`` into crisp, resolution-independent SVG."""
    st = _resolve_style(chart.style)
    w, h = int(chart.width), int(chart.height)
    palette = _series_palette(st, chart.colors, len(chart.series) + (1 if chart.secondary_y else 0))
    all_names = list(chart.series.keys())
    if chart.secondary_y:
        all_names.extend(chart.secondary_y.keys())
    draw_legend = chart.show_legend if chart.show_legend is not None else (len(all_names) > 1)

    pad_l = 70.0
    pad_r = 76.0 if (chart.direct_labels or chart.secondary_y) else 28.0
    pad_t, legend_y, stacked = compute_header_and_legend_layout(
        width=w,
        pad_l=pad_l,
        pad_r=pad_r,
        title=chart.title,
        series_names=all_names,
        show_legend=draw_legend,
    )
    pad_b = 48.0
    plot_w = max(80.0, w - pad_l - pad_r)
    plot_h = max(80.0, h - pad_t - pad_b)

    n_pts = max(2, len(chart.labels))
    xs = [pad_l + (i / max(1, n_pts - 1)) * plot_w for i in range(len(chart.labels))]

    all_vals = [v for vals in chart.series.values() for v in vals]
    if chart.band_low:
        all_vals.extend(chart.band_low)
    if chart.band_high:
        all_vals.extend(chart.band_high)
    lo, hi = _compute_y_domain(
        all_vals or [0.0, 1.0],
        y_min=chart.y_min,
        y_max=chart.y_max,
        y_auto_domain=chart.y_auto_domain,
        clamp_zero=chart.clamp_zero,
    )

    parts: list[str] = []
    if not chart.transparent_bg:
        parts.append(
            f'<rect x="0" y="0" width="{w}" height="{h}" rx="12" fill="{st.palette.bg_primary}"/>'
        )
    if chart.title:
        avail_w = max(120.0, float(w) - pad_l - max(36.0, pad_r))
        title_fs = 20
        est_w = len(chart.title) * title_fs * 0.68
        if est_w > avail_w:
            title_fs = max(12, int(title_fs * (avail_w / est_w)))
        parts.append(
            f'<text x="{pad_l:.1f}" y="34" font-family="Inter, sans-serif" '
            f'font-size="{title_fs}" font-weight="700" fill="{st.palette.text_primary}">'
            f"{_esc(chart.title)}</text>"
        )
    if draw_legend:
        parts.append(
            _svg_legend_pills(
                all_names,
                palette,
                st,
                width=w,
                pad_l=pad_l,
                pad_r=pad_r,
                y=legend_y,
                left_aligned=stacked,
            )
        )

    # Optional shaded vertical event spans (vspans) & vertical reference lines (vlines)
    def _resolve_x_coord(raw_x: Any) -> float:
        if isinstance(raw_x, str) and raw_x in chart.labels:
            idx = chart.labels.index(raw_x)
            return xs[idx] if idx < len(xs) else pad_l
        idx_i = max(0, min(len(xs) - 1, int(raw_x))) if xs else 0
        return xs[idx_i] if xs else pad_l

    for vs in getattr(chart, "vspans", []) or []:
        x_start = _resolve_x_coord(vs.get("x0", vs.get("start", 0)))
        x_end = _resolve_x_coord(vs.get("x1", vs.get("end", max(0, len(xs) - 1))))
        if x_end < x_start:
            x_start, x_end = x_end, x_start
        v_col = str(vs.get("color") or st.palette.accent)
        v_op = float(vs.get("opacity", 0.14))
        parts.append(
            f'<rect x="{x_start:.1f}" y="{pad_t:.1f}" width="{max(6.0, x_end - x_start):.1f}" '
            f'height="{plot_h:.1f}" fill="{v_col}" opacity="{v_op:.2f}"/>'
        )
        if vs.get("label"):
            parts.append(
                f'<text x="{(x_start + x_end) / 2:.1f}" y="{pad_t + 14:.1f}" text-anchor="middle" '
                f'font-family="JetBrains Mono, monospace" font-size="10" font-weight="700" '
                f'fill="{v_col}">{_esc(str(vs["label"]))}</text>'
            )

    for vl in getattr(chart, "vlines", []) or []:
        vx = _resolve_x_coord(vl.get("x", 0))
        v_col = str(vl.get("color") or st.palette.accent_bright)
        parts.append(
            f'<line x1="{vx:.1f}" y1="{pad_t:.1f}" x2="{vx:.1f}" y2="{pad_t + plot_h:.1f}" '
            f'stroke="{v_col}" stroke-width="1.5" stroke-dasharray="5 4"/>'
        )
        if vl.get("label"):
            parts.append(
                f'<text x="{vx + 6:.1f}" y="{pad_t + 14:.1f}" '
                f'font-family="JetBrains Mono, monospace" '
                f'font-size="10" font-weight="700" fill="{v_col}">{_esc(str(vl["label"]))}</text>'
            )

    # Horizontal gridlines + primary Y ticks
    from openstudio.charts.editorial import format_chart_value

    y_fmt = getattr(chart, "y_format", None)
    for tick_i in range(5):
        frac = tick_i / 4.0
        gy = pad_t + plot_h * (1.0 - frac)
        parts.append(
            f'<line x1="{pad_l:.1f}" y1="{gy:.1f}" x2="{pad_l + plot_w:.1f}" y2="{gy:.1f}" '
            f'stroke="{st.palette.border_subtle}" stroke-width="1" opacity="0.65"/>'
            f'<text x="{pad_l - 10:.1f}" y="{gy + 4:.1f}" text-anchor="end" '
            f'font-family="JetBrains Mono, monospace" font-size="11" '
            f'fill="{st.palette.text_secondary}">'
            f"{_esc(format_chart_value(lo + (hi - lo) * frac, y_fmt))}</text>"
        )

    # Optional horizontal reference lines (hlines)
    for hl in getattr(chart, "hlines", []) or []:
        hy_val = float(hl.get("y", 0.0))
        if lo <= hy_val <= hi:
            hy = pad_t + plot_h * (1.0 - (hy_val - lo) / (hi - lo))
            h_col = str(hl.get("color") or st.palette.accent)
            parts.append(
                f'<line x1="{pad_l:.1f}" y1="{hy:.1f}" x2="{pad_l + plot_w:.1f}" y2="{hy:.1f}" '
                f'stroke="{h_col}" stroke-width="1.6" stroke-dasharray="6 4"/>'
            )
            if hl.get("label"):
                lbl_s = str(hl["label"])
                pw_box = len(lbl_s) * 6.5 + 14.0
                parts.append(
                    f'<rect x="{pad_l + 6:.1f}" y="{hy - 20:.1f}" width="{pw_box:.1f}" '
                    f'height="16" rx="4" fill="{st.palette.surface}" stroke="{h_col}" '
                    f'stroke-width="1"/>'
                    f'<text x="{pad_l + 13:.1f}" y="{hy - 9:.1f}" '
                    f'font-family="JetBrains Mono, monospace" font-size="9.5" font-weight="700" '
                    f'fill="{h_col}">{_esc(lbl_s)}</text>'
                )

    # Optional confidence / error band (fill_between)
    if chart.band_low and chart.band_high and len(xs) >= 2:
        n_b = min(len(xs), len(chart.band_low), len(chart.band_high))
        upper = [
            f"{xs[i]:.1f},{pad_t + plot_h * (1.0 - (chart.band_high[i] - lo) / (hi - lo)):.1f}"
            for i in range(n_b)
        ]
        lower = [
            f"{xs[i]:.1f},{pad_t + plot_h * (1.0 - (chart.band_low[i] - lo) / (hi - lo)):.1f}"
            for i in range(n_b - 1, -1, -1)
        ]
        parts.append(
            f'<polygon points="{" ".join(upper + lower)}" fill="{palette[0]}" opacity="0.24" '
            f'stroke="{palette[0]}" stroke-opacity="0.38" stroke-width="1" '
            f'stroke-dasharray="3 3"/>'
        )

    # Primary series lines, areas, and markers
    end_labels: list[tuple[float, float, str, str]] = []
    for s_idx, vals in enumerate(chart.series.values()):
        col = palette[s_idx]
        pts = [
            (
                xs[i] if i < len(xs) else pad_l + plot_w,
                pad_t + plot_h * (1.0 - (v - lo) / (hi - lo)),
            )
            for i, v in enumerate(vals)
        ]
        pts_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        if chart.fill_area and len(pts) >= 2:
            poly = (
                f"{pts[0][0]:.1f},{pad_t + plot_h:.1f} "
                f"{pts_str} {pts[-1][0]:.1f},{pad_t + plot_h:.1f}"
            )
            parts.append(f'<polygon points="{poly}" fill="{col}" opacity="0.20"/>')
        if len(pts) >= 2:
            parts.append(
                f'<polyline class="os-chart-line" points="{pts_str}" fill="none" '
                f'stroke="{col}" stroke-width="2.8" stroke-linecap="round" '
                f'stroke-linejoin="round"/>'
            )
        for px, py in pts:
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.8" fill="{col}"/>')
        if chart.direct_labels and pts and vals:
            end_labels.append(
                (pts[-1][0] + 8.0, pts[-1][1], format_chart_value(vals[-1], y_fmt), col)
            )

    # Optional secondary Y-axis series
    if chart.secondary_y:
        sec_vals = [v for vals in chart.secondary_y.values() for v in vals] or [0.0, 1.0]
        s_lo, s_hi = _compute_y_domain(sec_vals, y_auto_domain=True, clamp_zero=chart.clamp_zero)
        sec_col = palette[len(chart.series)]
        sec_fmt = getattr(chart, "secondary_y_format", None)
        for tick_i in range(5):
            frac = tick_i / 4.0
            gy = pad_t + plot_h * (1.0 - frac)
            parts.append(
                f'<text x="{pad_l + plot_w + 10:.1f}" y="{gy + 4:.1f}" '
                f'font-family="JetBrains Mono, monospace" font-size="11" '
                f'fill="{sec_col}">'
                f"{_esc(format_chart_value(s_lo + (s_hi - s_lo) * frac, sec_fmt))}</text>"
            )
        for vals in chart.secondary_y.values():
            pts = [
                (
                    xs[i] if i < len(xs) else pad_l + plot_w,
                    pad_t + plot_h * (1.0 - (v - s_lo) / (s_hi - s_lo)),
                )
                for i, v in enumerate(vals)
            ]
            pts_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
            parts.append(
                f'<polyline points="{pts_str}" fill="none" stroke="{sec_col}" '
                'stroke-width="2.2" stroke-dasharray="6 4"/>'
            )

    # Dodged direct end-of-line labels
    if end_labels:
        dodged_ys = dodge_label_positions(
            [e[1] for e in end_labels],
            min_gap=15.0,
            y_min=pad_t + 8.0,
            y_max=pad_t + plot_h - 4.0,
        )
        for (lx, _orig_y, txt, col), dy in zip(end_labels, dodged_ys, strict=True):
            parts.append(
                f'<text x="{min(w - 42.0, lx):.1f}" y="{dy + 4:.1f}" '
                f'font-family="JetBrains Mono, monospace" font-size="11" font-weight="700" '
                f'fill="{col}">{_esc(txt)}</text>'
            )

    # Dodged callout annotations
    if chart.annotations and xs:
        raw_ann_ys: list[float] = []
        ann_meta: list[tuple[float, str, str]] = []
        for ann in chart.annotations:
            rx = ann.get("x", 0)
            p_idx = (
                chart.labels.index(rx) if isinstance(rx, str) and rx in chart.labels else int(rx)
            )
            p_idx = max(0, min(len(xs) - 1, p_idx))
            ay = pad_t + plot_h * (1.0 - (float(ann.get("y", lo)) - lo) / (hi - lo)) - 24.0
            raw_ann_ys.append(ay)
            ann_meta.append(
                (xs[p_idx], str(ann.get("text", "")), str(ann.get("color", palette[0])))
            )
        dodged_ann = dodge_label_positions(
            raw_ann_ys, min_gap=24.0, y_min=pad_t + 2.0, y_max=pad_t + plot_h - 24.0
        )
        for (ax, txt, acol), by in zip(ann_meta, dodged_ann, strict=True):
            tw = FontRegistry.measure_pil_text_width(txt, family="mono", font_size=11.0)
            bw = tw + 14.0
            bx = max(pad_l, min(w - bw - 8.0, ax - bw / 2.0))
            parts.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="20" rx="5" '
                f'fill="{st.palette.surface}" stroke="{acol}" stroke-width="1.2"/>'
                f'<text x="{bx + 7:.1f}" y="{by + 13.5:.1f}" '
                f'font-family="JetBrains Mono, monospace" font-size="11" font-weight="700" '
                f'fill="{st.palette.text_primary}">{_esc(txt)}</text>'
            )

    # X-axis tick labels
    for lbl, cx in zip(chart.labels, xs, strict=True):
        parts.append(
            f'<text x="{cx:.1f}" y="{pad_t + plot_h + 22:.1f}" text-anchor="middle" '
            f'font-family="JetBrains Mono, monospace" font-size="11.5" '
            f'fill="{st.palette.text_secondary}">{_esc(lbl)}</text>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}">{"".join(parts)}</svg>'
    )


def render_bar_chart_svg(chart: Any) -> str:
    """Compile a ``BarChart`` into crisp, resolution-independent SVG."""
    st = _resolve_style(chart.style)
    w, h = int(chart.width), int(chart.height)
    palette = _series_palette(st, chart.colors, len(chart.series))
    names = list(chart.series.keys())
    draw_legend = chart.show_legend if chart.show_legend is not None else (len(names) > 1)

    pad_l, pad_r, pad_b = 70.0, 28.0, 48.0
    pad_t, legend_y, stacked = compute_header_and_legend_layout(
        width=w,
        pad_l=pad_l,
        pad_r=pad_r,
        title=chart.title,
        series_names=names,
        show_legend=draw_legend,
    )
    plot_w = max(80.0, w - pad_l - pad_r)
    plot_h = max(80.0, h - pad_t - pad_b)
    n_groups = max(1, len(chart.labels))
    n_series = max(1, len(chart.series))
    all_vals = [v for vals in chart.series.values() for v in vals] or [1.0]
    lo, hi = _compute_y_domain(
        all_vals, y_min=chart.y_min, y_max=chart.y_max, y_auto_domain=chart.y_auto_domain
    )
    group_w = plot_w / n_groups
    inner_w = group_w * 0.72
    bar_w = max(6.0, inner_w / n_series - 4.0)

    parts: list[str] = []
    if not chart.transparent_bg:
        parts.append(
            f'<rect x="0" y="0" width="{w}" height="{h}" rx="12" fill="{st.palette.bg_primary}"/>'
        )
    if chart.title:
        avail_w = max(120.0, float(w) - pad_l - max(36.0, pad_r))
        title_fs = 20
        est_w = len(chart.title) * title_fs * 0.68
        if est_w > avail_w:
            title_fs = max(12, int(title_fs * (avail_w / est_w)))
        parts.append(
            f'<text x="{pad_l:.1f}" y="34" font-family="Inter, sans-serif" '
            f'font-size="{title_fs}" font-weight="700" fill="{st.palette.text_primary}">'
            f"{_esc(chart.title)}</text>"
        )
    if draw_legend:
        parts.append(
            _svg_legend_pills(
                names,
                palette,
                st,
                width=w,
                pad_l=pad_l,
                pad_r=pad_r,
                y=legend_y,
                left_aligned=stacked,
            )
        )
    for tick_i in range(5):
        frac = tick_i / 4.0
        gy = pad_t + plot_h * (1.0 - frac)
        parts.append(
            f'<line x1="{pad_l:.1f}" y1="{gy:.1f}" x2="{pad_l + plot_w:.1f}" y2="{gy:.1f}" '
            f'stroke="{st.palette.border_subtle}" stroke-width="1" opacity="0.65"/>'
            f'<text x="{pad_l - 10:.1f}" y="{gy + 4:.1f}" text-anchor="end" '
            f'font-family="JetBrains Mono, monospace" font-size="11" '
            f'fill="{st.palette.text_secondary}">{_fmt_tick(lo + (hi - lo) * frac)}</text>'
        )
    for s_idx, vals in enumerate(chart.series.values()):
        col = palette[s_idx]
        for g_idx, val in enumerate(vals[:n_groups]):
            norm = max(0.0, min(1.0, (val - lo) / (hi - lo)))
            bh = max(2.0, norm * plot_h)
            bx = pad_l + g_idx * group_w + (group_w - inner_w) / 2.0 + s_idx * (bar_w + 4.0)
            by = pad_t + plot_h - bh
            parts.append(
                f'<rect class="os-chart-bar" x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" '
                f'height="{bh:.1f}" rx="4" fill="{col}"/>'
            )
            if chart.direct_labels:
                parts.append(
                    f'<text x="{bx + bar_w / 2:.1f}" y="{max(pad_t + 10, by - 5):.1f}" '
                    'text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10" '
                    f'fill="{st.palette.text_primary}">{val:.1f}</text>'
                )
    for g_idx, lbl in enumerate(chart.labels):
        cx = pad_l + (g_idx + 0.5) * group_w
        parts.append(
            f'<text x="{cx:.1f}" y="{pad_t + plot_h + 22:.1f}" text-anchor="middle" '
            f'font-family="JetBrains Mono, monospace" font-size="11.5" '
            f'fill="{st.palette.text_secondary}">{_esc(lbl)}</text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}">{"".join(parts)}</svg>'
    )


def render_donut_chart_svg(chart: Any) -> str:
    """Compile a ``DonutChart`` into crisp vector SVG."""
    st = _resolve_style(chart.style)
    w, h = int(chart.width), int(chart.height)
    palette = _series_palette(st, chart.colors, len(chart.values))
    total = max(sum(max(0.0, v) for v in chart.values), 1e-6)
    cx, cy = w * 0.34, h * 0.54
    r = min(w, h) * 0.30
    circ = math.tau * r
    parts = [f'<rect x="0" y="0" width="{w}" height="{h}" rx="12" fill="{st.palette.bg_primary}"/>']
    if chart.title:
        parts.append(
            f'<text x="28" y="34" font-family="Inter, sans-serif" font-size="20" '
            f'font-weight="700" fill="{st.palette.text_primary}">{_esc(chart.title)}</text>'
        )
    offset = 0.0
    for idx, (lbl, val) in enumerate(zip(chart.labels, chart.values, strict=False)):
        frac = max(0.0, val) / total
        seg = frac * circ
        col = palette[idx]
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" stroke="{col}" '
            f'stroke-width="{r * 0.38:.1f}" stroke-dasharray="{seg:.2f} {circ:.2f}" '
            f'stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 {cx:.1f} {cy:.1f})"/>'
        )
        ly = h * 0.28 + idx * 30.0
        parts.append(
            f'<circle cx="{w * 0.66:.1f}" cy="{ly:.1f}" r="5" fill="{col}"/>'
            f'<text x="{w * 0.66 + 14:.1f}" y="{ly + 4:.1f}" '
            f'font-family="JetBrains Mono, monospace" font-size="12" '
            f'fill="{st.palette.text_primary}">{_esc(lbl)} ({frac * 100:.0f}%)</text>'
        )
        offset += seg
    parts.append(
        f'<text x="{cx:.1f}" y="{cy + 6:.1f}" text-anchor="middle" '
        f'font-family="Inter, sans-serif" font-size="22" font-weight="700" '
        f'fill="{st.palette.text_primary}">{total:.0f}</text>'
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}">{"".join(parts)}</svg>'
    )


def render_generic_canvas_svg(chart: Any) -> str:
    """Emit a vector SVG wrapper for specialized charts using ``Canvas.export_svg`` primitives."""
    c = chart.render_canvas()
    w, h = c.width, c.height
    bg = c.background if isinstance(c.background, str) else "#0B1120"
    from openstudio.canvas.layers import PathLayer, ShapeLayer, TextLayer

    parts = [f'<rect x="0" y="0" width="{w}" height="{h}" fill="{bg}"/>']
    for layer in c.layers:
        if not layer.visible:
            continue
        if isinstance(layer, ShapeLayer):
            fill = layer.fill if isinstance(layer.fill, str) else "none"
            stroke = layer.stroke or "none"
            if layer.shape_kind in {"circle", "ellipse"}:
                parts.append(
                    f'<ellipse cx="{layer.x + layer.width / 2:.1f}" '
                    f'cy="{layer.y + layer.height / 2:.1f}" rx="{layer.width / 2:.1f}" '
                    f'ry="{layer.height / 2:.1f}" fill="{fill}" stroke="{stroke}" '
                    f'opacity="{layer.opacity:.2f}"/>'
                )
            else:
                parts.append(
                    f'<rect x="{layer.x:.1f}" y="{layer.y:.1f}" width="{layer.width:.1f}" '
                    f'height="{layer.height:.1f}" rx="{layer.corner_radius:.1f}" '
                    f'fill="{fill}" stroke="{stroke}" stroke-width="{layer.stroke_width:.1f}" '
                    f'opacity="{layer.opacity:.2f}"/>'
                )
        elif isinstance(layer, PathLayer) and layer.points:
            pts = " ".join(f"{px:.1f},{py:.1f}" for px, py in layer.points)
            parts.append(
                f'<polyline points="{pts}" fill="none" stroke="{layer.stroke or "#38BDF8"}" '
                f'stroke-width="{layer.stroke_width:.1f}"/>'
            )
        elif isinstance(layer, TextLayer):
            ff = "JetBrains Mono, monospace" if layer.font_family == "mono" else "Inter, sans-serif"
            parts.append(
                f'<text x="{layer.x:.1f}" y="{layer.y + layer.font_size * 0.85:.1f}" '
                f'font-family="{ff}" font-size="{layer.font_size}" '
                f'fill="{layer.color}">{_esc(layer.text)}</text>'
            )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}">{"".join(parts)}</svg>'
    )


@dataclass(slots=True)
class FacetGrid:
    """Small-multiples grid tiling synchronized style-locked charts into one cohesive SVG/Image."""

    charts: Sequence[Any]
    columns: int = 2
    gap: int = 20
    title: str | None = None
    style: Style | str | None = None
    share_y: bool = False
    transparent_bg: bool = False

    def to_svg(self) -> str:
        """Compose all facet subplots into a single nested vector SVG."""
        if not self.charts:
            return '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180"></svg>'
        st = _resolve_style(self.style)
        cols = max(1, int(self.columns))
        rows = math.ceil(len(self.charts) / cols)
        cw = max(int(getattr(ch, "width", 400)) for ch in self.charts)
        ch_h = max(int(getattr(ch, "height", 260)) for ch in self.charts)
        header_h = 54 if self.title else 16
        pad = 20
        total_w = pad * 2 + cols * cw + (cols - 1) * self.gap
        total_h = header_h + pad + rows * ch_h + (rows - 1) * self.gap

        # Optional shared Y domain synchronization across subplots.
        if self.share_y:
            vals = [
                v
                for ch in self.charts
                if hasattr(ch, "series")
                for svals in ch.series.values()
                for v in svals
            ]
            if vals:
                lo, hi = _compute_y_domain(vals, y_auto_domain=True)
                for ch in self.charts:
                    if hasattr(ch, "y_min"):
                        ch.y_min = lo
                        ch.y_max = hi

        parts: list[str] = []
        if not self.transparent_bg:
            parts.append(
                f'<rect x="0" y="0" width="{total_w}" height="{total_h}" '
                f'rx="14" fill="{st.palette.bg_primary}"/>'
            )
        if self.title:
            parts.append(
                f'<text x="{pad}" y="36" font-family="Inter, sans-serif" font-size="22" '
                f'font-weight="700" fill="{st.palette.text_primary}">{_esc(self.title)}</text>'
            )
        for idx, ch in enumerate(self.charts):
            r, c_idx = divmod(idx, cols)
            x = pad + c_idx * (cw + self.gap)
            y = header_h + r * (ch_h + self.gap)
            sub_svg = ch.to_svg() if hasattr(ch, "to_svg") else render_generic_canvas_svg(ch)
            parts.append(f'<g transform="translate({x},{y})">{sub_svg}</g>')
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="{total_h}" '
            f'viewBox="0 0 {total_w} {total_h}">{"".join(parts)}</svg>'
        )

    def render_image(self) -> Image.Image:
        """Render this ``FacetGrid`` to an RGBA Pillow image via composited subplot canvases."""
        if not self.charts:
            return Image.new("RGBA", (320, 180), (11, 17, 32, 255))
        st = _resolve_style(self.style)
        cols = max(1, int(self.columns))
        rows = math.ceil(len(self.charts) / cols)
        imgs = [ch.render_image().convert("RGBA") for ch in self.charts]
        cw = max(im.width for im in imgs)
        ch_h = max(im.height for im in imgs)
        pad = 20
        total_w = pad * 2 + cols * cw + (cols - 1) * self.gap
        total_h = pad * 2 + rows * ch_h + (rows - 1) * self.gap
        from openstudio.canvas.effects import parse_hex_color

        bg = (0, 0, 0, 0) if self.transparent_bg else parse_hex_color(st.palette.bg_primary)
        out = Image.new("RGBA", (total_w, total_h), bg)
        for idx, im in enumerate(imgs):
            r, c_idx = divmod(idx, cols)
            out.alpha_composite(im, (pad + c_idx * (cw + self.gap), pad + r * (ch_h + self.gap)))
        return out


__all__ = [
    "FacetGrid",
    "compute_header_and_legend_layout",
    "dodge_label_positions",
    "render_bar_chart_svg",
    "render_donut_chart_svg",
    "render_generic_canvas_svg",
    "render_line_chart_svg",
]
