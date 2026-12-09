"""Golden Recipe 01: 1920x1080 product launch hero banner built with ``openstudio.Canvas``."""

from __future__ import annotations

from pathlib import Path

from openstudio import Anchor, BlendMode, Canvas, DropShadow, FontStyle


def build_launch_banner(output_path: str | Path = "workspace/01_launch_banner.png") -> Path:
    """Create, verify, and export a 1920x1080 hero launch banner using declarative anchoring.

    Parameters
    ----------
    output_path : str or Path, default="workspace/01_launch_banner.png"
        Destination PNG file path.

    Returns
    -------
    Path
        Resolved path to the rendered lossless PNG banner.
    """
    canvas = Canvas(width=1920, height=1080, background="#0B1120", id="launch_banner")

    with canvas.transaction(
        label="compose_launch_banner",
        validate_bounds=True,
        forbid_text_overlap=True,
    ):
        card = canvas.add_shape(
            "rect",
            width=1680,
            height=860,
            fill="#1E293B",
            stroke="#334155",
            stroke_width=2.0,
            corner_radius=32.0,
            shadow=DropShadow(offset_x=0.0, offset_y=20.0, blur_radius=32.0, opacity=0.45),
            id="hero_card",
        )
        canvas.align_to(card.id, target="canvas", anchor=Anchor.CENTER)

        glow = canvas.add_shape(
            "ellipse",
            width=520,
            height=520,
            fill="#38BDF8",
            opacity=0.18,
            blend_mode=BlendMode.SCREEN,
            id="accent_glow",
        )
        canvas.align_to(glow.id, target=card.id, anchor=Anchor.TOP_RIGHT, margin=48.0)

        eyebrow = canvas.add_text(
            "OPENSTUDIO 1.0  |  HEADLESS AI CREATIVE SUITE",
            font_family="mono",
            font_style=FontStyle.BOLD,
            font_size=22,
            color="#38BDF8",
            id="eyebrow",
        )
        canvas.align_to(eyebrow.id, target=card.id, anchor=Anchor.TOP_LEFT, margin=96.0)

        headline = canvas.add_text(
            "Code-First Design & Document Engineering for AI Agents",
            font_family="sans",
            font_style=FontStyle.BOLD,
            font_size=68,
            color="#F8FAFC",
            max_width=1160.0,
            line_height=1.18,
            id="headline",
        )
        canvas.place_below(headline.id, eyebrow.id, gap=28.0, align="left")

        subtitle = canvas.add_text(
            "Deterministic 2D compositing, compiler-style spatial assertions, "
            "WCAG contrast checks, and zero-copy vector PDF export.",
            font_family="sans",
            font_size=30,
            color="#CBD5E1",
            max_width=1080.0,
            line_height=1.4,
            id="subtitle",
        )
        canvas.place_below(subtitle.id, headline.id, gap=28.0, align="left")

        cta_pill = canvas.add_shape(
            "rect",
            width=360,
            height=74,
            fill="#0369A1",
            corner_radius=16.0,
            id="cta_pill",
        )
        canvas.place_below(cta_pill.id, subtitle.id, gap=52.0, align="left")

        cta_text = canvas.add_text(
            "pip install openstudio",
            font_family="mono",
            font_style=FontStyle.BOLD,
            font_size=24,
            color="#FFFFFF",
            id="cta_text",
        )
        canvas.align_to(cta_text.id, target=cta_pill.id, anchor=Anchor.CENTER)

        metric_badge = canvas.add_shape(
            "rect",
            width=420,
            height=74,
            fill="#0F172A",
            stroke="#334155",
            stroke_width=2.0,
            corner_radius=16.0,
            id="metric_badge",
        )
        canvas.place_right_of(metric_badge.id, cta_pill.id, gap=24.0, align="center")

        metric_text = canvas.add_text(
            "1080p < 150ms  |  Zero GUI",
            font_family="mono",
            font_size=22,
            color="#E2E8F0",
            id="metric_text",
        )
        canvas.align_to(metric_text.id, target=metric_badge.id, anchor=Anchor.CENTER)

    canvas.assert_within_bounds(padding=40.0)
    canvas.assert_no_overlaps(only_text=True)
    for text_id in ("eyebrow", "headline", "subtitle", "cta_text", "metric_text"):
        canvas.assert_contrast(text_id, min_ratio=4.5)

    return canvas.export_png(output_path)


if __name__ == "__main__":
    out = build_launch_banner()
    print(f"Rendered launch banner -> {out}")
