"""Automated LLM self-repair benchmark proving deterministic error recovery without a GUI."""

from __future__ import annotations

import pytest

from openstudio import (
    Anchor,
    Canvas,
    ContrastError,
    Document,
    LayerOverlapError,
    LayoutOverflowError,
    SpatialBoundsError,
)


def test_self_repair_canvas_boundary_clipping() -> None:
    """Prove an agent recovers from SpatialBoundsError using error details and align_to."""
    canvas = Canvas(800, 450, background="#0F172A", id="repair_bounds")

    with pytest.raises(SpatialBoundsError) as exc_info, canvas.transaction("naive_place"):
        canvas.add_shape("rect", x=720, y=40, width=200, height=100, fill="#38BDF8", id="card")

    err = exc_info.value
    assert err.code == "OS-E001"
    assert err.details["overflow_right"] == pytest.approx(120.0)
    assert canvas.version == 0
    assert len(canvas.layers) == 0  # Rolled back atomically

    # Automated repair pass using declarative align_to inside a fresh transaction.
    with canvas.transaction("repaired_place", validate_bounds=True):
        card = canvas.add_shape("rect", width=200, height=100, fill="#38BDF8", id="card")
        canvas.align_to(card.id, target="canvas", anchor=Anchor.TOP_RIGHT, margin=48.0)

    canvas.assert_within_bounds(padding=32.0)
    assert canvas.version == 1


def test_self_repair_overlapping_text_layers() -> None:
    """Prove an agent recovers from LayerOverlapError using place_below."""
    canvas = Canvas(900, 500, background="#FFFFFF", id="repair_overlap")

    with (
        pytest.raises(LayerOverlapError) as exc_info,
        canvas.transaction("naive_text", forbid_text_overlap=True),
    ):
        canvas.add_text("Quarterly Architecture Review", x=60, y=60, font_size=36, id="h1")
        canvas.add_text("Performance & Reliability Metrics", x=64, y=70, font_size=24, id="sub")

    assert exc_info.value.code == "OS-E002"
    assert exc_info.value.details["overlap_area"] > 0.0
    assert len(canvas.layers) == 0

    with canvas.transaction("repaired_text", forbid_text_overlap=True):
        canvas.add_text("Quarterly Architecture Review", x=60, y=60, font_size=36, id="h1")
        canvas.add_text("Performance & Reliability Metrics", font_size=24, id="sub")
        canvas.place_below("sub", "h1", gap=20.0, align="left")

    canvas.assert_no_overlaps(only_text=True)
    assert canvas.version == 1


def test_self_repair_wcag_contrast_failure() -> None:
    """Prove an agent recovers from ContrastError by applying details['recommended_color']."""
    canvas = Canvas(800, 300, background="#0F172A", id="repair_contrast")
    with canvas.transaction("initial_dark_text"):
        txt = canvas.add_text("Low Contrast Headline", font_size=40, color="#1E293B", id="title")
        canvas.align_to(txt.id, anchor=Anchor.CENTER)

    with pytest.raises(ContrastError) as exc_info:
        canvas.assert_contrast("title", min_ratio=4.5)

    recommended = exc_info.value.details["recommended_color"]
    assert recommended == "#FFFFFF"

    with canvas.transaction("repair_color"):
        canvas.update_layer("title", color=recommended)

    assert canvas.assert_contrast("title", min_ratio=4.5) >= 15.0


def test_self_repair_slide_vertical_overflow() -> None:
    """Prove an agent recovers from 16:9 LayoutOverflowError by splitting across slides."""
    deck = Document(size="16:9", margins=40.0, title="Self-Repair Deck", id="repair_deck")
    items = [f"Executive bullet item {i}: measurable outcome and milestone." for i in range(1, 22)]

    with pytest.raises(LayoutOverflowError) as exc_info, deck.transaction("packed_slide"):
        deck.add_heading("Overpacked Slide", level=1)
        deck.add_bullet_list(items, font_size=14.0, item_gap=10.0)

    assert exc_info.value.code == "OS-E101"
    assert exc_info.value.details["overflow_pt"] > 0.0
    assert deck.version == 0
    assert len(deck.pages[0].blocks) == 0  # Rolled back cleanly

    # Automated repair: split bullet list evenly across two 16:9 slides.
    midpoint = len(items) // 2
    with deck.transaction("split_two_slides", validate_layout=True):
        deck.add_heading("Executive Milestones (1/2)", level=1)
        deck.add_bullet_list(items[:midpoint], font_size=13.0, item_gap=8.0)
        deck.add_page()
        deck.add_heading("Executive Milestones (2/2)", level=1)
        deck.add_bullet_list(items[midpoint:], font_size=13.0, item_gap=8.0)

    deck.verify_layout()
    assert deck.version == 1
    assert len(deck.render_pages_images(dpi=96)) == 2
