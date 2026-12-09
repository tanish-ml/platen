"""Golden Recipe 06: Algorithmic Vector Logo & Pure-Math Geometric Poster (PNG + SVG)."""

from __future__ import annotations

from pathlib import Path

from openstudio import (
    Anchor,
    Canvas,
    ConicGradient,
    FontStyle,
    PatternFill,
    Rect,
    VectorPath,
)


def main() -> None:
    """Render a pure-math vector poster and export lossless PNG + scalable SVG."""
    out_dir = Path("workspace")
    out_dir.mkdir(parents=True, exist_ok=True)

    canvas = Canvas(
        width=1200,
        height=900,
        background=PatternFill(kind="grid", fg_color="#1E293B", bg_color="#090E1A", scale=32.0),
        id="math_vector_poster",
    )

    with canvas.transaction(label="build_math_poster", validate_bounds=False):
        # 1. Background Voronoi stained-glass mosaic panel
        canvas.add_voronoi(
            20,
            palette=["#0F172A", "#172554", "#1E1B4B", "#1E293B"],
            bounds=Rect(60, 60, 1080, 780),
            seed=24,
            stroke="#334155",
            stroke_width=1.5,
            opacity=0.85,
            id="mosaic",
        )

        # 2. VectorPath boolean subtraction: conic-gradient geometric crescent emblem
        outer_ring = VectorPath.circle(600.0, 340.0, 145.0)
        inner_cut = VectorPath.circle(650.0, 315.0, 110.0)
        emblem = outer_ring.subtract(inner_cut)
        canvas.add_vector_path(
            emblem,
            closed=True,
            fill=ConicGradient(
                colors=("#38BDF8", "#818CF8", "#C084FC", "#22C55E", "#38BDF8"),
                center=(0.5, 0.5),
                start_angle=45.0,
            ),
            stroke="#F8FAFC",
            stroke_width=2.0,
            id="conic_emblem",
        )

        # 3. Pure-math parametric Lissajous knot centered in the emblem
        canvas.add_parametric_curve(
            "sin(3*t + pi/4)",
            "sin(4*t)",
            samples=420,
            scale=125.0,
            center=(600.0, 340.0),
            stroke="#38BDF8",
            stroke_width=2.5,
            id="lissajous_knot",
        )

        # 4. Polar 7-petal rose curve on the left flank
        canvas.add_polar_curve(
            "cos(7*theta)",
            samples=360,
            scale=110.0,
            center=(240.0, 340.0),
            stroke="#C084FC",
            stroke_width=2.0,
            id="polar_rose",
        )

        # 5. L-system fractal botanical structure on the right flank
        canvas.add_lsystem(
            "F",
            {"F": "F[+F]F[-F]F"},
            iterations=3,
            angle_deg=24.0,
            step=10.0,
            start=(960.0, 560.0),
            initial_angle_deg=-90.0,
            stroke="#22C55E",
            stroke_width=2.0,
            id="fractal_tree",
        )

        # 6. Text-on-path curving gracefully across the top arc
        title_arc = VectorPath().move_to(140.0, 195.0).quad_to(600.0, 40.0, 1060.0, 195.0)
        canvas.add_text_on_path(
            "OPENSTUDIO MATHEMATICAL VECTOR ENGINE",
            title_arc,
            font_style=FontStyle.BOLD,
            font_size=26,
            color="#F8FAFC",
            start_offset=32.0,
            letter_spacing=1.5,
            id="curved_header",
        )

        # 7. Crisp footer caption
        footer = canvas.add_text(
            "Parametric Curves  |  Boolean VectorPath  |  L-Systems  |  Voronoi  |  SVG + PNG",
            font_family="mono",
            font_style=FontStyle.BOLD,
            font_size=18,
            color="#CBD5E1",
            id="footer_caption",
        )
        canvas.align_to(footer.id, target="canvas", anchor=Anchor.BOTTOM_CENTER, margin=72.0)

    png_path = canvas.export_png(out_dir / "06_math_vector_illustration.png")
    svg_path = canvas.export_svg(out_dir / "06_math_vector_illustration.svg")
    print(f"Exported {png_path.name} and {svg_path.name}")


if __name__ == "__main__":
    main()
