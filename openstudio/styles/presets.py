"""Fifteen curated orthogonal base ``Style`` presets for OpenStudio v2.0."""

from __future__ import annotations

from openstudio.canvas.creative import SurfaceShader
from openstudio.styles.core import (
    SkeletonSpec,
    StrokeFinishSpec,
    Style,
    SurfaceFXSpec,
    TypographySpec,
)
from openstudio.styles.palette import StylePalette


def _build_presets() -> dict[str, Style]:
    """Construct all 15 contrast-locked signature base styles."""
    specs: list[Style] = [
        # 1. MidnightPro
        Style(
            name="MidnightPro",
            skeleton=SkeletonSpec(
                "MidnightPro", grid_columns=12, margin_px=48, gap_px=20, corner_radius=18
            ),
            palette=StylePalette.locked(
                bg_primary="#0B1120",
                bg_elevated="#111C33",
                surface="#1E293B",
                border_subtle="#334155",
                accent="#38BDF8",
            ),
            typography=TypographySpec("sans", "sans", "mono", type_scale=1.25, base_size=18),
            surface_fx=SurfaceFXSpec(()),
            stroke_finish=StrokeFinishSpec(
                "crisp", border_width=1.5, shadow_offset_y=12, shadow_blur=28, shadow_opacity=0.35
            ),
            traits={
                "mood": "sleek",
                "era": "modern",
                "domain": "tech",
                "density": "balanced",
                "temp": "cool",
                "mode": "dark",
            },
            motion_easing="ease_out",
        ),
        # 2. SwissEditorial
        Style(
            name="SwissEditorial",
            skeleton=SkeletonSpec(
                "SwissEditorial", grid_columns=12, margin_px=56, gap_px=24, corner_radius=2
            ),
            palette=StylePalette.locked(
                bg_primary="#F8FAFC",
                bg_elevated="#FFFFFF",
                surface="#F1F5F9",
                border_subtle="#CBD5E1",
                accent="#DC2626",
            ),
            typography=TypographySpec("sans", "serif", "mono", type_scale=1.414, base_size=17),
            surface_fx=SurfaceFXSpec(()),
            stroke_finish=StrokeFinishSpec(
                "crisp", border_width=1.0, shadow_offset_y=0, shadow_blur=0, shadow_opacity=0.0
            ),
            traits={
                "mood": "editorial",
                "era": "modernist",
                "domain": "publishing",
                "density": "airy",
                "temp": "neutral",
                "mode": "light",
            },
            motion_easing="ease_in_out",
        ),
        # 3. CyberNeon
        Style(
            name="CyberNeon",
            skeleton=SkeletonSpec(
                "CyberNeon", grid_columns=12, margin_px=40, gap_px=18, corner_radius=10
            ),
            palette=StylePalette.locked(
                bg_primary="#050814",
                bg_elevated="#0C1226",
                surface="#131B36",
                border_subtle="#2E3B6B",
                accent="#22D3EE",
                accent_bright="#67E8F9",
            ),
            typography=TypographySpec("mono", "sans", "mono", type_scale=1.25, base_size=17),
            surface_fx=SurfaceFXSpec(
                (SurfaceShader("scanlines", intensity=0.14, color="#22D3EE", scale=6.0),)
            ),
            stroke_finish=StrokeFinishSpec(
                "crisp", border_width=1.5, shadow_offset_y=0, shadow_blur=22, shadow_opacity=0.45
            ),
            traits={
                "mood": "futuristic",
                "era": "cyber",
                "domain": "gaming",
                "density": "dense",
                "temp": "cool",
                "mode": "dark",
            },
            motion_easing="spring",
        ),
        # 4. WarmStudio
        Style(
            name="WarmStudio",
            skeleton=SkeletonSpec(
                "WarmStudio", grid_columns=12, margin_px=52, gap_px=22, corner_radius=20
            ),
            palette=StylePalette.locked(
                bg_primary="#FAF6F0",
                bg_elevated="#FFFFFF",
                surface="#F3ECE1",
                border_subtle="#DDD0BE",
                accent="#C2410C",
            ),
            typography=TypographySpec("serif", "sans", "mono", type_scale=1.25, base_size=18),
            surface_fx=SurfaceFXSpec(
                (SurfaceShader("grain", intensity=0.12, color="#78716C", scale=4.0),)
            ),
            stroke_finish=StrokeFinishSpec(
                "soft", border_width=1.0, shadow_offset_y=10, shadow_blur=24, shadow_opacity=0.14
            ),
            traits={
                "mood": "warm",
                "era": "contemporary",
                "domain": "lifestyle",
                "density": "airy",
                "temp": "warm",
                "mode": "light",
            },
            motion_easing="ease_out",
        ),
        # 5. MonoBlueprint
        Style(
            name="MonoBlueprint",
            skeleton=SkeletonSpec(
                "MonoBlueprint", grid_columns=12, margin_px=44, gap_px=16, corner_radius=4
            ),
            palette=StylePalette.locked(
                bg_primary="#0A192F",
                bg_elevated="#102442",
                surface="#173056",
                border_subtle="#3B82F6",
                accent="#60A5FA",
            ),
            typography=TypographySpec("mono", "mono", "mono", type_scale=1.25, base_size=16),
            surface_fx=SurfaceFXSpec(
                (SurfaceShader("ascii_grid", intensity=0.12, color="#60A5FA", scale=12.0),)
            ),
            stroke_finish=StrokeFinishSpec(
                "crisp", border_width=1.25, shadow_offset_y=0, shadow_blur=0, shadow_opacity=0.0
            ),
            traits={
                "mood": "technical",
                "era": "industrial",
                "domain": "engineering",
                "density": "dense",
                "temp": "cool",
                "mode": "dark",
            },
            motion_easing="linear",
        ),
        # 6. Synthwave
        Style(
            name="Synthwave",
            skeleton=SkeletonSpec(
                "Synthwave", grid_columns=12, margin_px=44, gap_px=20, corner_radius=14
            ),
            palette=StylePalette.locked(
                bg_primary="#140926",
                bg_elevated="#1F0E3A",
                surface="#2B1452",
                border_subtle="#7C3AED",
                accent="#F43F5E",
                accent_bright="#FB7185",
            ),
            typography=TypographySpec("sans", "sans", "mono", type_scale=1.414, base_size=18),
            surface_fx=SurfaceFXSpec(
                (SurfaceShader("scanlines", intensity=0.16, color="#F43F5E", scale=6.0),)
            ),
            stroke_finish=StrokeFinishSpec(
                "crisp", border_width=2.0, shadow_offset_y=8, shadow_blur=28, shadow_opacity=0.45
            ),
            traits={
                "mood": "vibrant",
                "era": "retro80s",
                "domain": "music",
                "density": "balanced",
                "temp": "warm",
                "mode": "dark",
            },
            motion_easing="ease_in_out",
        ),
        # 7. Risograph
        Style(
            name="Risograph",
            skeleton=SkeletonSpec(
                "Risograph", grid_columns=12, margin_px=48, gap_px=20, corner_radius=8
            ),
            palette=StylePalette.locked(
                bg_primary="#FBF7EE",
                bg_elevated="#FFFFFF",
                surface="#F3EAD8",
                border_subtle="#1D4ED8",
                accent="#E11D48",
            ),
            typography=TypographySpec("serif", "sans", "mono", type_scale=1.25, base_size=18),
            surface_fx=SurfaceFXSpec(
                (
                    SurfaceShader("halftone", intensity=0.16, color="#1D4ED8", scale=8.0),
                    SurfaceShader("grain", intensity=0.15, color="#78716C", scale=4.0),
                )
            ),
            stroke_finish=StrokeFinishSpec(
                "organic",
                border_width=2.0,
                jitter=0.25,
                shadow_offset_x=5,
                shadow_offset_y=5,
                shadow_blur=0,
                shadow_opacity=0.25,
            ),
            traits={
                "mood": "artistic",
                "era": "print",
                "domain": "culture",
                "density": "balanced",
                "temp": "warm",
                "mode": "light",
            },
            motion_easing="ease_out",
        ),
        # 8. Bauhaus
        Style(
            name="Bauhaus",
            skeleton=SkeletonSpec(
                "Bauhaus", grid_columns=12, margin_px=48, gap_px=20, corner_radius=0
            ),
            palette=StylePalette.locked(
                bg_primary="#F5F0E6",
                bg_elevated="#FFFFFF",
                surface="#EAE2D3",
                border_subtle="#111827",
                accent="#EAB308",
            ),
            typography=TypographySpec("sans", "sans", "mono", type_scale=1.414, base_size=18),
            surface_fx=SurfaceFXSpec(()),
            stroke_finish=StrokeFinishSpec(
                "brutal",
                border_width=3.0,
                shadow_offset_x=6,
                shadow_offset_y=6,
                shadow_blur=0,
                shadow_opacity=0.85,
            ),
            traits={
                "mood": "geometric",
                "era": "bauhaus",
                "domain": "design",
                "density": "balanced",
                "temp": "warm",
                "mode": "light",
            },
            motion_easing="ease_in_out",
        ),
        # 9. Brutalist
        Style(
            name="Brutalist",
            skeleton=SkeletonSpec(
                "Brutalist", grid_columns=12, margin_px=36, gap_px=16, corner_radius=0
            ),
            palette=StylePalette.locked(
                bg_primary="#FACC15",
                bg_elevated="#FEF08A",
                surface="#FFFFFF",
                border_subtle="#09090B",
                accent="#09090B",
            ),
            typography=TypographySpec("mono", "sans", "mono", type_scale=1.414, base_size=18),
            surface_fx=SurfaceFXSpec(()),
            stroke_finish=StrokeFinishSpec(
                "brutal",
                border_width=4.0,
                shadow_offset_x=8,
                shadow_offset_y=8,
                shadow_blur=0,
                shadow_opacity=1.0,
            ),
            traits={
                "mood": "bold",
                "era": "neo_brutal",
                "domain": "poster",
                "density": "dense",
                "temp": "warm",
                "mode": "light",
            },
            motion_easing="linear",
        ),
        # 10. ArtDeco
        Style(
            name="ArtDeco",
            skeleton=SkeletonSpec(
                "ArtDeco", grid_columns=12, margin_px=56, gap_px=22, corner_radius=4
            ),
            palette=StylePalette.locked(
                bg_primary="#0B1315",
                bg_elevated="#132124",
                surface="#1B2E33",
                border_subtle="#D4AF37",
                accent="#D4AF37",
            ),
            typography=TypographySpec("serif", "sans", "mono", type_scale=1.414, base_size=18),
            surface_fx=SurfaceFXSpec(
                (SurfaceShader("grain", intensity=0.10, color="#D4AF37", scale=4.0),)
            ),
            stroke_finish=StrokeFinishSpec(
                "crisp", border_width=2.0, shadow_offset_y=12, shadow_blur=24, shadow_opacity=0.4
            ),
            traits={
                "mood": "luxury",
                "era": "deco1920s",
                "domain": "hospitality",
                "density": "airy",
                "temp": "warm",
                "mode": "dark",
            },
            motion_easing="ease_in_out",
        ),
        # 11. Y2K
        Style(
            name="Y2K",
            skeleton=SkeletonSpec(
                "Y2K", grid_columns=12, margin_px=40, gap_px=18, corner_radius=24
            ),
            palette=StylePalette.locked(
                bg_primary="#0F172A",
                bg_elevated="#1E1B4B",
                surface="#312E81",
                border_subtle="#A5B4FC",
                accent="#EC4899",
            ),
            typography=TypographySpec("sans", "mono", "mono", type_scale=1.25, base_size=18),
            surface_fx=SurfaceFXSpec(
                (SurfaceShader("halftone", intensity=0.14, color="#A5B4FC", scale=10.0),)
            ),
            stroke_finish=StrokeFinishSpec(
                "soft", border_width=2.0, shadow_offset_y=10, shadow_blur=20, shadow_opacity=0.35
            ),
            traits={
                "mood": "playful",
                "era": "y2k",
                "domain": "social",
                "density": "balanced",
                "temp": "cool",
                "mode": "dark",
            },
            motion_easing="spring",
        ),
        # 12. Rubberhose
        Style(
            name="Rubberhose",
            skeleton=SkeletonSpec(
                "Rubberhose", grid_columns=12, margin_px=44, gap_px=20, corner_radius=18
            ),
            palette=StylePalette.locked(
                bg_primary="#FEF9E7",
                bg_elevated="#FFFFFF",
                surface="#FDE68A",
                border_subtle="#18181B",
                accent="#EF4444",
            ),
            typography=TypographySpec("sans", "sans", "mono", type_scale=1.25, base_size=19),
            surface_fx=SurfaceFXSpec(
                (SurfaceShader("grain", intensity=0.14, color="#78716C", scale=4.0),)
            ),
            stroke_finish=StrokeFinishSpec(
                "organic",
                border_width=3.5,
                jitter=0.4,
                shadow_offset_x=6,
                shadow_offset_y=6,
                shadow_blur=0,
                shadow_opacity=0.9,
            ),
            traits={
                "mood": "playful",
                "era": "vintage",
                "domain": "illustration",
                "density": "balanced",
                "temp": "warm",
                "mode": "light",
            },
            motion_easing="spring",
        ),
        # 13. NordicMinimal
        Style(
            name="NordicMinimal",
            skeleton=SkeletonSpec(
                "NordicMinimal", grid_columns=12, margin_px=64, gap_px=26, corner_radius=14
            ),
            palette=StylePalette.locked(
                bg_primary="#F4F6F8",
                bg_elevated="#FFFFFF",
                surface="#E9EEF2",
                border_subtle="#CBD5E1",
                accent="#0F766E",
            ),
            typography=TypographySpec("sans", "sans", "mono", type_scale=1.25, base_size=17),
            surface_fx=SurfaceFXSpec(()),
            stroke_finish=StrokeFinishSpec(
                "soft", border_width=1.0, shadow_offset_y=8, shadow_blur=24, shadow_opacity=0.08
            ),
            traits={
                "mood": "calm",
                "era": "minimal",
                "domain": "product",
                "density": "airy",
                "temp": "cool",
                "mode": "light",
            },
            motion_easing="ease_out",
        ),
        # 14. BotanicalPress
        Style(
            name="BotanicalPress",
            skeleton=SkeletonSpec(
                "BotanicalPress", grid_columns=12, margin_px=56, gap_px=22, corner_radius=12
            ),
            palette=StylePalette.locked(
                bg_primary="#10221B",
                bg_elevated="#163026",
                surface="#1E3F32",
                border_subtle="#34D399",
                accent="#10B981",
            ),
            typography=TypographySpec("serif", "sans", "mono", type_scale=1.25, base_size=18),
            surface_fx=SurfaceFXSpec(
                (SurfaceShader("grain", intensity=0.12, color="#A7F3D0", scale=4.0),)
            ),
            stroke_finish=StrokeFinishSpec(
                "soft", border_width=1.25, shadow_offset_y=10, shadow_blur=20, shadow_opacity=0.3
            ),
            traits={
                "mood": "organic",
                "era": "editorial",
                "domain": "nature",
                "density": "airy",
                "temp": "cool",
                "mode": "dark",
            },
            motion_easing="ease_out",
        ),
        # 15. NoirCinema
        Style(
            name="NoirCinema",
            skeleton=SkeletonSpec(
                "NoirCinema", grid_columns=12, margin_px=52, gap_px=22, corner_radius=6
            ),
            palette=StylePalette.locked(
                bg_primary="#09090B",
                bg_elevated="#141417",
                surface="#1E1E24",
                border_subtle="#3F3F46",
                accent="#F59E0B",
            ),
            typography=TypographySpec("serif", "sans", "mono", type_scale=1.414, base_size=18),
            surface_fx=SurfaceFXSpec(
                (SurfaceShader("grain", intensity=0.18, color="#E4E4E7", scale=4.0),)
            ),
            stroke_finish=StrokeFinishSpec(
                "crisp", border_width=1.0, shadow_offset_y=14, shadow_blur=32, shadow_opacity=0.55
            ),
            traits={
                "mood": "dramatic",
                "era": "cinema",
                "domain": "media",
                "density": "airy",
                "temp": "neutral",
                "mode": "dark",
            },
            motion_easing="ease_in_out",
        ),
    ]
    return {s.name: s for s in specs}


SIGNATURE_STYLES: dict[str, Style] = _build_presets()
_BY_LOWER: dict[str, Style] = {k.lower(): v for k, v in SIGNATURE_STYLES.items()}


def get_style(name: str) -> Style:
    """Resolve one of the 15 signature base styles by name (case-insensitive)."""
    key = name.strip().lower().replace("_", "").replace("-", "").replace(" ", "")
    for canon_low, style in _BY_LOWER.items():
        if canon_low == key:
            return style
    available = ", ".join(sorted(SIGNATURE_STYLES.keys()))
    raise ValueError(
        f"Unknown Style preset {name!r}; available styles: [{available}]. "
        "Remediation: Use Style.get('MidnightPro') or Style.resolve(traits=[...])."
    )


def list_styles() -> list[str]:
    """Return sorted names of all 15 signature base styles."""
    return sorted(SIGNATURE_STYLES.keys())


__all__ = ["SIGNATURE_STYLES", "get_style", "list_styles"]
