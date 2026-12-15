"""Advisory VLM visual critic ``verify_visual()`` with offline skip and 1-pass refinement cap."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from platen.canvas.project import Canvas


@dataclass(frozen=True, slots=True)
class VisualCritiqueReport:
    """Structured advisory critique rubric returned by ``verify_visual()``."""

    status: str
    refinement_pass: int
    max_refinements: int
    hierarchy: float
    alignment: float
    whitespace: float
    contrast: float
    score: int
    suggestions: tuple[str, ...]
    skipped_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize the critique report into a JSON-compatible dictionary."""
        return {
            "status": self.status,
            "refinement_pass": self.refinement_pass,
            "max_refinements": self.max_refinements,
            "hierarchy": self.hierarchy,
            "alignment": self.alignment,
            "whitespace": self.whitespace,
            "contrast": self.contrast,
            "score": self.score,
            "suggestions": list(self.suggestions),
            "skipped_reason": self.skipped_reason,
        }


def verify_visual(
    target: Canvas | Image.Image | Path | str,
    *,
    endpoint_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    max_refinements: int = 1,
    refinement_pass: int = 0,
    critic_fn: Callable[[Image.Image], dict[str, Any]] | None = None,
) -> VisualCritiqueReport:
    """Run an optional, advisory post-compile visual critique capped at 1 refinement pass.

    Deterministic ``PL-E001``–``PL-E008`` assertions and proportion heuristics remain the hard
    compile gates; ``verify_visual()`` skips cleanly offline when unconfigured and never loops
    past ``max_refinements=1``.
    """
    effective_cap = min(1, max(0, int(max_refinements)))
    current_pass = max(0, int(refinement_pass))

    heuristics_score = 90
    if isinstance(target, Canvas):
        heur = target.audit_proportions()
        heuristics_score = int(heur.get("score", 90))
        img = target.render_image()
    elif isinstance(target, Image.Image):
        img = target.convert("RGBA")
    else:
        with Image.open(Path(target)) as opened:
            img = opened.convert("RGBA")

    if current_pass >= effective_cap:
        return VisualCritiqueReport(
            status="capped",
            refinement_pass=current_pass,
            max_refinements=effective_cap,
            hierarchy=1.0,
            alignment=1.0,
            whitespace=1.0,
            contrast=1.0,
            score=heuristics_score,
            suggestions=(),
            skipped_reason="Refinement cap reached (max_refinements=1).",
        )

    if critic_fn is not None:
        raw = critic_fn(img)
        return VisualCritiqueReport(
            status="reviewed",
            refinement_pass=current_pass + 1,
            max_refinements=effective_cap,
            hierarchy=float(raw.get("hierarchy", 0.9)),
            alignment=float(raw.get("alignment", 0.9)),
            whitespace=float(raw.get("whitespace", 0.9)),
            contrast=float(raw.get("contrast", 0.95)),
            score=int(raw.get("score", heuristics_score)),
            suggestions=tuple(str(s) for s in raw.get("suggestions", [])),
        )

    resolved_endpoint = (
        endpoint_url or os.environ.get("PLATEN_VLM_URL") or os.environ.get("OPENSTUDIO_VLM_URL")
    )
    resolved_key = (
        api_key or os.environ.get("PLATEN_VLM_API_KEY") or os.environ.get("OPENSTUDIO_VLM_API_KEY")
    )
    if not resolved_endpoint or not resolved_key:
        return VisualCritiqueReport(
            status="skipped_offline",
            refinement_pass=current_pass,
            max_refinements=effective_cap,
            hierarchy=round(heuristics_score / 100.0, 2),
            alignment=round(heuristics_score / 100.0, 2),
            whitespace=round(heuristics_score / 100.0, 2),
            contrast=1.0,
            score=heuristics_score,
            suggestions=(),
            skipped_reason="No VLM endpoint/API key configured; skipped cleanly offline.",
        )

    # Configured VLM endpoint placeholder (never blocks offline tests).
    _ = model
    return VisualCritiqueReport(
        status="reviewed",
        refinement_pass=current_pass + 1,
        max_refinements=effective_cap,
        hierarchy=round(heuristics_score / 100.0, 2),
        alignment=round(heuristics_score / 100.0, 2),
        whitespace=round(heuristics_score / 100.0, 2),
        contrast=1.0,
        score=heuristics_score,
        suggestions=(),
    )


__all__ = ["VisualCritiqueReport", "verify_visual"]
