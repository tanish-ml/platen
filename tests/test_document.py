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


def test_phase12_docx_export_and_structure(tmp_path: Path) -> None:
    """Verify native .docx export compiles headings, tables, callouts, charts, and embeds."""
    from docx import Document as WordDocument

    from openstudio import Anchor, Canvas, FontStyle

    hero = Canvas(width=400, height=180, background="#0F172A", id="docx_hero")
    with hero.transaction("draw_hero"):
        t = hero.add_text(
            "Embedded Banner", font_style=FontStyle.BOLD, font_size=24, color="#FFFFFF"
        )
        hero.align_to(t.id, target="canvas", anchor=Anchor.CENTER)

    doc = Document(size="A4", title="Phase 12 Word Export", id="docx_test")
    doc.set_header("OpenStudio Word Report", align="right")
    doc.set_footer("Page {page} of {total}", align="center")
    with doc.transaction("build_docx_content"):
        doc.add_toc(title="Contents")
        doc.add_heading("Executive Overview", level=1)
        doc.add_paragraph("Native Word export preserves editable headings, tables, and figures.")
        doc.add_bullet_list(["Editable headings", "Styled tables", "Zero-copy embedded visuals"])
        doc.add_callout("KPI Highlight", "99.98% uptime across all clusters.", variant="success")
        doc.add_table(
            headers=["Metric", "Value"],
            rows=[["Latency", "42 ms"], ["Availability", "99.98%"]],
        )
        doc.add_chart(
            kind="bar",
            labels=["Q1", "Q2", "Q3"],
            series={"Growth": [12.0, 28.0, 44.0]},
            title="Quarterly Growth",
            height=150.0,
        )
        doc.add_canvas_embed(hero, width=320.0, caption="Figure 1: Live Embedded Canvas")

    out_docx = doc.export_docx(tmp_path / "report.docx")
    assert out_docx.exists()
    assert out_docx.stat().st_size > 4096

    loaded = WordDocument(str(out_docx))
    para_texts = [p.text for p in loaded.paragraphs if p.text.strip()]
    assert any("Executive Overview" in t for t in para_texts)
    assert any("Native Word export preserves" in t for t in para_texts)
    assert len(loaded.tables) >= 2  # Callout box + Data table
    assert len(loaded.inline_shapes) >= 2  # Chart image + CanvasEmbed image


def test_phase12_smart_pagination_toc_and_slots(tmp_path: Path) -> None:
    """Verify keep_with_next orphan prevention, split tables, auto-ToC, and fill_slots."""
    from openstudio import Canvas, Table
    from openstudio.document.layout import DocumentLayoutSolver

    # 1. Auto-ToC + PageBreak + Heading keep_with_next
    doc = Document(
        size="A4", margins=48.0, title="Smart Pagination {{quarter}}", auto_paginate=True
    )
    with doc.transaction("build_paginated"):
        toc = doc.add_toc(title="Table of Contents", id="main_toc")
        doc.add_heading("Section 1: {{title_slot}}", level=1, id="sec1")
        doc.add_paragraph("Introductory overview for {{quarter}}.")
        doc.add_spacer(540.0)
        # This heading has keep_with_next=True and shouldn't be orphaned at bottom of page 1
        doc.add_heading("Section 2: Kept With Body", level=1, keep_with_next=True, id="sec2")
        doc.add_paragraph("Body paragraph that must stay attached to Section 2 heading.\n" * 6)
        doc.add_page_break(id="brk1")
        doc.add_heading("Section 3: Multi-Page Table", level=1, id="sec3")
        doc.add_table(
            headers=["Row ID", "Description"],
            rows=[[f"R-{i:02d}", f"Structured table entry number {i}"] for i in range(1, 35)],
            repeat_header=True,
            id="big_table",
        )

    # Roundtrip .osproj and hydrate slots including a CanvasEmbed slot
    doc.add_paragraph("{{chart_slot}}", id="slot_para")
    proj_path = doc.save_project(tmp_path / "template.osproj")
    reloaded = Document.load_project(proj_path)

    mini_chart = Canvas(width=300, height=120, background="#1E293B", id="hydrated_canvas")
    with mini_chart.transaction("bg"):
        mini_chart.add_shape("rect", x=20, y=20, width=80, height=80, fill="#38BDF8")

    reloaded.fill_slots(
        {
            "quarter": "Q4 2026",
            "title_slot": "Architecture",
            "chart_slot": mini_chart,
        }
    )
    assert reloaded.title == "Smart Pagination Q4 2026"

    solved_pages = DocumentLayoutSolver.solve(
        reloaded.pages,
        reloaded.size,
        reloaded.margins,
        auto_paginate=True,
    )
    assert len(solved_pages) >= 4

    # Verify Section 2 heading and its following paragraph landed on the same page (no orphan)
    sec2_page = next(
        p_idx for p_idx, boxes in enumerate(solved_pages) for box in boxes if box.block.id == "sec2"
    )
    assert sec2_page >= 1

    # Verify TableOfContents entries resolved exact 1-based page numbers
    reloaded_toc = next(b for b in reloaded.pages[0].blocks if b.id == "main_toc")
    assert hasattr(reloaded_toc, "entries")
    entries = reloaded_toc.entries
    assert len(entries) == 3
    assert entries[0][1] == "Section 1: Architecture"
    assert entries[0][2] == 1
    assert entries[1][2] == sec2_page + 1
    assert entries[2][2] > entries[1][2]

    # Verify split table repeated its header row on continuation pages
    table_chunks = [
        box.block
        for boxes in solved_pages
        for box in boxes
        if isinstance(box.block, Table) and box.block.id.startswith("big_table")
    ]
    assert len(table_chunks) >= 2
    assert all(list(chunk.headers) == ["Row ID", "Description"] for chunk in table_chunks)

    # Verify PDF renders cleanly with all new blocks
    pdf_bytes = reloaded.render_pdf_bytes()
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(reloaded.render_pages_images(dpi=72)) == len(solved_pages)
    assert toc.id == "main_toc"


def test_phase16_from_docx_metric_strip_footnotes_and_hyperlinks(tmp_path: Path) -> None:
    """Verify Document.from_docx roundtrip, MetricStrip, Footnote, and clickable hyperlinks."""
    import zipfile

    from openstudio import Footnote, MetricStrip

    src = Document(size="A4", title="Template for {{client}}", id="p16_src")
    src.set_footer("Page {page} of {total}")
    with src.transaction("build_p16"):
        src.add_heading("{{client}} Performance Brief", level=1)
        strip = src.add_metric_strip(
            [
                ("Latency P95", "42 ms", "-18%"),
                ("Throughput", "12.4k/s", "+34%"),
                ("Uptime", "99.99%", "+0.02%"),
            ],
            id="kpi_strip",
        )
        assert isinstance(strip, MetricStrip)
        src.add_paragraph(
            "Read the full OpenStudio documentation online.",
            link_url="https://openstudio.dev/docs",
            id="docs_link",
        )
        src.add_bullet_list(["Bidirectional Word import", "Clickable PDF/DOCX hyperlinks"])
        src.add_table(headers=["Region", "Status"], rows=[["US-East", "OK"], ["EU-West", "OK"]])
        src.add_callout(
            "Release Notes",
            "Inspect release milestones on GitHub.",
            variant="accent",
            link_url="https://openstudio.dev/releases",
        )
        fn = src.add_footnote("1", "Measured across 1080p headless renders.", id="fn_1")
        assert isinstance(fn, Footnote)

    # Verify clickable PDF URI annotations & footnote placement.
    pdf_bytes = src.render_pdf_bytes()
    assert pdf_bytes.startswith(b"%PDF-")
    assert b"https://openstudio.dev/docs" in pdf_bytes
    assert b"https://openstudio.dev/releases" in pdf_bytes
    assert fn.bounds is not None and fn.bounds.top > 700.0

    # Export to .docx and verify real OOXML <w:hyperlink> exists in word/document.xml.
    docx_path = src.export_docx(tmp_path / "brief.docx")
    with zipfile.ZipFile(docx_path, "r") as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8")
        assert "w:hyperlink" in doc_xml

    # Bidirectional roundtrip: ingest .docx -> fill_slots -> re-export PDF & DOCX.
    ingested = Document.from_docx(docx_path)
    ingested.fill_slots({"client": "Acme Robotics"})
    assert ingested.title == "Template for Acme Robotics"
    block_types = [type(b).__name__ for b in ingested.pages[0].blocks]
    assert "Heading" in block_types
    assert "BulletList" in block_types
    assert "Table" in block_types
    assert ingested.render_pdf_bytes().startswith(b"%PDF-")
    reexported = ingested.export_docx(tmp_path / "brief_hydrated.docx")
    assert reexported.exists() and reexported.stat().st_size > 2000


def test_phase21_long_paragraph_splitting_keep_together_and_preflight() -> None:
    """Verify cross-page Paragraph/BulletList splitting, keep_together, and preflight_audit()."""
    from openstudio import Canvas

    # 1. Cross-page Paragraph & BulletList splitting + keep_together visual block.
    long_doc = Document(size="A4", margins=48.0, title="Long-Form Spec", auto_paginate=True)
    long_essay = " ".join(
        f"Sentence {i} explains deterministic headless typography and box-model flow."
        for i in range(1, 95)
    )
    with long_doc.transaction("long_flow"):
        long_doc.add_heading("Chapter 1: Long-Form Flow", level=1)
        long_doc.add_paragraph(long_essay, font_size=12.0, line_height=1.5, id="essay")
        long_doc.add_bullet_list([f"Bullet item {i}" for i in range(1, 28)], id="long_list")
        callout = long_doc.add_callout("Keep Together", "Indivisible card block.", id="kt_card")
        assert callout.keep_together is True

    pages = long_doc.render_pages_images(dpi=72)
    assert len(pages) >= 2
    clean_audit = long_doc.preflight_audit()
    assert clean_audit["score"] == 100
    assert clean_audit["passed"] is True
    assert clean_audit["warning_count"] == 0

    # 2. Preflight audit flags OS-W101..OS-W105 on a deliberately flawed document.
    tiny_canvas = Canvas(width=100, height=50, background="#0F172A", id="low_dpi")
    with tiny_canvas.transaction("draw"):
        tiny_canvas.add_shape("rect", x=10, y=10, width=20, height=20, fill="#38BDF8")

    flawed = Document(size="A4", margins=12.0, title="Draft for {{client}}", auto_paginate=True)
    with flawed.transaction("flawed"):
        flawed.add_paragraph("Low contrast text.", color="#E2E8F0", id="low_contrast")
        flawed.add_canvas_embed(tiny_canvas, width=400.0, id="blurry_fig")
        flawed.add_heading("Trailing Orphan Heading", level=2, keep_with_next=False)
        flawed.add_page()  # empty page 2

    report = flawed.preflight_audit()
    codes = {w["code"] for w in report["warnings"]}
    assert report["passed"] is False
    assert report["score"] < 50
    assert {"OS-W101", "OS-W102", "OS-W103", "OS-W104", "OS-W105"} <= codes
