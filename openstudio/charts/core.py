"""Style-locked native charting primitives with DataFrame/NumPy ingestion and OS-E002/E003."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from PIL import Image

from openstudio.canvas.effects import parse_hex_color
from openstudio.canvas.project import Canvas
from openstudio.canvas.renderer import _contrast_ratio
from openstudio.core.errors import ContrastError, LayerOverlapError
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.styles.core import Style


def _resolve_style(style: Style | str | None) -> Style:
    if isinstance(style, Style):
        return style
    if isinstance(style, str):
        return Style.get(style)
    return Style.get("MidnightPro")


def _extract_tabular(
    data: Any,
    *,
    x: str | None = None,
    y: str | Sequence[str] | None = None,
) -> tuple[list[str], dict[str, list[float]]]:
    """Ingest a ``pandas.DataFrame``, 2D ``numpy.ndarray``, or column mapping into labels/series."""
    if isinstance(data, np.ndarray):
        arr = np.asarray(data)
        if arr.ndim == 1:
            labels = [str(i) for i in range(arr.shape[0])]
            return labels, {"value": [float(v) for v in arr.tolist()]}
        if arr.ndim == 2:
            labels = [f"R{i + 1}" for i in range(arr.shape[0])]
            series = {
                f"col_{c}": [float(arr[r, c]) for r in range(arr.shape[0])]
                for c in range(arr.shape[1])
            }
            return labels, series
        raise ValueError(f"Expected 1D or 2D ndarray, got shape {arr.shape}.")

    # Support real pandas.DataFrame or any duck-typed object with `.columns` and `__getitem__`.
    if hasattr(data, "columns") and hasattr(data, "__getitem__"):
        cols = [str(c) for c in list(data.columns)]
        if not cols:
            return [], {}
        x_col = x if x is not None else cols[0]
        if y is None:
            y_cols = [c for c in cols if c != x_col] or [cols[0]]
        elif isinstance(y, str):
            y_cols = [y]
        else:
            y_cols = [str(c) for c in y]
        raw_x = data[x_col]
        labels = [str(v) for v in (raw_x.tolist() if hasattr(raw_x, "tolist") else list(raw_x))]
        series_out: dict[str, list[float]] = {}
        for yc in y_cols:
            col_vals = data[yc]
            vals = col_vals.tolist() if hasattr(col_vals, "tolist") else list(col_vals)
            series_out[yc] = [float(v) for v in vals]
        return labels, series_out

    if isinstance(data, Mapping):
        keys = [str(k) for k in data]
        if not keys:
            return [], {}
        x_key = x if x is not None else keys[0]
        if y is None:
            y_keys = [k for k in keys if k != x_key] or [keys[0]]
        elif isinstance(y, str):
            y_keys = [y]
        else:
            y_keys = [str(k) for k in y]
        labels = [str(v) for v in data[x_key]]
        return labels, {yk: [float(v) for v in data[yk]] for yk in y_keys}

    raise TypeError(
        f"from_df() expects a DataFrame, 2D numpy.ndarray, or column mapping, got {type(data)!r}."
    )


def _series_palette(st: Style, custom: Sequence[str] | None, count: int) -> list[str]:
    if custom:
        colors = list(custom)
    else:
        colors = [
            st.palette.accent_bright,
            st.palette.text_primary,
            "#22C55E",
            "#F59E0B",
            "#EC4899",
            "#A855F7",
        ]
    return [colors[i % len(colors)] for i in range(max(1, count))]


def _validate_series_contrast(
    colors: Sequence[str], bg_hex: str, *, min_ratio: float = 3.0
) -> None:
    """Enforce ``OS-E003 [LowContrast]`` on chart series colors against the chart background."""
    br, bg_g, bb, _ = parse_hex_color(bg_hex)
    for idx, col in enumerate(colors):
        fr, fg_g, fb, _ = parse_hex_color(col)
        ratio = _contrast_ratio(
            (float(fr), float(fg_g), float(fb)), (float(br), float(bg_g), float(bb))
        )
        if ratio < min_ratio:
            raise ContrastError(
                f"Chart series {idx} color {col} has contrast {ratio:.2f}:1 against background "
                f"{bg_hex} (minimum {min_ratio:.2f}:1).",
                remediation=(
                    "Pass higher-contrast series colors or let the chart inherit its active Style."
                ),
                details={"series_index": idx, "color": col, "bg": bg_hex, "ratio": round(ratio, 2)},
            )


def _check_x_label_collisions(
    labels: Sequence[str],
    centers_x: Sequence[float],
    *,
    font_size: int,
    check_collisions: bool,
) -> None:
    """Detect colliding X-axis tick labels and raise ``OS-E002 [ElementOverlap]``."""
    if not check_collisions or len(labels) < 2:
        return
    prev_right = -1e9
    prev_lbl = ""
    for lbl, cx in zip(labels, centers_x, strict=True):
        w = FontRegistry.measure_pil_text_width(
            lbl, family="mono", style=FontStyle.REGULAR, font_size=float(font_size)
        )
        left = cx - w / 2.0
        right = cx + w / 2.0
        if left < prev_right + 4.0:
            raise LayerOverlapError(
                f"Chart X-axis tick labels {prev_lbl!r} and {lbl!r} overlap horizontally "
                f"(gap={left - prev_right:.1f}px).",
                remediation=(
                    "Increase chart width, shorten tick labels, or pass check_collisions=False."
                ),
                details={
                    "label_a": prev_lbl,
                    "label_b": lbl,
                    "overlap_px": round(prev_right - left, 2),
                },
            )
        prev_right = right
        prev_lbl = lbl


def _fmt_tick(val: float) -> str:
    """Format a numeric axis tick cleanly, normalizing ``-0.0`` to ``'0.0'``."""
    return "0.0" if abs(val) < 1e-9 else f"{val:.1f}"


def _compute_y_domain(
    all_vals: Sequence[float],
    *,
    y_min: float | None = None,
    y_max: float | None = None,
    y_auto_domain: bool = False,
    clamp_zero: bool = True,
) -> tuple[float, float]:
    """Compute ``(lo, hi)`` Y-axis bounds with explicit overrides or padded auto-zoom."""
    vals = list(all_vals) if all_vals else [0.0, 1.0]
    data_min = min(vals)
    data_max = max(vals)
    if y_auto_domain:
        span = max(data_max - data_min, abs(data_max) * 0.1, 1e-6)
        pad = span * 0.12
        lo = data_min - pad if y_min is None else float(y_min)
        if y_min is None and clamp_zero and data_min >= 0.0:
            lo = max(0.0, lo)
        hi = data_max + pad if y_max is None else float(y_max)
    else:
        lo = min(0.0, data_min) if y_min is None else float(y_min)
        hi = max(data_max, lo + 1e-6) if y_max is None else float(y_max)
    if abs(lo) < 1e-9:
        lo = 0.0
    if abs(hi) < 1e-9:
        hi = 0.0
    if hi <= lo:
        hi = lo + 1e-6
    return lo, hi


def _draw_legend_pills(
    c: Canvas,
    series_names: Sequence[str],
    palette: Sequence[str],
    st: Style,
    *,
    pad_r: float,
    y: float = 18.0,
) -> None:
    """Render right-aligned non-overlapping legend pills for chart series."""
    cursor_right = float(c.width) - pad_r
    for s_idx in range(len(series_names) - 1, -1, -1):
        label = series_names[s_idx][:18]
        col = palette[s_idx]
        text_w = FontRegistry.measure_pil_text_width(
            label, family="mono", style=FontStyle.REGULAR, font_size=11.0
        )
        pill_w = 10.0 + 7.0 + text_w + 18.0
        pill_x = max(8.0, cursor_right - pill_w)
        c.add_shape(
            "rect",
            x=pill_x,
            y=y,
            width=pill_w,
            height=24.0,
            fill=st.palette.surface,
            stroke=st.palette.border_subtle,
            stroke_width=1.0,
            corner_radius=12.0,
            id=f"leg_pill_{s_idx}",
        )
        c.add_shape(
            "circle",
            x=pill_x + 8.0,
            y=y + 7.0,
            width=10.0,
            height=10.0,
            fill=col,
            id=f"leg_b_{s_idx}",
        )
        c.add_text(
            label,
            x=pill_x + 23.0,
            y=y + 5.0,
            font_family="mono",
            font_size=11,
            color=st.palette.text_primary,
            id=f"leg_t_{s_idx}",
        )
        cursor_right = pill_x - 8.0


def _draw_annotations(
    c: Canvas,
    annotations: Sequence[Mapping[str, Any]],
    labels: Sequence[str],
    xs: Sequence[float],
    lo: float,
    hi: float,
    pad_t: float,
    plot_h: float,
    st: Style,
) -> None:
    """Render callout annotation badges anchored to chart ``(x, y)`` coordinates."""
    for a_idx, ann in enumerate(annotations):
        raw_x = ann.get("x", 0)
        if isinstance(raw_x, str) and raw_x in labels:
            pt_idx = labels.index(raw_x)
        else:
            pt_idx = max(0, min(len(xs) - 1, int(raw_x))) if xs else 0
        if not xs:
            continue
        ax = xs[pt_idx]
        ay_val = float(ann.get("y", lo))
        ay = pad_t + plot_h * (1.0 - (ay_val - lo) / (hi - lo))
        text = str(ann.get("text", "")).strip()
        if not text:
            continue
        accent = str(ann.get("color", st.palette.accent_bright))
        tw = FontRegistry.measure_pil_text_width(
            text, family="mono", style=FontStyle.BOLD, font_size=11.0
        )
        bw = tw + 16.0
        bh = 22.0
        bx = max(8.0, min(float(c.width) - bw - 8.0, ax - bw / 2.0))
        by = max(pad_t + 2.0, ay - bh - 12.0)
        c.add_shape(
            "rect",
            x=bx,
            y=by,
            width=bw,
            height=bh,
            fill=st.palette.surface,
            stroke=accent,
            stroke_width=1.2,
            corner_radius=6.0,
            id=f"ann_bg_{a_idx}",
        )
        c.add_text(
            text,
            x=bx + 8.0,
            y=by + 4.0,
            font_family="mono",
            font_style=FontStyle.BOLD,
            font_size=11,
            color=st.palette.text_primary,
            id=f"ann_txt_{a_idx}",
        )


@dataclass(slots=True)
class BarChart:
    """Style-locked multi-series vertical bar chart with ``from_df()`` and ``OS-E002/E003``."""

    labels: list[str]
    series: dict[str, list[float]]
    title: str | None = None
    width: int = 800
    height: int = 440
    style: Style | str | None = None
    colors: list[str] | None = None
    y_min: float | None = None
    y_max: float | None = None
    y_auto_domain: bool = False
    clamp_zero: bool = True
    y_format: str | None = None
    secondary_y_format: str | None = None
    hlines: list[dict[str, Any]] = field(default_factory=list)
    vlines: list[dict[str, Any]] = field(default_factory=list)
    vspans: list[dict[str, Any]] = field(default_factory=list)
    show_legend: bool | None = None
    annotations: list[dict[str, Any]] = field(default_factory=list)
    direct_labels: bool = False
    transparent_bg: bool = False
    check_collisions: bool = True
    check_contrast: bool = True

    @classmethod
    def from_df(
        cls,
        df: Any,
        *,
        x: str | None = None,
        y: str | Sequence[str] | None = None,
        title: str | None = None,
        width: int = 800,
        height: int = 440,
        style: Style | str | None = None,
        colors: list[str] | None = None,
        y_min: float | None = None,
        y_max: float | None = None,
        y_auto_domain: bool = False,
        clamp_zero: bool = True,
        y_format: str | None = None,
        secondary_y_format: str | None = None,
        hlines: list[dict[str, Any]] | None = None,
        vlines: list[dict[str, Any]] | None = None,
        vspans: list[dict[str, Any]] | None = None,
        show_legend: bool | None = None,
        annotations: list[dict[str, Any]] | None = None,
        direct_labels: bool = False,
        transparent_bg: bool = False,
        check_collisions: bool = True,
    ) -> BarChart:
        """Construct a ``BarChart`` directly from a ``DataFrame``, ``ndarray``, or mapping."""
        labels, series = _extract_tabular(df, x=x, y=y)
        return cls(
            labels=labels,
            series=series,
            title=title,
            width=width,
            height=height,
            style=style,
            colors=colors,
            y_min=y_min,
            y_max=y_max,
            y_auto_domain=y_auto_domain,
            clamp_zero=clamp_zero,
            y_format=y_format,
            secondary_y_format=secondary_y_format,
            hlines=list(hlines) if hlines else [],
            vlines=list(vlines) if vlines else [],
            vspans=list(vspans) if vspans else [],
            show_legend=show_legend,
            annotations=list(annotations) if annotations else [],
            direct_labels=direct_labels,
            transparent_bg=transparent_bg,
            check_collisions=check_collisions,
        )

    def render_canvas(self) -> Canvas:
        """Compile this bar chart into a deterministic ``Canvas``."""
        st = _resolve_style(self.style)
        bg = "#00000000" if self.transparent_bg else st.palette.bg_primary
        palette = _series_palette(st, self.colors, len(self.series))
        if self.check_contrast and not self.transparent_bg:
            _validate_series_contrast(palette, bg)

        c = Canvas(self.width, self.height, background=bg, id="bar_chart")
        draw_legend = self.show_legend if self.show_legend is not None else (len(self.series) > 1)
        from openstudio.charts.svg import compute_header_and_legend_layout

        pad_l, pad_r, pad_b = 76.0, 32.0, 56.0
        pad_t, legend_y, _stacked = compute_header_and_legend_layout(
            width=self.width,
            pad_l=pad_l,
            pad_r=pad_r,
            title=self.title,
            series_names=list(self.series.keys()),
            show_legend=draw_legend,
        )
        plot_w = max(80.0, self.width - pad_l - pad_r)
        plot_h = max(80.0, self.height - pad_t - pad_b)
        n_groups = max(1, len(self.labels))
        n_series = max(1, len(self.series))
        all_vals = [v for vals in self.series.values() for v in vals] or [1.0]
        lo, hi = _compute_y_domain(
            all_vals,
            y_min=self.y_min,
            y_max=self.y_max,
            y_auto_domain=self.y_auto_domain,
            clamp_zero=self.clamp_zero,
        )
        group_w = plot_w / n_groups
        centers = [pad_l + (i + 0.5) * group_w for i in range(len(self.labels))]
        _check_x_label_collisions(
            self.labels, centers, font_size=12, check_collisions=self.check_collisions
        )

        with c.transaction("render_bar_chart", validate_bounds=False):
            if self.title:
                c.add_text(
                    self.title,
                    x=pad_l,
                    y=18.0,
                    font_family="sans",
                    font_style=FontStyle.BOLD,
                    font_size=22,
                    color=st.palette.text_primary,
                    id="chart_title",
                )
            for tick_i in range(5):
                frac = tick_i / 4.0
                gy = pad_t + plot_h * (1.0 - frac)
                c.add_shape(
                    "rect",
                    x=pad_l,
                    y=gy,
                    width=plot_w,
                    height=1.0,
                    fill=st.palette.border_subtle,
                    id=f"grid_{tick_i}",
                )
                c.add_text(
                    f"{lo + (hi - lo) * frac:.1f}",
                    x=12.0,
                    y=max(0.0, gy - 7.0),
                    font_family="mono",
                    font_size=11,
                    color=st.palette.text_secondary,
                    id=f"ytick_{tick_i}",
                )

            inner_w = group_w * 0.72
            bar_w = max(6.0, inner_w / n_series - 4.0)
            for s_idx, vals in enumerate(self.series.values()):
                col = palette[s_idx]
                for g_idx, val in enumerate(vals[:n_groups]):
                    norm = max(0.0, min(1.0, (val - lo) / (hi - lo)))
                    bh = max(2.0, norm * plot_h)
                    bx = pad_l + g_idx * group_w + (group_w - inner_w) / 2.0 + s_idx * (bar_w + 4.0)
                    by = pad_t + plot_h - bh
                    c.add_shape(
                        "rect",
                        x=bx,
                        y=by,
                        width=bar_w,
                        height=bh,
                        fill=col,
                        corner_radius=4.0,
                        id=f"bar_{s_idx}_{g_idx}",
                    )
                    if self.direct_labels:
                        vtxt = f"{val:.1f}"
                        vtw = FontRegistry.measure_pil_text_width(
                            vtxt, family="mono", font_size=10.0
                        )
                        c.add_text(
                            vtxt,
                            x=max(4.0, bx + (bar_w - vtw) / 2.0),
                            y=max(pad_t, by - 14.0),
                            font_family="mono",
                            font_size=10,
                            color=st.palette.text_primary,
                            id=f"dval_{s_idx}_{g_idx}",
                        )
            if draw_legend:
                _draw_legend_pills(
                    c, list(self.series.keys()), palette, st, pad_r=pad_r, y=legend_y
                )
            if self.annotations:
                _draw_annotations(
                    c, self.annotations, self.labels, centers, lo, hi, pad_t, plot_h, st
                )

            for idx, (lbl, cx) in enumerate(zip(self.labels, centers, strict=True)):
                tw = FontRegistry.measure_pil_text_width(lbl, family="mono", font_size=12.0)
                c.add_text(
                    lbl,
                    x=max(4.0, cx - tw / 2.0),
                    y=pad_t + plot_h + 12.0,
                    font_family="mono",
                    font_size=12,
                    color=st.palette.text_secondary,
                    id=f"xtick_{idx}",
                )
        return c

    def render_image(self) -> Image.Image:
        """Render this bar chart to an RGBA Pillow image."""
        return self.render_canvas().render_image()

    def to_svg(self) -> str:
        """Emit a resolution-independent vector SVG string for this ``BarChart``."""
        from openstudio.charts.svg import render_bar_chart_svg

        return render_bar_chart_svg(self)


@dataclass(slots=True)
class LineChart:
    """Style-locked multi-series line chart with ``from_df()`` and ``OS-E002/E003``."""

    labels: list[str]
    series: dict[str, list[float]]
    title: str | None = None
    width: int = 800
    height: int = 440
    style: Style | str | None = None
    colors: list[str] | None = None
    fill_area: bool = False
    y_min: float | None = None
    y_max: float | None = None
    y_auto_domain: bool = False
    clamp_zero: bool = True
    y_format: str | None = None
    secondary_y_format: str | None = None
    hlines: list[dict[str, Any]] = field(default_factory=list)
    vlines: list[dict[str, Any]] = field(default_factory=list)
    vspans: list[dict[str, Any]] = field(default_factory=list)
    show_legend: bool | None = None
    annotations: list[dict[str, Any]] = field(default_factory=list)
    direct_labels: bool = False
    transparent_bg: bool = False
    band_low: list[float] | None = None
    band_high: list[float] | None = None
    secondary_y: dict[str, list[float]] | None = None
    check_collisions: bool = True
    check_contrast: bool = True

    @classmethod
    def from_df(
        cls,
        df: Any,
        *,
        x: str | None = None,
        y: str | Sequence[str] | None = None,
        title: str | None = None,
        width: int = 800,
        height: int = 440,
        style: Style | str | None = None,
        colors: list[str] | None = None,
        y_min: float | None = None,
        y_max: float | None = None,
        y_auto_domain: bool = False,
        clamp_zero: bool = True,
        y_format: str | None = None,
        secondary_y_format: str | None = None,
        hlines: list[dict[str, Any]] | None = None,
        vlines: list[dict[str, Any]] | None = None,
        vspans: list[dict[str, Any]] | None = None,
        show_legend: bool | None = None,
        annotations: list[dict[str, Any]] | None = None,
        direct_labels: bool = False,
        transparent_bg: bool = False,
        band_low: list[float] | None = None,
        band_high: list[float] | None = None,
        secondary_y: dict[str, list[float]] | None = None,
        check_collisions: bool = True,
    ) -> LineChart:
        """Construct a ``LineChart`` directly from a ``DataFrame``, ``ndarray``, or mapping."""
        labels, series = _extract_tabular(df, x=x, y=y)
        return cls(
            labels=labels,
            series=series,
            title=title,
            width=width,
            height=height,
            style=style,
            colors=colors,
            y_min=y_min,
            y_max=y_max,
            y_auto_domain=y_auto_domain,
            clamp_zero=clamp_zero,
            y_format=y_format,
            secondary_y_format=secondary_y_format,
            hlines=list(hlines) if hlines else [],
            vlines=list(vlines) if vlines else [],
            vspans=list(vspans) if vspans else [],
            show_legend=show_legend,
            annotations=list(annotations) if annotations else [],
            direct_labels=direct_labels,
            transparent_bg=transparent_bg,
            band_low=band_low,
            band_high=band_high,
            secondary_y=secondary_y,
            check_collisions=check_collisions,
        )

    def render_canvas(self) -> Canvas:
        """Compile this line/area chart into a deterministic ``Canvas``."""
        st = _resolve_style(self.style)
        bg = "#00000000" if self.transparent_bg else st.palette.bg_primary
        palette = _series_palette(st, self.colors, len(self.series))
        if self.check_contrast and not self.transparent_bg:
            _validate_series_contrast(palette, bg)

        c = Canvas(self.width, self.height, background=bg, id="line_chart")
        draw_legend = self.show_legend if self.show_legend is not None else (len(self.series) > 1)
        from openstudio.charts.svg import compute_header_and_legend_layout

        pad_l = 76.0
        pad_r = 76.0 if (self.direct_labels or self.secondary_y) else 32.0
        pad_t, legend_y, _stacked = compute_header_and_legend_layout(
            width=self.width,
            pad_l=pad_l,
            pad_r=pad_r,
            title=self.title,
            series_names=list(self.series.keys()),
            show_legend=draw_legend,
        )
        pad_b = 56.0
        plot_w = max(80.0, self.width - pad_l - pad_r)
        plot_h = max(80.0, self.height - pad_t - pad_b)
        n_pts = max(2, len(self.labels))
        xs = [pad_l + (i / max(1, n_pts - 1)) * plot_w for i in range(len(self.labels))]
        _check_x_label_collisions(
            self.labels, xs, font_size=12, check_collisions=self.check_collisions
        )

        all_vals = [v for vals in self.series.values() for v in vals] or [0.0, 1.0]
        lo, hi = _compute_y_domain(
            all_vals,
            y_min=self.y_min,
            y_max=self.y_max,
            y_auto_domain=self.y_auto_domain,
            clamp_zero=self.clamp_zero,
        )

        with c.transaction("render_line_chart", validate_bounds=False):
            if self.title:
                c.add_text(
                    self.title,
                    x=pad_l,
                    y=18.0,
                    font_family="sans",
                    font_style=FontStyle.BOLD,
                    font_size=22,
                    color=st.palette.text_primary,
                    id="chart_title",
                )
            for tick_i in range(5):
                frac = tick_i / 4.0
                gy = pad_t + plot_h * (1.0 - frac)
                c.add_shape(
                    "rect",
                    x=pad_l,
                    y=gy,
                    width=plot_w,
                    height=1.0,
                    fill=st.palette.border_subtle,
                    id=f"grid_{tick_i}",
                )
                c.add_text(
                    f"{lo + (hi - lo) * frac:.1f}",
                    x=12.0,
                    y=max(0.0, gy - 7.0),
                    font_family="mono",
                    font_size=11,
                    color=st.palette.text_secondary,
                    id=f"ytick_{tick_i}",
                )

            for s_idx, vals in enumerate(self.series.values()):
                col = palette[s_idx]
                pts = [
                    (
                        xs[i] if i < len(xs) else pad_l + plot_w,
                        pad_t + plot_h * (1.0 - (v - lo) / (hi - lo)),
                    )
                    for i, v in enumerate(vals)
                ]
                if self.fill_area and len(pts) >= 2:
                    poly_pts = [
                        (pts[0][0], pad_t + plot_h),
                        *pts,
                        (pts[-1][0], pad_t + plot_h),
                    ]
                    c.add_shape(
                        "polygon",
                        points=poly_pts,
                        fill=col,
                        opacity=0.22,
                        id=f"area_{s_idx}",
                    )
                if len(pts) >= 2:
                    c.add_path(
                        points=pts,
                        stroke=col,
                        stroke_width=3.0,
                        id=f"line_{s_idx}",
                    )
                for p_idx, (px, py) in enumerate(pts):
                    c.add_shape(
                        "circle",
                        x=px - 4.0,
                        y=py - 4.0,
                        width=8.0,
                        height=8.0,
                        fill=col,
                        id=f"pt_{s_idx}_{p_idx}",
                    )
                if self.direct_labels and pts and vals:
                    lx, ly = pts[-1]
                    c.add_text(
                        f"{vals[-1]:.1f}",
                        x=min(float(self.width) - 48.0, lx + 8.0),
                        y=max(pad_t, ly - 7.0),
                        font_family="mono",
                        font_style=FontStyle.BOLD,
                        font_size=11,
                        color=col,
                        id=f"dval_{s_idx}",
                    )

            if draw_legend:
                _draw_legend_pills(c, list(self.series.keys()), palette, st, pad_r=32.0, y=legend_y)
            if self.annotations:
                _draw_annotations(c, self.annotations, self.labels, xs, lo, hi, pad_t, plot_h, st)

            for idx, (lbl, cx) in enumerate(zip(self.labels, xs, strict=True)):
                tw = FontRegistry.measure_pil_text_width(lbl, family="mono", font_size=12.0)
                c.add_text(
                    lbl,
                    x=max(4.0, min(self.width - tw - 4.0, cx - tw / 2.0)),
                    y=pad_t + plot_h + 12.0,
                    font_family="mono",
                    font_size=12,
                    color=st.palette.text_secondary,
                    id=f"xtick_{idx}",
                )
        return c

    def render_image(self) -> Image.Image:
        """Render this line chart to an RGBA Pillow image."""
        return self.render_canvas().render_image()

    def to_svg(self) -> str:
        """Emit a resolution-independent vector SVG string for this ``LineChart``."""
        from openstudio.charts.svg import render_line_chart_svg

        return render_line_chart_svg(self)


@dataclass(slots=True)
class AreaChart(LineChart):
    """Style-locked filled area chart inheriting ``LineChart`` with ``fill_area=True``."""

    fill_area: bool = True


@dataclass(slots=True)
class DonutChart:
    """Style-locked donut chart with centered KPI summary and legend."""

    labels: list[str]
    values: list[float]
    title: str | None = None
    width: int = 560
    height: int = 400
    style: Style | str | None = None
    colors: list[str] | None = None
    check_contrast: bool = True

    @classmethod
    def from_df(
        cls,
        df: Any,
        *,
        x: str | None = None,
        y: str | None = None,
        title: str | None = None,
        width: int = 560,
        height: int = 400,
        style: Style | str | None = None,
    ) -> DonutChart:
        """Construct a ``DonutChart`` directly from a ``DataFrame``, ``ndarray``, or mapping."""
        labels, series = _extract_tabular(df, x=x, y=y)
        first_vals = next(iter(series.values()), [])
        return cls(
            labels=labels,
            values=first_vals,
            title=title,
            width=width,
            height=height,
            style=style,
        )

    def render_canvas(self) -> Canvas:
        """Compile this donut chart into a deterministic ``Canvas``."""
        st = _resolve_style(self.style)
        bg = st.palette.bg_primary
        palette = _series_palette(st, self.colors, len(self.values))
        if self.check_contrast:
            _validate_series_contrast(palette, bg)

        c = Canvas(self.width, self.height, background=bg, id="donut_chart")
        total = max(sum(max(0.0, v) for v in self.values), 1e-6)
        cx = self.width * 0.34
        cy = self.height * 0.54
        outer_r = min(self.width * 0.26, self.height * 0.34)
        inner_r = outer_r * 0.58

        with c.transaction("render_donut_chart", validate_bounds=False):
            if self.title:
                c.add_text(
                    self.title,
                    x=28.0,
                    y=18.0,
                    font_family="sans",
                    font_style=FontStyle.BOLD,
                    font_size=22,
                    color=st.palette.text_primary,
                    id="donut_title",
                )
            angle = -math.pi / 2.0
            for idx, (lbl, val) in enumerate(zip(self.labels, self.values, strict=True)):
                frac = max(0.0, val) / total
                sweep = frac * 2.0 * math.pi
                steps = max(8, int(round(sweep * 18)))
                pts: list[tuple[float, float]] = []
                for k in range(steps + 1):
                    a = angle + sweep * (k / steps)
                    pts.append((cx + outer_r * math.cos(a), cy + outer_r * math.sin(a)))
                for k in range(steps, -1, -1):
                    a = angle + sweep * (k / steps)
                    pts.append((cx + inner_r * math.cos(a), cy + inner_r * math.sin(a)))
                c.add_shape("polygon", points=pts, fill=palette[idx], id=f"slice_{idx}")
                angle += sweep

                ly = 84.0 + idx * 34.0
                lx = self.width * 0.64
                c.add_shape(
                    "rect",
                    x=lx,
                    y=ly,
                    width=14.0,
                    height=14.0,
                    fill=palette[idx],
                    corner_radius=3.0,
                    id=f"dleg_b_{idx}",
                )
                c.add_text(
                    f"{lbl} ({frac * 100.0:.0f}%)",
                    x=lx + 22.0,
                    y=ly - 1.0,
                    font_family="mono",
                    font_size=13,
                    color=st.palette.text_primary,
                    id=f"dleg_t_{idx}",
                )
        return c

    def render_image(self) -> Image.Image:
        """Render this donut chart to an RGBA Pillow image."""
        return self.render_canvas().render_image()

    def to_svg(self) -> str:
        """Emit a resolution-independent vector SVG string for this ``DonutChart``."""
        from openstudio.charts.svg import render_donut_chart_svg

        return render_donut_chart_svg(self)


@dataclass(slots=True)
class Sparkline:
    """Compact inline style-locked sparkline curve."""

    values: list[float]
    width: int = 240
    height: int = 64
    style: Style | str | None = None
    color: str | None = None

    @classmethod
    def from_df(cls, df: Any, *, y: str | None = None, **kwargs: Any) -> Sparkline:
        """Construct a ``Sparkline`` from a 1D array, ``DataFrame`` column, or mapping."""
        _, series = _extract_tabular(df, y=y)
        vals = next(iter(series.values()), [])
        return cls(values=vals, **kwargs)

    def render_canvas(self) -> Canvas:
        """Compile this sparkline into a compact ``Canvas``."""
        st = _resolve_style(self.style)
        col = self.color or st.palette.accent_bright
        c = Canvas(self.width, self.height, background=st.palette.bg_primary, id="sparkline")
        vals = self.values or [0.0, 0.0]
        lo, hi = min(vals), max(vals)
        span = max(hi - lo, 1e-6)
        pad = 8.0
        pts = [
            (
                pad + (i / max(1, len(vals) - 1)) * (self.width - 2 * pad),
                pad + (1.0 - (v - lo) / span) * (self.height - 2 * pad),
            )
            for i, v in enumerate(vals)
        ]
        with c.transaction("render_sparkline", validate_bounds=False):
            if len(pts) >= 2:
                c.add_path(points=pts, stroke=col, stroke_width=2.5, id="spark_path")
        return c

    def render_image(self) -> Image.Image:
        """Render this sparkline to an RGBA Pillow image."""
        return self.render_canvas().render_image()

    def to_svg(self) -> str:
        """Emit a vector SVG string for this ``Sparkline``."""
        from openstudio.charts.svg import render_generic_canvas_svg

        return render_generic_canvas_svg(self)


@dataclass(slots=True)
class FlowDiagram:
    """Style-locked horizontal node-and-arrow architecture flow diagram."""

    nodes: list[str]
    edges: list[tuple[int, int]] = field(default_factory=list)
    title: str | None = None
    width: int = 860
    height: int = 240
    style: Style | str | None = None

    def render_canvas(self) -> Canvas:
        """Compile this flow diagram into a deterministic ``Canvas``."""
        st = _resolve_style(self.style)
        c = Canvas(self.width, self.height, background=st.palette.bg_primary, id="flow_diagram")
        n = max(1, len(self.nodes))
        gap = 36.0
        pad_x = 32.0
        node_w = max(80.0, (self.width - 2 * pad_x - gap * (n - 1)) / n)
        node_h = 72.0
        ny = (self.height - node_h) / 2.0 + (14.0 if self.title else 0.0)
        active_edges = (
            self.edges if self.edges else [(i, i + 1) for i in range(len(self.nodes) - 1)]
        )

        with c.transaction("render_flow", validate_bounds=False):
            if self.title:
                c.add_text(
                    self.title,
                    x=pad_x,
                    y=18.0,
                    font_family="sans",
                    font_style=FontStyle.BOLD,
                    font_size=20,
                    color=st.palette.text_primary,
                    id="flow_title",
                )
            centers: list[tuple[float, float]] = []
            for idx, label in enumerate(self.nodes):
                nx = pad_x + idx * (node_w + gap)
                c.add_shape(
                    "rect",
                    x=nx,
                    y=ny,
                    width=node_w,
                    height=node_h,
                    fill=st.palette.surface,
                    stroke=st.palette.accent_bright,
                    stroke_width=2.0,
                    corner_radius=12.0,
                    id=f"node_{idx}",
                )
                tw = FontRegistry.measure_pil_text_width(label, family="mono", font_size=13.0)
                c.add_text(
                    label,
                    x=nx + max(8.0, (node_w - tw) / 2.0),
                    y=ny + (node_h - 16.0) / 2.0,
                    font_family="mono",
                    font_style=FontStyle.BOLD,
                    font_size=13,
                    color=st.palette.text_primary,
                    id=f"node_lbl_{idx}",
                )
                centers.append((nx + node_w / 2.0, ny + node_h / 2.0))

            for e_idx, (src, dst) in enumerate(active_edges):
                if 0 <= src < len(centers) and 0 <= dst < len(centers):
                    sx = pad_x + src * (node_w + gap) + node_w
                    dx = pad_x + dst * (node_w + gap)
                    cy = ny + node_h / 2.0
                    c.add_path(
                        points=[(sx + 2.0, cy), (dx - 2.0, cy)],
                        stroke=st.palette.accent_bright,
                        stroke_width=2.5,
                        id=f"edge_{e_idx}",
                    )
        return c

    def render_image(self) -> Image.Image:
        """Render this flow diagram to an RGBA Pillow image."""
        return self.render_canvas().render_image()

    def to_svg(self) -> str:
        """Emit a vector SVG string for this ``FlowDiagram``."""
        from openstudio.charts.svg import render_generic_canvas_svg

        return render_generic_canvas_svg(self)


__all__ = [
    "AreaChart",
    "BarChart",
    "DonutChart",
    "FlowDiagram",
    "LineChart",
    "Sparkline",
]
