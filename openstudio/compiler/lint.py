"""Zero-latency deterministic aesthetic and grid linting rules (``OS-W201``..``OS-W205``)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from openstudio.compiler.ast import SpatialAST

ACCENT_OPTOUT_STYLES: frozenset[str] = frozenset({"brutalist", "y2k", "synthwave", "cyberneon"})


@dataclass(frozen=True, slots=True)
class AestheticWarning:
    """Non-fatal deterministic design-math warning emitted by the Spatial Compiler."""

    code: str
    slug: str
    target_id: str
    message: str
    measured: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize this warning into a JSON-compatible dictionary."""
        return {
            "code": self.code,
            "slug": self.slug,
            "target_id": self.target_id,
            "message": self.message,
            "measured": dict(self.measured),
        }


def lint_spatial_ast(
    ast: SpatialAST,
    *,
    style_name: str | None = None,
) -> list[AestheticWarning]:
    """Run zero-latency ``OS-W201``..``OS-W205`` aesthetic and grid alignment checks."""
    warnings: list[AestheticWarning] = []
    content_nodes = [n for n in ast.nodes if n.role != "motif" and n.bounds.area > 0.0]
    if not content_nodes:
        for tw in ast.metadata.get("tag_warnings", []):
            if isinstance(tw, dict) and tw.get("code") == "OS-W206":
                warnings.append(
                    AestheticWarning(
                        code="OS-W206",
                        slug="UnknownIcon",
                        target_id=str(tw.get("requested", "icon")),
                        message=str(tw.get("message", "OS-W206 [UnknownIcon]")),
                        measured={
                            "requested": tw.get("requested"),
                            "suggestions": tw.get("suggestions", []),
                        },
                    )
                )
        return warnings

    # OS-W201 [MarginAsymmetry]: check outer horizontal margin balance of overall content bbox.
    min_left = min(n.bounds.left for n in content_nodes)
    max_right = max(n.bounds.right for n in content_nodes)
    right_margin = ast.width - max_right
    asym = abs(min_left - right_margin)
    if asym > max(48.0, ast.width * 0.14):
        warnings.append(
            AestheticWarning(
                code="OS-W201",
                slug="MarginAsymmetry",
                target_id="canvas",
                message=(
                    f"OS-W201 [MarginAsymmetry]: outer horizontal margins differ by {asym:.1f}px "
                    f"(left={min_left:.1f}px, right={right_margin:.1f}px). "
                    f"Suggestion: balance horizontal padding by ~{asym / 2.0:.0f}px."
                ),
                measured={"left_px": round(min_left, 1), "right_px": round(right_margin, 1)},
            )
        )

    # OS-W202 [DeadSpace]: excessive empty top band (> 38% of frame height).
    min_top = min(n.bounds.top for n in content_nodes)
    if ast.height > 0 and (min_top / ast.height) > 0.38:
        warnings.append(
            AestheticWarning(
                code="OS-W202",
                slug="DeadSpace",
                target_id=content_nodes[0].node_id,
                message=(
                    f"OS-W202 [DeadSpace]: top {min_top / ast.height * 100:.0f}% of frame "
                    f"({min_top:.0f}px) is empty. "
                    f"Suggestion: reduce top offset by "
                    f"~{max(24.0, min_top - ast.height * 0.12):.0f}px."
                ),
                measured={"top_empty_ratio": round(min_top / ast.height, 3)},
            )
        )

    # OS-W203 [AlignmentDrift]: near-miss left-edge grid drift (3px..8px off sibling).
    text_nodes = [n for n in content_nodes if n.is_text]
    flagged_drift: set[str] = set()
    for i in range(len(text_nodes)):
        for j in range(i + 1, len(text_nodes)):
            a, b = text_nodes[i], text_nodes[j]
            diff = abs(a.bounds.left - b.bounds.left)
            if 3.0 <= diff <= 8.0 and b.node_id not in flagged_drift:
                flagged_drift.add(b.node_id)
                warnings.append(
                    AestheticWarning(
                        code="OS-W203",
                        slug="AlignmentDrift",
                        target_id=b.node_id,
                        message=(
                            f"OS-W203 [AlignmentDrift]: '{b.node_id}' left edge drifts by "
                            f"{diff:.1f}px from '{a.node_id}'."
                        ),
                        measured={"drift_px": round(diff, 2), "reference_id": a.node_id},
                    )
                )

    # OS-W204 [LineMeasure]: readable body prose measure (45..85 chars per line).
    for node in text_nodes:
        if node.role != "body" or not node.text or not node.font_size:
            continue
        if len(node.text) < 95:
            continue
        est_cpl = node.bounds.width / max(4.0, node.font_size * 0.54)
        if est_cpl > 85.0 or est_cpl < 35.0:
            warnings.append(
                AestheticWarning(
                    code="OS-W204",
                    slug="LineMeasure",
                    target_id=node.node_id,
                    message=(
                        f"OS-W204 [LineMeasure]: body node '{node.node_id}' measures "
                        f"~{est_cpl:.0f} chars/line (recommended 45-85)."
                    ),
                    measured={"estimated_chars_per_line": round(est_cpl, 1)},
                )
            )

    # OS-W205 [AccentOveruse]: > 20% area in bright accent (respecting style opt-outs).
    active_style = (style_name or ast.style_name or "").strip().lower()
    if not any(opt in active_style for opt in ACCENT_OPTOUT_STYLES):
        canvas_area = max(1.0, ast.width * ast.height)
        accent_area = sum(
            n.bounds.area
            for n in content_nodes
            if not n.is_text and n.role in {"cta", "eyebrow"} and n.alpha_coverage >= 0.5
        )
        if (accent_area / canvas_area) > 0.20:
            warnings.append(
                AestheticWarning(
                    code="OS-W205",
                    slug="AccentOveruse",
                    target_id="canvas",
                    message=(
                        f"OS-W205 [AccentOveruse]: accent elements cover "
                        f"{accent_area / canvas_area * 100:.1f}% of frame (> 20% Von Restorff cap)."
                    ),
                    measured={"accent_area_ratio": round(accent_area / canvas_area, 3)},
                )
            )

    # OS-W206 [UnknownIcon]: unmapped <os-icon> names with close-match suggestions.
    for tw in ast.metadata.get("tag_warnings", []):
        if isinstance(tw, dict) and tw.get("code") == "OS-W206":
            warnings.append(
                AestheticWarning(
                    code="OS-W206",
                    slug="UnknownIcon",
                    target_id=str(tw.get("requested", "icon")),
                    message=str(tw.get("message", "OS-W206 [UnknownIcon]")),
                    measured={
                        "requested": tw.get("requested"),
                        "suggestions": tw.get("suggestions", []),
                    },
                )
            )

    return warnings


__all__ = ["ACCENT_OPTOUT_STYLES", "AestheticWarning", "lint_spatial_ast"]
