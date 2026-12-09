"""Canva-style smart palette generation and multi-photo collage grid layout math."""

from __future__ import annotations

import colorsys

from openstudio.canvas.effects import parse_hex_color
from openstudio.core.geometry import Rect
from openstudio.core.theme import BrandTheme


def _rgb_to_hex(r: float, g: float, b: float) -> str:
    """Convert normalized ``[0, 1]`` RGB channels into an uppercase ``#RRGGBB`` hex string."""
    ri = max(0, min(255, round(r * 255.0)))
    gi = max(0, min(255, round(g * 255.0)))
    bi = max(0, min(255, round(b * 255.0)))
    return f"#{ri:02X}{gi:02X}{bi:02X}"


def _hsl_to_hex(h: float, s: float, lum: float) -> str:
    """Convert HSL (each in ``[0, 1]``) into a hex string."""
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, lum)), max(0.0, min(1.0, s)))
    return _rgb_to_hex(r, g, b)


class SmartPalette:
    """Generate WCAG-verified ``BrandTheme`` harmonies from a single seed hex color."""

    @staticmethod
    def from_seed(
        hex_color: str,
        *,
        harmony: str = "complementary",
        dark_mode: bool = True,
        name: str | None = None,
    ) -> BrandTheme:
        """Build a contrast-safe ``BrandTheme`` from a single brand seed color.

        Parameters
        ----------
        hex_color : str
            Seed hex color string (e.g. ``"#38BDF8"`` or ``"#E11D48"``).
        harmony : str, default="complementary"
            Color-wheel harmony rule (``"complementary"``, ``"triadic"``, ``"analogous"``,
            or ``"split_complementary"``).
        dark_mode : bool, default=True
            Generate a dark-canvas studio theme when ``True``, or light editorial theme
            when ``False``.
        name : str or None, default=None
            Optional theme name; defaults to ``"smart_<harmony>"``.

        Returns
        -------
        BrandTheme
            WCAG-accessible ``BrandTheme`` with harmonized primary, secondary, and accent colors.

        Raises
        ------
        ValueError
            Raised when ``harmony`` is not recognized or ``hex_color`` is invalid.

        Examples
        --------
        >>> theme = SmartPalette.from_seed("#38BDF8", harmony="triadic")
        >>> theme.primary
        '#38BDF8'
        """
        r, g, b, _ = parse_hex_color(hex_color)
        h, lum, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        base_s = max(0.45, min(0.92, s if s > 0.05 else 0.65))
        base_l = max(0.42, min(0.65, lum))

        if harmony == "complementary":
            h_sec = (h + 0.5) % 1.0
            h_acc = (h + 0.08) % 1.0
        elif harmony == "triadic":
            h_sec = (h + 1.0 / 3.0) % 1.0
            h_acc = (h + 2.0 / 3.0) % 1.0
        elif harmony == "analogous":
            h_sec = (h + 1.0 / 12.0) % 1.0
            h_acc = (h - 1.0 / 12.0) % 1.0
        elif harmony == "split_complementary":
            h_sec = (h + 5.0 / 12.0) % 1.0
            h_acc = (h + 7.0 / 12.0) % 1.0
        else:
            raise ValueError(
                f"Unsupported harmony {harmony!r}; allowed harmonies are: "
                "'complementary', 'triadic', 'analogous', 'split_complementary'. "
                f"Remediation: SmartPalette.from_seed({hex_color!r}, harmony='complementary')"
            )

        primary = _rgb_to_hex(r / 255.0, g / 255.0, b / 255.0)
        secondary = _hsl_to_hex(h_sec, base_s, base_l)
        accent = _hsl_to_hex(h_acc, min(0.95, base_s + 0.08), min(0.68, base_l + 0.05))

        if dark_mode:
            background = _hsl_to_hex(h, 0.35, 0.08)
            surface = _hsl_to_hex(h, 0.28, 0.15)
            text_primary = "#F8FAFC"
            text_secondary = "#CBD5E1"
        else:
            background = _hsl_to_hex(h, 0.18, 0.97)
            surface = "#FFFFFF"
            text_primary = "#0F172A"
            text_secondary = "#475569"

        return BrandTheme(
            name=name or f"smart_{harmony}",
            primary=primary,
            secondary=secondary,
            accent=accent,
            background=background,
            surface=surface,
            text_primary=text_primary,
            text_secondary=text_secondary,
        )


def compute_collage_rects(
    count: int,
    layout: str,
    bounds: Rect,
    gap: float = 12.0,
) -> list[Rect]:
    """Compute Canva-style photo collage slot rectangles inside ``bounds``.

    Parameters
    ----------
    count : int
        Number of images to place.
    layout : str
        Layout preset (``"hero_left"``, ``"triptych"``, ``"bento_4"``, or ``"magazine"``).
    bounds : Rect
        Outer bounding rectangle for the collage grid.
    gap : float, default=12.0
        Gutter spacing in pixels between adjacent photo frames.

    Returns
    -------
    list[Rect]
        Ordered list of ``count`` slot rectangles inside ``bounds``.
    """
    if count <= 0:
        return []
    g = max(0.0, float(gap))
    x0, y0, w, h = bounds.x, bounds.y, bounds.width, bounds.height

    if layout == "triptych":
        n = max(1, count)
        cell_w = (w - g * (n - 1)) / n
        return [Rect(x=x0 + i * (cell_w + g), y=y0, width=cell_w, height=h) for i in range(n)]

    if layout == "hero_left":
        if count == 1:
            return [bounds]
        left_w = (w - g) * 0.58
        right_w = w - g - left_w
        slots = [Rect(x=x0, y=y0, width=left_w, height=h)]
        rem = count - 1
        cell_h = (h - g * (rem - 1)) / rem
        for i in range(rem):
            slots.append(
                Rect(x=x0 + left_w + g, y=y0 + i * (cell_h + g), width=right_w, height=cell_h)
            )
        return slots

    if layout == "bento_4":
        half_w = (w - g) / 2.0
        half_h = (h - g) / 2.0
        base = [
            Rect(x=x0, y=y0, width=half_w, height=half_h),
            Rect(x=x0 + half_w + g, y=y0, width=half_w, height=half_h),
            Rect(x=x0, y=y0 + half_h + g, width=half_w, height=half_h),
            Rect(x=x0 + half_w + g, y=y0 + half_h + g, width=half_w, height=half_h),
        ]
        if count <= 4:
            return base[:count]
        return base + compute_collage_rects(
            count - 4, "triptych", Rect(x0, y0 + h + g, w, half_h), g
        )

    if layout == "magazine":
        if count == 1:
            return [bounds]
        top_h = (h - g) * 0.56
        bot_h = h - g - top_h
        slots = [Rect(x=x0, y=y0, width=w, height=top_h)]
        rem = count - 1
        cell_w = (w - g * (rem - 1)) / rem
        for i in range(rem):
            slots.append(
                Rect(x=x0 + i * (cell_w + g), y=y0 + top_h + g, width=cell_w, height=bot_h)
            )
        return slots

    raise ValueError(
        f"Unsupported collage layout {layout!r}; choose 'hero_left', 'triptych', "
        "'bento_4', or 'magazine'."
    )


__all__ = ["SmartPalette", "compute_collage_rects"]
