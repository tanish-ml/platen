"""Remotion-style animated data widgets (``AnimatedCounterClip`` & ``AnimatedChartClip``)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from PIL import Image, ImageDraw

from openstudio.canvas.effects import parse_hex_color
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.timeline.keyframes import Easing, evaluate_easing

_WIDGET_PALETTE: tuple[str, ...] = ("#38BDF8", "#22C55E", "#A855F7", "#F59E0B", "#EF4444")


@runtime_checkable
class TimeRenderable(Protocol):
    """Protocol for time-varying clip sources rendered at clip-local timestamp ``local_t``."""

    def render_at(self, local_t: float, width: int, height: int) -> Image.Image:
        """Render an RGBA Pillow frame for clip-local timestamp ``local_t``."""
        ...


@dataclass(slots=True)
class AnimatedCounterClip:
    """Animate a numeric KPI counter from ``start_val`` to ``end_val`` over ``duration``.

    Parameters
    ----------
    start_val : float
        Starting numeric value at ``t = 0``.
    end_val : float
        Target numeric value at ``t = duration``.
    prefix : str, default=""
        Optional leading string (for example ``"$"``).
    suffix : str, default=""
        Optional trailing string (for example ``"%"`` or ``" ms"``).
    duration : float, default=1.5
        Animation duration in seconds.
    easing : Easing or str, default="ease_out"
        Interpolation easing curve.
    decimals : int, default=0
        Decimal places formatted in the displayed number.
    font_size : int, default=64
        Numeric readout font size in pixels.
    color : str, default="#F8FAFC"
        Numeric readout hex color.
    background : str, default="#0F172A"
        Backdrop hex color.
    label : str or None, default=None
        Optional subtitle label displayed beneath the numeric readout.
    """

    start_val: float
    end_val: float
    prefix: str = ""
    suffix: str = ""
    duration: float = 1.5
    easing: Easing | str = Easing.EASE_OUT
    decimals: int = 0
    font_size: int = 64
    color: str = "#F8FAFC"
    background: str = "#0F172A"
    label: str | None = None

    def value_at(self, local_t: float) -> float:
        """Evaluate the eased numeric counter value at clip-local timestamp ``local_t``."""
        frac = max(0.0, min(1.0, local_t / max(1e-6, self.duration)))
        eased = evaluate_easing(frac, self.easing)
        return self.start_val + (self.end_val - self.start_val) * eased

    def render_at(self, local_t: float, width: int, height: int) -> Image.Image:
        """Render the animated numeric counter frame at ``local_t``."""
        val = self.value_at(local_t)
        formatted = f"{val:,.{max(0, self.decimals)}f}"
        display = f"{self.prefix}{formatted}{self.suffix}"

        img = Image.new("RGBA", (width, height), parse_hex_color(self.background))
        draw = ImageDraw.Draw(img)
        num_font = FontRegistry.get_pil_font("sans", FontStyle.BOLD, self.font_size)
        nw, nh = FontRegistry.measure_text(
            display, family="sans", style=FontStyle.BOLD, font_size=float(self.font_size)
        )
        nx = round((width - nw) / 2.0)
        ny = round((height - nh) / 2.0) - (16 if self.label else 0)
        draw.text((nx, ny), display, font=num_font, fill=parse_hex_color(self.color))

        if self.label:
            lbl_size = max(14, round(self.font_size * 0.34))
            lbl_font = FontRegistry.get_pil_font("sans", FontStyle.REGULAR, lbl_size)
            lw, _ = FontRegistry.measure_text(
                self.label, family="sans", style=FontStyle.REGULAR, font_size=float(lbl_size)
            )
            lx = round((width - lw) / 2.0)
            ly = ny + round(nh) + 12
            draw.text((lx, ly), self.label, font=lbl_font, fill=parse_hex_color("#94A3B8"))
        return img

    def to_dict(self) -> dict[str, Any]:
        """Serialize animated counter configuration into a JSON-compatible dictionary."""
        return {
            "type": "AnimatedCounterClip",
            "start_val": self.start_val,
            "end_val": self.end_val,
            "prefix": self.prefix,
            "suffix": self.suffix,
            "duration": self.duration,
            "easing": str(Easing(self.easing)),
            "label": self.label,
        }


@dataclass(slots=True)
class AnimatedChartClip:
    """Animate a bar or line chart growing smoothly over ``duration`` seconds.

    Parameters
    ----------
    kind : str, default="bar"
        Chart style (``"bar"`` or ``"line"``).
    labels : Sequence[str], optional
        Category axis labels.
    series : Mapping[str, Sequence[float]], optional
        Named numeric series mapping series title to values.
    duration : float, default=2.0
        Growth animation duration in seconds.
    easing : Easing or str, default="ease_out"
        Progress easing curve.
    title : str or None, default=None
        Optional chart heading.
    colors : Sequence[str] or None, default=None
        Optional custom series hex color palette.
    background : str, default="#0F172A"
        Frame background hex color.
    """

    kind: str = "bar"
    labels: Sequence[str] = ()
    series: Mapping[str, Sequence[float]] = field(default_factory=dict)
    duration: float = 2.0
    easing: Easing | str = Easing.EASE_OUT
    title: str | None = None
    colors: Sequence[str] | None = None
    background: str = "#0F172A"

    def __post_init__(self) -> None:
        """Validate chart kind."""
        if self.kind not in {"bar", "line"}:
            raise ValueError(f"AnimatedChartClip kind must be 'bar' or 'line', got {self.kind!r}.")

    def render_at(self, local_t: float, width: int, height: int) -> Image.Image:
        """Render the animated chart frame at clip-local timestamp ``local_t``."""
        frac = max(0.0, min(1.0, local_t / max(1e-6, self.duration)))
        progress = evaluate_easing(frac, self.easing)

        img = Image.new("RGBA", (width, height), parse_hex_color(self.background))
        draw = ImageDraw.Draw(img)
        palette = list(self.colors) if self.colors else list(_WIDGET_PALETTE)

        pad_x = round(width * 0.1)
        plot_top = round(height * (0.22 if self.title else 0.12))
        plot_bottom = round(height * 0.84)
        plot_left = pad_x
        plot_right = width - pad_x
        plot_w = max(20, plot_right - plot_left)
        plot_h = max(20, plot_bottom - plot_top)

        if self.title:
            t_font = FontRegistry.get_pil_font(
                "sans", FontStyle.BOLD, max(16, round(height * 0.06))
            )
            draw.text(
                (plot_left, round(height * 0.06)),
                self.title,
                font=t_font,
                fill=(248, 250, 252, 255),
            )

        # Baseline
        draw.line(
            [(plot_left, plot_bottom), (plot_right, plot_bottom)],
            fill=(100, 116, 139, 255),
            width=2,
        )

        items = list(self.series.items())
        if not items:
            return img
        all_vals = [float(v) for _, vals in items for v in vals]
        max_val = max(all_vals, default=1.0)
        if max_val <= 0.0:
            max_val = 1.0

        n_cats = max(len(self.labels), max((len(v) for _, v in items), default=1))
        group_w = plot_w / float(max(1, n_cats))

        if self.kind == "bar":
            n_series = len(items)
            bar_w = max(6.0, (group_w * 0.7) / float(max(1, n_series)))
            for s_idx, (_, vals) in enumerate(items):
                col = parse_hex_color(palette[s_idx % len(palette)])
                for c_idx, val in enumerate(vals):
                    bh = max(1, round((max(0.0, float(val)) / max_val) * plot_h * progress))
                    bx0 = round(plot_left + c_idx * group_w + group_w * 0.15 + s_idx * bar_w)
                    bx1 = round(bx0 + bar_w - 3.0)
                    draw.rounded_rectangle(
                        [bx0, plot_bottom - bh, max(bx0 + 2, bx1), plot_bottom],
                        radius=4,
                        fill=col,
                    )
        else:
            for s_idx, (_, vals) in enumerate(items):
                col = parse_hex_color(palette[s_idx % len(palette)])
                pts: list[tuple[int, int]] = []
                for c_idx, val in enumerate(vals):
                    px = round(plot_left + (c_idx + 0.5) * group_w)
                    py = round(plot_bottom - (max(0.0, float(val)) / max_val) * plot_h * progress)
                    pts.append((px, py))
                if len(pts) >= 2:
                    draw.line(pts, fill=col, width=4)
                for px, py in pts:
                    draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=col)

        lbl_font = FontRegistry.get_pil_font(
            "sans", FontStyle.REGULAR, max(12, round(height * 0.038))
        )
        for c_idx in range(n_cats):
            lbl = self.labels[c_idx] if c_idx < len(self.labels) else str(c_idx + 1)
            lw, _ = FontRegistry.measure_text(
                lbl,
                family="sans",
                style=FontStyle.REGULAR,
                font_size=float(max(12, round(height * 0.038))),
            )
            lx = round(plot_left + (c_idx + 0.5) * group_w - lw / 2.0)
            draw.text((lx, plot_bottom + 8), lbl, font=lbl_font, fill=(203, 213, 225, 255))

        return img

    def to_dict(self) -> dict[str, Any]:
        """Serialize animated chart configuration into a JSON-compatible dictionary."""
        return {
            "type": "AnimatedChartClip",
            "kind": self.kind,
            "labels": list(self.labels),
            "series": {k: [float(v) for v in vals] for k, vals in self.series.items()},
            "duration": self.duration,
            "title": self.title,
        }


__all__ = ["AnimatedChartClip", "AnimatedCounterClip", "TimeRenderable"]
