"""Cross-app integration tests proving zero-copy ``Canvas`` embedding inside ``Document``."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from openstudio import (
    Anchor,
    Canvas,
    CanvasEmbed,
    Document,
    FontStyle,
    LayoutOverflowError,
    Paragraph,
    Session,
)
from openstudio.core.ipc import LocalWebSocketHub


def _build_chart_canvas(session: Session | None = None) -> Canvas:
    """Build a vivid in-memory KPI chart Canvas for zero-copy embedding."""
    chart = Canvas(width=800, height=320, background="#0F172A", id="kpi_chart", session=session)
    with chart.transaction("draw_chart", validate_bounds=True, forbid_text_overlap=True):
        title = chart.add_text(
            "Quarterly Throughput",
            font_style=FontStyle.BOLD,
            font_size=28,
            color="#F8FAFC",
            id="chart_title",
        )
        chart.align_to(title.id, anchor=Anchor.TOP_LEFT, margin=28.0)

        bar1 = chart.add_shape("rect", width=180, height=140, fill="#38BDF8", corner_radius=8.0)
        chart.place_below(bar1.id, title.id, gap=24.0, align="left")

        bar2 = chart.add_shape("rect", width=180, height=190, fill="#22C55E", corner_radius=8.0)
        chart.place_right_of(bar2.id, bar1.id, gap=24.0, align="bottom")
    return chart


def test_zero_copy_canvas_embed_in_document_without_temp_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify CanvasEmbed renders directly from memory without calling export_png or disk I/O."""
    chart = _build_chart_canvas()

    def _forbid_disk_export(*_args: object, **_kwargs: object) -> Path:
        raise AssertionError("Canvas.export_png must NOT be called for zero-copy CanvasEmbed!")

    monkeypatch.setattr(Canvas, "export_png", _forbid_disk_export)

    doc = Document(size="16:9", margins=36.0, title="Cross-App Deck", id="cross_deck")
    with doc.transaction("slide_with_embed"):
        doc.add_heading("Cross-App Zero-Copy Architecture", level=1)
        doc.add_grid(
            blocks=[
                Paragraph(
                    "The chart on the right is a live openstudio.Canvas composited directly "
                    "into the vector PDF stream via in-memory RGBA buffers.",
                    font_size=12.0,
                ),
                CanvasEmbed(
                    canvas=chart,
                    width=420.0,
                    caption="Figure 1: Live Embedded Canvas",
                    align="center",
                ),
            ],
            columns=[1.0, 1.3],
            gap=20.0,
        )

    pdf_bytes = doc.render_pdf_bytes()
    assert pdf_bytes.startswith(b"%PDF-")

    arrays = doc.render_pages_arrays(dpi=120)
    assert len(arrays) == 1
    page_arr = arrays[0]
    # Confirm dark slate / cyan / green pixels from the embedded Canvas appear on the page.
    dark_navy_pixels = np.sum(
        (page_arr[:, :, 0] < 30) & (page_arr[:, :, 1] < 40) & (page_arr[:, :, 2] > 25)
    )
    assert dark_navy_pixels > 1000
    # Confirm nothing was written into tmp_path.
    assert list(tmp_path.iterdir()) == []


def test_canvas_embed_overflow_rollback_with_live_session() -> None:
    """Verify rollback with live Session-bound CanvasEmbed succeeds cleanly."""
    with LocalWebSocketHub(port=0) as hub:
        with Session(port=hub.bound_port, enable_ipc=True) as session:
            chart = _build_chart_canvas(session=session)
            doc = Document(size="16:9", margins=48.0, id="deck_ipc", session=session)
            with doc.transaction("valid_slide"):
                doc.add_heading("Executive KPI Slide", level=1)
                doc.add_canvas_embed(chart, width=480.0, caption="Live KPI Chart")

            assert doc.version == 1

            # Attempt an oversized embed that overflows the 16:9 printable height.
            with pytest.raises(LayoutOverflowError), doc.transaction("oversized_embed"):
                doc.add_canvas_embed(chart, width=800.0, height=600.0, id="too_tall")

            assert doc.version == 1
            assert len(doc.pages[0].blocks) == 2
            assert session.flush_ipc(timeout=2.0)

        events = hub.recent_events()
        assert any(
            e.artifact_id == "deck_ipc" and e.event_type == "state_committed" for e in events
        )
        assert any(
            e.artifact_id == "deck_ipc" and e.event_type == "transaction_rolled_back"
            for e in events
        )
