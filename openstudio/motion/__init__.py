"""Choreographed motion primitives: spring physics, staggers, line reveals, and wipes."""

from __future__ import annotations

from openstudio.motion.choreography import (
    beat_locked_end_card,
    card_slide,
    compose_motion_vars,
    reveal_lines,
    stagger_children,
    wipe_transition,
)
from openstudio.motion.easing import (
    NAMED_EASINGS,
    EasingFn,
    cubic_bezier,
    ease_out_expo,
    ease_out_quint,
    overshoot,
    resolve_easing,
    spring,
)

__all__ = [
    "NAMED_EASINGS",
    "EasingFn",
    "beat_locked_end_card",
    "card_slide",
    "compose_motion_vars",
    "cubic_bezier",
    "ease_out_expo",
    "ease_out_quint",
    "overshoot",
    "resolve_easing",
    "reveal_lines",
    "spring",
    "stagger_children",
    "wipe_transition",
]
