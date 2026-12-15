"""Cross-engine ``Style`` DNA compiler, 15 signature presets, and Smart Style Synthesizer."""

from __future__ import annotations

from platen.styles.core import (
    FX_ENERGY_WEIGHTS,
    SkeletonSpec,
    StrokeFinishSpec,
    Style,
    SurfaceFXSpec,
    TypographySpec,
)
from platen.styles.palette import StylePalette
from platen.styles.presets import SIGNATURE_STYLES, get_style, list_styles
from platen.styles.synthesizer import (
    MAX_FX_BUDGET,
    harmonize_image,
    harmonize_svg,
    remix_style,
    resolve_style,
)

__all__ = [
    "FX_ENERGY_WEIGHTS",
    "MAX_FX_BUDGET",
    "SIGNATURE_STYLES",
    "SkeletonSpec",
    "StrokeFinishSpec",
    "Style",
    "StylePalette",
    "SurfaceFXSpec",
    "TypographySpec",
    "get_style",
    "harmonize_image",
    "harmonize_svg",
    "list_styles",
    "remix_style",
    "resolve_style",
]
