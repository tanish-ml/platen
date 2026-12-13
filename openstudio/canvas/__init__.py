"""Headless 2D raster/vector layer compositor (``openstudio.canvas``)."""

from __future__ import annotations

from openstudio.canvas.adjustments import (
    AdjustmentSpec,
    CurvesAdjustment,
    GradientMapAdjustment,
    HSLAdjustment,
    LevelsAdjustment,
)
from openstudio.canvas.browser_pool import (
    CHROMIUM_DETERMINISTIC_FLAGS,
    GLOBAL_BROWSER_POOL,
    BrowserPool,
    BrowserSandboxPolicy,
)
from openstudio.canvas.creative import MeshGradient, SurfaceShader, jitter_polyline
from openstudio.canvas.effects import (
    BlendMode,
    ColorAdjustment,
    ConicGradient,
    DropShadow,
    FillSpec,
    InnerShadow,
    LayerFilter,
    LayerStyle,
    LinearGradient,
    OuterGlow,
    PatternFill,
    RadialGradient,
    StrokeOutline,
)
from openstudio.canvas.heuristics import LayoutHeuristicsReport, evaluate_layout_heuristics
from openstudio.canvas.html_block import TAILWIND_LITE_CSS, HtmlBlock, audit_dom_nodes
from openstudio.canvas.latex_block import LatexBlock, validate_latex_source
from openstudio.canvas.layers import (
    AdjustmentLayer,
    ArrowHead,
    GroupLayer,
    ImageLayer,
    Layer,
    PathLayer,
    RichTextLayer,
    ShapeLayer,
    TextLayer,
    TextOnPathLayer,
    TextSpan,
)
from openstudio.canvas.layout_containers import FlexContainer
from openstudio.canvas.math_art import SafeMathExpr
from openstudio.canvas.project import Canvas
from openstudio.canvas.reformat import ASPECT_PRESETS, reformat
from openstudio.canvas.renderer import CanvasRenderer
from openstudio.canvas.smart_design import SmartPalette
from openstudio.canvas.vector import VectorPath

__all__ = [
    "ASPECT_PRESETS",
    "AdjustmentLayer",
    "AdjustmentSpec",
    "ArrowHead",
    "BlendMode",
    "BrowserPool",
    "BrowserSandboxPolicy",
    "CHROMIUM_DETERMINISTIC_FLAGS",
    "Canvas",
    "CanvasRenderer",
    "ColorAdjustment",
    "ConicGradient",
    "CurvesAdjustment",
    "DropShadow",
    "FillSpec",
    "FlexContainer",
    "GLOBAL_BROWSER_POOL",
    "GradientMapAdjustment",
    "GroupLayer",
    "HSLAdjustment",
    "HtmlBlock",
    "ImageLayer",
    "InnerShadow",
    "LatexBlock",
    "Layer",
    "LayerFilter",
    "LayerStyle",
    "LayoutHeuristicsReport",
    "LevelsAdjustment",
    "LinearGradient",
    "MeshGradient",
    "OuterGlow",
    "PathLayer",
    "PatternFill",
    "RadialGradient",
    "RichTextLayer",
    "SafeMathExpr",
    "ShapeLayer",
    "SmartPalette",
    "StrokeOutline",
    "SurfaceShader",
    "TAILWIND_LITE_CSS",
    "TextLayer",
    "TextOnPathLayer",
    "TextSpan",
    "VectorPath",
    "audit_dom_nodes",
    "evaluate_layout_heuristics",
    "jitter_polyline",
    "reformat",
    "validate_latex_source",
]
