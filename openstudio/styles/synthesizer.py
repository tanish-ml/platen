"""Smart Style Synthesizer (``Style.remix`` / ``Style.resolve``) & mount-time harmonization."""

from __future__ import annotations

import re
from collections.abc import Sequence

import numpy as np
from PIL import Image

from openstudio.canvas.creative import SurfaceShader, render_surface_shader
from openstudio.canvas.effects import parse_hex_color
from openstudio.styles.core import (
    FX_ENERGY_WEIGHTS,
    SkeletonSpec,
    StrokeFinishSpec,
    Style,
    SurfaceFXSpec,
    TypographySpec,
)
from openstudio.styles.palette import StylePalette
from openstudio.styles.presets import SIGNATURE_STYLES, get_style

MAX_FX_BUDGET: float = 1.0


def _resolve_slot_style(slot: str | Style) -> Style:
    return slot if isinstance(slot, Style) else get_style(slot)


def _enforce_fx_budget(shaders: Sequence[SurfaceShader]) -> tuple[SurfaceShader, ...]:
    """Drop lower-priority shaders if total visual energy weight exceeds ``1.0``."""
    kept: list[SurfaceShader] = []
    used = 0.0
    for shader in shaders:
        w = FX_ENERGY_WEIGHTS.get(shader.kind, 0.2)
        if used + w <= MAX_FX_BUDGET + 1e-6:
            kept.append(shader)
            used += w
    return tuple(kept)


def _normalize_finish_compatibility(
    skeleton: SkeletonSpec,
    finish: StrokeFinishSpec,
) -> tuple[SkeletonSpec, StrokeFinishSpec]:
    """Enforce finish-class compatibility matrix (organic/brutal vs soft shadows/radii)."""
    if finish.finish_class == "organic" and finish.jitter > 0.0 and finish.shadow_blur > 0.0:
        # Organic jitter strokes normalize soft blurred shadows into crisp flat offset ink shadows.
        finish = StrokeFinishSpec(
            finish_class="organic",
            border_width=max(2.0, finish.border_width),
            jitter=finish.jitter,
            shadow_offset_x=max(4.0, finish.shadow_offset_x or 5.0),
            shadow_offset_y=max(4.0, finish.shadow_offset_y or 5.0),
            shadow_blur=0.0,
            shadow_opacity=max(0.25, finish.shadow_opacity),
        )
    elif finish.finish_class == "brutal":
        skeleton = SkeletonSpec(
            name=skeleton.name,
            grid_columns=skeleton.grid_columns,
            margin_px=skeleton.margin_px,
            gap_px=skeleton.gap_px,
            corner_radius=0.0,
        )
        finish = StrokeFinishSpec(
            finish_class="brutal",
            border_width=max(3.0, finish.border_width),
            jitter=0.0,
            shadow_offset_x=max(6.0, finish.shadow_offset_x or 6.0),
            shadow_offset_y=max(6.0, finish.shadow_offset_y or 6.0),
            shadow_blur=0.0,
            shadow_opacity=max(0.85, finish.shadow_opacity),
        )
    return skeleton, finish


def remix_style(
    *,
    skeleton: str | Style = "MidnightPro",
    palette: str | Style | StylePalette | None = None,
    typography: str | Style | None = None,
    surface_fx: str | Style | SurfaceFXSpec | None = None,
    stroke_finish: str | Style | StrokeFinishSpec | None = None,
    name: str | None = None,
) -> Style:
    """Assemble a validated hybrid ``Style`` across the 5 orthogonal DNA slots.

    Enforces single-authority skeleton & WCAG-locked palette, ``max_fx_budget <= 1.0``,
    finish-class auto-normalization, 2-font-family cap, and transparent lineage recording.
    """
    sk_src = _resolve_slot_style(skeleton)
    sk_spec = sk_src.skeleton

    # Palette authority
    if palette is None:
        pal_spec = sk_src.palette
        pal_label = sk_src.name
    elif isinstance(palette, StylePalette):
        pal_spec = StylePalette.locked(
            bg_primary=palette.bg_primary,
            bg_elevated=palette.bg_elevated,
            surface=palette.surface,
            border_subtle=palette.border_subtle,
            accent=palette.accent,
            accent_bright=palette.accent_bright,
            text_primary=palette.text_primary,
            text_secondary=palette.text_secondary,
            on_accent=palette.on_accent,
        )
        pal_label = "CustomPalette"
    else:
        p_src = _resolve_slot_style(palette)
        pal_spec = p_src.palette
        pal_label = p_src.name

    # Typography authority (2-family cap enforced by TypographySpec)
    if typography is None:
        ty_spec = sk_src.typography
        ty_label = sk_src.name
    else:
        t_src = _resolve_slot_style(typography)
        ty_spec = TypographySpec(
            heading_font=t_src.typography.heading_font,
            body_font=t_src.typography.body_font,
            mono_font=t_src.typography.mono_font,
            type_scale=t_src.typography.type_scale,
            base_size=t_src.typography.base_size,
        )
        ty_label = t_src.name

    # Surface FX authority (visual energy budget <= 1.0)
    if surface_fx is None:
        fx_spec = SurfaceFXSpec(_enforce_fx_budget(sk_src.surface_fx.shaders))
        fx_label = sk_src.name
    elif isinstance(surface_fx, SurfaceFXSpec):
        fx_spec = SurfaceFXSpec(_enforce_fx_budget(surface_fx.shaders))
        fx_label = "CustomFX"
    else:
        fx_src = _resolve_slot_style(surface_fx)
        fx_spec = SurfaceFXSpec(_enforce_fx_budget(fx_src.surface_fx.shaders))
        fx_label = fx_src.name

    # Stroke finish authority + compatibility matrix normalization
    if stroke_finish is None:
        sf_spec = sk_src.stroke_finish
        sf_label = sk_src.name
    elif isinstance(stroke_finish, StrokeFinishSpec):
        sf_spec = stroke_finish
        sf_label = "CustomFinish"
    else:
        sf_src = _resolve_slot_style(stroke_finish)
        sf_spec = sf_src.stroke_finish
        sf_label = sf_src.name

    sk_spec, sf_spec = _normalize_finish_compatibility(sk_spec, sf_spec)

    # Build transparent grouped lineage string
    slot_map: dict[str, list[str]] = {}
    for slot_name, src_label in (
        ("palette", pal_label),
        ("skeleton", sk_src.name),
        ("typography", ty_label),
        ("surface_fx", fx_label),
        ("stroke_finish", sf_label),
    ):
        slot_map.setdefault(src_label, []).append(slot_name)
    lineage = " + ".join(f"{src}[{', '.join(slots)}]" for src, slots in slot_map.items())

    return Style(
        name=name or f"Remix({pal_label}/{sk_src.name})",
        skeleton=sk_spec,
        palette=pal_spec,
        typography=ty_spec,
        surface_fx=fx_spec,
        stroke_finish=sf_spec,
        traits=dict(sk_src.traits),
        motion_easing=sk_src.motion_easing,
        lineage=lineage,
    )


_SLOT_TRAIT_HINTS: dict[str, dict[str, tuple[str, ...]]] = {
    "palette": {
        "warm": ("WarmStudio", "Risograph", "Bauhaus", "ArtDeco"),
        "vintage": ("WarmStudio", "Risograph", "ArtDeco", "Bauhaus"),
        "retro": ("Synthwave", "Risograph", "WarmStudio"),
        "space": ("MidnightPro", "CyberNeon", "MonoBlueprint", "Synthwave"),
        "dark": ("MidnightPro", "CyberNeon", "MonoBlueprint", "ArtDeco", "Synthwave"),
        "light": ("SwissEditorial", "WarmStudio", "Risograph", "Bauhaus"),
        "cool": ("MidnightPro", "MonoBlueprint", "CyberNeon"),
        "cyber": ("CyberNeon", "Synthwave"),
        "neon": ("CyberNeon", "Synthwave"),
        "luxury": ("ArtDeco", "MidnightPro"),
        "editorial": ("SwissEditorial", "WarmStudio"),
        "brutal": ("Brutalist", "Bauhaus"),
        "vibrant": ("Synthwave", "CyberNeon", "Risograph"),
        "print": ("Risograph", "WarmStudio"),
    },
    "skeleton": {
        "technical": ("MonoBlueprint", "SwissEditorial", "MidnightPro"),
        "engineering": ("MonoBlueprint", "MidnightPro"),
        "blueprint": ("MonoBlueprint",),
        "space": ("MonoBlueprint", "MidnightPro", "CyberNeon"),
        "editorial": ("SwissEditorial", "WarmStudio"),
        "publishing": ("SwissEditorial",),
        "geometric": ("Bauhaus", "SwissEditorial"),
        "poster": ("Brutalist", "Bauhaus", "Risograph"),
        "dense": ("MonoBlueprint", "CyberNeon", "Brutalist"),
        "airy": ("SwissEditorial", "WarmStudio"),
        "modern": ("MidnightPro", "SwissEditorial"),
        "vintage": ("Risograph", "ArtDeco", "Bauhaus"),
    },
    "typography": {
        "technical": ("MonoBlueprint", "CyberNeon"),
        "mono": ("MonoBlueprint", "CyberNeon", "Brutalist"),
        "engineering": ("MonoBlueprint",),
        "space": ("MonoBlueprint", "MidnightPro", "CyberNeon"),
        "editorial": ("SwissEditorial", "WarmStudio"),
        "serif": ("WarmStudio", "ArtDeco", "Risograph", "SwissEditorial"),
        "vintage": ("ArtDeco", "Risograph", "WarmStudio"),
        "warm": ("WarmStudio", "Risograph"),
        "modern": ("MidnightPro", "SwissEditorial"),
        "brutal": ("Brutalist", "Bauhaus"),
    },
    "surface_fx": {
        "vintage": ("Risograph", "WarmStudio", "ArtDeco"),
        "print": ("Risograph", "WarmStudio"),
        "grain": ("WarmStudio", "Risograph", "ArtDeco"),
        "halftone": ("Risograph",),
        "retro": ("Risograph", "Synthwave"),
        "scanlines": ("CyberNeon", "Synthwave"),
        "cyber": ("CyberNeon", "Synthwave"),
        "space": ("MonoBlueprint", "CyberNeon", "Synthwave"),
        "technical": ("MonoBlueprint",),
        "blueprint": ("MonoBlueprint",),
        "clean": ("MidnightPro", "SwissEditorial"),
        "minimal": ("SwissEditorial", "MidnightPro"),
    },
    "stroke_finish": {
        "technical": ("MonoBlueprint", "MidnightPro", "SwissEditorial"),
        "crisp": ("MidnightPro", "SwissEditorial", "MonoBlueprint"),
        "soft": ("WarmStudio",),
        "warm": ("WarmStudio", "Risograph"),
        "vintage": ("Risograph", "ArtDeco"),
        "print": ("Risograph",),
        "organic": ("Risograph",),
        "brutal": ("Brutalist", "Bauhaus"),
        "geometric": ("Bauhaus", "SwissEditorial"),
    },
}


def _score_preset_for_slot(
    style: Style,
    tokens: set[str],
    slot: str,
) -> float:
    """Compute a deterministic affinity score for ``style`` on ``slot``."""
    score = 0.0
    low_name = style.name.lower()
    if low_name in tokens:
        score += 10.0

    style_traits = {v.lower() for v in style.traits.values()}
    score += 2.0 * float(len(tokens & style_traits))

    hints = _SLOT_TRAIT_HINTS.get(slot, {})
    for tok in sorted(tokens):
        candidates = hints.get(tok)
        if candidates and style.name in candidates:
            rank = candidates.index(style.name)
            score += max(1.0, 4.0 - 0.8 * rank)

    # Respect explicit dark/light mode constraints strongly on the palette slot.
    if slot == "palette":
        mode = style.traits.get("mode", "dark").lower()
        if ("dark" in tokens and mode == "dark") or ("light" in tokens and mode == "light"):
            score += 3.5
        elif ("dark" in tokens and mode == "light") or ("light" in tokens and mode == "dark"):
            score -= 2.5

    return score


def resolve_style(
    traits: Sequence[str] | dict[str, str],
    *,
    seed_hex: str | None = None,
) -> Style:
    """Resolve semantic traits (and optional ``seed_hex``) into a validated ``Style``.

    When traits align cleanly with a single preset, returns that preset directly.
    When multi-faceted traits span distinct aesthetic dimensions (e.g.
    ``["vintage", "space", "warm", "technical"]``), synthesizes a validated
    multi-parent hybrid via :func:`remix_style` with full slot-level lineage.
    """
    tokens: set[str] = set()
    if isinstance(traits, dict):
        for k, v in traits.items():
            tokens.add(k.strip().lower())
            tokens.add(v.strip().lower())
    else:
        for item in traits:
            for part in str(item).lower().replace("-", "_").split():
                cleaned = part.strip(",;")
                if cleaned:
                    tokens.add(cleaned)

    if not tokens:
        return SIGNATURE_STYLES["MidnightPro"]

    # Check if an exact preset name was requested or a single preset cleanly wins all tokens.
    overall_scores: list[tuple[float, Style]] = []
    for style in SIGNATURE_STYLES.values():
        style_tokens = {style.name.lower(), *(v.lower() for v in style.traits.values())}
        exact_hits = len(tokens & style_tokens)
        total = float(exact_hits) * 3.0
        for slot in ("palette", "skeleton", "typography", "surface_fx", "stroke_finish"):
            total += _score_preset_for_slot(style, tokens, slot) * 0.25
        overall_scores.append((total, style))
    overall_scores.sort(key=lambda pair: (-pair[0], pair[1].name))
    best_overall = overall_scores[0][1]

    # Pick the best parent independently for each of the 5 orthogonal DNA slots.
    slot_winners: dict[str, Style] = {}
    for slot in ("palette", "skeleton", "typography", "surface_fx", "stroke_finish"):
        ranked = sorted(
            SIGNATURE_STYLES.values(),
            key=lambda st: (
                -_score_preset_for_slot(st, tokens, slot),
                0 if st.name == best_overall.name else 1,
                st.name,
            ),
        )
        top_score = _score_preset_for_slot(ranked[0], tokens, slot)
        slot_winners[slot] = ranked[0] if top_score > 0.0 else best_overall

    # If a single preset matches all requested traits (or fewer than 2 tokens given),
    # return that single preset directly unless seed_hex overrides the palette.
    unique_parents = {st.name for st in slot_winners.values()}
    exact_overall_hits = len(
        tokens & ({best_overall.name.lower()} | {v.lower() for v in best_overall.traits.values()})
    )
    single_preset_wins = (
        best_overall.name.lower() in tokens
        or len(unique_parents) == 1
        or (len(tokens) <= 2 and exact_overall_hits >= len(tokens))
    )

    if seed_hex is not None:
        dark_mode = "light" not in tokens and (
            "dark" in tokens or slot_winners["palette"].traits.get("mode", "dark") == "dark"
        )
        pal = StylePalette.from_seed(seed_hex, dark_mode=dark_mode)
        if single_preset_wins:
            return remix_style(
                skeleton=best_overall,
                palette=pal,
                typography=best_overall,
                surface_fx=best_overall,
                stroke_finish=best_overall,
                name=f"Resolved({best_overall.name}+{seed_hex.upper()})",
            )
        return remix_style(
            skeleton=slot_winners["skeleton"],
            palette=pal,
            typography=slot_winners["typography"],
            surface_fx=slot_winners["surface_fx"],
            stroke_finish=slot_winners["stroke_finish"],
            name=f"Resolved({slot_winners['skeleton'].name}+{seed_hex.upper()})",
        )

    if single_preset_wins:
        return best_overall

    return remix_style(
        skeleton=slot_winners["skeleton"],
        palette=slot_winners["palette"],
        typography=slot_winners["typography"],
        surface_fx=slot_winners["surface_fx"],
        stroke_finish=slot_winners["stroke_finish"],
        name=f"Resolved({slot_winners['palette'].name}/{slot_winners['skeleton'].name})",
    )


def harmonize_svg(svg_text: str, style: Style) -> str:
    """Re-skin borrowed SVG markup to match ``style`` stroke, fill, and stroke-width tokens."""
    out = re.sub(
        r'stroke="currentColor"|stroke="#[0-9A-Fa-f]{3,8}"',
        f'stroke="{style.palette.accent_bright}"',
        svg_text,
    )
    out = re.sub(
        r'stroke-width="[0-9.]+"',
        f'stroke-width="{style.stroke_finish.border_width:.2f}"',
        out,
    )
    return out


def harmonize_image(
    image: Image.Image,
    style: Style,
    *,
    tint_strength: float = 0.18,
) -> Image.Image:
    """Apply lightweight tint and optional grain grading so photos harmonize with ``style``."""
    rgba = image.convert("RGBA")
    arr = np.array(rgba, dtype=np.float32)
    r, g, b, _ = parse_hex_color(style.palette.accent)
    tint = np.array([float(r), float(g), float(b)], dtype=np.float32)
    s = max(0.0, min(0.5, float(tint_strength)))
    arr[:, :, :3] = arr[:, :, :3] * (1.0 - s) + tint[None, None, :] * s
    out = Image.fromarray(np.clip(np.round(arr), 0, 255).astype(np.uint8), mode="RGBA")
    for shader in style.surface_fx.shaders:
        if shader.kind == "grain":
            grain = render_surface_shader(out.width, out.height, shader)
            out.alpha_composite(grain)
            break
    return out


__all__ = [
    "MAX_FX_BUDGET",
    "harmonize_image",
    "harmonize_svg",
    "remix_style",
    "resolve_style",
]
