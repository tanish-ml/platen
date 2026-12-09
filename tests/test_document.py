"""Unit, layout solver, pagination, rollback, and performance tests for ``openstudio.Document``."""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pytest

from openstudio import (
    BulletList,
    Divider,
    Document,
    InvalidTransactionError,
    LayoutOverflowError,
    PageSize,
    Paragraph,
    Spacer,
    Table,
)


def test_page_size_resolve_and_block_constructors() -> None:
    """Verify PageSize presets and ergonomic positional Block constructors."""
    assert PageSize.resolve("A4") == PageSize.A4
    assert PageSize.resolve("letter") == PageSize.LETTER
    assert PageSize.resolve("16:9") == PageSize.SLIDE_16_9
    with pytest.raises(ValueError, match="Unknown page size"):
        PageSize.resolve("B5")

    p = Paragraph("Hello world", font_size=10.5)
    assert p.text == "Hello world"
    assert p.id.startswith("block_")
    assert Divider().thickness == 1.0
    assert Spacer(12.0).height == 12.0
    assert BulletList(["One", "Two"]).items == ["One", "Two"]
    assert Table(headers=["A"], rows=[["1"]]).headers == ["A"]


def test_a4_report_with_all_blocks_and_auto_pagination(tmp_path: Path) -> None:
    """Verify A4 report with grids, tables, lists, dividers, and automatic pagination."""
    doc = Document(size="A4", margins=48.0, title="Q4 Engineering Report", id="q4_rep")
    assert doc.auto_paginate is True

    with doc.transaction("compose_report", validate_layout=True):
        doc.add_heading("Q4 Architecture Summary", level=1, id="h1")
        doc.add_paragraph(
            "Headless deterministic composition across Canvas and Document engines.",
            id="intro",
        )
        doc.add_divider(id="div1")
        doc.add_grid(
            blocks=[
                Paragraph(
                    "Left column metric summary with automatic word wrapping.", font_size=10.5
                ),
                Paragraph("Right column architecture notes and SLA telemetry.", font_size=10.5),
            ],
            columns=[1.0, 1.5],
            gap=16.0,
            id="grid_2col",
        )
        doc.add_bullet_list(
            [
                "Zero PySide6 or display server imports in openstudio core.",
                "Deterministic Bitstream Vera TrueType font metrics across OSes.",
                "Atomic copy-on-write state rollback on spatial or layout failure.",
            ],
            id="bullets",
        )
        doc.add_table(
            headers=["Subsystem", "Target SLA", "Status"],
            rows=[
                ["Canvas 1080p", "< 150 ms", "PASS"],
                ["Document 2-Page", "< 400 ms", "PASS"],
                ["IPC Broadcast", "< 50 ms", "PASS"],
            ],
            id="kpi_table",
        )
        # Add enough body paragraphs to trigger deterministic auto-pagination onto page 2.
        for idx in range(18):
            doc.add_paragraph(
                f"Section {idx + 1}: Deterministic layout verification paragraph detailing "
                "reproducible typography, box-model flow, and cross-platform vector PDF export.",
                space_after=10.0,
            )

    assert doc.version == 1
    pdf_bytes = doc.render_pdf_bytes()
    assert pdf_bytes.startswith(b"%PDF-")

    images = doc.render_pages_images(dpi=144)
    assert len(images) >= 2
    assert all(img.mode == "RGBA" for img in images)

    arrays = doc.render_pages_arrays(dpi=72)
    assert len(arrays) == len(images)
    assert arrays[0].dtype == np.uint8
    assert arrays[0].shape[2] == 4

    pdf_path = doc.export_pdf(tmp_path / "report.pdf")
    assert pdf_path.exists()
    png_paths = doc.export_pages_png(tmp_path / "pages", prefix="rep", dpi=96)
    assert len(png_paths) == len(images)
    assert all(p.exists() for p in png_paths)

    state = doc.inspect_state()
    assert state["kind"] == "document"
    assert state["id"] == "q4_rep"
    json.dumps(state)


def test_empty_table_and_empty_bullet_list_handled_safely() -> None:
    """Verify empty tables and empty bullet lists do not crash layout or PDF export."""
    doc = Document(size="A4")
    with doc.transaction("empty_edge_cases"):
        doc.add_heading("Empty Structures Edge Case", level=2)
        doc.add_table(headers=[], rows=[])
        doc.add_bullet_list([])
        doc.add_spacer(12.0)

    pdf_bytes = doc.render_pdf_bytes()
    assert pdf_bytes.startswith(b"%PDF-")


def test_slide_16_9_overflow_rolls_back_atomically() -> None:
    """Verify 16:9 slide overflow raises LayoutOverflowError and rolls back cleanly."""
    doc = Document(size="16:9", margins=36.0, title="Product Deck", id="deck")
    assert doc.auto_paginate is False

    with doc.transaction("slide_1"):
        doc.add_heading("Slide 1: Overview", level=1, id="s1_title")
        doc.add_paragraph("Concise executive overview.", id="s1_body")

    assert doc.version == 1
    assert len(doc.pages[0].blocks) == 2

    with pytest.raises(LayoutOverflowError) as exc_info, doc.transaction("overflow_attempt"):
        for idx in range(25):
            doc.add_paragraph(
                f"Overflow line {idx}: Packing way too many lines onto a single 16:9 slide.",
                font_size=14.0,
                space_after=10.0,
                id=f"overflow_{idx}",
            )

    err = exc_info.value
    assert err.code == "OS-E101"
    assert err.details["overflow_pt"] > 0.0
    assert err.remediation is not None
    # Verify atomic rollback preserved exact pre-transaction state.
    assert doc.version == 1
    assert len(doc.pages) == 1
    assert len(doc.pages[0].blocks) == 2

    # Self-repair: spill onto a second explicit slide and verify clean commit.
    with doc.transaction("add_slide_2"):
        doc.add_page(background="#F8FAFC")
        doc.add_heading("Slide 2: Details", level=1, id="s2_title")
        doc.add_paragraph("Cleanly separated onto slide 2.", id="s2_body")

    assert doc.version == 2
    assert len(doc.render_pages_images(dpi=72)) == 2


def test_table_horizontal_overflow_raises_layout_overflow_error() -> None:
    """Verify explicit Table col_widths exceeding printable width raise LayoutOverflowError."""
    doc = Document(size="A4", margins=48.0)
    with pytest.raises(LayoutOverflowError) as exc_info, doc.transaction("wide_table"):
        doc.add_table(
            headers=["Col A", "Col B"],
            rows=[["1", "2"]],
            col_widths=[400.0, 400.0],
            id="too_wide",
        )
    assert exc_info.value.code == "OS-E101"
    assert exc_info.value.details["axis"] == "horizontal"
    assert len(doc.pages[0].blocks) == 0


def test_nested_document_transaction_raises_invalid_transaction_error() -> None:
    """Verify nested Document transactions raise InvalidTransactionError (OS-E201)."""
    doc = Document(size="A4")
    with (
        doc.transaction("outer"),
        pytest.raises(InvalidTransactionError) as exc_info,
        doc.transaction("inner"),
    ):
        pass
    assert exc_info.value.code == "OS-E201"


def test_two_page_document_pdf_and_png_render_under_400ms() -> None:
    """Verify 2-page A4 PDF + rasterization meets the <400ms performance SLA."""
    doc = Document(size="A4", margins=48.0, title="Perf Benchmark")
    with doc.transaction("two_pages"):
        doc.add_heading("Page 1 Benchmark", level=1)
        doc.add_paragraph("Performance verification content for page one.")
        doc.add_table(
            headers=["Metric", "Value"],
            rows=[["Latency", "Fast"], ["Determinism", "100%"]],
        )
        doc.add_page()
        doc.add_heading("Page 2 Benchmark", level=1)
        doc.add_bullet_list(["Item A", "Item B", "Item C"])

    # Warm up font registry and pdfium once, then benchmark steady-state render.
    _ = doc.render_pages_images(dpi=144)

    start = time.perf_counter()
    pdf_bytes = doc.render_pdf_bytes()
    pages = doc.render_pages_images(dpi=144)
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pages) == 2
    assert elapsed_ms < 400.0, f"2-page Document PDF+PNG took {elapsed_ms:.1f} ms (SLA < 400 ms)"


def test_document_charts_callouts_headers_footers_markdown_and_osproj(tmp_path: Path) -> None:
    """Verify Chart, Callout, running headers/footers, from_markdown, undo/redo, and .osproj."""
    doc = Document(size="A4", margins=48.0, title="Phase 6 Report", id="p6_doc")
    doc.set_header("OpenStudio Engineering — Confidential", align="right")
    doc.set_footer("Page {page} of {total}", align="center")

    with doc.transaction("v1_content"):
        doc.add_heading("Phase 6 Native Analytics & Callouts", level=1, id="h1")
        doc.add_callout(
            "Key SLA Achievement",
            "All headless pipelines render under strict latency budgets without GUI libs.",
            variant="success",
            id="kpi_callout",
        )
        doc.add_chart(
            kind="bar",
            labels=["Q1", "Q2", "Q3", "Q4"],
            series={"Latency": [140.0, 110.0, 82.0, 64.0]},
            title="Render Latency Trend (ms)",
            height=170.0,
            id="bar_chart",
        )
        doc.add_chart(
            kind="line",
            labels=["W1", "W2", "W3", "W4"],
            series={"Pass Rate": [72.0, 85.0, 94.0, 99.0]},
            title="Self-Repair Convergence (%)",
            height=150.0,
            id="line_chart",
        )
        doc.add_chart(
            kind="donut",
            labels=["Canvas", "Document", "Timeline"],
            series={"Share": [40.0, 35.0, 25.0]},
            title="Workload Split",
            height=150.0,
            id="donut_chart",
        )

    assert doc.version == 1
    with doc.transaction("v2_note"):
        doc.add_paragraph("Temporary appendix note.", id="temp_note")
    assert doc.diff_versions(1, 2).added == ("temp_note",)
    assert doc.undo() is True
    assert doc.version == 1
    assert doc.redo() is True
    assert doc.undo() is True

    proj_file = doc.save_project(tmp_path / "report.osproj")
    reloaded = Document.load_project(proj_file)
    assert reloaded.id == "p6_doc"
    assert reloaded.render_pdf_bytes().startswith(b"%PDF-")
    assert len(reloaded.render_pages_images(dpi=96)) >= 1

    md_source = """
# Markdown Compiled Report

OpenStudio compiles GitHub-flavored Markdown directly into deterministic PDF blocks.

---

## Highlights

- Headings, paragraphs, dividers, and lists
- Native GFM Markdown tables

| Engine | Format | Status |
| --- | --- | --- |
| Canvas | PNG / RGBA | PASS |
| Document | PDF / PNG | PASS |
"""
    md_doc = Document.from_markdown(md_source, title="MD Report")
    assert md_doc.render_pdf_bytes().startswith(b"%PDF-")
    block_types = [type(b).__name__ for b in md_doc.pages[0].blocks]
    assert "Heading" in block_types
    assert "Divider" in block_types
    assert "BulletList" in block_types
    assert "Table" in block_types
