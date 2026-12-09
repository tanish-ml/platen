"""Golden Recipe 05: Full Phase 15-18 Showcase (FlexContainer, RichText, DOCX, Audio MP4)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from openstudio import (
    Anchor,
    AnimatedChartClip,
    AnimatedCounterClip,
    ArrowHead,
    AudioClip,
    BrandTheme,
    Canvas,
    Caption,
    Document,
    FontStyle,
    TextSpan,
    Timeline,
)


def build_studio_showcase(
    output_dir: str | Path = "workspace/05_studio_showcase",
) -> dict[str, Path]:
    """Run the end-to-end Phase 15-18 production showcase across Canvas, Document, and Timeline.

    Parameters
    ----------
    output_dir : str or Path, default="workspace/05_studio_showcase"
        Directory where all generated showcase artifacts are written.

    Returns
    -------
    dict[str, Path]
        Mapping of artifact keys (``"banner_png"``, ``"banner_svg"``, ``"report_pdf"``,
        ``"report_docx"``, ``"video_mp4"``) to resolved output paths.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    # 1. Canvas: FlexContainer + RichTextLayer + PathLayer + Palette Extraction
    theme = BrandTheme.resolve("midnight_pro")
    swatch = Image.new("RGBA", (120, 40), (15, 23, 42, 255))
    swatch.paste(Image.new("RGBA", (40, 40), (56, 189, 248, 255)), (40, 0))
    swatch.paste(Image.new("RGBA", (40, 40), (34, 197, 94, 255)), (80, 0))

    canvas = Canvas(width=960, height=540, theme=theme, id="showcase_canvas")
    with canvas.transaction("compose_showcase", validate_bounds=True):
        pic = canvas.add_image(swatch, x=48.0, y=420.0, width=180.0, height=60.0, id="brand_swatch")
        palette = canvas.extract_image_palette(pic.id, num_colors=3)
        accent = palette[1] if len(palette) > 1 else theme.primary

        rich = canvas.add_rich_text(
            [
                TextSpan("OpenStudio "),
                TextSpan("Production ", color=accent, font_style=FontStyle.BOLD),
                TextSpan("Suite", color="#0F172A", highlight_bg="#FACC15", underline=True),
            ],
            x=48.0,
            y=48.0,
            font_size=44,
            color=theme.text_primary,
            max_width=860.0,
            id="showcase_headline",
        )
        assert rich.width > 100.0

        flex = canvas.add_flex_container(
            direction="row",
            x=48.0,
            y=160.0,
            width=864.0,
            gap=20.0,
            justify="space_between",
            id="kpi_flex",
        )
        for idx, (col, label) in enumerate(
            [("#38BDF8", "Canvas SVG"), ("#22C55E", "DOCX I/O"), ("#A855F7", "MP4 + Audio")]
        ):
            card = canvas.add_shape(
                "rect",
                width=260.0,
                height=110.0,
                fill=theme.surface,
                stroke=col,
                stroke_width=2.0,
                corner_radius=14.0,
                id=f"feature_card_{idx}",
            )
            flex.add(card.id)
            lbl = canvas.add_text(
                label,
                font_style=FontStyle.BOLD,
                font_size=24,
                color=theme.text_primary,
                id=f"l_{idx}",
            )
            canvas.align_to(lbl.id, target=card.id, anchor=Anchor.CENTER)

        canvas.add_path(
            bezier_segments=[((260.0, 450.0), (520.0, 340.0), (880.0, 440.0))],
            stroke=accent,
            stroke_width=4.0,
            dash_pattern=(12.0, 6.0),
            arrow=ArrowHead(kind="triangle", size=14.0, at_end=True),
            id="flow_arrow",
        )

    banner_png = canvas.export_png(out / "showcase_banner.png")
    banner_svg = canvas.export_svg(out / "showcase_banner.svg")

    # 2. Document: MetricStrip + Footnote + Hyperlink + Bidirectional .docx roundtrip
    tmpl = Document(size="A4", title="OpenStudio {{edition}} Report", id="showcase_tmpl")
    tmpl.set_footer("Page {page} of {total}")
    with tmpl.transaction("build_template"):
        tmpl.add_heading("OpenStudio {{edition}} Executive Summary", level=1)
        tmpl.add_metric_strip(
            [
                ("Test Suite", "134+ PASS", "+100%"),
                ("Self-Repair", "18 / 18", "+100%"),
                ("Engines", "3 Unified", "Zero-Copy"),
            ],
            id="exec_metrics",
        )
        tmpl.add_paragraph(
            "Explore the headless architecture at openstudio.dev.",
            link_url="https://openstudio.dev",
        )
        tmpl.add_table(
            headers=["Engine", "Key Capability"],
            rows=[
                ["Canvas", "FlexContainer, RichTextLayer, PathLayer, SVG"],
                ["Document", "Bidirectional DOCX, Auto-ToC, MetricStrip"],
                ["Timeline", "Choreography, Audio Muxing, Data Widgets, MP4"],
            ],
        )
        tmpl.add_footnote("1", "Generated headlessly with zero GUI automation.")

    seed_docx = tmpl.export_docx(out / "seed_template.docx")
    ingested = Document.from_docx(seed_docx)
    ingested.fill_slots({"edition": "2.0 Production"})
    report_pdf = ingested.export_pdf(out / "showcase_report.pdf")
    report_docx = ingested.export_docx(out / "showcase_report.docx")

    # 3. Timeline: Sequential append_clip + AnimatedCounter + AnimatedChart + Audio-Muxed MP4
    tl = Timeline(width=640, height=360, fps=15, theme=theme, id="showcase_video")
    with tl.transaction("sequence_showcase"):
        tr = tl.add_track("main")
        tr.append_clip(
            AnimatedCounterClip(0.0, 100.0, suffix="%", duration=1.0, label="Self-Repair Rate"),
            duration=1.0,
            id="counter_scene",
        )
        tr.append_clip(
            AnimatedChartClip(
                kind="bar",
                labels=["Canvas", "Document", "Timeline"],
                series={"Score": [98.0, 99.0, 100.0]},
                duration=1.0,
                title="Headless Engine Coverage",
            ),
            duration=1.0,
            id="chart_scene",
        )
        tl.add_captions(
            [
                Caption(0.05, 0.95, "100% Self-Repair Reliability", highlight_word="Self-Repair"),
                Caption(1.05, 1.95, "Three Headless Engines in Python", highlight_word="Python"),
            ],
            style="pill_dark",
        )
        tl.add_audio_clip(
            AudioClip.tone(
                freq_hz=261.63,
                duration=1.9,
                start=0.0,
                gain_db=-10.0,
                fade_in=0.1,
                fade_out=0.2,
                waveform="chord",
            )
        )

    video_mp4 = tl.export_mp4(out / "showcase_video.mp4", crf=24, preset="ultrafast")
    return {
        "banner_png": banner_png,
        "banner_svg": banner_svg,
        "report_pdf": report_pdf,
        "report_docx": report_docx,
        "video_mp4": video_mp4,
    }


if __name__ == "__main__":
    outputs = build_studio_showcase()
    for name, path in outputs.items():
        print(f"Exported {name} -> {path}")
