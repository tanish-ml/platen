"""Style-paired dual-API archetype templates and advisory ``verify_visual()`` critic."""

from __future__ import annotations

from openstudio.templates.archetypes import (
    TEMPLATE_REGISTRY,
    EventFlyer,
    ExecutiveBrief,
    LaunchPoster,
    ManimExplainerVideo,
    MetricInfographic,
    ProductTeaserMotion,
    TechnicalSpecSheet,
    TelemetryHeroBanner,
    get_template,
    get_template_code,
    list_templates,
)
from openstudio.templates.visual_critic import VisualCritiqueReport, verify_visual

__all__ = [
    "TEMPLATE_REGISTRY",
    "EventFlyer",
    "ExecutiveBrief",
    "LaunchPoster",
    "ManimExplainerVideo",
    "MetricInfographic",
    "ProductTeaserMotion",
    "TechnicalSpecSheet",
    "TelemetryHeroBanner",
    "VisualCritiqueReport",
    "get_template",
    "get_template_code",
    "list_templates",
    "verify_visual",
]
