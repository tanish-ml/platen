"""Tests for Phase 24: VectorPath, boolean ops, conic/pattern fills, text-on-path, and math art."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from openstudio import (
    Canvas,
    ConicGradient,
    FontStyle,
    PatternFill,
    Rect,
    SafeMathExpr,
    VectorPath,
)


def test_vector_path_fluent_svg_and_splines() -> None:
    """Verify fluent VectorPath commands, arcs, smooth splines, and SVG serialization."""
    vp = (
        VectorPath()
        .move_to(20, 20)
        .line_to(120, 20)
        .quad_to(160, 60, 120, 100)
        .cubic_to(90, 130, 50, 130, 20, 100)
        .close()
    )
    svg_d = vp.to_svg_d()
    assert svg_d.startswith("M 20.00 20.00")
    assert "Q 160.00 60.00 120.00 100.00" in svg_d
    assert "C 90.00 130.00 50.00 130.00 20.00 100.00" in svg_d
    assert svg_d.endswith("Z")
    assert vp.area() > 5000.0

    spline = VectorPath().smooth_spline([(10, 80), (60, 20), (120, 90), (180, 30)])
    pts = spline.sample_points()
    assert len(pts) > 30

    arc = VectorPath().move_to(50, 100).arc_to(50, 50, 150, 100)
    assert len(arc.sample_points()) > 10


def test_vector_path_boolean_operations_and_offset() -> None:
    """Verify 2D polygon union, subtract, intersect, xor, and offset expansion/inset."""
    a = VectorPath.rect(40, 40, 120, 120)
    b = VectorPath.rect(100, 40, 120, 120)

    u = a.union(b)
    inter = a.intersect(b)
    sub = a.subtract(b)
    xored = a.xor(b)
    grown = a.offset(12.0)
    shrunk = a.offset(-12.0)

    assert u.area() > a.area()
    assert 0.0 < inter.area() < a.area()
    assert 0.0 < sub.area() < a.area()
    assert xored.area() > 0.0
    assert grown.area() > a.area() > shrunk.area() > 0.0


def test_conic_gradient_and_pattern_fill_render_and_svg(tmp_path: Path) -> None:
    """Verify ConicGradient and PatternFill render cleanly in both PNG and SVG."""
    canvas = Canvas(
        width=400,
        height=300,
        background=PatternFill(kind="grid", fg_color="#1E293B", bg_color="#0F172A", scale=20.0),
    )
    with canvas.transaction(label="fills"):
        canvas.add_shape(
            "circle",
            x=40,
            y=40,
            width=140,
            height=140,
            fill=ConicGradient(colors=("#38BDF8", "#A855F7", "#22C55E", "#38BDF8")),
            id="wheel",
        )
        canvas.add_shape(
            "rect",
            x=210,
            y=60,
            width=150,
            height=120,
            corner_radius=12.0,
            fill=PatternFill(kind="dots", fg_color="#38BDF8", bg_color="#1E293B", scale=14.0),
            id="dotted_card",
        )

    arr = canvas.render_array()
    assert arr.shape == (300, 400, 4)
    assert float(arr[:, :, :3].std()) > 10.0

    svg_path = canvas.export_svg(tmp_path / "fills.svg")
    svg_text = svg_path.read_text(encoding="utf-8")
    assert "<pattern " in svg_text
    assert 'id="wheel"' in svg_text


def test_text_on_path_png_and_svg(tmp_path: Path) -> None:
    """Verify TextOnPathLayer renders visible glyphs in PNG and emits SVG <textPath>."""
    canvas = Canvas(width=500, height=300, background="#0F172A")
    arc = VectorPath().move_to(50, 220).quad_to(250, 40, 450, 220)
    with canvas.transaction(label="text_on_path"):
        canvas.add_text_on_path(
            "OPENSTUDIO VECTOR",
            arc,
            font_style=FontStyle.BOLD,
            font_size=26,
            color="#38BDF8",
            start_offset=20.0,
            id="curved_title",
        )

    arr = canvas.render_array()
    # Non-background bright pixels must exist from rendered glyphs.
    bright = np.sum(arr[:, :, 2] > 180)
    assert int(bright) > 200

    svg_path = canvas.export_svg(tmp_path / "curved.svg")
    svg_text = svg_path.read_text(encoding="utf-8")
    assert "<textPath " in svg_text
    assert "OPENSTUDIO VECTOR" in svg_text


def test_safe_math_expr_security_and_evaluation() -> None:
    """Verify SafeMathExpr evaluates valid formulas and blocks unsafe AST constructs."""
    expr = SafeMathExpr("sin(3*t) + 0.5*cos(2*t)")
    val = expr.evaluate(t=math.pi / 6.0)
    assert abs(val - (math.sin(math.pi / 2.0) + 0.5 * math.cos(math.pi / 3.0))) < 1e-6

    arr = expr.evaluate_array(t=np.linspace(0.0, 2.0 * math.pi, 32))
    assert arr.shape == (32,)

    for dangerous in [
        "__import__('os').system('echo hi')",
        "open('secret.txt').read()",
        "(lambda x: x)(1)",
        "x.__class__",
    ]:
        with pytest.raises(ValueError):
            SafeMathExpr(dangerous)


def test_pure_math_procedural_drawing_builders(tmp_path: Path) -> None:
    """Verify parametric, polar, implicit contour, L-system, and Voronoi Canvas builders."""
    canvas = Canvas(width=800, height=600, background="#0B1120")
    with canvas.transaction(label="math_art", validate_bounds=False):
        vor_cells = canvas.add_voronoi(
            12,
            palette=["#0F172A", "#1E293B", "#172554"],
            bounds=Rect(0, 0, 800, 600),
            seed=7,
            stroke="#334155",
            stroke_width=1.5,
            id="bg_voronoi",
        )
        assert len(vor_cells) == 12

        param = canvas.add_parametric_curve(
            "sin(3*t)",
            "sin(4*t)",
            samples=240,
            scale=120.0,
            center=(200.0, 180.0),
            stroke="#38BDF8",
            stroke_width=2.5,
            id="lissajous",
        )
        assert param.vector_path is not None

        polar = canvas.add_polar_curve(
            "cos(5*theta)",
            samples=240,
            scale=110.0,
            center=(600.0, 180.0),
            stroke="#A855F7",
            stroke_width=2.5,
            id="rose",
        )
        assert polar.vector_path is not None

        contours = canvas.add_implicit_contour(
            "x**2 + y**2 - 1.0",
            x_bounds=(-1.5, 1.5),
            y_bounds=(-1.5, 1.5),
            resolution=48,
            levels=[0.0, 0.5],
            bounds=Rect(60, 340, 220, 220),
            stroke="#22C55E",
            id="circle_contour",
        )
        assert len(contours) == 2

        branches = canvas.add_lsystem(
            "F",
            {"F": "F[+F]F[-F]F"},
            iterations=2,
            angle_deg=25.0,
            step=14.0,
            start=(580.0, 560.0),
            stroke="#F59E0B",
            id="tree",
        )
        assert len(branches) >= 1

    png_path = canvas.export_png(tmp_path / "math_art.png")
    svg_path = canvas.export_svg(tmp_path / "math_art.svg")
    assert png_path.exists() and png_path.stat().st_size > 2000
    assert svg_path.exists() and "<path " in svg_path.read_text(encoding="utf-8")
