"""Curated, CI-verified Taste Cookbook of 22 multi-module ``VisualIdiom`` recipes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class VisualIdiom:
    """A curated multi-module visual composition pattern with safe FX defaults.

    Parameters
    ----------
    id : str
        Unique slug identifying this idiom (e.g. ``"botanical_risograph"``).
    name : str
        Human-readable title.
    summary : str
        One-sentence description of the visual aesthetic and module pairing.
    mediums : tuple[str, ...]
        Applicable mediums (``"poster"``, ``"infographic"``, ``"document"``, ``"slide"``,
        ``"motion"``).
    traits : tuple[str, ...]
        Semantic keywords and aesthetic tags used by :func:`plan_design`.
    modules_used : tuple[str, ...]
        OpenStudio engines combined in this idiom (e.g. ``"lsystem"``, ``"risograph"``).
    fx_energy : float
        Total visual FX budget weight (strictly ``<= 1.0``).
    finish_class : str
        Stroke/surface finish class (``"crisp"``, ``"soft"``, ``"organic"``, ``"brutal"``).
    recommended_style : str
        Suggested anchor preset name.
    safe_defaults : dict[str, Any]
        Recommended opacity, blend mode, and spacing parameters.
    snippet : str
        Concise, CI-verified runnable ``<os-*>`` HTML fragment or composition snippet.
    """

    id: str
    name: str
    summary: str
    mediums: tuple[str, ...]
    traits: tuple[str, ...]
    modules_used: tuple[str, ...]
    fx_energy: float
    finish_class: str
    recommended_style: str
    safe_defaults: dict[str, Any] = field(default_factory=dict)
    snippet: str = ""

    def __post_init__(self) -> None:
        """Validate ``fx_energy <= 1.0`` and ``finish_class`` membership."""
        if not 0.0 <= self.fx_energy <= 1.0:
            raise ValueError(f"Idiom {self.id!r} fx_energy must be in [0, 1], got {self.fx_energy}")
        if self.finish_class not in {"crisp", "soft", "organic", "brutal"}:
            raise ValueError(f"Idiom {self.id!r} invalid finish_class {self.finish_class!r}")

    def to_dict(self) -> dict[str, Any]:
        """Serialize this idiom into a compact JSON-ready dictionary."""
        return {
            "id": self.id,
            "name": self.name,
            "summary": self.summary,
            "mediums": list(self.mediums),
            "traits": list(self.traits),
            "modules_used": list(self.modules_used),
            "fx_energy": self.fx_energy,
            "finish_class": self.finish_class,
            "recommended_style": self.recommended_style,
            "safe_defaults": dict(self.safe_defaults),
            "snippet": self.snippet,
        }


COOKBOOK_IDIOMS: tuple[VisualIdiom, ...] = (
    VisualIdiom(
        id="botanical_risograph",
        name="Botanical Risograph",
        summary=(
            "Organic L-system silhouette layered under a multiply Risograph grain shader "
            "with warm editorial serif typography."
        ),
        mediums=("poster", "slide"),
        traits=(
            "botanical",
            "tea",
            "kyoto",
            "vinyl",
            "analog",
            "warm",
            "vintage",
            "print",
            "organic",
        ),
        modules_used=("os-motif:lsystem", "os-shader:risograph", "Style:WarmStudio"),
        fx_energy=0.75,
        finish_class="organic",
        recommended_style="WarmStudio",
        safe_defaults={"motif_opacity": 0.42, "shader_opacity": 0.28, "blend": "multiply"},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-8 bg-primary">'
            '<os-motif kind="lsystem" seed="42" width="380" height="440" opacity="0.42" />'
            '<os-shader kind="risograph" opacity="0.28" blend="multiply" /></div>'
        ),
    ),
    VisualIdiom(
        id="telemetry_dossier",
        name="Telemetry Dossier",
        summary=(
            "Low-opacity orbital/Voronoi field paired with MonoBlueprint grid, "
            "block LaTeX equations, and a transparent zoomed LineChart."
        ),
        mediums=("poster", "infographic", "document"),
        traits=(
            "space",
            "satellite",
            "telemetry",
            "dossier",
            "technical",
            "equation",
            "chart",
            "orbital",
        ),
        modules_used=("os-motif:orbital", "os-math", "os-chart:line", "Style:MonoBlueprint"),
        fx_energy=0.45,
        finish_class="crisp",
        recommended_style="MonoBlueprint",
        safe_defaults={"motif_opacity": 0.24, "chart_transparent": True, "y_auto": True},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-6 bg-primary">'
            '<os-motif kind="orbital" width="320" height="320" opacity="0.24" blend="screen" />'
            '<os-math display="block">v^2 = GM(\\frac{2}{r} - \\frac{1}{a})</os-math>'
            '<os-chart type="line" width="520" height="220" y-auto="true" transparent="true" />'
            "</div>"
        ),
    ),
    VisualIdiom(
        id="swiss_architectural_monolith",
        name="Swiss Architectural Monolith",
        summary=(
            "Crisp <os-boolean> intersecting monolith mark on an asymmetric Swiss grid "
            "with flat offset shadow and a single Von Restorff accent."
        ),
        mediums=("poster", "slide"),
        traits=(
            "zurich",
            "concrete",
            "architecture",
            "biennale",
            "swiss",
            "brutal",
            "monolith",
            "geometric",
        ),
        modules_used=("os-boolean:subtract", "os-shader:grain", "Style:SwissEditorial"),
        fx_energy=0.25,
        finish_class="brutal",
        recommended_style="SwissEditorial",
        safe_defaults={"boolean_op": "subtract", "shapes": "monolith", "grain_opacity": 0.16},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-8 bg-primary">'
            '<os-boolean op="subtract" shapes="monolith" width="320" height="320" />'
            '<os-shader kind="grain" opacity="0.16" blend="multiply" /></div>'
        ),
    ),
    VisualIdiom(
        id="editorial_photo_data_hybrid",
        name="Editorial Photo-Data Hybrid",
        summary=(
            "Style-graded photography with a bottom WCAG scrim overlaid by a transparent "
            "zoomed trend chart and concise callout."
        ),
        mediums=("poster", "infographic", "slide"),
        traits=("editorial", "photo", "data", "magazine", "report", "chart", "storytelling"),
        modules_used=("os-chart:line", "os-icon", "Style:MidnightPro"),
        fx_energy=0.35,
        finish_class="crisp",
        recommended_style="MidnightPro",
        safe_defaults={"scrim": "bottom", "grade": "style", "chart_transparent": True},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-6 bg-primary">'
            '<os-icon name="chart" size="22" />'
            '<os-chart type="line" width="540" height="240" y-auto="true" transparent="true" />'
            "</div>"
        ),
    ),
    VisualIdiom(
        id="kinetic_cyber_launch",
        name="Kinetic Cyber Launch",
        summary=(
            "Beat-synced AnimatedHtmlClip typography with CyberNeon scanlines and "
            "high-contrast icon badges."
        ),
        mediums=("motion", "poster"),
        traits=("kinetic", "motion", "video", "cyber", "neon", "launch", "teaser", "futuristic"),
        modules_used=("AnimatedHtmlClip", "os-shader:scanlines", "os-icon", "Style:CyberNeon"),
        fx_energy=0.55,
        finish_class="crisp",
        recommended_style="CyberNeon",
        safe_defaults={"shader_opacity": 0.22, "quantize_steps": 12},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-6 bg-primary">'
            '<os-icon name="zap" size="24" />'
            '<os-shader kind="scanlines" opacity="0.22" blend="screen" /></div>'
        ),
    ),
    VisualIdiom(
        id="bauhaus_geometric_grid",
        name="Bauhaus Geometric Grid",
        summary=(
            "Intersecting lens boolean geometry set in a structured Bauhaus primary grid "
            "with sharp 0px corners."
        ),
        mediums=("poster", "slide"),
        traits=("bauhaus", "geometric", "exhibition", "design", "modernist", "bold", "poster"),
        modules_used=("os-boolean:intersect", "Style:Bauhaus"),
        fx_energy=0.20,
        finish_class="brutal",
        recommended_style="Bauhaus",
        safe_defaults={"boolean_op": "intersect", "shapes": "lens"},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-8 bg-primary">'
            '<os-boolean op="intersect" shapes="lens" width="260" height="260" /></div>'
        ),
    ),
    VisualIdiom(
        id="art_deco_annual_report",
        name="Art Deco Annual Report",
        summary=(
            "Deep emerald-obsidian surface framed by a crescent boolean emblem, "
            "fine grain texture, and serif display headings."
        ),
        mediums=("poster", "document", "slide"),
        traits=("luxury", "annual", "report", "gold", "deco", "elegant", "gala", "executive"),
        modules_used=("os-boolean:subtract", "os-shader:grain", "Style:ArtDeco"),
        fx_energy=0.30,
        finish_class="crisp",
        recommended_style="ArtDeco",
        safe_defaults={"shapes": "crescent", "grain_opacity": 0.14},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-8 bg-primary">'
            '<os-boolean op="subtract" shapes="crescent" width="220" height="220" />'
            '<os-shader kind="grain" opacity="0.14" blend="screen" /></div>'
        ),
    ),
    VisualIdiom(
        id="minimalist_data_sheet",
        name="Minimalist Data Sheet",
        summary=(
            "Airy SwissEditorial white grid pairing a transparent multi-series BarChart "
            "with crisp monochrome icon headers."
        ),
        mediums=("infographic", "document", "slide"),
        traits=("minimal", "clean", "data", "benchmark", "swiss", "light", "analytics", "bar"),
        modules_used=("os-chart:bar", "os-icon", "Style:SwissEditorial"),
        fx_energy=0.10,
        finish_class="crisp",
        recommended_style="SwissEditorial",
        safe_defaults={"chart_transparent": True, "direct_labels": True},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-6 bg-primary">'
            '<os-icon name="layers" size="20" />'
            '<os-chart type="bar" width="520" height="240" '
            'transparent="true" direct-labels="true" />'
            "</div>"
        ),
    ),
    VisualIdiom(
        id="orbital_mission_brief",
        name="Orbital Mission Brief",
        summary=(
            "Concentric SVG orbital crosshairs behind a crisp midnight-blue technical "
            "brief with inline LaTeX mechanics."
        ),
        mediums=("poster", "slide", "document"),
        traits=("orbital", "aerospace", "space", "mission", "physics", "dark", "sleek"),
        modules_used=("os-motif:orbital", "os-math", "os-icon", "Style:MidnightPro"),
        fx_energy=0.30,
        finish_class="crisp",
        recommended_style="MidnightPro",
        safe_defaults={"motif_opacity": 0.28, "blend": "screen"},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-6 bg-primary">'
            '<os-motif kind="orbital" width="300" height="300" opacity="0.28" blend="screen" />'
            '<os-math display="block">F = G\\frac{m_1 m_2}{r^2}</os-math></div>'
        ),
    ),
    VisualIdiom(
        id="topographic_field_poster",
        name="Topographic Field Poster",
        summary=(
            "Marching-squares implicit contour lines over warm studio paper with "
            "subtle tactile grain."
        ),
        mediums=("poster", "slide"),
        traits=(
            "topographic",
            "map",
            "contour",
            "nature",
            "outdoor",
            "festival",
            "warm",
            "organic",
        ),
        modules_used=("os-motif:contour", "os-shader:grain", "Style:WarmStudio"),
        fx_energy=0.45,
        finish_class="soft",
        recommended_style="WarmStudio",
        safe_defaults={"motif_opacity": 0.35, "grain_opacity": 0.20},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-6 bg-primary">'
            '<os-motif kind="contour" width="360" height="300" opacity="0.35" />'
            '<os-shader kind="grain" opacity="0.20" blend="multiply" /></div>'
        ),
    ),
    VisualIdiom(
        id="voronoi_stained_glass",
        name="Voronoi Stained Glass",
        summary=(
            "Geometric Voronoi tessellation blended into a vibrant Synthwave backdrop "
            "for music and creative tech events."
        ),
        mediums=("poster", "motion"),
        traits=("voronoi", "music", "concert", "synthwave", "vibrant", "retro", "art", "stained"),
        modules_used=("os-motif:voronoi", "os-shader:scanlines", "Style:Synthwave"),
        fx_energy=0.65,
        finish_class="crisp",
        recommended_style="Synthwave",
        safe_defaults={"motif_opacity": 0.26, "blend": "screen"},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-6 bg-primary">'
            '<os-motif kind="voronoi" width="360" height="360" opacity="0.26" blend="screen" />'
            '<os-shader kind="scanlines" opacity="0.18" blend="screen" /></div>'
        ),
    ),
    VisualIdiom(
        id="ml_evaluation_card",
        name="ML Evaluation Card",
        summary=(
            "Side-by-side ConfusionMatrix and zoomed accuracy LineChart for edge-AI "
            "model evaluation reports."
        ),
        mediums=("infographic", "document", "slide"),
        traits=("ml", "ai", "model", "benchmark", "accuracy", "confusion", "evaluation", "science"),
        modules_used=("os-chart:confusion", "os-chart:line", "Style:MidnightPro"),
        fx_energy=0.15,
        finish_class="crisp",
        recommended_style="MidnightPro",
        safe_defaults={"y_auto": True, "chart_transparent": True},
        snippet=(
            '<div class="grid grid-cols-2 gap-4 p-4 bg-primary">'
            '<os-chart type="confusion" width="280" height="240" />'
            '<os-chart type="line" width="280" height="240" y-auto="true" transparent="true" />'
            "</div>"
        ),
    ),
    VisualIdiom(
        id="executive_kpi_bento",
        name="Executive KPI Bento",
        summary=(
            "Structured bento grid pairing icon-led KPI callouts with a transparent "
            "filled AreaChart."
        ),
        mediums=("infographic", "slide"),
        traits=("executive", "kpi", "dashboard", "saas", "metrics", "bento", "growth", "business"),
        modules_used=("os-chart:area", "os-icon", "Style:MidnightPro"),
        fx_energy=0.15,
        finish_class="crisp",
        recommended_style="MidnightPro",
        safe_defaults={"chart_transparent": True, "y_auto": True},
        snippet=(
            '<div class="p-6 bg-primary">'
            '<os-icon name="award" size="22" />'
            '<os-chart type="area" width="520" height="220" y-auto="true" transparent="true" />'
            "</div>"
        ),
    ),
    VisualIdiom(
        id="scientific_preprint_brief",
        name="Scientific Preprint Brief",
        summary=(
            "High-DPI display math and crisp structured Swiss typography designed for "
            "two-page technical whitepapers."
        ),
        mediums=("document",),
        traits=("whitepaper", "paper", "research", "math", "academic", "scientific", "pdf"),
        modules_used=("os-math", "Document.add_markdown", "Style:SwissEditorial"),
        fx_energy=0.05,
        finish_class="crisp",
        recommended_style="SwissEditorial",
        safe_defaults={"math_dpi": 240},
        snippet=(
            '<div class="p-6 bg-primary">'
            '<os-math display="block">\\nabla \\cdot \\mathbf{E} = \\frac{\\rho}{\\varepsilon_0}'
            "</os-math></div>"
        ),
    ),
    VisualIdiom(
        id="analog_vinyl_sleeve",
        name="Analog Vinyl Sleeve",
        summary=(
            "Concentric ring boolean mark layered with warm Risograph halftone-grain "
            "for listening sessions and record releases."
        ),
        mediums=("poster",),
        traits=("vinyl", "jazz", "music", "analog", "record", "warm", "vintage", "listening"),
        modules_used=("os-boolean:subtract", "os-shader:risograph", "Style:Risograph"),
        fx_energy=0.70,
        finish_class="organic",
        recommended_style="Risograph",
        safe_defaults={"shapes": "ring", "shader_opacity": 0.30, "blend": "multiply"},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-8 bg-primary">'
            '<os-boolean op="subtract" shapes="ring" width="280" height="280" />'
            '<os-shader kind="risograph" opacity="0.30" blend="multiply" /></div>'
        ),
    ),
    VisualIdiom(
        id="brutalist_exhibition_poster",
        name="Brutalist Exhibition Poster",
        summary=(
            "High-impact neo-brutalist yellow/ink contrast with sharp boolean geometry "
            "and monospace exhibition metadata."
        ),
        mediums=("poster",),
        traits=("brutalist", "exhibition", "gallery", "bold", "punk", "architecture", "poster"),
        modules_used=("os-boolean:xor", "Style:Brutalist"),
        fx_energy=0.15,
        finish_class="brutal",
        recommended_style="Brutalist",
        safe_defaults={"boolean_op": "xor", "shapes": "monolith"},
        snippet=(
            '<div class="relative w-full h-full overflow-hidden p-6 bg-primary">'
            '<os-boolean op="xor" shapes="monolith" width="240" height="240" /></div>'
        ),
    ),
    VisualIdiom(
        id="product_feature_split",
        name="Product Feature Split",
        summary=(
            "Balanced two-column launch layout with icon feature pills and subtle "
            "background film grain."
        ),
        mediums=("poster", "slide"),
        traits=("product", "launch", "saas", "startup", "modern", "tech", "clean", "feature"),
        modules_used=("os-icon", "os-shader:grain", "Style:MidnightPro"),
        fx_energy=0.20,
        finish_class="crisp",
        recommended_style="MidnightPro",
        safe_defaults={"grain_opacity": 0.14},
        snippet=(
            '<div class="relative grid grid-cols-2 gap-4 p-6 bg-primary">'
            '<div><os-icon name="rocket" size="24" /></div>'
            '<div><os-icon name="shield" size="24" /></div>'
            '<os-shader kind="grain" opacity="0.14" blend="screen" /></div>'
        ),
    ),
    VisualIdiom(
        id="donut_allocation_infographic",
        name="Donut Allocation Infographic",
        summary=("Centered DonutChart resource breakdown paired with crisp icon legend cards."),
        mediums=("infographic", "slide", "document"),
        traits=("allocation", "budget", "share", "donut", "finance", "breakdown", "portfolio"),
        modules_used=("os-chart:donut", "os-icon", "Style:MidnightPro"),
        fx_energy=0.10,
        finish_class="crisp",
        recommended_style="MidnightPro",
        safe_defaults={"chart_type": "donut"},
        snippet=(
            '<div class="p-6 bg-primary">'
            '<os-chart type="donut" width="420" height="280" title="Allocation" /></div>'
        ),
    ),
    VisualIdiom(
        id="math_explainer_card",
        name="Math Explainer Card",
        summary=(
            "Blueprint-styled technical explainer pairing implicit contour curves with "
            "a centered block LaTeX identity."
        ),
        mediums=("poster", "slide", "document"),
        traits=("math", "calculus", "physics", "explainer", "education", "blueprint", "formula"),
        modules_used=("os-math", "os-motif:contour", "Style:MonoBlueprint"),
        fx_energy=0.35,
        finish_class="crisp",
        recommended_style="MonoBlueprint",
        safe_defaults={"motif_opacity": 0.22},
        snippet=(
            '<div class="relative p-6 bg-primary">'
            '<os-motif kind="contour" width="300" height="220" opacity="0.22" />'
            '<os-math display="block">e^{i\\pi} + 1 = 0</os-math></div>'
        ),
    ),
    VisualIdiom(
        id="kinetic_metric_reel",
        name="Kinetic Metric Reel",
        summary=(
            "Beat-synchronized AnimatedHtmlClip motion card with progress meter and icon accent."
        ),
        mediums=("motion",),
        traits=("reel", "teaser", "motion", "video", "metrics", "beat", "audio", "social"),
        modules_used=("AnimatedHtmlClip", "os-icon", "Style:MidnightPro"),
        fx_energy=0.25,
        finish_class="crisp",
        recommended_style="MidnightPro",
        safe_defaults={"quantize_steps": 16, "beat_decay": 0.18},
        snippet=(
            '<div class="p-6 bg-primary flex items-center gap-3">'
            '<os-icon name="play" size="24" />'
            '<span class="font-heading text-xl">Kinetic Reel</span></div>'
        ),
    ),
    VisualIdiom(
        id="halftone_editorial_zine",
        name="Halftone Editorial Zine",
        summary=(
            "Print-inspired halftone dot motif and warm serif hierarchy for culture "
            "and independent publication posters."
        ),
        mediums=("poster", "document"),
        traits=("zine", "culture", "print", "halftone", "editorial", "indie", "warm", "artistic"),
        modules_used=("os-motif:halftone", "os-shader:grain", "Style:Risograph"),
        fx_energy=0.65,
        finish_class="organic",
        recommended_style="Risograph",
        safe_defaults={"motif_opacity": 0.28, "grain_opacity": 0.18},
        snippet=(
            '<div class="relative p-6 bg-primary">'
            '<os-motif kind="halftone" width="280" height="220" opacity="0.28" />'
            '<os-shader kind="grain" opacity="0.18" blend="multiply" /></div>'
        ),
    ),
    VisualIdiom(
        id="cyber_neon_blueprint",
        name="Cyber Neon Blueprint",
        summary=(
            "High-contrast neon orbital grid and scanline atmosphere for developer "
            "tools, hackathons, and hardware launches."
        ),
        mediums=("poster", "slide", "motion"),
        traits=("hackathon", "developer", "hardware", "cyber", "neon", "blueprint", "terminal"),
        modules_used=("os-motif:orbital", "os-shader:scanlines", "os-icon", "Style:CyberNeon"),
        fx_energy=0.60,
        finish_class="crisp",
        recommended_style="CyberNeon",
        safe_defaults={"motif_opacity": 0.30, "scanlines_opacity": 0.20},
        snippet=(
            '<div class="relative p-6 bg-primary">'
            '<os-icon name="terminal" size="22" />'
            '<os-motif kind="orbital" width="260" height="260" opacity="0.30" blend="screen" />'
            '<os-shader kind="scanlines" opacity="0.20" blend="screen" /></div>'
        ),
    ),
)


def list_idioms() -> list[VisualIdiom]:
    """Return all curated ``VisualIdiom`` entries in the Taste Cookbook."""
    return list(COOKBOOK_IDIOMS)


def get_idiom(idiom_id: str) -> VisualIdiom:
    """Look up a ``VisualIdiom`` by exact or case-insensitive slug."""
    target = idiom_id.strip().lower()
    for idiom in COOKBOOK_IDIOMS:
        if idiom.id.lower() == target:
            return idiom
    raise KeyError(
        f"Unknown VisualIdiom {idiom_id!r}. Available: {[i.id for i in COOKBOOK_IDIOMS]}"
    )


__all__ = ["COOKBOOK_IDIOMS", "VisualIdiom", "get_idiom", "list_idioms"]
