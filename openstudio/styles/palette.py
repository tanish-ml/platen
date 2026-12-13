"""Contrast-locked semantic color palette guaranteeing WCAG AAA/AA readability."""

from __future__ import annotations

import colorsys
from dataclasses import dataclass
from typing import Any

from openstudio.canvas.effects import parse_hex_color
from openstudio.canvas.renderer import _contrast_ratio
from openstudio.core.theme import BrandTheme


def _rgb_tuple(hex_color: str) -> tuple[float, float, float]:
    r, g, b, _ = parse_hex_color(hex_color)
    return (float(r), float(g), float(b))


def _hex_from_hls(h: float, lum: float, sat: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, lum)), max(0.0, min(1.0, sat)))
    return f"#{round(r * 255):02X}{round(g * 255):02X}{round(b * 255):02X}"


def _ensure_contrast(
    fg_hex: str,
    bg_hex: str,
    min_ratio: float,
    *,
    prefer_light: bool,
) -> str:
    """Adjust ``fg_hex`` lightness along its hue until contrast vs ``bg_hex`` >= ``min_ratio``."""
    bg_rgb = _rgb_tuple(bg_hex)
    if _contrast_ratio(_rgb_tuple(fg_hex), bg_rgb) >= min_ratio:
        return fg_hex.upper()
    r, g, b, _ = parse_hex_color(fg_hex)
    h, lum, sat = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    step = 0.04 if prefer_light else -0.04
    cur = lum
    for _ in range(25):
        cur = max(0.0, min(1.0, cur + step))
        cand = _hex_from_hls(h, cur, sat)
        if _contrast_ratio(_rgb_tuple(cand), bg_rgb) >= min_ratio:
            return cand
    return "#FFFFFF" if prefer_light else "#0B1120"


def _pick_on_accent(accent_hex: str) -> str:
    """Return ``#FFFFFF`` or ``#0B1120``, whichever yields higher WCAG contrast on ``accent``."""
    acc = _rgb_tuple(accent_hex)
    w_ratio = _contrast_ratio((255.0, 255.0, 255.0), acc)
    d_ratio = _contrast_ratio((11.0, 17.0, 32.0), acc)
    return "#FFFFFF" if w_ratio >= d_ratio else "#0B1120"


@dataclass(frozen=True, slots=True)
class StylePalette:
    """Contrast-locked semantic palette tokens shared across Canvas, HTML, LaTeX, and Manim.

    Parameters
    ----------
    bg_primary : str
        Primary canvas / page background hex color.
    bg_elevated : str
        Elevated card / secondary container background hex color.
    surface : str
        Interactive surface / panel hex color.
    border_subtle : str
        Hairline divider / card border hex color.
    accent : str
        Primary brand accent hex color.
    accent_bright : str
        High-contrast accent guaranteed ``>= 4.5:1`` against ``bg_primary``.
    text_primary : str
        Primary foreground text guaranteed ``>= 7.0:1`` against ``bg_primary``.
    text_secondary : str
        Secondary caption/body text guaranteed ``>= 4.5:1`` against ``bg_primary``.
    on_accent : str
        Foreground ink guaranteed ``>= 4.5:1`` against ``accent``.
    """

    bg_primary: str
    bg_elevated: str
    surface: str
    border_subtle: str
    accent: str
    accent_bright: str
    text_primary: str
    text_secondary: str
    on_accent: str

    @classmethod
    def locked(
        cls,
        *,
        bg_primary: str,
        bg_elevated: str,
        surface: str,
        border_subtle: str,
        accent: str,
        accent_bright: str | None = None,
        text_primary: str | None = None,
        text_secondary: str | None = None,
        on_accent: str | None = None,
    ) -> StylePalette:
        """Construct a ``StylePalette`` automatically enforcing WCAG contrast thresholds."""
        bg_rgb = _rgb_tuple(bg_primary)
        is_dark = _contrast_ratio((255.0, 255.0, 255.0), bg_rgb) >= _contrast_ratio(
            (0.0, 0.0, 0.0), bg_rgb
        )
        raw_tp = text_primary or ("#F8FAFC" if is_dark else "#0F172A")
        raw_ts = text_secondary or ("#CBD5E1" if is_dark else "#334155")
        raw_ab = accent_bright or accent

        tp = _ensure_contrast(raw_tp, bg_primary, 7.0, prefer_light=is_dark)
        tp = _ensure_contrast(tp, surface, 7.0, prefer_light=is_dark)
        ts = _ensure_contrast(raw_ts, bg_primary, 4.5, prefer_light=is_dark)
        ts = _ensure_contrast(ts, surface, 4.5, prefer_light=is_dark)
        ab = _ensure_contrast(raw_ab, bg_primary, 4.5, prefer_light=is_dark)
        oa = on_accent or _pick_on_accent(accent)
        if _contrast_ratio(_rgb_tuple(oa), _rgb_tuple(accent)) < 4.5:
            oa = _pick_on_accent(accent)

        return cls(
            bg_primary=bg_primary.upper(),
            bg_elevated=bg_elevated.upper(),
            surface=surface.upper(),
            border_subtle=border_subtle.upper(),
            accent=accent.upper(),
            accent_bright=ab,
            text_primary=tp,
            text_secondary=ts,
            on_accent=oa,
        )

    @classmethod
    def from_seed(cls, hex_color: str, *, dark_mode: bool = True) -> StylePalette:
        """Synthesize a contrast-locked ``StylePalette`` from a single brand seed hex color."""
        r, g, b, _ = parse_hex_color(hex_color)
        h, lum, sat = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        base_s = max(0.45, min(0.92, sat if sat > 0.08 else 0.65))
        accent = _hex_from_hls(h, max(0.42, min(0.62, lum)), base_s)
        if dark_mode:
            bg_primary = _hex_from_hls(h, 0.07, 0.30)
            bg_elevated = _hex_from_hls(h, 0.12, 0.28)
            surface = _hex_from_hls(h, 0.16, 0.25)
            border_subtle = _hex_from_hls(h, 0.26, 0.22)
        else:
            bg_primary = _hex_from_hls(h, 0.97, 0.18)
            bg_elevated = "#FFFFFF"
            surface = _hex_from_hls(h, 0.93, 0.16)
            border_subtle = _hex_from_hls(h, 0.80, 0.16)
        return cls.locked(
            bg_primary=bg_primary,
            bg_elevated=bg_elevated,
            surface=surface,
            border_subtle=border_subtle,
            accent=accent,
        )

    def verify_contrast(self) -> dict[str, float]:
        """Return measured WCAG contrast ratios for all locked semantic pairs."""
        return {
            "text_primary_vs_bg": round(
                _contrast_ratio(_rgb_tuple(self.text_primary), _rgb_tuple(self.bg_primary)), 2
            ),
            "text_secondary_vs_bg": round(
                _contrast_ratio(_rgb_tuple(self.text_secondary), _rgb_tuple(self.bg_primary)), 2
            ),
            "accent_bright_vs_bg": round(
                _contrast_ratio(_rgb_tuple(self.accent_bright), _rgb_tuple(self.bg_primary)), 2
            ),
            "on_accent_vs_accent": round(
                _contrast_ratio(_rgb_tuple(self.on_accent), _rgb_tuple(self.accent)), 2
            ),
        }

    def to_brand_theme(self, name: str = "style_palette") -> BrandTheme:
        """Convert this semantic palette into a V1-compatible ``BrandTheme``."""
        return BrandTheme(
            name=name,
            primary=self.accent,
            secondary=self.border_subtle,
            accent=self.accent_bright,
            background=self.bg_primary,
            surface=self.surface,
            text_primary=self.text_primary,
            text_secondary=self.text_secondary,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize semantic palette tokens into a JSON-compatible dictionary."""
        return {
            "bg_primary": self.bg_primary,
            "bg_elevated": self.bg_elevated,
            "surface": self.surface,
            "border_subtle": self.border_subtle,
            "accent": self.accent,
            "accent_bright": self.accent_bright,
            "text_primary": self.text_primary,
            "text_secondary": self.text_secondary,
            "on_accent": self.on_accent,
        }


__all__ = ["StylePalette"]
