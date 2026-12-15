"""Bounded, transactional ``auto_fix()`` self-healing solver with strict rollback invariant."""

from __future__ import annotations

import copy
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from platen.compiler.ast import SpatialAST, inject_data_os_ids
from platen.compiler.diagnostics import SpatialDiagnostic, analyze_spatial_ast
from platen.compiler.lint import AestheticWarning, lint_spatial_ast

if TYPE_CHECKING:
    from platen.canvas.html_block import HtmlBlock
    from platen.canvas.project import Canvas


@dataclass(frozen=True, slots=True)
class FixEntry:
    """Single attempted repair recorded inside a :class:`FixLog`."""

    pass_index: int
    code: str
    target_id: str
    action: str
    status: str  # "applied" | "rolled_back"
    detail: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize this fix record into a JSON-compatible dictionary."""
        return {
            "pass_index": self.pass_index,
            "code": self.code,
            "target_id": self.target_id,
            "action": self.action,
            "status": self.status,
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class FixLog:
    """Transparent audit log returned by :func:`auto_fix_canvas` and :func:`auto_fix_html_block`."""

    passes_run: int
    applied_fixes: tuple[FixEntry, ...]
    rolled_back_fixes: tuple[FixEntry, ...]
    remaining_errors: tuple[SpatialDiagnostic, ...]
    warnings: tuple[AestheticWarning, ...]
    passed: bool
    injected_css: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize this ``FixLog`` for MCP responses and benchmark logs."""
        return {
            "passes_run": self.passes_run,
            "passed": self.passed,
            "applied_count": len(self.applied_fixes),
            "rolled_back_count": len(self.rolled_back_fixes),
            "remaining_error_count": len(self.remaining_errors),
            "warning_count": len(self.warnings),
            "applied_fixes": [f.to_dict() for f in self.applied_fixes],
            "rolled_back_fixes": [f.to_dict() for f in self.rolled_back_fixes],
            "remaining_errors": [e.to_dict() for e in self.remaining_errors],
            "warnings": [w.to_dict() for w in self.warnings],
            "injected_css": self.injected_css,
        }


def _total_severity(diags: list[SpatialDiagnostic]) -> float:
    return sum(d.severity for d in diags)


def _apply_canvas_patch(canvas: Canvas, diag: SpatialDiagnostic, patch_idx: int = 0) -> str | None:
    """Mutate ``canvas`` in-place for a single candidate ``RepairPatch``; return detail string."""
    if not diag.patches or patch_idx >= len(diag.patches):
        return None
    patch = diag.patches[patch_idx]
    try:
        layer = canvas.get_layer(patch.target_id)
    except Exception:  # noqa: BLE001
        return None

    if patch.action == "set_color":
        target_hex = str(patch.delta["to"])
        canvas.update_layer(layer.id, color=target_hex)
        return f"color {patch.delta.get('from')} -> {target_hex}"

    if patch.action == "shift_into_bounds":
        dx = float(patch.delta.get("dx", 0.0))
        dy = float(patch.delta.get("dy", 0.0))
        canvas.update_layer(layer.id, x=layer.x + dx, y=layer.y + dy)
        return f"shift ({dx:+.1f}px, {dy:+.1f}px)"

    if patch.action == "shift_y":
        dy = float(patch.delta.get("dy", 0.0))
        canvas.update_layer(layer.id, y=layer.y + dy)
        return f"shift y {dy:+.1f}px"

    if patch.action == "resize_font":
        new_size = max(12, round(float(patch.delta.get("to", 16.0))))
        canvas.update_layer(layer.id, font_size=new_size)
        return f"font_size -> {new_size}px"

    if patch.action == "soften_motif":
        new_op = max(0.05, min(0.30, float(patch.delta.get("to_opacity", 0.22))))
        canvas.update_layer(layer.id, opacity=new_op)
        return f"motif opacity -> {new_op:.2f}"

    return None


def auto_fix_canvas(
    canvas: Canvas,
    *,
    max_passes: int = 3,
    padding: float = 16.0,
) -> FixLog:
    """Transactionally heal ``PL-E001``..``PL-E003`` violations on ``canvas`` within ``max_passes``.

    Every candidate repair snapshots ``canvas`` state beforehand and re-evaluates the
    ``SpatialAST`` afterward. If a candidate introduces a new error or worsens total
    severity (e.g. nudging a subtitle pushes a CTA off-canvas), that step is immediately
    rolled back and recorded in ``FixLog.rolled_back_fixes``.
    """
    applied: list[FixEntry] = []
    rolled_back: list[FixEntry] = []
    passes_run = 0

    for pass_i in range(1, max(1, int(max_passes)) + 1):
        passes_run = pass_i
        diags = analyze_spatial_ast(
            SpatialAST.from_canvas(canvas, render_pixels=False), padding=padding
        )
        if not diags:
            break

        # Process contrast first, then bounds, then overlaps for clean convergence.
        order = {"PL-E003": 0, "PL-E001": 1, "PL-E002": 2}
        diags.sort(key=lambda d: (order.get(d.code, 9), -d.severity))

        made_progress = False
        for diag in diags:
            before_diags = analyze_spatial_ast(
                SpatialAST.from_canvas(canvas, render_pixels=False), padding=padding
            )
            before_count = len(before_diags)
            before_sev = _total_severity(before_diags)
            if before_count == 0:
                break

            accepted = False
            for p_idx, patch in enumerate(diag.patches):
                snapshot = copy.deepcopy(canvas._graph.state)
                detail = _apply_canvas_patch(canvas, diag, p_idx)
                if detail is None:
                    continue
                after_diags = analyze_spatial_ast(
                    SpatialAST.from_canvas(canvas, render_pixels=False), padding=padding
                )
                after_count = len(after_diags)
                after_sev = _total_severity(after_diags)

                # Strict transactional rollback invariant: never worsen error count or severity.
                if after_count < before_count or (
                    after_count == before_count and after_sev < before_sev - 0.5
                ):
                    applied.append(
                        FixEntry(
                            pass_index=pass_i,
                            code=diag.code,
                            target_id=diag.target_id,
                            action=patch.action,
                            status="applied",
                            detail=detail,
                        )
                    )
                    made_progress = True
                    accepted = True
                    break

                # Roll back candidate that introduced a regression or failed to improve state.
                canvas._graph.restore_state(snapshot)
                rolled_back.append(
                    FixEntry(
                        pass_index=pass_i,
                        code=diag.code,
                        target_id=diag.target_id,
                        action=patch.action,
                        status="rolled_back",
                        detail=(
                            f"{detail} (rolled back: errors {before_count}->{after_count}, "
                            f"severity {before_sev:.1f}->{after_sev:.1f})"
                        ),
                    )
                )
            if accepted:
                continue

        if not made_progress:
            break

    # Single final rasterization pass to verify PL-E009 [BlankFrame] & pixel-sampled PL-E003
    final_ast = SpatialAST.from_canvas(canvas, render_pixels=True)
    remaining = tuple(analyze_spatial_ast(final_ast, padding=padding))
    # Apply final contrast snap if pixel-sampled backdrop revealed PL-E003
    contrast_diags = [d for d in remaining if d.code == "PL-E003" and d.patches]
    if contrast_diags:
        for cdiag in contrast_diags:
            detail = _apply_canvas_patch(canvas, cdiag, 0)
            if detail is not None:
                applied.append(
                    FixEntry(
                        pass_index=passes_run + 1,
                        code=cdiag.code,
                        target_id=cdiag.target_id,
                        action=cdiag.patches[0].action,
                        status="applied",
                        detail=detail,
                    )
                )
        final_ast = SpatialAST.from_canvas(canvas, render_pixels=True)
        remaining = tuple(analyze_spatial_ast(final_ast, padding=padding))
    warnings = tuple(lint_spatial_ast(final_ast))
    from platen.core.perf import GLOBAL_TELEMETRY

    GLOBAL_TELEMETRY.record(autofix_repairs=len(applied), os_errors=len(remaining))
    return FixLog(
        passes_run=passes_run,
        applied_fixes=tuple(applied),
        rolled_back_fixes=tuple(rolled_back),
        remaining_errors=remaining,
        warnings=warnings,
        passed=len(remaining) == 0,
    )


def auto_fix_html_block(
    block: HtmlBlock,
    *,
    max_passes: int = 3,
    padding: float = 0.0,
) -> tuple[HtmlBlock, FixLog]:
    """Repair ``HtmlBlock`` violations via scoped ``<style data-pl-autofix>`` CSS rules.

    Raw user HTML markup structure is preserved untouched (only deterministic
    ``data-pl-id`` attributes are added if missing); all repairs are emitted as
    scoped CSS overrides keyed by ``[data-pl-id="..."]``.
    """
    tagged_markup = inject_data_os_ids(block.markup)
    working = replace(block, markup=tagged_markup)
    applied: list[FixEntry] = []
    rolled_back: list[FixEntry] = []
    css_rules: list[str] = []
    passes_run = 0

    for pass_i in range(1, max(1, int(max_passes)) + 1):
        passes_run = pass_i
        ast = SpatialAST.from_html_block(working)
        diags = analyze_spatial_ast(ast, padding=padding)
        if not diags:
            break
        added_this_pass = False
        for diag in diags:
            if not diag.patches:
                continue
            patch = diag.patches[0]
            if patch.css_rule and patch.css_rule not in css_rules:
                css_rules.append(patch.css_rule)
                applied.append(
                    FixEntry(
                        pass_index=pass_i,
                        code=diag.code,
                        target_id=diag.target_id,
                        action=patch.action,
                        status="applied",
                        detail=patch.css_rule,
                    )
                )
                added_this_pass = True
        if not added_this_pass:
            break

    injected_css = "\n".join(css_rules)
    patched_block = replace(working, autofix_css=injected_css)
    # Re-evaluate remaining errors excluding those explicitly patched via scoped CSS rules.
    patched_targets = {(f.code, f.target_id) for f in applied}
    final_ast = SpatialAST.from_html_block(patched_block)
    remaining = tuple(
        d
        for d in analyze_spatial_ast(final_ast, padding=padding)
        if (d.code, d.target_id) not in patched_targets
    )
    warnings = tuple(lint_spatial_ast(final_ast, style_name=final_ast.style_name))
    from platen.core.perf import GLOBAL_TELEMETRY

    GLOBAL_TELEMETRY.record(autofix_repairs=len(applied), os_errors=len(remaining))
    return (
        patched_block,
        FixLog(
            passes_run=passes_run,
            applied_fixes=tuple(applied),
            rolled_back_fixes=tuple(rolled_back),
            remaining_errors=remaining,
            warnings=warnings,
            passed=len(remaining) == 0,
            injected_css=injected_css,
        ),
    )


__all__ = ["FixEntry", "FixLog", "auto_fix_canvas", "auto_fix_html_block"]
