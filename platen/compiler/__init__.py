"""Spatial Compiler 2.0: Unified Spatial AST, exact-delta diagnostics, and auto-healing."""

from __future__ import annotations

from platen.compiler.ast import SpatialAST, SpatialNode, inject_data_os_ids
from platen.compiler.autofix import FixEntry, FixLog, auto_fix_canvas, auto_fix_html_block
from platen.compiler.diagnostics import (
    RepairPatch,
    SpatialDiagnostic,
    analyze_spatial_ast,
    suggest_wcag_color,
)
from platen.compiler.lint import ACCENT_OPTOUT_STYLES, AestheticWarning, lint_spatial_ast

__all__ = [
    "ACCENT_OPTOUT_STYLES",
    "AestheticWarning",
    "FixEntry",
    "FixLog",
    "RepairPatch",
    "SpatialAST",
    "SpatialDiagnostic",
    "SpatialNode",
    "analyze_spatial_ast",
    "auto_fix_canvas",
    "auto_fix_html_block",
    "inject_data_os_ids",
    "lint_spatial_ast",
    "suggest_wcag_color",
]
