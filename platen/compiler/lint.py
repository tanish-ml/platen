"""Zero-latency deterministic aesthetic and grid linting rules (``PL-W201``..``PL-W205``)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from platen.compiler.ast import SpatialAST

ACCENT_OPTOUT_STYLES: frozenset[str] = frozenset({"brutalist", "y2k", "synthwave", "cyberneon"})


@dataclass(frozen=True, slots=True)
class AestheticWarning:
    """Non-fatal deterministic design-math warning emitted by the Spatial Compiler."""

    code: str
    slug: str
    target_id: str
    message: str
    measured: dict[str, Any] = field(default_factory=dict)

    @property
    def legacy_code(self) -> str:
        """Return the legacy ``OS-*`` warning code for backward-compatible assertions."""
        if self.code.startswith("PL-"):
            return "OS-" + self.code[3:]
        return self.code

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
    """Run zero-latency ``PL-W201``..``PL-W205`` aesthetic and grid alignment checks."""
    warnings: list[AestheticWarning] = []
    content_nodes = [n for n in ast.nodes if n.role != "motif" and n.bounds.area > 0.0]
    if not content_nodes:
        for tw in ast.metadata.get("tag_warnings", []):
            if isinstance(tw, dict) and tw.get("code") == "PL-W206":
                warnings.append(
                    AestheticWarning(
                        code="PL-W206",
                        slug="UnknownIcon",
                        target_id=str(tw.get("requested", "icon")),
                        message=str(tw.get("message", "PL-W206 [UnknownIcon]")),
                        measured={
                            "requested": tw.get("requested"),
                            "suggestions": tw.get("suggestions", []),
                        },
                    )
                )
        return warnings

    # PL-W201 [MarginAsymmetry]: check outer horizontal margin balance of overall content bbox.
    min_left = min(n.bounds.left for n in content_nodes)
    max_right = max(n.bounds.right for n in content_nodes)
    right_margin = ast.width - max_right
    asym = abs(min_left - right_margin)
    if asym > max(48.0, ast.width * 0.14):
        warnings.append(
            AestheticWarning(
                code="PL-W201",
                slug="MarginAsymmetry",
                target_id="canvas",
                message=(
                    f"PL-W201 [MarginAsymmetry]: outer horizontal margins differ by {asym:.1f}px "
                    f"(left={min_left:.1f}px, right={right_margin:.1f}px). "
                    f"Suggestion: balance horizontal padding by ~{asym / 2.0:.0f}px."
                ),
                measured={"left_px": round(min_left, 1), "right_px": round(right_margin, 1)},
            )
        )

    # PL-W202 [DeadSpace]: excessive empty top band (> 38% of frame height).
    min_top = min(n.bounds.top for n in content_nodes)
    if ast.height > 0 and (min_top / ast.height) > 0.38:
        warnings.append(
            AestheticWarning(
                code="PL-W202",
                slug="DeadSpace",
                target_id=content_nodes[0].node_id,
                message=(
                    f"PL-W202 [DeadSpace]: top {min_top / ast.height * 100:.0f}% of frame "
                    f"({min_top:.0f}px) is empty. "
                    f"Suggestion: reduce top offset by "
                    f"~{max(24.0, min_top - ast.height * 0.12):.0f}px."
                ),
                measured={"top_empty_ratio": round(min_top / ast.height, 3)},
            )
        )

    # PL-W203 [AlignmentDrift]: near-miss left-edge grid drift (3px..8px off sibling).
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
                        code="PL-W203",
                        slug="AlignmentDrift",
                        target_id=b.node_id,
                        message=(
                            f"PL-W203 [AlignmentDrift]: '{b.node_id}' left edge drifts by "
                            f"{diff:.1f}px from '{a.node_id}'."
                        ),
                        measured={"drift_px": round(diff, 2), "reference_id": a.node_id},
                    )
                )

    # PL-W204 [LineMeasure]: readable body prose measure (45..85 chars per line).
    for node in text_nodes:
        if node.role != "body" or not node.text or not node.font_size:
            continue
        if len(node.text) < 95:
            continue
        est_cpl = node.bounds.width / max(4.0, node.font_size * 0.54)
        if est_cpl > 85.0 or est_cpl < 35.0:
            warnings.append(
                AestheticWarning(
                    code="PL-W204",
                    slug="LineMeasure",
                    target_id=node.node_id,
                    message=(
                        f"PL-W204 [LineMeasure]: body node '{node.node_id}' measures "
                        f"~{est_cpl:.0f} chars/line (recommended 45-85)."
                    ),
                    measured={"estimated_chars_per_line": round(est_cpl, 1)},
                )
            )

    # PL-W205 [AccentOveruse]: > 20% area in bright accent (respecting style opt-outs).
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
                    code="PL-W205",
                    slug="AccentOveruse",
                    target_id="canvas",
                    message=(
                        f"PL-W205 [AccentOveruse]: accent elements cover "
                        f"{accent_area / canvas_area * 100:.1f}% of frame (> 20% Von Restorff cap)."
                    ),
                    measured={"accent_area_ratio": round(accent_area / canvas_area, 3)},
                )
            )

    # PL-W208 [TextClipped]: silent text cutoff under overflow: hidden
    for node in ast.nodes:
        if not node.is_text or not node.metadata.get("overflow_hidden"):
            continue
        runs = node.metadata.get("runs") or []
        if not runs:
            continue
        max_rx = max(float(r.get("x", 0.0)) + float(r.get("width", 0.0)) for r in runs)
        max_ry = max(float(r.get("y", 0.0)) + float(r.get("height", 0.0)) for r in runs)
        if max_rx > node.bounds.width + 2.0 or max_ry > node.bounds.height + 2.0:
            warnings.append(
                AestheticWarning(
                    code="PL-W208",
                    slug="TextClipped",
                    target_id=node.node_id,
                    message=(
                        f"PL-W208 [TextClipped]: '{node.node_id}' text runs "
                        f"({max_rx:.1f}x{max_ry:.1f}px) exceed overflow-hidden box "
                        f"({node.bounds.width:.1f}x{node.bounds.height:.1f}px)."
                    ),
                    measured={
                        "runs_width": round(max_rx, 1),
                        "runs_height": round(max_ry, 1),
                        "box_width": round(node.bounds.width, 1),
                        "box_height": round(node.bounds.height, 1),
                    },
                )
            )

    # PL-W209 [HierarchyCollapse]: headline < 1.35x median body font size
    headline_sizes = [
        float(n.font_size) for n in ast.nodes if n.is_text and n.role == "headline" and n.font_size
    ]
    body_sizes = sorted(
        float(n.font_size) for n in ast.nodes if n.is_text and n.role == "body" and n.font_size
    )
    if headline_sizes and body_sizes:
        mid = len(body_sizes) // 2
        median_body = (
            body_sizes[mid]
            if len(body_sizes) % 2 == 1
            else (body_sizes[mid - 1] + body_sizes[mid]) / 2.0
        )
        max_head = max(headline_sizes)
        ratio = max_head / max(1.0, median_body)
        if ratio < 1.35:
            warnings.append(
                AestheticWarning(
                    code="PL-W209",
                    slug="HierarchyCollapse",
                    target_id="typography",
                    message=(
                        f"PL-W209 [HierarchyCollapse]: headline ({max_head:.1f}px) is only "
                        f"{ratio:.2f}x median body ({median_body:.1f}px, < 1.35x)."
                    ),
                    measured={
                        "headline_px": round(max_head, 1),
                        "median_body_px": round(median_body, 1),
                        "ratio": round(ratio, 2),
                    },
                )
            )

    # PL-W210 [FontOverload]: > 3 distinct font families on one canvas
    families = sorted(
        {
            str(n.metadata["font_family"]).strip().lower()
            for n in ast.nodes
            if n.is_text and n.metadata.get("font_family")
        }
    )
    if len(families) > 3:
        warnings.append(
            AestheticWarning(
                code="PL-W210",
                slug="FontOverload",
                target_id="typography",
                message=(
                    f"PL-W210 [FontOverload]: {len(families)} distinct font families "
                    f"({', '.join(families)}) exceed the 3-family budget."
                ),
                measured={"family_count": len(families), "families": families},
            )
        )

    # PL-W211 [AspectDistortion]: image stretched > 20% off native aspect ratio under fit='fill'
    for node in ast.nodes:
        nat_w = int(node.metadata.get("native_width", 0) or 0)
        nat_h = int(node.metadata.get("native_height", 0) or 0)
        fit = str(node.metadata.get("fit", "")).lower()
        if nat_w > 0 and nat_h > 0 and fit == "fill" and node.bounds.height > 0:
            native_ar = nat_w / nat_h
            rendered_ar = node.bounds.width / node.bounds.height
            dist = abs(rendered_ar - native_ar) / native_ar
            if dist > 0.20:
                warnings.append(
                    AestheticWarning(
                        code="PL-W211",
                        slug="AspectDistortion",
                        target_id=node.node_id,
                        message=(
                            f"PL-W211 [AspectDistortion]: '{node.node_id}' stretched "
                            f"{dist * 100:.0f}% off native aspect ratio ({native_ar:.2f} -> "
                            f"{rendered_ar:.2f}). Use fit='cover' or 'contain'."
                        ),
                        measured={
                            "native_ar": round(native_ar, 3),
                            "rendered_ar": round(rendered_ar, 3),
                            "distortion": round(dist, 3),
                        },
                    )
                )

    # PL-W216 [OrphanWord]: single-word trailing line on large display headlines
    for node in ast.nodes:
        if not node.is_text or node.role != "headline" or (node.font_size or 0.0) < 28.0:
            continue
        runs = node.metadata.get("runs") or []
        if len(runs) < 2:
            continue
        lines: list[tuple[float, list[str]]] = []
        for r in runs:
            txt_r = str(r.get("text", "")).strip()
            if not txt_r:
                continue
            ry = float(r.get("y", 0.0))
            if lines and abs(ry - lines[-1][0]) <= 3.0:
                lines[-1][1].append(txt_r)
            else:
                lines.append((ry, [txt_r]))
        if len(lines) >= 2:
            last_words = " ".join(lines[-1][1]).split()
            prev_words = " ".join(lines[-2][1]).split()
            if len(last_words) == 1 and len(prev_words) >= 2:
                warnings.append(
                    AestheticWarning(
                        code="PL-W216",
                        slug="OrphanWord",
                        target_id=node.node_id,
                        message=(
                            f"PL-W216 [OrphanWord]: headline '{node.node_id}' ends with "
                            f"single orphan word {last_words[0]!r} on its own line."
                        ),
                        measured={"orphan_word": last_words[0], "line_count": len(lines)},
                    )
                )

    # PL-W206 [UnknownIcon], PL-W214 [UnknownMotif], PL-W215 [UnsupportedTakumiCSS]
    for tw in ast.metadata.get("tag_warnings", []):
        if not isinstance(tw, dict):
            continue
        code = str(tw.get("code", ""))
        if code in {"PL-W206", "PL-W214", "PL-W215"}:
            warnings.append(
                AestheticWarning(
                    code=code,
                    slug=str(tw.get("slug", code)),
                    target_id=str(tw.get("requested") or tw.get("property") or code),
                    message=str(tw.get("message", f"{code}")),
                    measured={
                        k: v for k, v in tw.items() if k in {"requested", "suggestions", "property"}
                    },
                )
            )

    return warnings


StyleLintWarning = AestheticWarning

__all__ = ["ACCENT_OPTOUT_STYLES", "AestheticWarning", "StyleLintWarning", "lint_spatial_ast"]
