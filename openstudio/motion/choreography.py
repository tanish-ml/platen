"""Declarative frame-deterministic choreography helpers for ``AnimatedHtmlClip`` & ``Timeline``."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from openstudio.motion.easing import EasingFn, resolve_easing


def stagger_children(
    t: float,
    count: int,
    *,
    start: float = 0.0,
    delay: float = 0.08,
    duration: float = 0.45,
    y_offset: float = 24.0,
    easing: str | EasingFn = "spring",
    prefix: str = "item",
) -> dict[str, str]:
    """Compute per-child opacity and translateY CSS variables for staggered entrances.

    Parameters
    ----------
    t : float
        Clip-local timestamp in seconds.
    count : int
        Number of staggered child elements (indexed ``0..count-1``).
    start : float, default=0.0
        Start time offset in seconds before child 0 begins animating.
    delay : float, default=0.08
        Delay in seconds between successive children.
    duration : float, default=0.45
        Individual entrance duration in seconds.
    y_offset : float, default=24.0
        Initial vertical offset in pixels before settling to ``0px``.
    easing : str or Callable, default="spring"
        Easing function or named preset.
    prefix : str, default="item"
        CSS variable prefix (emits ``--{prefix}-{i}-opacity`` and ``--{prefix}-{i}-y``).

    Returns
    -------
    dict[str, str]
        Deterministic CSS custom property dictionary for the current frame.
    """
    fn = resolve_easing(easing)
    dur = max(1e-4, float(duration))
    out: dict[str, str] = {}
    for idx in range(max(0, int(count))):
        local = (float(t) - float(start) - idx * float(delay)) / dur
        prog = max(0.0, min(1.0, local))
        eased = fn(prog)
        opacity = max(0.0, min(1.0, prog * 1.6))
        dy = float(y_offset) * (1.0 - eased)
        out[f"--{prefix}-{idx}-opacity"] = f"{opacity:.3f}"
        out[f"--{prefix}-{idx}-y"] = f"{dy:.2f}px"
    return out


def reveal_lines(
    t: float,
    line_count: int,
    *,
    start: float = 0.0,
    delay: float = 0.07,
    duration: float = 0.40,
    line_height_px: float = 64.0,
    easing: str | EasingFn = "ease_out_expo",
    prefix: str = "line",
) -> dict[str, str]:
    """Compute masked line-by-line headline reveal CSS variables (for ``overflow: hidden``)."""
    fn = resolve_easing(easing)
    dur = max(1e-4, float(duration))
    out: dict[str, str] = {}
    for idx in range(max(0, int(line_count))):
        prog = max(0.0, min(1.0, (float(t) - float(start) - idx * float(delay)) / dur))
        eased = fn(prog)
        dy = float(line_height_px) * (1.0 - eased)
        out[f"--{prefix}-{idx}-y"] = f"{dy:.2f}px"
        out[f"--{prefix}-{idx}-opacity"] = f"{min(1.0, prog * 2.0):.3f}"
    return out


def wipe_transition(progress: float, *, direction: str = "left") -> str:
    """Return a crisp CSS ``clip-path: inset(...)`` string for directional scene wipes."""
    p = max(0.0, min(1.0, float(progress)))
    rem = (1.0 - p) * 100.0
    d = direction.strip().lower()
    if d == "right":
        return f"inset(0% 0% 0% {rem:.2f}%)"
    if d == "up":
        return f"inset({rem:.2f}% 0% 0% 0%)"
    if d == "down":
        return f"inset(0% 0% {rem:.2f}% 0%)"
    return f"inset(0% {rem:.2f}% 0% 0%)"


def card_slide(
    t: float,
    *,
    start: float = 0.0,
    duration: float = 0.50,
    dx: float = 80.0,
    dy: float = 0.0,
    easing: str | EasingFn = "spring",
    prefix: str = "slide",
) -> dict[str, str]:
    """Compute directional card-morph slide CSS variables (``--{prefix}-x/y/opacity``)."""
    fn = resolve_easing(easing)
    prog = max(0.0, min(1.0, (float(t) - float(start)) / max(1e-4, float(duration))))
    eased = fn(prog)
    return {
        f"--{prefix}-x": f"{float(dx) * (1.0 - eased):.2f}px",
        f"--{prefix}-y": f"{float(dy) * (1.0 - eased):.2f}px",
        f"--{prefix}-opacity": f"{min(1.0, prog * 1.8):.3f}",
    }


def beat_locked_end_card(
    beat_times: Sequence[float],
    *,
    min_start: float = 4.0,
    total_duration: float = 6.0,
) -> tuple[float, float]:
    """Snap a hero end-card entrance to the nearest beat at or after ``min_start``."""
    candidates = [float(b) for b in beat_times if float(min_start) <= float(b) < total_duration]
    start = candidates[0] if candidates else min(float(min_start), max(0.0, total_duration - 1.0))
    return round(start, 3), round(max(0.5, total_duration - start), 3)


def compose_motion_vars(*mappings: Mapping[str, str]) -> dict[str, str]:
    """Merge multiple choreography CSS custom-property dictionaries in order."""
    merged: dict[str, str] = {}
    for m in mappings:
        merged.update(m)
    return merged


__all__ = [
    "beat_locked_end_card",
    "card_slide",
    "compose_motion_vars",
    "reveal_lines",
    "stagger_children",
    "wipe_transition",
]
