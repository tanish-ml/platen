"""Golden Recipe 03: 16:9 presentation deck with zero-copy in-memory ``Canvas`` embeds."""

from __future__ import annotations

from pathlib import Path

from openstudio import Anchor, BrandTheme, Canvas, CanvasEmbed, Document, FontStyle, Paragraph


def _create_kpi_chart() -> Canvas:
    """Build an in-memory bar chart Canvas using BrandTheme, GroupLayer, and fit_text_to_box."""
    theme = BrandTheme.resolve("midnight_pro")
    chart = Canvas(width=960, height=440, theme=theme, id="deck_kpi_chart")
    with chart.transaction("draw_kpi_chart", validate_bounds=True, forbid_text_overlap=True):
        title = chart.add_text(
            "Render Latency vs. SLA Budget (ms)",
            font_style=FontStyle.BOLD,
            font_size=40,
            color=theme.text_primary,
            id="kpi_title",
        )
        chart.fit_text_to_box(title.id, max_width=880.0, max_height=48.0, min_size=18, max_size=34)
        chart.align_to(title.id, anchor=Anchor.TOP_LEFT, margin=36.0)

        bars = [
            ("bar_canvas", "Canvas 1080p", 120, theme.primary),
            ("bar_doc", "Doc 2-Page", 190, theme.accent),
            ("bar_ipc", "IPC Frame", 60, "#A855F7"),
        ]
        prev_id: str | None = None
        grouped_ids: list[str] = []
        for bar_id, label_text, bar_h, color in bars:
            bar = chart.add_shape(
                "rect",
                width=220,
                height=float(bar_h),
                fill=color,
                corner_radius=10.0,
                id=bar_id,
            )
            if prev_id is None:
                chart.align_to(bar.id, anchor=Anchor.BOTTOM_LEFT, margin=64.0)
            else:
                chart.place_right_of(bar.id, prev_id, gap=48.0, align="bottom")
            lbl = chart.add_text(
                label_text,
                font_family="mono",
                font_size=18,
                color=theme.text_secondary,
                id=f"{bar_id}_lbl",
            )
            chart.place_below(lbl.id, bar.id, gap=12.0, align="center")
            grouped_ids.extend([bar.id, lbl.id])
            prev_id = bar.id

        chart.group_layers(grouped_ids, id="kpi_bars_group")

    chart.assert_within_bounds(padding=16.0)
    chart.assert_contrast("kpi_title", min_ratio=4.5)
    return chart


def build_cross_app_deck(
    pdf_path: str | Path = "workspace/03_cross_app_deck.pdf",
    slides_dir: str | Path = "workspace/03_cross_app_deck_slides",
) -> tuple[Path, list[Path]]:
    """Build and export a 2-slide 16:9 deck embedding a live ``Canvas`` in memory.

    Parameters
    ----------
    pdf_path : str or Path, default="workspace/03_cross_app_deck.pdf"
        Destination path for the vector PDF deck.
    slides_dir : str or Path, default="workspace/03_cross_app_deck_slides"
        Destination directory for rasterized slide PNG previews.

    Returns
    -------
    tuple[Path, list[Path]]
        ``(written_pdf_path, written_slide_png_paths)``.
    """
    chart = _create_kpi_chart()
    deck = Document(size="16:9", margins=44.0, title="OpenStudio Cross-App Deck", id="cross_deck")

    with deck.transaction("compose_deck", validate_layout=True):
        deck.add_heading("OpenStudio: Zero-Copy Cross-App Architecture", level=1)
        deck.add_divider()
        deck.add_grid(
            blocks=[
                Paragraph(
                    "Canvas and Document share a unified geometry, typography, and transaction "
                    "core. Live Canvas scenes stream directly into vector PDF pages via in-memory "
                    "RGBA buffers with zero temporary disk I/O.",
                    font_size=13.0,
                    line_height=1.5,
                ),
                CanvasEmbed(
                    canvas=chart,
                    width=480.0,
                    caption="Figure 1: Live In-Memory Canvas Embedded Directly into Slide 1",
                    align="center",
                ),
            ],
            columns=[1.0, 1.35],
            gap=24.0,
        )

        deck.add_page(background="#F8FAFC")
        deck.add_heading("Slide 2: Deterministic Agent Control Loop", level=1)
        deck.add_bullet_list(
            [
                "Step 1: Inspect structured JSON state via inspect_state() and API schemas.",
                "Step 2: Apply declarative layout mutations inside atomic transactions.",
                "Step 3: Enforce SpatialBoundsError, LayerOverlapError, "
                "ContrastError, and LayoutOverflowError.",
                "Step 4: Inspect rasterized PNG previews for visual polish.",
            ],
            font_size=13.0,
            item_gap=10.0,
        )

    deck.verify_layout()
    written_pdf = deck.export_pdf(pdf_path)
    deck.export_docx(Path(pdf_path).with_suffix(".docx"))
    written_pngs = deck.export_pages_png(slides_dir, prefix="slide", dpi=144)
    return written_pdf, written_pngs


if __name__ == "__main__":
    pdf_out, slide_outs = build_cross_app_deck()
    print(f"Exported cross-app deck -> {pdf_out} ({len(slide_outs)} slides)")
