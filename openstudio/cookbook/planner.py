"""Single-call ``plan_design()`` discovery engine for OpenStudio v3.0."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from openstudio.cookbook.idioms import COOKBOOK_IDIOMS, VisualIdiom
from openstudio.directives.engine import get_design_brief
from openstudio.styles.core import Style

_INTENT_SYNONYMS: dict[str, tuple[str, ...]] = {
    "kyoto": ("warm", "vintage", "botanical", "print", "organic"),
    "tea": ("warm", "botanical", "organic", "vintage"),
    "botanical": ("warm", "organic", "print", "vintage"),
    "vinyl": ("analog", "vintage", "warm", "music", "print"),
    "jazz": ("warm", "vintage", "music", "analog"),
    "zurich": ("swiss", "geometric", "editorial", "brutal"),
    "concrete": ("brutal", "monolith", "swiss", "architecture"),
    "architecture": ("swiss", "geometric", "monolith", "brutal"),
    "biennale": ("exhibition", "swiss", "poster", "editorial"),
    "space": ("space", "orbital", "technical", "dark"),
    "satellite": ("space", "orbital", "telemetry", "technical"),
    "telemetry": ("technical", "mono", "orbital", "chart", "dark"),
    "dossier": ("technical", "blueprint", "editorial", "mono"),
    "equation": ("math", "technical", "scientific"),
    "chart": ("data", "analytics", "chart"),
    "benchmark": ("data", "ml", "analytics", "minimal"),
    "ai": ("tech", "ml", "modern", "dark"),
    "edge": ("tech", "ml", "technical"),
    "cyber": ("cyber", "neon", "futuristic", "dark"),
    "launch": ("modern", "tech", "product", "sleek"),
    "whitepaper": ("editorial", "light", "scientific", "math"),
    "report": ("editorial", "executive", "data"),
}

_MEDIUM_DEFAULTS: dict[str, tuple[tuple[int, int], tuple[str, ...]]] = {
    "poster": ((1080, 1350), ("4:5", "1:1", "16:9", "9:16")),
    "infographic": ((1200, 1500), ("4:5", "16:9", "A4")),
    "document": ((595, 842), ("A4",)),
    "slide": ((1920, 1080), ("16:9",)),
    "motion": ((1280, 720), ("16:9", "9:16")),
}


@dataclass(frozen=True, slots=True)
class DesignPlan:
    """Structured Turn-1 design brief returned by :func:`plan_design`."""

    intent: str
    medium: str
    style: Style
    style_lineage: str
    directive_summary: str
    idioms: tuple[VisualIdiom, ...]
    recommended_dimensions: tuple[int, int]
    aspect_targets: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Serialize this ``DesignPlan`` into a compact JSON-ready dictionary for MCP/agents."""
        from openstudio.canvas.html_tags import tag_schema_summary

        summary = tag_schema_summary()
        return {
            "intent": self.intent,
            "medium": self.medium,
            "style": {
                "name": self.style.name,
                "lineage": self.style_lineage,
                "palette": self.style.palette.to_dict(),
                "finish_class": self.style.stroke_finish.finish_class,
                "fx_energy": self.style.surface_fx.total_energy,
            },
            "directive_summary": self.directive_summary,
            "recommended_dimensions": {
                "width": self.recommended_dimensions[0],
                "height": self.recommended_dimensions[1],
            },
            "aspect_targets": list(self.aspect_targets),
            "idioms": [idiom.to_dict() for idiom in self.idioms],
            "tag_guidance": {
                "registered_tags": summary["registered_tags"],
                "valid_motifs": summary["valid_motifs"],
                "valid_illustrations": summary["valid_illustrations"],
                "valid_icons": summary["valid_icons"],
            },
        }


def _tokenize_intent(intent: str) -> set[str]:
    raw_words = re.findall(r"[a-z0-9]+", intent.lower())
    expanded: set[str] = set(raw_words)
    for word in raw_words:
        if word in _INTENT_SYNONYMS:
            expanded.update(_INTENT_SYNONYMS[word])
    return expanded


def plan_design(
    intent: str,
    *,
    medium: str = "poster",
    style: Style | str | None = None,
    top_k: int = 3,
) -> DesignPlan:
    """Map any natural-language ``intent`` + ``medium`` into a complete Turn-1 ``DesignPlan``.

    Returns in one deterministic call:
    1. Resolved multi-parent ``Style`` (via :meth:`Style.resolve` or explicit ``style``),
    2. Active ``Design Directive`` summary (``User Prompt > Custom > Default``),
    3. Top 2-3 matched ``VisualIdiom`` recipes from the Taste Cookbook with safe opacity/blend
       defaults respecting ``max_fx_budget <= 1.0`` and finish-class compatibility,
    4. Recommended canvas dimensions and aspect targets.

    Parameters
    ----------
    intent : str
        Natural-language design request (e.g. ``"Kyoto botanical tea & analog vinyl evening"``).
    medium : str, default="poster"
        Target medium (``"poster"``, ``"infographic"``, ``"document"``, ``"slide"``, ``"motion"``).
    style : Style or str or None, default=None
        Optional explicit ``Style`` or preset name overriding automatic :meth:`Style.resolve`.
    top_k : int, default=3
        Number of top matching ``VisualIdiom`` recipes to return (clamped to ``1..5``).

    Returns
    -------
    DesignPlan
        Structured design plan with resolved style, directive summary, and runnable idioms.
    """
    norm_medium = medium.strip().lower()
    if norm_medium not in _MEDIUM_DEFAULTS:
        norm_medium = "poster"
    tokens = _tokenize_intent(intent)

    if isinstance(style, Style):
        resolved_style = style
    elif isinstance(style, str):
        resolved_style = Style.get(style)
    else:
        resolved_style = Style.resolve(sorted(tokens))

    brief = get_design_brief(norm_medium)
    top_rules = " | ".join(brief.rules[:2]) if brief.rules else brief.content[:140].strip()
    directive_summary = f"[{brief.source}] {brief.precedence_note} :: {top_rules}"

    scored: list[tuple[float, VisualIdiom]] = []
    for idiom in COOKBOOK_IDIOMS:
        score = 0.0
        if norm_medium in idiom.mediums:
            score += 3.0
        trait_set = set(idiom.traits)
        overlap = tokens & trait_set
        score += 2.5 * float(len(overlap))
        if idiom.id.replace("_", " ") in intent.lower():
            score += 5.0
        if idiom.finish_class == resolved_style.stroke_finish.finish_class:
            score += 1.0
        if idiom.recommended_style.lower() in resolved_style.lineage.lower():
            score += 1.5
        scored.append((score, idiom))

    scored.sort(key=lambda item: (-item[0], item[1].id))
    k = max(1, min(5, int(top_k)))
    chosen = tuple(idiom for _, idiom in scored[:k])
    dims, targets = _MEDIUM_DEFAULTS[norm_medium]

    return DesignPlan(
        intent=intent,
        medium=norm_medium,
        style=resolved_style,
        style_lineage=resolved_style.lineage,
        directive_summary=directive_summary,
        idioms=chosen,
        recommended_dimensions=dims,
        aspect_targets=targets,
    )


__all__ = ["DesignPlan", "plan_design"]
