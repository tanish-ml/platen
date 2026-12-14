"""Cross-engine frozen ``Style`` DNA compiler with 5 orthogonal slots."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, overload

from openstudio.canvas.creative import SurfaceShader
from openstudio.core.theme import BrandTheme
from openstudio.styles.palette import StylePalette

FX_ENERGY_WEIGHTS: dict[str, float] = {
    "grain": 0.2,
    "paper_grain": 0.2,
    "scanlines": 0.5,
    "halftone": 0.6,
    "ascii_grid": 0.8,
}


@dataclass(frozen=True, slots=True)
class SkeletonSpec:
    """Define structural grid, spacing rhythm, and corner geometry for a ``Style``."""

    name: str
    grid_columns: int = 12
    margin_px: float = 48.0
    gap_px: float = 20.0
    corner_radius: float = 16.0


@dataclass(frozen=True, slots=True)
class TypographySpec:
    """Define font families, modular type scale ratio, and base size for a ``Style``."""

    heading_font: str = "sans"
    body_font: str = "sans"
    mono_font: str = "mono"
    type_scale: float = 1.25
    base_size: int = 18

    def __post_init__(self) -> None:
        """Enforce the 2-family cap across primary heading and body fonts."""
        distinct = {self.heading_font.lower(), self.body_font.lower()}
        if len(distinct) > 2:
            raise ValueError("TypographySpec allows at most 2 distinct primary font families.")
        if self.type_scale < 1.1:
            raise ValueError(f"type_scale must be >= 1.1, got {self.type_scale}.")


@dataclass(frozen=True, slots=True)
class SurfaceFXSpec:
    """Define background surface shaders governed by ``max_fx_budget <= 1.0``."""

    shaders: tuple[SurfaceShader, ...] = ()

    @property
    def total_energy(self) -> float:
        """Return total visual energy weight across active shaders."""
        return round(sum(FX_ENERGY_WEIGHTS.get(s.kind, 0.2) for s in self.shaders), 3)


@dataclass(frozen=True, slots=True)
class StrokeFinishSpec:
    """Define finish class (``crisp``, ``soft``, ``organic``, ``brutal``) and border rules."""

    finish_class: str = "crisp"
    border_width: float = 1.5
    jitter: float = 0.0
    shadow_offset_x: float = 0.0
    shadow_offset_y: float = 10.0
    shadow_blur: float = 24.0
    shadow_opacity: float = 0.30

    def __post_init__(self) -> None:
        """Validate finish class membership."""
        if self.finish_class not in {"crisp", "soft", "organic", "brutal"}:
            raise ValueError(
                f"Invalid finish_class {self.finish_class!r}; expected "
                "'crisp', 'soft', 'organic', or 'brutal'."
            )


class _StyleRemixDescriptor:
    """Descriptor allowing ``Style.remix(...)`` on both the ``Style`` class and instances."""

    @overload
    def __get__(
        self,
        instance: None,
        owner: type[Style],
    ) -> Callable[..., Style]: ...

    @overload
    def __get__(
        self,
        instance: Style,
        owner: type[Style],
    ) -> Callable[..., Style]: ...

    def __get__(
        self,
        instance: Style | None,
        owner: type[Style],
    ) -> Callable[..., Style]:
        """Bind ``remix`` to either the ``Style`` class or a specific base ``Style`` instance."""
        from openstudio.styles.synthesizer import remix_style

        if instance is None:

            def _class_remix(
                *,
                skeleton: str | Style = "MidnightPro",
                palette: str | Style | StylePalette | None = None,
                typography: str | Style | None = None,
                surface_fx: str | Style | SurfaceFXSpec | None = None,
                stroke_finish: str | Style | StrokeFinishSpec | None = None,
                name: str | None = None,
            ) -> Style:
                return remix_style(
                    skeleton=skeleton,
                    palette=palette,
                    typography=typography,
                    surface_fx=surface_fx,
                    stroke_finish=stroke_finish,
                    name=name,
                )

            return _class_remix

        base = instance

        def _instance_remix(
            *,
            skeleton: str | Style | None = None,
            palette: str | Style | StylePalette | None = None,
            typography: str | Style | None = None,
            surface_fx: str | Style | SurfaceFXSpec | None = None,
            stroke_finish: str | Style | StrokeFinishSpec | None = None,
            name: str | None = None,
        ) -> Style:
            return remix_style(
                skeleton=base if skeleton is None else skeleton,
                palette=base if palette is None else palette,
                typography=base if typography is None else typography,
                surface_fx=base if surface_fx is None else surface_fx,
                stroke_finish=base if stroke_finish is None else stroke_finish,
                name=name,
            )

        return _instance_remix


@dataclass(frozen=True, slots=True)
class Style:
    """Cross-engine frozen ``Style`` DNA compiling to CSS, LaTeX, shaders, and Manim themes.

    Parameters
    ----------
    name : str
        Canonical style name (e.g. ``"MidnightPro"`` or synthesized remix name).
    skeleton : SkeletonSpec
        Structural grid, margins, gaps, and corner radii.
    palette : StylePalette
        Contrast-locked semantic color palette.
    typography : TypographySpec
        Font families and modular scale ratio (``1.25`` or ``1.414``).
    surface_fx : SurfaceFXSpec
        Background surface shaders within the ``<= 1.0`` visual energy budget.
    stroke_finish : StrokeFinishSpec
        Finish class and border/shadow styling rules.
    traits : dict[str, str], optional
        Semantic trait tags (``mood``, ``era``, ``domain``, ``density``, ``temp``, ``mode``).
    motion_easing : str, default="ease_in_out"
        Default Timeline/Manim easing curve.
    lineage : str, default=""
        Transparent lineage recipe string recording source slots.
    """

    name: str
    skeleton: SkeletonSpec
    palette: StylePalette
    typography: TypographySpec
    surface_fx: SurfaceFXSpec
    stroke_finish: StrokeFinishSpec
    traits: dict[str, str] = field(default_factory=dict)
    motion_easing: str = "ease_in_out"
    lineage: str = ""

    def __post_init__(self) -> None:
        """Enforce default lineage string when omitted."""
        if not self.lineage:
            object.__setattr__(self, "lineage", f"{self.name}[all]")

    def _css_font_name(self, role: str) -> str:
        mapping = {
            "sans": "'Inter', 'DejaVu Sans', sans-serif",
            "serif": "'Source Serif 4', 'DejaVu Sans', serif",
            "mono": "'JetBrains Mono', 'DejaVu Sans', monospace",
            "display_geo": "'Space Grotesk', 'Inter', sans-serif",
            "display_condensed": "'Barlow Condensed', 'Inter', sans-serif",
            "display_serif": "'Playfair Display', 'Source Serif 4', serif",
        }
        return mapping.get(role.lower(), f"'{role}', 'Inter', sans-serif")

    def to_css_vars(self) -> str:
        """Compile this ``Style`` into a ``:root`` CSS custom-property stylesheet."""
        p = self.palette
        sk = self.skeleton
        ty = self.typography
        sf = self.stroke_finish
        shadow = (
            f"{sf.shadow_offset_x:.0f}px {sf.shadow_offset_y:.0f}px "
            f"{sf.shadow_blur:.0f}px rgba(0, 0, 0, {sf.shadow_opacity:.2f})"
        )
        return (
            ":root {\n"
            f"  --os-bg-primary: {p.bg_primary};\n"
            f"  --os-bg-elevated: {p.bg_elevated};\n"
            f"  --os-surface: {p.surface};\n"
            f"  --os-border-subtle: {p.border_subtle};\n"
            f"  --os-accent: {p.accent};\n"
            f"  --os-accent-bright: {p.accent_bright};\n"
            f"  --os-text-primary: {p.text_primary};\n"
            f"  --os-text-secondary: {p.text_secondary};\n"
            f"  --os-on-accent: {p.on_accent};\n"
            f"  --os-font-heading: {self._css_font_name(ty.heading_font)};\n"
            f"  --os-font-body: {self._css_font_name(ty.body_font)};\n"
            f"  --os-font-mono: {self._css_font_name(ty.mono_font)};\n"
            f"  --os-type-scale: {ty.type_scale};\n"
            f"  --os-base-size: {ty.base_size}px;\n"
            f"  --os-radius: {sk.corner_radius:.1f}px;\n"
            f"  --os-margin: {sk.margin_px:.1f}px;\n"
            f"  --os-gap: {sk.gap_px:.1f}px;\n"
            f"  --os-border-width: {sf.border_width:.1f}px;\n"
            f"  --os-shadow-card: {shadow};\n"
            "}\n"
        )

    def to_latex_preamble(self) -> str:
        """Compile this ``Style`` into LaTeX ``xcolor`` color definitions."""
        p = self.palette
        return (
            "\\usepackage{xcolor}\n"
            f"\\definecolor{{osBgPrimary}}{{HTML}}{{{p.bg_primary.lstrip('#')}}}\n"
            f"\\definecolor{{osSurface}}{{HTML}}{{{p.surface.lstrip('#')}}}\n"
            f"\\definecolor{{osAccent}}{{HTML}}{{{p.accent.lstrip('#')}}}\n"
            f"\\definecolor{{osTextPrimary}}{{HTML}}{{{p.text_primary.lstrip('#')}}}\n"
            f"\\definecolor{{osTextSecondary}}{{HTML}}{{{p.text_secondary.lstrip('#')}}}\n"
        )

    def to_shader_uniforms(self) -> dict[str, Any]:
        """Compile background shader and finish parameters into a JSON-ready uniform dict."""
        return {
            "style": self.name,
            "finish_class": self.stroke_finish.finish_class,
            "jitter": self.stroke_finish.jitter,
            "fx_energy": self.surface_fx.total_energy,
            "shaders": [s.to_dict() for s in self.surface_fx.shaders],
        }

    def to_manim_theme(self) -> dict[str, Any]:
        """Compile palette, font families, and motion easing for Manim scenes."""
        return {
            "background_color": self.palette.bg_primary,
            "primary_color": self.palette.accent,
            "accent_color": self.palette.accent_bright,
            "text_color": self.palette.text_primary,
            "secondary_text_color": self.palette.text_secondary,
            "heading_font": self.typography.heading_font,
            "body_font": self.typography.body_font,
            "mono_font": self.typography.mono_font,
            "default_easing": self.motion_easing,
        }

    def to_mesh_gradient(self, *, power: float = 2.2) -> Any:
        """Build a contrast-clamped ``MeshGradient`` matching this ``Style`` palette."""
        from openstudio.canvas.creative import MeshGradient

        return MeshGradient.from_style(self, power=power)

    def to_brand_theme(self) -> BrandTheme:
        """Return a V1-compatible ``BrandTheme`` derived from this ``Style``."""
        return BrandTheme(
            name=self.name,
            primary=self.palette.accent,
            secondary=self.palette.border_subtle,
            accent=self.palette.accent_bright,
            background=self.palette.bg_primary,
            surface=self.palette.surface,
            text_primary=self.palette.text_primary,
            text_secondary=self.palette.text_secondary,
            font_heading=self.typography.heading_font,
            font_body=self.typography.body_font,
            radius=self.skeleton.corner_radius,
            spacing=self.skeleton.gap_px,
        )

    def style_hash(self) -> str:
        """Return a deterministic SHA-256 digest of all style tokens for ``RenderCache`` keys."""
        payload = {
            "name": self.name,
            "palette": self.palette.to_dict(),
            "css": self.to_css_vars(),
            "shaders": self.to_shader_uniforms(),
        }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()[:16]

    @classmethod
    def get(cls, name: str) -> Style:
        """Look up one of the 15 curated base ``Style`` presets by name (case-insensitive)."""
        from openstudio.styles.presets import get_style

        return get_style(name)

    @classmethod
    def list_styles(cls) -> list[str]:
        """Return the sorted names of all 15 curated signature base styles."""
        from openstudio.styles.presets import list_styles

        return list_styles()

    @classmethod
    def from_seed(
        cls,
        hex_color: str,
        *,
        base: str = "MidnightPro",
        dark_mode: bool = True,
        name: str | None = None,
    ) -> Style:
        """Create a contrast-locked ``Style`` from a single seed hex color."""
        anchor = cls.get(base)
        pal = StylePalette.from_seed(hex_color, dark_mode=dark_mode)
        mode_tag = "dark" if dark_mode else "light"
        return Style(
            name=name or f"Seed({hex_color.upper()})",
            skeleton=anchor.skeleton,
            palette=pal,
            typography=anchor.typography,
            surface_fx=anchor.surface_fx,
            stroke_finish=anchor.stroke_finish,
            traits={**anchor.traits, "mode": mode_tag},
            motion_easing=anchor.motion_easing,
            lineage=f"Seed({hex_color.upper()})[palette] + {anchor.name}[skeleton, typography]",
        )

    remix = _StyleRemixDescriptor()

    @classmethod
    def resolve(
        cls,
        traits: list[str] | tuple[str, ...] | dict[str, str],
        *,
        seed_hex: str | None = None,
    ) -> Style:
        """Resolve semantic traits (and optional seed hex) into a validated ``Style``."""
        from openstudio.styles.synthesizer import resolve_style

        return resolve_style(traits, seed_hex=seed_hex)


__all__ = [
    "FX_ENERGY_WEIGHTS",
    "SkeletonSpec",
    "StrokeFinishSpec",
    "Style",
    "SurfaceFXSpec",
    "TypographySpec",
]
