"""SVG-native editorial charts: ``SlopeChart`` and ``Heatmap``."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from html import escape as _esc
from typing import TYPE_CHECKING

from PIL import Image

from openstudio.charts.core import _resolve_style, _series_palette
from openstudio.charts.svg import dodge_label_positions
from openstudio.styles.core import Style

if TYPE_CHECKING:
    from openstudio.canvas.project import Canvas


def format_chart_value(val: float, fmt: str | None = None) -> str:
    """Format a chart numeric value using optional Python ``{v:...}`` template (zero ``-0.0``)."""
    clean = 0.0 if abs(val) < 1e-9 else float(val)
    if not fmt:
        return f"{clean:.1f}"
    try:
        return fmt.format(v=clean)
    except Exception:  # noqa: BLE001
        return f"{clean:.1f}"


def _lerp_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    h1, h2 = c1.lstrip("#"), c2.lstrip("#")
    r1, g1, b1 = int(h1[0:2], 16), int(h1[2:4], 16), int(h1[4:6], 16)
    r2, g2, b2 = int(h2[0:2], 16), int(h2[2:4], 16), int(h2[4:6], 16)
    r = round(r1 + (r2 - r1) * t)
    g = round(g1 + (g2 - g1) * t)
    b = round(b1 + (b2 - b1) * t)
    return f"#{r:02X}{g:02X}{b:02X}"


def _is_dark_hex(hex_color: str) -> bool:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 135.0


@dataclass(slots=True)
class SlopeChart:
    """Before/after comparative ranking and transition chart with greedy label dodging."""

    labels: list[str]
    left_values: list[float]
    right_values: list[float]
    left_title: str = "Before"
    right_title: str = "After"
    title: str | None = None
    highlight: Sequence[str] | None = None
    value_format: str | None = None
    width: int = 680
    height: int = 400
    style: Style | str | None = None
    transparent_bg: bool = False

    def to_svg(self) -> str:
        """Render this ``SlopeChart`` directly into crisp, standalone vector SVG."""
        st = _resolve_style(self.style)
        w, h = int(self.width), int(self.height)
        pad_t = 76.0 if self.title else 46.0
        pad_b = 34.0
        lx = w * 0.28
        rx = w * 0.72
        plot_h = max(80.0, h - pad_t - pad_b)

        all_v = [*self.left_values, *self.right_values] or [0.0, 1.0]
        lo, hi = min(all_v), max(all_v)
        if hi <= lo:
            hi = lo + 1.0

        def _y(v: float) -> float:
            return pad_t + plot_h * (1.0 - (v - lo) / (hi - lo))

        left_ys = [_y(v) for v in self.left_values]
        right_ys = [_y(v) for v in self.right_values]
        dodged_l = dodge_label_positions(left_ys, min_gap=18.0, y_min=pad_t, y_max=pad_t + plot_h)
        dodged_r = dodge_label_positions(right_ys, min_gap=18.0, y_min=pad_t, y_max=pad_t + plot_h)

        hi_set = set(self.highlight) if self.highlight else set()
        palette = _series_palette(st, None, max(1, len(self.labels)))

        parts: list[str] = []
        if not self.transparent_bg:
            parts.append(
                f'<rect x="0" y="0" width="{w}" height="{h}" rx="12" '
                f'fill="{st.palette.bg_primary}"/>'
            )
        if self.title:
            parts.append(
                f'<text x="32" y="34" font-family="Inter, sans-serif" font-size="18" '
                f'font-weight="700" fill="{st.palette.text_primary}">{_esc(self.title)}</text>'
            )
        # Column headers & vertical guide rules
        parts.append(
            f'<line x1="{lx:.1f}" y1="{pad_t - 6:.1f}" x2="{lx:.1f}" y2="{pad_t + plot_h + 6:.1f}" '
            f'stroke="{st.palette.border_subtle}" stroke-width="1.4"/>'
            f'<line x1="{rx:.1f}" y1="{pad_t - 6:.1f}" x2="{rx:.1f}" y2="{pad_t + plot_h + 6:.1f}" '
            f'stroke="{st.palette.border_subtle}" stroke-width="1.4"/>'
            f'<text x="{lx:.1f}" y="{pad_t - 16:.1f}" text-anchor="middle" '
            f'font-family="JetBrains Mono, monospace" font-size="12" font-weight="700" '
            f'fill="{st.palette.text_secondary}">{_esc(self.left_title)}</text>'
            f'<text x="{rx:.1f}" y="{pad_t - 16:.1f}" text-anchor="middle" '
            f'font-family="JetBrains Mono, monospace" font-size="12" font-weight="700" '
            f'fill="{st.palette.text_secondary}">{_esc(self.right_title)}</text>'
        )

        n = min(len(self.labels), len(self.left_values), len(self.right_values))
        for i in range(n):
            lbl = self.labels[i]
            is_hi = (not hi_set) or (lbl in hi_set)
            col = palette[i % len(palette)] if is_hi else st.palette.border_subtle
            sw = 3.0 if is_hi else 1.5
            op = 0.95 if is_hi else 0.55
            ly, ry = left_ys[i], right_ys[i]
            l_txt = f"{lbl}  {format_chart_value(self.left_values[i], self.value_format)}"
            r_txt = f"{format_chart_value(self.right_values[i], self.value_format)}  {lbl}"
            txt_col = col if is_hi else st.palette.text_secondary
            fw = "700" if is_hi else "400"
            parts.append(
                f'<line x1="{lx:.1f}" y1="{ly:.1f}" x2="{rx:.1f}" y2="{ry:.1f}" '
                f'stroke="{col}" stroke-width="{sw:.1f}" opacity="{op:.2f}"/>'
                f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4.2" fill="{col}"/>'
                f'<circle cx="{rx:.1f}" cy="{ry:.1f}" r="4.2" fill="{col}"/>'
                f'<text x="{lx - 12:.1f}" y="{dodged_l[i] + 4:.1f}" text-anchor="end" '
                f'font-family="JetBrains Mono, monospace" font-size="11" '
                f'font-weight="{fw}" fill="{txt_col}">{_esc(l_txt)}</text>'
                f'<text x="{rx + 12:.1f}" y="{dodged_r[i] + 4:.1f}" text-anchor="start" '
                f'font-family="JetBrains Mono, monospace" font-size="11" '
                f'font-weight="{fw}" fill="{txt_col}">{_esc(r_txt)}</text>'
            )

        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}">{"".join(parts)}</svg>'
        )

    def render_canvas(self) -> Canvas:
        """Compile this ``SlopeChart`` into a ``Canvas`` via ``HtmlBlock``."""
        from openstudio.canvas.project import Canvas

        st = _resolve_style(self.style)
        c = Canvas(
            self.width,
            self.height,
            background="#00000000" if self.transparent_bg else st.palette.bg_primary,
            id="slope_chart",
        )
        with c.transaction("slope_chart", validate_bounds=False):
            c.add_html_block(
                self.to_svg(),
                x=0,
                y=0,
                width=self.width,
                height=self.height,
                style=st,
                audit_dom=False,
                id="slope_svg",
            )
        return c

    def render_image(self) -> Image.Image:
        """Render this ``SlopeChart`` into an RGBA Pillow image."""
        return self.render_canvas().render_image()


@dataclass(slots=True)
class Heatmap:
    """SVG-native matrix correlation and temporal intensity heatmap with WCAG cell text."""

    matrix: list[list[float]]
    x_labels: list[str]
    y_labels: list[str]
    title: str | None = None
    value_format: str = "{v:.1f}"
    width: int = 680
    height: int = 420
    style: Style | str | None = None
    transparent_bg: bool = False

    def to_svg(self) -> str:
        """Render this ``Heatmap`` directly into crisp, standalone vector SVG."""
        st = _resolve_style(self.style)
        w, h = int(self.width), int(self.height)
        pad_l, pad_r, pad_b = 96.0, 28.0, 48.0
        pad_t = 64.0 if self.title else 28.0
        rows = max(1, len(self.matrix))
        cols = max(1, len(self.matrix[0]) if self.matrix else 1)
        plot_w = max(80.0, w - pad_l - pad_r)
        plot_h = max(80.0, h - pad_t - pad_b)
        cw = plot_w / cols
        ch = plot_h / rows

        flat = [float(v) for row in self.matrix for v in row] or [0.0, 1.0]
        lo, hi = min(flat), max(flat)
        if hi <= lo:
            hi = lo + 1.0

        parts: list[str] = []
        if not self.transparent_bg:
            parts.append(
                f'<rect x="0" y="0" width="{w}" height="{h}" rx="12" '
                f'fill="{st.palette.bg_primary}"/>'
            )
        if self.title:
            parts.append(
                f'<text x="{pad_l:.1f}" y="34" font-family="Inter, sans-serif" font-size="18" '
                f'font-weight="700" fill="{st.palette.text_primary}">{_esc(self.title)}</text>'
            )

        for r_idx, row in enumerate(self.matrix):
            y0 = pad_t + r_idx * ch
            if r_idx < len(self.y_labels):
                parts.append(
                    f'<text x="{pad_l - 10:.1f}" y="{y0 + ch / 2 + 4:.1f}" text-anchor="end" '
                    f'font-family="JetBrains Mono, monospace" font-size="11" '
                    f'fill="{st.palette.text_secondary}">{_esc(self.y_labels[r_idx])}</text>'
                )
            for c_idx, val in enumerate(row):
                x0 = pad_l + c_idx * cw
                frac = (float(val) - lo) / (hi - lo)
                cell_bg = _lerp_hex(st.palette.surface, st.palette.accent, frac)
                cell_fg = "#F8FAFC" if _is_dark_hex(cell_bg) else "#0F172A"
                val_s = _esc(format_chart_value(float(val), self.value_format))
                parts.append(
                    f'<rect x="{x0 + 2:.1f}" y="{y0 + 2:.1f}" width="{max(4.0, cw - 4):.1f}" '
                    f'height="{max(4.0, ch - 4):.1f}" rx="6" fill="{cell_bg}" '
                    f'stroke="{st.palette.bg_primary}" stroke-width="1"/>'
                    f'<text x="{x0 + cw / 2:.1f}" y="{y0 + ch / 2 + 4:.1f}" text-anchor="middle" '
                    f'font-family="JetBrains Mono, monospace" font-size="11" font-weight="700" '
                    f'fill="{cell_fg}">{val_s}</text>'
                )

        for c_idx, xl in enumerate(self.x_labels[:cols]):
            cx = pad_l + (c_idx + 0.5) * cw
            parts.append(
                f'<text x="{cx:.1f}" y="{pad_t + plot_h + 22:.1f}" text-anchor="middle" '
                f'font-family="JetBrains Mono, monospace" font-size="11" '
                f'fill="{st.palette.text_secondary}">{_esc(xl)}</text>'
            )

        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}">{"".join(parts)}</svg>'
        )

    def render_canvas(self) -> Canvas:
        """Compile this ``Heatmap`` into a ``Canvas`` via ``HtmlBlock``."""
        from openstudio.canvas.project import Canvas

        st = _resolve_style(self.style)
        c = Canvas(
            self.width,
            self.height,
            background="#00000000" if self.transparent_bg else st.palette.bg_primary,
            id="heatmap_chart",
        )
        with c.transaction("heatmap_chart", validate_bounds=False):
            c.add_html_block(
                self.to_svg(),
                x=0,
                y=0,
                width=self.width,
                height=self.height,
                style=st,
                audit_dom=False,
                id="heatmap_svg",
            )
        return c

    def render_image(self) -> Image.Image:
        """Render this ``Heatmap`` into an RGBA Pillow image."""
        return self.render_canvas().render_image()


__all__ = ["Heatmap", "SlopeChart", "format_chart_value"]
