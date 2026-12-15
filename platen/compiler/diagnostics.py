"""Exact-delta spatial diagnostics (``PL-E001``..``PL-E003``) with ranked ``RepairPatch`` fixes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from platen.canvas.effects import parse_hex_color
from platen.canvas.renderer import _contrast_ratio
from platen.compiler.ast import SpatialAST, SpatialNode
from platen.core.geometry import Rect


@dataclass(frozen=True, slots=True)
class RepairPatch:
    """Structured machine-actionable repair suggestion with exact numeric delta."""

    action: str
    target_id: str
    delta: dict[str, Any]
    rationale: str
    css_rule: str | None = None
    priority: int = 1

    def to_dict(self) -> dict[str, Any]:
        """Serialize this ``RepairPatch`` into a JSON-compatible dictionary."""
        return {
            "action": self.action,
            "target_id": self.target_id,
            "delta": dict(self.delta),
            "rationale": self.rationale,
            "css_rule": self.css_rule,
            "priority": self.priority,
        }


@dataclass(frozen=True, slots=True)
class SpatialDiagnostic:
    """Compiler-style spatial error carrying exact pixel/contrast deltas and ranked fixes."""

    code: str
    slug: str
    target_id: str
    severity: float
    message: str
    measured: dict[str, Any] = field(default_factory=dict)
    other_id: str | None = None
    patches: tuple[RepairPatch, ...] = ()

    @property
    def legacy_code(self) -> str:
        """Return the legacy ``OS-*`` diagnostic code for backward-compatible assertions."""
        if self.code.startswith("PL-"):
            return "OS-" + self.code[3:]
        return self.code

    def to_dict(self) -> dict[str, Any]:
        """Serialize this diagnostic for MCP / ``FixLog`` reporting."""
        return {
            "code": self.code,
            "slug": self.slug,
            "target_id": self.target_id,
            "other_id": self.other_id,
            "severity": round(self.severity, 3),
            "message": self.message,
            "measured": dict(self.measured),
            "patches": [p.to_dict() for p in self.patches],
        }


def _relative_luminance(hex_color: str) -> float:
    r, g, b, _ = parse_hex_color(hex_color)
    channels: list[float] = []
    for c in (r, g, b):
        s = c / 255.0
        channels.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def suggest_wcag_color(fg_hex: str, bg_hex: str, *, min_ratio: float = 4.5) -> str:
    """Nudge ``fg_hex`` toward dark ink or bright white until WCAG ``min_ratio`` is met."""
    br, bg_g, bb, _ = parse_hex_color(bg_hex)
    bg_lum = _relative_luminance(bg_hex)
    target_rgb = (15.0, 23.0, 42.0) if bg_lum >= 0.35 else (248.0, 250.0, 252.0)
    fr, fg_g, fb, _ = parse_hex_color(fg_hex)

    for step in range(1, 21):
        t = step / 20.0
        nr = fr + (target_rgb[0] - fr) * t
        ng = fg_g + (target_rgb[1] - fg_g) * t
        nb = fb + (target_rgb[2] - fb) * t
        ratio = _contrast_ratio((nr, ng, nb), (float(br), float(bg_g), float(bb)))
        if ratio >= min_ratio:
            return f"#{int(round(nr)):02X}{int(round(ng)):02X}{int(round(nb)):02X}"
    return "#0F172A" if bg_lum >= 0.35 else "#F8FAFC"


_RAW_MARKUP_RE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"<(?:pl|os)-[a-z][a-z0-9_-]*\b", "unexpanded custom tag"),
    (r"\\(?:frac|mathbb|begin)\{", "raw LaTeX command"),
    (r"\\quad\b", "raw LaTeX \\quad"),
    (r"\$\$[^$]+\$\$", "unparsed $$...$$ math block"),
)


def check_blank_frame(image: Any, ast: SpatialAST) -> SpatialDiagnostic | None:
    """Return ``PL-E009 [BlankFrame]`` if ``image`` has near-zero variance despite visible nodes."""
    import numpy as np

    fg_nodes = [n for n in ast.nodes if not n.metadata.get("full_bleed")]
    if not fg_nodes:
        return None
    arr = np.asarray(image.convert("RGB"), dtype=np.float32)
    std_val = float(np.max(np.std(arr, axis=(0, 1))))
    if std_val < 0.75:
        return SpatialDiagnostic(
            code="PL-E009",
            slug="BlankFrame",
            target_id="canvas",
            severity=1.0,
            message=(
                f"PL-E009 [BlankFrame]: rendered frame is blank/uniform (rgb_std={std_val:.3f}) "
                f"despite {len(fg_nodes)} visible foreground node(s)."
            ),
            measured={"pixel_std": round(std_val, 4), "foreground_nodes": len(fg_nodes)},
        )
    return None


def analyze_spatial_ast(
    ast: SpatialAST,
    *,
    padding: float = 0.0,
    min_contrast_normal: float = 4.5,
    min_contrast_large: float = 3.0,
) -> list[SpatialDiagnostic]:
    """Evaluate a ``SpatialAST`` and return exact-delta diagnostics for ``PL-E001``..``PL-E003``."""
    diags: list[SpatialDiagnostic] = []
    safe_rect = Rect(0.0, 0.0, ast.width, ast.height).inset(padding)

    # 1. PL-E001 [BoundsOverflow]
    full_frame_rect = Rect(0.0, 0.0, ast.width, ast.height)
    for node in ast.nodes:
        if node.role == "motif":
            continue
        target_rect = full_frame_rect if node.metadata.get("full_bleed") else safe_rect
        deltas = node.bounds.overflow_deltas(target_rect)
        max_over = max(deltas.values())
        if max_over > 1.0:
            shift_x = deltas["left"] - deltas["right"]
            shift_y = deltas["top"] - deltas["bottom"]
            patches: list[RepairPatch] = [
                RepairPatch(
                    action="shift_into_bounds",
                    target_id=node.node_id,
                    delta={"dx": round(shift_x, 1), "dy": round(shift_y, 1)},
                    rationale=(
                        f"Shift '{node.node_id}' by dx={shift_x:+.1f}px, dy={shift_y:+.1f}px "
                        f"to clear boundary overflow ({max_over:.1f}px)."
                    ),
                    css_rule=(
                        f'[data-pl-id="{node.node_id}"] {{ '
                        f"transform: translate({shift_x:.1f}px, {shift_y:.1f}px) !important; }}"
                        if node.engine == "html"
                        else None
                    ),
                    priority=1,
                )
            ]
            if node.is_text and node.font_size and node.font_size > 14.0:
                smaller = max(12.0, round(node.font_size / 1.2, 1))
                patches.append(
                    RepairPatch(
                        action="resize_font",
                        target_id=node.node_id,
                        delta={"from": node.font_size, "to": smaller},
                        rationale=(
                            f"Reduce '{node.node_id}' font_size "
                            f"{node.font_size:.0f} -> {smaller:.0f}."
                        ),
                        css_rule=(
                            f'[data-pl-id="{node.node_id}"] '
                            f"{{ font-size: {smaller:.0f}px !important; }}"
                            if node.engine == "html"
                            else None
                        ),
                        priority=2,
                    )
                )
            diags.append(
                SpatialDiagnostic(
                    code="PL-E001",
                    slug="BoundsOverflow",
                    target_id=node.node_id,
                    severity=max_over,
                    message=(
                        f"PL-E001 [BoundsOverflow]: '{node.node_id}' overflows frame by "
                        f"{max_over:.1f}px (deltas={deltas})."
                    ),
                    measured={"overflow_px": round(max_over, 2), "deltas": deltas},
                    patches=tuple(patches),
                )
            )

    # 2. PL-E002 [ElementOverlap] among text nodes
    text_nodes: list[SpatialNode] = [n for n in ast.nodes if n.is_text]
    for i in range(len(text_nodes)):
        a = text_nodes[i]
        for j in range(i + 1, len(text_nodes)):
            b = text_nodes[j]
            inter = a.bounds.intersection(b.bounds)
            if inter is None or inter.width <= 1.0 or inter.height <= 1.0:
                continue
            upper, lower = (a, b) if a.bounds.top <= b.bounds.top else (b, a)
            nudge_y = round(inter.height + 8.0, 1)
            patches_ov: list[RepairPatch] = [
                RepairPatch(
                    action="shift_y",
                    target_id=lower.node_id,
                    delta={"dy": nudge_y},
                    rationale=(
                        f"Shift '{lower.node_id}' y +{nudge_y:.0f}px to clear "
                        f"{inter.height:.1f}px vertical collision with '{upper.node_id}'."
                    ),
                    css_rule=(
                        f'[data-pl-id="{lower.node_id}"] '
                        f"{{ margin-top: {nudge_y:.0f}px !important; }}"
                        if lower.engine == "html"
                        else None
                    ),
                    priority=1,
                )
            ]
            if upper.font_size and upper.font_size >= 24.0:
                smaller = max(14.0, round(upper.font_size * 0.84, 1))
                patches_ov.append(
                    RepairPatch(
                        action="resize_font",
                        target_id=upper.node_id,
                        delta={"from": upper.font_size, "to": smaller},
                        rationale=(
                            f"Reduce '{upper.node_id}' font_size "
                            f"{upper.font_size:.0f} -> {smaller:.0f}."
                        ),
                        css_rule=(
                            f'[data-pl-id="{upper.node_id}"] '
                            f"{{ font-size: {smaller:.0f}px !important; }}"
                            if upper.engine == "html"
                            else None
                        ),
                        priority=2,
                    )
                )
            diags.append(
                SpatialDiagnostic(
                    code="PL-E002",
                    slug="ElementOverlap",
                    target_id=lower.node_id,
                    other_id=upper.node_id,
                    severity=inter.height,
                    message=(
                        f"PL-E002 [ElementOverlap]: '{lower.node_id}' collides with "
                        f"'{upper.node_id}' by {inter.height:.1f}px vertically "
                        f"({inter.width:.1f}px horizontally) -> shift y +{nudge_y:.0f}px."
                    ),
                    measured={
                        "overlap_dx": round(inter.width, 2),
                        "overlap_dy": round(inter.height, 2),
                    },
                    patches=tuple(patches_ov),
                )
            )

    # 2b. PL-E002 [ElementOverlap] between text nodes and opaque foreground motifs
    fg_motifs = [
        n
        for n in ast.nodes
        if n.role == "motif"
        and n.metadata.get("motif_role") == "foreground"
        and n.alpha_coverage > 0.30
    ]
    for motif in fg_motifs:
        for tnode in text_nodes:
            inter = tnode.bounds.intersection(motif.bounds)
            if inter is None or inter.width <= 4.0 or inter.height <= 4.0:
                continue
            nudge_y = round(inter.height + 12.0, 1)
            patches_m: list[RepairPatch] = [
                RepairPatch(
                    action="soften_motif",
                    target_id=motif.node_id,
                    delta={"from_opacity": round(motif.alpha_coverage, 2), "to_opacity": 0.22},
                    rationale=(
                        f"Soften foreground motif '{motif.node_id}' opacity to 0.22 (backdrop) "
                        f"to clear collision with '{tnode.node_id}'."
                    ),
                    css_rule=(
                        f'[data-pl-id="{motif.node_id}"] {{ opacity: 0.22 !important; }}'
                        if motif.engine == "html"
                        else None
                    ),
                    priority=1,
                ),
                RepairPatch(
                    action="shift_y",
                    target_id=tnode.node_id,
                    delta={"dy": nudge_y},
                    rationale=(
                        f"Shift '{tnode.node_id}' y +{nudge_y:.0f}px below motif '{motif.node_id}'."
                    ),
                    css_rule=(
                        f'[data-pl-id="{tnode.node_id}"] '
                        f"{{ margin-top: {nudge_y:.0f}px !important; }}"
                        if tnode.engine == "html"
                        else None
                    ),
                    priority=2,
                ),
            ]
            diags.append(
                SpatialDiagnostic(
                    code="PL-E002",
                    slug="ElementOverlap",
                    target_id=motif.node_id,
                    other_id=tnode.node_id,
                    severity=inter.height,
                    message=(
                        f"PL-E002 [ElementOverlap]: foreground motif '{motif.node_id}' collides "
                        f"with text '{tnode.node_id}' ({inter.width:.1f}x{inter.height:.1f}px) "
                        "-> set role='backdrop' / opacity<=0.25 or shift text."
                    ),
                    measured={
                        "overlap_dx": round(inter.width, 2),
                        "overlap_dy": round(inter.height, 2),
                        "motif_kind": motif.metadata.get("motif_kind", "motif"),
                    },
                    patches=tuple(patches_m),
                )
            )

    # 3. PL-E003 [LowContrast] on all text nodes (including micro-eyebrows inside HtmlBlock)
    for node in text_nodes:
        if not node.fg_color or not node.bg_color:
            continue
        fr, fg_g, fb, _ = parse_hex_color(node.fg_color)
        br, bg_g, bb, _ = parse_hex_color(node.bg_color)
        ratio = _contrast_ratio(
            (float(fr), float(fg_g), float(fb)), (float(br), float(bg_g), float(bb))
        )
        required = (
            min_contrast_large
            if (node.font_size is not None and node.font_size >= 24.0 and node.role != "eyebrow")
            else min_contrast_normal
        )
        if ratio < required:
            is_primary = node.role in {"headline", "title", "cta"} or (
                node.font_size is not None and node.font_size >= 24.0
            )
            repair_target = max(required + 0.5, 7.2 if is_primary else 5.6)
            target_hex = suggest_wcag_color(node.fg_color, node.bg_color, min_ratio=repair_target)
            patch = RepairPatch(
                action="set_color",
                target_id=node.node_id,
                delta={"from": node.fg_color, "to": target_hex},
                rationale=(
                    f"Update '{node.node_id}' color {node.fg_color} -> {target_hex} "
                    f"for WCAG AA (>= {required:.1f}:1 against {node.bg_color})."
                ),
                css_rule=(
                    f'[data-pl-id="{node.node_id}"] {{ color: {target_hex} !important; }}'
                    if node.engine == "html"
                    else None
                ),
                priority=1,
            )
            diags.append(
                SpatialDiagnostic(
                    code="PL-E003",
                    slug="LowContrast",
                    target_id=node.node_id,
                    severity=required - ratio,
                    message=(
                        f"PL-E003 [LowContrast]: '{node.node_id}' ({node.role}) contrast "
                        f"{ratio:.2f}:1 < {required:.1f}:1 ({node.fg_color} on {node.bg_color}) "
                        f"-> set color {target_hex}."
                    ),
                    measured={
                        "ratio": round(ratio, 2),
                        "required": required,
                        "fg": node.fg_color,
                        "bg": node.bg_color,
                    },
                    patches=(patch,),
                )
            )

    import re

    # 4. PL-E009 [BlankFrame] (when pixel_std is attached to AST)
    px_std = ast.metadata.get("pixel_std")
    fg_nodes = [n for n in ast.nodes if not n.metadata.get("full_bleed")]
    if px_std is not None and float(px_std) < 0.75 and fg_nodes:
        diags.append(
            SpatialDiagnostic(
                code="PL-E009",
                slug="BlankFrame",
                target_id="canvas",
                severity=1.0,
                message=(
                    f"PL-E009 [BlankFrame]: rendered frame is blank/uniform "
                    f"(rgb_std={float(px_std):.3f}) despite {len(fg_nodes)} foreground node(s)."
                ),
                measured={"pixel_std": float(px_std), "foreground_nodes": len(fg_nodes)},
            )
        )

    # 5. PL-E010 [RawMarkupLeak] in non-code text nodes (skip <code> / <pre>)
    emitted_e010: set[str] = set()
    for node in ast.nodes:
        if not node.is_text or not node.text or node.metadata.get("in_code"):
            continue
        for pat, desc in _RAW_MARKUP_RE_PATTERNS:
            m = re.search(pat, node.text, flags=re.IGNORECASE)
            if m:
                emitted_e010.add(node.node_id)
                diags.append(
                    SpatialDiagnostic(
                        code="PL-E010",
                        slug="RawMarkupLeak",
                        target_id=node.node_id,
                        severity=1.0,
                        message=(
                            f"PL-E010 [RawMarkupLeak]: '{node.node_id}' contains {desc} "
                            f"({m.group(0)!r}) in rendered non-code text."
                        ),
                        measured={"token": m.group(0), "kind": desc},
                    )
                )
                break

    exp_html = str(ast.metadata.get("expanded_html", "") or "")
    if exp_html:
        stripped = re.sub(
            r"<(style|script|svg|code|pre)\b[^>]*>.*?</\1>",
            " ",
            exp_html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        m_tag = re.search(r"<(?:pl|os)-([a-z][a-z0-9_-]*)\b", stripped, flags=re.IGNORECASE)
        if m_tag and "html_document" not in emitted_e010:
            diags.append(
                SpatialDiagnostic(
                    code="PL-E010",
                    slug="RawMarkupLeak",
                    target_id="html_document",
                    severity=1.0,
                    message=(
                        f"PL-E010 [RawMarkupLeak]: unexpanded custom tag "
                        f"{m_tag.group(0)!r} leaked into rendered non-code HTML."
                    ),
                    measured={"token": m_tag.group(0), "kind": "unexpanded custom tag"},
                )
            )

    return diags


def pre_render_audit_html(
    html: str,
    *,
    width: int = 800,
    height: int = 600,
    workspace_root: Any = None,
    packs_root: Any = None,
) -> dict[str, Any]:
    """Run zero-trust pre-render sandbox auditing via ``takumi::needs()`` (``PL-E601``).

    Rejects unauthorized remote URLs or path-traversal file reads *before* layout or
    rasterization begins.
    """
    from pathlib import Path
    from urllib.parse import unquote, urlparse

    from platen.canvas.backend import TakumiBackend, takumi_available
    from platen.core.errors import SandboxSecurityError

    ws_root = (
        Path(workspace_root).resolve()
        if workspace_root is not None
        else (Path.cwd() / "workspace").resolve()
    )
    pk_root = (
        Path(packs_root).resolve()
        if packs_root is not None
        else (
            (Path.home() / ".platen" / "packs").resolve()
            if (Path.home() / ".platen" / "packs").exists()
            else (Path.home() / ".openstudio" / "packs").resolve()
        )
    )
    if not takumi_available():
        return {"images": [], "font_files": [], "missing_characters": [], "diagnostics": []}

    needs = TakumiBackend().inspect_needs(html, width=width, height=height)
    for kind_key in ("images", "font_files"):
        for raw_url in needs.get(kind_key, []):
            ref = str(raw_url).strip()
            if not ref or ref.startswith("data:"):
                continue
            low = ref.lower()
            if low.startswith(("http://", "https://", "ftp://", "ws://", "wss://", "//")):
                raise SandboxSecurityError(
                    f"Blocked remote {kind_key[:-1]} URL {ref!r} in Takumi pre-render audit.",
                    remediation="Use local assets inside workspace/ or ~/.platen/packs/.",
                    details={"url": ref, "resource_kind": kind_key, "violation": "remote_url"},
                )
            path_part = ref
            if low.startswith("file://"):
                parsed = urlparse(ref)
                path_part = unquote(parsed.path or "")
                if len(path_part) >= 3 and path_part[0] == "/" and path_part[2] == ":":
                    path_part = path_part[1:]
            fonts_root = (Path(__file__).resolve().parent.parent / "assets" / "fonts").resolve()
            cand = Path(path_part)
            resolved = cand.resolve() if cand.is_absolute() else (Path.cwd() / cand).resolve()
            if not any(
                resolved == r or r in resolved.parents for r in (ws_root, pk_root, fonts_root)
            ):
                raise SandboxSecurityError(
                    f"Blocked path traversal outside jailed roots in {kind_key}: {ref!r}.",
                    remediation="Place image/font assets inside workspace/ or ~/.platen/packs/.",
                    details={"url": ref, "resource_kind": kind_key, "violation": "path_traversal"},
                )
    return needs


def inspect_uncovered_glyphs(
    html: str,
    *,
    width: int = 800,
    height: int = 600,
) -> list[SpatialDiagnostic]:
    """Return ``PL-E004 [MissingGlyph]`` diagnostics for characters missing in bundled fonts."""
    from platen.canvas.backend import TakumiBackend, takumi_available

    if not takumi_available():
        return []
    missing = TakumiBackend().uncovered_characters(html, width=width, height=height)
    if not missing:
        return []
    codepoints = [f"{ch!r} (U+{ord(ch):04X})" for ch in missing]
    return [
        SpatialDiagnostic(
            code="PL-E004",
            slug="MissingGlyph",
            target_id="html_document",
            severity=float(len(missing)),
            message=(
                f"PL-E004 [MissingGlyph]: {len(missing)} character(s) unsupported by bundled "
                f"fonts: {', '.join(codepoints[:8])}."
            ),
            measured={"missing_characters": missing, "codepoints": codepoints},
        )
    ]


__all__ = [
    "RepairPatch",
    "SpatialDiagnostic",
    "analyze_spatial_ast",
    "check_blank_frame",
    "inspect_uncovered_glyphs",
    "pre_render_audit_html",
    "suggest_wcag_color",
]
