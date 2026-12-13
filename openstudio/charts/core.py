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
            check_collisions=check_collisions,
        )

    def render_canvas(self) -> Canvas:
        """Compile this bar chart into a deterministic ``Canvas``."""
        st = _resolve_style(self.style)
        bg = st.palette.bg_primary
        palette = _series_palette(st, self.colors, len(self.series))
        if self.check_contrast:
            _validate_series_contrast(palette, bg)

        c = Canvas(self.width, self.height, background=bg, id="bar_chart")
        pad_l, pad_r, pad_t, pad_b = 76.0, 32.0, 68.0 if self.title else 28.0, 56.0
        plot_w = max(80.0, self.width - pad_l - pad_r)
        plot_h = max(80.0, self.height - pad_t - pad_b)
        n_groups = max(1, len(self.labels))
        n_series = max(1, len(self.series))
        all_vals = [v for vals in self.series.values() for v in vals] or [1.0]
        max_val = max(max(all_vals), 1e-6)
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
                    f"{max_val * frac:.1f}",
                    x=12.0,
                    y=max(0.0, gy - 7.0),
                    font_family="mono",
                    font_size=11,
                    color=st.palette.text_secondary,
                    id=f"ytick_{tick_i}",
                )

            inner_w = group_w * 0.72
            bar_w = max(6.0, inner_w / n_series - 4.0)
            for s_idx, (s_name, vals) in enumerate(self.series.items()):
                col = palette[s_idx]
                for g_idx, val in enumerate(vals[:n_groups]):
                    bh = max(2.0, (max(0.0, val) / max_val) * plot_h)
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
                if len(self.series) > 1:
                    lx = self.width - pad_r - 120.0 * (len(self.series) - s_idx)
                    c.add_shape(
                        "rect", x=lx, y=24.0, width=10.0, height=10.0, fill=col, id=f"leg_b_{s_idx}"
                    )
                    c.add_text(
                        s_name[:12],
                        x=lx + 16.0,
                        y=21.0,
                        font_family="mono",
                        font_size=11,
                        color=st.palette.text_secondary,
                        id=f"leg_t_{s_idx}",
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
            check_collisions=check_collisions,
        )

    def render_canvas(self) -> Canvas:
        """Compile this line/area chart into a deterministic ``Canvas``."""
        st = _resolve_style(self.style)
        bg = st.palette.bg_primary
        palette = _series_palette(st, self.colors, len(self.series))
        if self.check_contrast:
            _validate_series_contrast(palette, bg)

        c = Canvas(self.width, self.height, background=bg, id="line_chart")
        pad_l, pad_r, pad_t, pad_b = 76.0, 32.0, 68.0 if self.title else 28.0, 56.0
        plot_w = max(80.0, self.width - pad_l - pad_r)
        plot_h = max(80.0, self.height - pad_t - pad_b)
        n_pts = max(2, len(self.labels))
        xs = [pad_l + (i / max(1, n_pts - 1)) * plot_w for i in range(len(self.labels))]
        _check_x_label_collisions(
            self.labels, xs, font_size=12, check_collisions=self.check_collisions
        )

        all_vals = [v for vals in self.series.values() for v in vals] or [0.0, 1.0]
        lo = min(0.0, min(all_vals))
        hi = max(max(all_vals), lo + 1e-6)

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


__all__ = [
    "AreaChart",
    "BarChart",
    "DonutChart",
    "FlowDiagram",
    "LineChart",
    "Sparkline",
]
