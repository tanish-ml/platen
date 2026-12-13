"""Deterministic zero-latency visual taste and proportion heuristics for ``Canvas``."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from openstudio.canvas.layers import AdjustmentLayer, GroupLayer, RichTextLayer, TextLayer

if TYPE_CHECKING:
    from openstudio.canvas.project import Canvas


@dataclass(frozen=True, slots=True)
class LayoutHeuristicsReport:
    """Summarize center-of-mass balance, outer margin consistency, and typographic hierarchy.

    Parameters
    ----------
    score : int
        Composite visual-proportion score in ``0..100``.
    balance_offset_x : float
        Normalized horizontal center-of-mass offset in ``[-1.0, 1.0]`` (``0.0`` = dead-center).
    balance_offset_y : float
        Normalized vertical center-of-mass offset in ``[-1.0, 1.0]``.
    outer_margins : dict[str, float]
        Measured ``left``, ``right``, ``top``, ``bottom`` outer margins in pixels.
    typography_ratio : float or None
        Ratio of largest heading font size to smallest body font size (``None`` if < 2 text sizes).
    warnings : tuple[str, ...]
        Actionable proportion suggestions when heuristics detect imbalance or flat hierarchy.
    """

    score: int
    balance_offset_x: float
    balance_offset_y: float
    outer_margins: dict[str, float]
    typography_ratio: float | None
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Serialize the heuristics report into a JSON-compatible dictionary."""
        return {
            "score": self.score,
            "balance": {
                "offset_x": round(self.balance_offset_x, 4),
                "offset_y": round(self.balance_offset_y, 4),
            },
            "margins": {k: round(v, 2) for k, v in self.outer_margins.items()},
            "typography_ratio": (
                round(self.typography_ratio, 3) if self.typography_ratio is not None else None
            ),
            "warnings": list(self.warnings),
        }


def evaluate_layout_heuristics(canvas: Canvas) -> LayoutHeuristicsReport:
    """Compute zero-latency visual balance, margin rhythm, and typographic hierarchy checks.

    Parameters
    ----------
    canvas : Canvas
        Target ``Canvas`` to audit.

    Returns
    -------
    LayoutHeuristicsReport
        Structured proportion audit with composite ``score`` (``0..100``) and ``warnings``.
    """
    canvas_area = max(1.0, canvas.bounds.area)
    fg_layers = [
        layer
        for layer in canvas.layers
        if layer.visible
        and not isinstance(layer, (GroupLayer, AdjustmentLayer))
        and (layer.bounds.area / canvas_area) < 0.85
    ]

    if not fg_layers:
        return LayoutHeuristicsReport(
            score=40,
            balance_offset_x=0.0,
            balance_offset_y=0.0,
            outer_margins={"left": 0.0, "right": 0.0, "top": 0.0, "bottom": 0.0},
            typography_ratio=None,
            warnings=("No foreground layers found to evaluate visual balance.",),
        )

    score = 100
    warnings: list[str] = []

    # 1. Area-weighted center of mass vs canvas center.
    total_weight = sum(max(1.0, layer.bounds.area) for layer in fg_layers)
    com_x = sum(layer.bounds.center_x * max(1.0, layer.bounds.area) for layer in fg_layers)
    com_y = sum(layer.bounds.center_y * max(1.0, layer.bounds.area) for layer in fg_layers)
    com_x /= total_weight
    com_y /= total_weight
    offset_x = (com_x - canvas.width / 2.0) / max(1.0, canvas.width / 2.0)
    offset_y = (com_y - canvas.height / 2.0) / max(1.0, canvas.height / 2.0)

    if abs(offset_x) > 0.35:
        score -= 15
        warnings.append(
            f"Horizontal center-of-mass is skewed ({offset_x:+.2f}); consider balancing elements "
            "or centering primary blocks with canvas.align_to(..., Anchor.CENTER)."
        )
    if abs(offset_y) > 0.40:
        score -= 10
        warnings.append(
            f"Vertical center-of-mass is skewed ({offset_y:+.2f}); distribute vertical spacing "
            "more evenly across the canvas."
        )

    # 2. Outer margin consistency.
    left_m = max(0.0, min(layer.bounds.left for layer in fg_layers))
    right_m = max(0.0, canvas.width - max(layer.bounds.right for layer in fg_layers))
    top_m = max(0.0, min(layer.bounds.top for layer in fg_layers))
    bottom_m = max(0.0, canvas.height - max(layer.bounds.bottom for layer in fg_layers))
    margins = {"left": left_m, "right": right_m, "top": top_m, "bottom": bottom_m}

    min_margin = min(margins.values())
    if min_margin < 16.0:
        score -= 10
        warnings.append(
            f"Tight outer margin detected ({min_margin:.1f}px < 16px); add breathing room "
            "via align_to(..., margin=32.0)."
        )
    if abs(left_m - right_m) > max(48.0, canvas.width * 0.15):
        score -= 10
        warnings.append(
            f"Asymmetric left/right margins ({left_m:.1f}px vs {right_m:.1f}px); align "
            "outer container consistently."
        )

    # 3. Typographic scale hierarchy.
    font_sizes = sorted(
        {
            float(layer.font_size)
            for layer in fg_layers
            if isinstance(layer, (TextLayer, RichTextLayer))
        }
    )
    typo_ratio: float | None = None
    if len(font_sizes) >= 2:
        typo_ratio = font_sizes[-1] / max(1.0, font_sizes[0])
        if typo_ratio < 1.25:
            score -= 12
            warnings.append(
                f"Flat typographic hierarchy (max/min size ratio {typo_ratio:.2f}x < 1.25x); "
                "increase display heading font_size relative to body copy."
            )

    return LayoutHeuristicsReport(
        score=max(0, min(100, score)),
        balance_offset_x=offset_x,
        balance_offset_y=offset_y,
        outer_margins=margins,
        typography_ratio=typo_ratio,
        warnings=tuple(warnings),
    )


__all__ = ["LayoutHeuristicsReport", "evaluate_layout_heuristics"]
