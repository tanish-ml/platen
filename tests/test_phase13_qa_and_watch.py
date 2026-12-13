"""Tests for Phase 13 visual QA contact sheets, pixel diffs, and ``openstudio watch``."""

from __future__ import annotations

from pathlib import Path

from openstudio import (
    Canvas,
    Document,
    ProductTeaserMotion,
    diff_visual,
    render_contact_sheet,
)
from openstudio.cli import main as cli_main


def test_render_contact_sheet_document_timeline_and_canvas_list(tmp_path: Path) -> None:
    """Verify render_contact_sheet() tiles multi-page PDFs, Timeline keyframes, and Canvases."""
    doc = Document(size="A4", title="Contact Sheet PDF")
    with doc.transaction("two_pages"):
        doc.add_heading("Page One", level=1)
        doc.add_page_break()
        doc.add_heading("Page Two", level=1)

    doc_sheet = render_contact_sheet(
        doc, columns=2, thumb_width=320, output_path=tmp_path / "doc_sheet.png"
    )
    assert doc_sheet.width > 640
    assert (tmp_path / "doc_sheet.png").is_file()

    tl = ProductTeaserMotion.build(duration=1.0, fps=6, style="MidnightPro")
    tl_sheet = render_contact_sheet(tl, columns=3, num_keyframes=3, thumb_width=240)
    assert tl_sheet.width > 720

    c1 = Canvas(200, 120, background="#0F172A", id="c1")
    c2 = Canvas(200, 120, background="#1E293B", id="c2")
    list_sheet = render_contact_sheet([c1, c2], columns=2, thumb_width=180)
    assert list_sheet.mode == "RGBA"


def test_diff_visual_identical_and_changed_images(tmp_path: Path) -> None:
    """Verify diff_visual() reports zero diff for identical images and highlights changes."""
    c1 = Canvas(200, 120, background="#0F172A", id="a")
    c2 = Canvas(200, 120, background="#0F172A", id="b")
    with c1.transaction("s"):
        c1.add_shape("rect", x=20, y=20, width=60, height=60, fill="#38BDF8")
    with c2.transaction("s"):
        c2.add_shape("rect", x=20, y=20, width=60, height=60, fill="#38BDF8")

    same = diff_visual(c1, c2)
    assert same.passed is True
    assert same.changed_pixels == 0
    assert same.diff_ratio == 0.0

    with c2.transaction("change"):
        c2.add_shape("rect", x=100, y=20, width=60, height=60, fill="#EC4899")
    changed = diff_visual(c1, c2, output_path=tmp_path / "diff.png")
    assert changed.passed is False
    assert changed.changed_pixels > 1000
    assert changed.diff_ratio > 0.05
    assert (tmp_path / "diff.png").is_file()


def test_cli_watch_once_renders_script(tmp_path: Path) -> None:
    """Verify ``openstudio watch <script.py> --once`` executes a live render cycle cleanly."""
    out_png = tmp_path / "watched.png"
    script = tmp_path / "watch_demo.py"
    script.write_text(
        "from openstudio import Canvas\n"
        "c = Canvas(160, 90, background='#0F172A')\n"
        f"c.export_png({str(out_png)!r})\n",
        encoding="utf-8",
    )
    assert cli_main(["watch", str(script), "--once"]) == 0
    assert out_png.is_file()
