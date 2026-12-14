"""Twenty-four graded benchmark tasks across Canvas, Document, Timeline, Vector, and Compositing."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from openstudio import Canvas, Document, Timeline


@dataclass(frozen=True, slots=True)
class BenchmarkTask:
    """Define a single graded benchmark task with programmatic verification.

    Parameters
    ----------
    task_id : str
        Short identifier (for example ``"C1"``, ``"D3"``, ``"X2"``).
    category : str
        Task domain (``"Canvas"``, ``"Document"``, ``"Timeline"``, or ``"Cross-App"``).
    title : str
        Concise human-readable task title.
    prompt : str
        Natural-language instruction given to an LLM provider.
    verifier : Callable[[dict[str, Any]], None]
        Programmatic assertion function inspecting the execution namespace.
    turn1_code : str
        Initial script used by ``OfflineOracleProvider`` (may trigger a spatial error).
    repaired_code : str
        Self-repaired script used on Turn 2+ after inspecting the compiler error.
    max_turns : int, default=3
        Maximum self-repair attempts allowed.
    """

    task_id: str
    category: str
    title: str
    prompt: str
    verifier: Callable[[dict[str, Any]], None]
    turn1_code: str
    repaired_code: str
    max_turns: int = 3


def _verify_canvas_non_uniform(ns: dict[str, Any], min_layers: int = 2) -> Canvas:
    obj = ns.get("result")
    assert isinstance(obj, Canvas), "Expected `result` to be an openstudio.Canvas."
    assert len(obj.layers) >= min_layers
    obj.assert_within_bounds(padding=0.0)
    arr = obj.render_array()
    assert float(np.std(arr[:, :, :3])) > 5.0, "Rendered canvas lacks visual variance."
    return obj


def _verify_document_pdf(ns: dict[str, Any], min_pages: int = 1) -> Document:
    obj = ns.get("result")
    assert isinstance(obj, Document), "Expected `result` to be an openstudio.Document."
    obj.verify_layout()
    pdf_bytes = obj.render_pdf_bytes()
    assert pdf_bytes.startswith(b"%PDF-")
    pages = obj.render_pages_images(dpi=72)
    assert len(pages) >= min_pages
    return obj


def _verify_timeline(ns: dict[str, Any], min_frames: int = 5) -> Timeline:
    obj = ns.get("result")
    assert isinstance(obj, Timeline), "Expected `result` to be an openstudio.Timeline."
    obj.assert_no_track_overlaps()
    frames = obj.render_frames_array()
    assert frames.shape[0] >= min_frames
    assert float(np.std(frames[:, :, :, :3])) > 3.0
    return obj


def _verify_docx_export(ns: dict[str, Any]) -> None:
    import tempfile
    from pathlib import Path

    obj = _verify_document_pdf(ns, min_pages=1)
    with tempfile.TemporaryDirectory() as td:
        out = obj.export_docx(Path(td) / "out.docx")
        assert out.exists() and out.stat().st_size > 2000


def _verify_svg_and_group(ns: dict[str, Any]) -> None:
    import tempfile
    from pathlib import Path

    from openstudio import GroupLayer

    obj = _verify_canvas_non_uniform(ns, min_layers=3)
    assert any(isinstance(layer, GroupLayer) for layer in obj.layers)
    with tempfile.TemporaryDirectory() as td:
        svg_path = obj.export_svg(Path(td) / "out.svg")
        assert "<svg" in svg_path.read_text(encoding="utf-8")


def get_benchmark_tasks() -> list[BenchmarkTask]:
    """Return the canonical 18-task OpenStudio benchmark suite across 4 categories."""
    return [
        # --- Canvas (3) ---
        BenchmarkTask(
            task_id="C1",
            category="Canvas",
            title="Gradient Hero Card & WCAG Contrast",
            prompt=(
                "Create an 800x450 Canvas named `result` with a LinearGradient background, "
                "a centered card, and WCAG AA verified headline text."
            ),
            verifier=lambda ns: (
                _verify_canvas_non_uniform(ns, min_layers=2).assert_contrast("title", min_ratio=4.5)
                and None
            ),
            turn1_code=(
                "result = Canvas(800, 450, background=LinearGradient('#0B1120', '#1E3A8A', 45), "
                "id='c1')\n"
                "with result.transaction('draft'):\n"
                "    card = result.add_shape('rect', width=640, height=320, fill='#1E293B', "
                "id='card')\n"
                "    result.align_to(card.id, anchor=Anchor.CENTER)\n"
                "    t = result.add_text('OpenStudio', font_size=44, color='#1E293B', id='title')\n"
                "    result.align_to(t.id, target=card.id, anchor=Anchor.CENTER)\n"
                "result.assert_contrast('title', min_ratio=4.5)\n"
            ),
            repaired_code=(
                "result = Canvas(800, 450, background=LinearGradient('#0B1120', '#1E3A8A', 45), "
                "id='c1')\n"
                "with result.transaction('repaired'):\n"
                "    card = result.add_shape('rect', width=640, height=320, fill='#1E293B', "
                "id='card')\n"
                "    result.align_to(card.id, anchor=Anchor.CENTER)\n"
                "    t = result.add_text('OpenStudio', font_size=44, color='#FFFFFF', id='title')\n"
                "    result.align_to(t.id, target=card.id, anchor=Anchor.CENTER)\n"
                "result.assert_contrast('title', min_ratio=4.5)\n"
            ),
        ),
        BenchmarkTask(
            task_id="C2",
            category="Canvas",
            title="Rotated Accent Badge & Bounds Repair",
            prompt=(
                "Create a 640x360 Canvas named `result` with a rotated accent badge safely "
                "aligned inside canvas bounds."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=2) and None,
            turn1_code=(
                "result = Canvas(640, 360, background='#0F172A', id='c2')\n"
                "with result.transaction('bad_bounds'):\n"
                "    result.add_shape('rect', x=580, y=20, width=120, height=80, rotation=30.0, "
                "fill='#38BDF8', id='badge')\n"
            ),
            repaired_code=(
                "result = Canvas(640, 360, background='#0F172A', id='c2')\n"
                "with result.transaction('repaired_bounds'):\n"
                "    b = result.add_shape('rect', width=120, height=80, rotation=30.0, "
                "fill='#38BDF8', id='badge')\n"
                "    result.align_to(b.id, anchor=Anchor.TOP_RIGHT, margin=48.0)\n"
                "    t = result.add_text('NEW', font_size=24, color='#FFFFFF', id='lbl')\n"
                "    result.align_to(t.id, anchor=Anchor.CENTER_LEFT, margin=48.0)\n"
            ),
        ),
        BenchmarkTask(
            task_id="C3",
            category="Canvas",
            title="Distributed 3-Card Row Without Overlap",
            prompt=(
                "Create an 800x400 Canvas named `result` with 3 evenly distributed cards and "
                "non-overlapping text labels."
            ),
            verifier=lambda ns: (
                _verify_canvas_non_uniform(ns, min_layers=3).assert_no_overlaps(only_text=True)
                and None
            ),
            turn1_code=(
                "result = Canvas(800, 400, background='#FFFFFF', id='c3')\n"
                "with result.transaction('overlap', forbid_text_overlap=True):\n"
                "    result.add_text('Card A', x=40, y=40, font_size=28, id='t1')\n"
                "    result.add_text('Card B', x=44, y=44, font_size=28, id='t2')\n"
            ),
            repaired_code=(
                "result = Canvas(800, 400, background='#FFFFFF', id='c3')\n"
                "with result.transaction('clean_row', forbid_text_overlap=True):\n"
                "    ids = []\n"
                "    for idx, col in enumerate(['#38BDF8', '#22C55E', '#A855F7']):\n"
                "        box = result.add_shape('rect', width=180, height=120, fill=col, "
                "id=f'card_{idx}')\n"
                "        ids.append(box.id)\n"
                "    result.distribute_horizontally(ids, bounds=Rect(60, 120, 680, 140))\n"
                "    result.align_group(ids, edge='top')\n"
                "    t1 = result.add_text('Card A', font_size=22, color='#0F172A', id='t1')\n"
                "    result.place_below(t1.id, 'card_0', gap=12.0, align='center')\n"
                "    t2 = result.add_text('Card B', font_size=22, color='#0F172A', id='t2')\n"
                "    result.place_below(t2.id, 'card_1', gap=12.0, align='center')\n"
            ),
        ),
        BenchmarkTask(
            task_id="C4",
            category="Canvas",
            title="BrandTheme, GroupLayer Alignment & SVG Export",
            prompt=(
                "Create a 640x360 Canvas named `result` using BrandTheme('editorial_light'), "
                "group a badge and headline with group_layers(), center the group, and support SVG."
            ),
            verifier=_verify_svg_and_group,
            turn1_code=(
                "result = Canvas(640, 360, theme='editorial_light', id='c4')\n"
                "with result.transaction('group_build', validate_bounds=True):\n"
                "    b = result.add_shape('rect', width=360, height=120, fill='#1D4ED8', id='bg')\n"
                "    t = result.add_text('Design System', font_size=28, "
                "color='#FFFFFF', id='lbl')\n"
                "    result.align_to(t.id, target=b.id, anchor=Anchor.CENTER)\n"
                "    grp = result.group_layers([b.id, t.id], id='hero_group')\n"
                "    result.align_to(grp.id, anchor=Anchor.CENTER)\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="C5",
            category="Canvas",
            title="Auto-Fit Typography (fit_text_to_box) & Locked Layer Repair",
            prompt=(
                "Create a 640x320 Canvas named `result`, lock the background card, and auto-fit "
                "a long headline inside the card with fit_text_to_box()."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=2) and None,
            turn1_code=(
                "result = Canvas(640, 320, background='#0F172A', id='c5')\n"
                "with result.transaction('setup'):\n"
                "    bg = result.add_shape('rect', width=560, height=240, "
                "fill='#1E293B', id='card')\n"
                "    result.update_layer(bg.id, locked=True)\n"
                "with result.transaction('locked_err'):\n"
                "    result.align_to('card', anchor=Anchor.CENTER)\n"
            ),
            repaired_code=(
                "result = Canvas(640, 320, background='#0F172A', id='c5')\n"
                "with result.transaction('autofit_ok', validate_bounds=True):\n"
                "    bg = result.add_shape('rect', width=560, height=240, "
                "fill='#1E293B', id='card')\n"
                "    result.align_to(bg.id, anchor=Anchor.CENTER)\n"
                "    result.update_layer('card', locked=True)\n"
                "    h = result.add_text('OpenStudio Production Auto-Fit Headline', "
                "font_style=FontStyle.BOLD, font_size=64, color='#F8FAFC', id='h1')\n"
                "    result.fit_text_to_box(h.id, max_width=480.0, max_height=80.0)\n"
                "    result.align_to(h.id, target='card', anchor=Anchor.CENTER)\n"
            ),
        ),
        BenchmarkTask(
            task_id="C6",
            category="Canvas",
            title="Focal-Point Cover Cropping & Extended Blend Modes",
            prompt=(
                "Create a 480x270 Canvas named `result` with an ImageLayer using cover fit and "
                "focal_point=(0.25, 0.25) plus a SOFT_LIGHT accent overlay."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=2) and None,
            turn1_code=(
                "import numpy as np\n"
                "arr = np.zeros((200, 400, 4), dtype=np.uint8)\n"
                "arr[:, :200] = [56, 189, 248, 255]\n"
                "arr[:, 200:] = [15, 23, 42, 255]\n"
                "result = Canvas(480, 270, background='#0F172A', id='c6')\n"
                "with result.transaction('focal'):\n"
                "    img = result.add_image(arr, width=420, height=220, fit='cover', "
                "focal_point=(0.25, 0.25), id='photo')\n"
                "    result.align_to(img.id, anchor=Anchor.CENTER)\n"
                "    ov = result.add_shape('rect', width=420, height=220, fill='#A855F7', "
                "opacity=0.35, blend_mode=BlendMode.SOFT_LIGHT, id='tint')\n"
                "    result.align_to(ov.id, anchor=Anchor.CENTER)\n"
            ),
            repaired_code="",
        ),
        # --- Document (6) ---
        BenchmarkTask(
            task_id="D1",
            category="Document",
            title="A4 Report with Native Bar Chart & Callout",
            prompt=(
                "Create an A4 Document named `result` containing a heading, Callout card, "
                "native bar Chart, and running footer."
            ),
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=1) and None,
            turn1_code=(
                "result = Document(size='A4', title='KPI Report', id='d1')\n"
                "result.set_footer('Page {page} of {total}')\n"
                "with result.transaction('build'):\n"
                "    result.add_heading('Quarterly Metrics', level=1)\n"
                "    result.add_callout('Target Met', 'Latency stayed below 100ms.', "
                "variant='success')\n"
                "    result.add_chart('bar', ['Q1', 'Q2', 'Q3'], {'ms': [120, 95, 70]}, "
                "title='Latency')\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="D2",
            category="Document",
            title="Markdown-to-Document Compiler with GFM Table",
            prompt=(
                "Compile a Markdown report with heading, bullets, and GFM table into `result`."
            ),
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=1) and None,
            turn1_code=(
                "md = '# Architecture\\n\\n- Fast\\n- Headless\\n\\n"
                "| Engine | Status |\\n| --- | --- |\\n| Canvas | PASS |\\n'\n"
                "result = Document.from_markdown(md, title='MD Bench')\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="D3",
            category="Document",
            title="16:9 Slide Deck Overflow Recovery",
            prompt=(
                "Create a 16:9 Document named `result` with 18 bullet items split cleanly "
                "across slides with zero LayoutOverflowError."
            ),
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=2) and None,
            turn1_code=(
                "result = Document(size='16:9', margins=40.0, id='d3')\n"
                "items = [f'Milestone item {i} with measurable impact.' for i in range(18)]\n"
                "with result.transaction('packed'):\n"
                "    result.add_heading('All Milestones', level=1)\n"
                "    result.add_bullet_list(items, font_size=14.0, item_gap=10.0)\n"
            ),
            repaired_code=(
                "result = Document(size='16:9', margins=40.0, id='d3')\n"
                "items = [f'Milestone item {i} with measurable impact.' for i in range(18)]\n"
                "with result.transaction('split_slides'):\n"
                "    result.add_heading('Milestones (1/2)', level=1)\n"
                "    result.add_bullet_list(items[:9], font_size=13.0, item_gap=8.0)\n"
                "    result.add_page()\n"
                "    result.add_heading('Milestones (2/2)', level=1)\n"
                "    result.add_bullet_list(items[9:], font_size=13.0, item_gap=8.0)\n"
            ),
        ),
        BenchmarkTask(
            task_id="D4",
            category="Document",
            title="Editable Microsoft Word (.docx) Publishing Pipeline",
            prompt=(
                "Create an A4 Document named `result` with headings, a table, callout, and chart "
                "that exports cleanly to both PDF and editable .docx."
            ),
            verifier=_verify_docx_export,
            turn1_code=(
                "result = Document(size='A4', title='Word Publishing Spec', id='d4')\n"
                "result.set_header('OpenStudio Publishing')\n"
                "result.set_footer('Page {page} of {total}')\n"
                "with result.transaction('build_docx'):\n"
                "    result.add_heading('Quarterly Architecture Review', level=1)\n"
                "    result.add_callout('Summary', 'All systems green.', variant='success')\n"
                "    result.add_table(['Area', 'Status'], [['Canvas', 'PASS'], ['Doc', 'PASS']])\n"
                "    result.add_chart('bar', ['Q1', 'Q2'], {'Score': [88.0, 96.0]}, height=150.0)\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="D5",
            category="Document",
            title="Smart Pagination: Auto-ToC, Orphan Prevention & Split Table",
            prompt=(
                "Create an auto-paginated A4 Document named `result` with add_toc(), "
                "keep_with_next headings, a page break, and a 30-row split table."
            ),
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=3) and None,
            turn1_code=(
                "result = Document(size='A4', title='Paginated Spec', "
                "auto_paginate=True, id='d5')\n"
                "with result.transaction('smart_pages'):\n"
                "    result.add_toc(title='Contents')\n"
                "    result.add_heading('Overview', level=1, keep_with_next=True)\n"
                "    result.add_paragraph('Executive overview of the paginated report.')\n"
                "    result.add_page_break()\n"
                "    result.add_heading('Full Metrics Table', level=1, keep_with_next=True)\n"
                "    result.add_table(['ID', 'Metric'], "
                "[[f'M-{i:02d}', f'Value {i}'] for i in range(30)], repeat_header=True)\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="D6",
            category="Document",
            title="Template Slot Hydration (fill_slots) with Live Canvas",
            prompt=(
                "Create a Document named `result` with {{org}} and {{chart_slot}} placeholders "
                "and hydrate them via fill_slots()."
            ),
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=1) and None,
            turn1_code=(
                "ch = Canvas(360, 140, background='#0F172A', id='d6_ch')\n"
                "with ch.transaction('c'):\n"
                "    ch.add_shape('rect', x=24, y=24, width=90, height=90, fill='#38BDF8')\n"
                "result = Document(size='A4', title='Report for {{org}}', id='d6')\n"
                "with result.transaction('tmpl'):\n"
                "    result.add_heading('{{org}} Executive Brief', level=1)\n"
                "    result.add_paragraph('{{chart_slot}}')\n"
                "result.fill_slots({'org': 'OpenStudio Labs', 'chart_slot': ch})\n"
            ),
            repaired_code="",
        ),
        # --- Timeline (3) ---
        BenchmarkTask(
            task_id="T1",
            category="Timeline",
            title="Keyframed Opacity & Easing Intro",
            prompt=(
                "Create a 320x180 10fps Timeline named `result` with a keyframed fade-in clip."
            ),
            verifier=lambda ns: _verify_timeline(ns, min_frames=10) and None,
            turn1_code=(
                "c = Canvas(320, 180, background='#0F172A', id='t1_c')\n"
                "with c.transaction('b'):\n"
                "    s = c.add_shape('rect', width=140, height=70, fill='#38BDF8', id='s1')\n"
                "    c.align_to(s.id, anchor=Anchor.CENTER)\n"
                "result = Timeline(320, 180, fps=10, id='t1')\n"
                "with result.transaction('seq'):\n"
                "    result.add_clip('main', c, start=0.0, duration=1.0, "
                "opacity=[Keyframe(0.0, 0.0), Keyframe(0.5, 1.0, Easing.EASE_OUT)])\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="T2",
            category="Timeline",
            title="Track Overlap Detection & Self-Repair",
            prompt=(
                "Create a 320x180 10fps Timeline named `result` sequencing two non-overlapping "
                "clips on a single track."
            ),
            verifier=lambda ns: _verify_timeline(ns, min_frames=10) and None,
            turn1_code=(
                "result = Timeline(320, 180, fps=10, id='t2')\n"
                "with result.transaction('bad_overlap'):\n"
                "    result.add_clip('main', '#38BDF8', start=0.0, duration=0.8, id='a')\n"
                "    result.add_clip('main', '#22C55E', start=0.4, duration=0.8, id='b')\n"
            ),
            repaired_code=(
                "result = Timeline(320, 180, fps=10, id='t2')\n"
                "with result.transaction('fixed_seq'):\n"
                "    result.add_clip('main', '#38BDF8', start=0.0, duration=0.5, id='a')\n"
                "    result.add_clip('main', '#22C55E', start=0.5, duration=0.5, id='b')\n"
            ),
        ),
        BenchmarkTask(
            task_id="T3",
            category="Timeline",
            title="Camera2D Rig, Kinetic Captions & Audio Sync Self-Repair",
            prompt=(
                "Create a 320x180 10fps Timeline named `result` with Camera2D zoom, kinetic "
                "captions, and an AudioCue validated via validate_sync=True."
            ),
            verifier=lambda ns: _verify_timeline(ns, min_frames=10) and None,
            turn1_code=(
                "result = Timeline(320, 180, fps=10, id='t3')\n"
                "with result.transaction('bad_sync', validate_sync=True):\n"
                "    result.add_clip('bg', LinearGradient('#0F172A', '#1E3A8A', 90), "
                "start=0.0, duration=1.0)\n"
                "    result.add_audio_cue(AudioCue(id='vo', start=0.0, duration=2.2))\n"
            ),
            repaired_code=(
                "result = Timeline(320, 180, fps=10, id='t3')\n"
                "with result.transaction('synced_cam', validate_sync=True):\n"
                "    result.add_clip('bg', LinearGradient('#0F172A', '#1E3A8A', 90), "
                "start=0.0, duration=1.0)\n"
                "    result.camera.add_keyframe(0.0, zoom=1.0, easing='ease_in_out')\n"
                "    result.camera.add_keyframe(1.0, zoom=1.25, x=12.0)\n"
                "    result.add_captions([Caption(0.0, 1.0, 'Camera Rig Active', "
                "highlight_word='Rig')], style='pill_dark')\n"
                "    result.add_audio_cue(AudioCue(id='vo', start=0.0, duration=0.95))\n"
            ),
        ),
        # --- Cross-App (3) ---
        BenchmarkTask(
            task_id="X1",
            category="Cross-App",
            title="Zero-Copy Canvas Embedded in 16:9 Document Grid",
            prompt=(
                "Build a Canvas chart and embed it zero-copy inside a 2-column 16:9 Document "
                "named `result`."
            ),
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=1) and None,
            turn1_code=(
                "ch = Canvas(400, 220, background='#0F172A', id='x1_ch')\n"
                "with ch.transaction('d'):\n"
                "    b = ch.add_shape('rect', width=120, height=120, fill='#38BDF8', id='b')\n"
                "    ch.align_to(b.id, anchor=Anchor.CENTER)\n"
                "result = Document(size='16:9', margins=40.0, id='x1')\n"
                "with result.transaction('slide'):\n"
                "    result.add_heading('Cross-App Grid', level=1)\n"
                "    result.add_grid([Paragraph('Left copy.'), CanvasEmbed(ch, width=360.0)])\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="X2",
            category="Cross-App",
            title="3-Way Pipeline: Canvas -> Timeline -> Document",
            prompt=(
                "Compose a Canvas, sequence it on a Timeline, and embed a sampled keyframe "
                "directly into a Document named `result`."
            ),
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=1) and None,
            turn1_code=(
                "c = Canvas(320, 180, background='#0F172A', id='x2_c')\n"
                "with c.transaction('c'):\n"
                "    s = c.add_shape('ellipse', width=90, height=90, fill='#22C55E', id='e')\n"
                "    c.align_to(s.id, anchor=Anchor.CENTER)\n"
                "tl = Timeline(320, 180, fps=10, id='x2_tl')\n"
                "with tl.transaction('tl'):\n"
                "    tl.add_clip('main', c, start=0.0, duration=1.0)\n"
                "result = Document(size='16:9', margins=40.0, id='x2_doc')\n"
                "with result.transaction('doc'):\n"
                "    result.add_heading('3-Way Hero Frame', level=1)\n"
                "    result.add_canvas_embed(tl.frame_as_canvas(0.5), width=360.0)\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="X3",
            category="Cross-App",
            title="Cross-App Embed Width Overflow Self-Repair",
            prompt=(
                "Embed a Canvas in an A4 Document named `result` and repair any horizontal "
                "LayoutOverflowError."
            ),
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=1) and None,
            turn1_code=(
                "ch = Canvas(400, 200, background='#0F172A', id='x3_ch')\n"
                "with ch.transaction('c'):\n"
                "    ch.add_shape('rect', x=20, y=20, width=80, height=80, fill='#38BDF8')\n"
                "result = Document(size='A4', margins=48.0, id='x3')\n"
                "with result.transaction('too_wide'):\n"
                "    result.add_canvas_embed(ch, width=700.0, id='wide_embed')\n"
            ),
            repaired_code=(
                "ch = Canvas(400, 200, background='#0F172A', id='x3_ch')\n"
                "with ch.transaction('c'):\n"
                "    ch.add_shape('rect', x=20, y=20, width=80, height=80, fill='#38BDF8')\n"
                "result = Document(size='A4', margins=48.0, id='x3')\n"
                "with result.transaction('fitted'):\n"
                "    result.add_canvas_embed(ch, width=460.0, id='wide_embed')\n"
            ),
        ),
        # --- Vector & Math Illustration (3 tasks) ---
        BenchmarkTask(
            task_id="V1",
            category="Vector & Math",
            title="Boolean VectorPath Ring with ConicGradient",
            prompt=(
                "Create a 500x400 Canvas named `result` containing a boolean-subtracted "
                "VectorPath ring filled with a ConicGradient."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "result = Canvas(500, 400, background='#0F172A', id='v1')\n"
                "outer = VectorPath.circle(250, 200, 120)\n"
                "ring = outer.subtract(VectorPath.circle(250, 200, 60))\n"
                "with result.transaction('ring'):\n"
                "    result.add_vector_path(\n"
                "        ring, closed=True,\n"
                "        fill=ConicGradient(colors=('#38BDF8', '#A855F7', '#22C55E', '#38BDF8')),\n"
                "        stroke='#F8FAFC', stroke_width=2.0, id='emblem',\n"
                "    )\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V2",
            category="Vector & Math",
            title="Pure-Math Parametric, Polar & Voronoi Composition",
            prompt=(
                "Create a 600x450 Canvas named `result` combining Voronoi cells, a parametric "
                "Lissajous curve, and a polar rose curve."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=6) and None,
            turn1_code=(
                "result = Canvas(600, 450, background='#0B1120', id='v2')\n"
                "with result.transaction('math_art', validate_bounds=False):\n"
                "    result.add_voronoi(8, palette=['#0F172A', '#1E293B'], seed=7, id='vor')\n"
                "    result.add_parametric_curve('sin(3*t)', 'sin(4*t)', scale=120.0, id='liss')\n"
                "    result.add_polar_curve('cos(5*theta)', scale=100.0, id='rose')\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V3",
            category="Vector & Math",
            title="Unsafe Math Expression Self-Repair + Text-on-Path",
            prompt=(
                "Plot a safe parametric curve and curved text-on-path on a 500x360 Canvas "
                "named `result`, recovering from any SafeMathExpr validation error."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=2) and None,
            turn1_code=(
                "result = Canvas(500, 360, background='#0F172A', id='v3')\n"
                "with result.transaction('unsafe_math', validate_bounds=False):\n"
                "    result.add_parametric_curve('__import__(\"os\")', 'sin(t)', id='bad')\n"
            ),
            repaired_code=(
                "result = Canvas(500, 360, background='#0F172A', id='v3')\n"
                "arc = VectorPath().move_to(60, 260).quad_to(250, 60, 440, 260)\n"
                "with result.transaction('safe_math', validate_bounds=False):\n"
                "    result.add_parametric_curve('sin(2*t)', 'cos(3*t)', scale=90.0, id='ok')\n"
                "    result.add_text_on_path('OPENSTUDIO', arc, font_size=24, id='curved')\n"
            ),
        ),
        # --- Photoshop & Canva Compositing (3 tasks) ---
        BenchmarkTask(
            task_id="P1",
            category="Photoshop & Canva",
            title="SmartPalette Collage Grid with Auto-Contrast Pill",
            prompt=(
                "Create a 600x420 Canvas named `result` using SmartPalette, a 3-photo "
                "hero_left collage grid, and an auto_contrast_pill headline."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=4) and None,
            turn1_code=(
                "from PIL import Image\n"
                "theme = SmartPalette.from_seed('#38BDF8', harmony='triadic')\n"
                "result = Canvas(600, 420, theme=theme, id='p1')\n"
                "imgs = [\n"
                "    Image.new('RGBA', (120, 120), (40 + i*60, 120, 200, 255)) for i in range(3)\n"
                "]\n"
                "with result.transaction('collage'):\n"
                "    result.add_collage_grid(\n"
                "        imgs, layout='hero_left', bounds=Rect(24, 24, 552, 300)\n"
                "    )\n"
                "    t = result.add_text('SMART STUDIO', font_size=26, color='#FFFFFF', "
                "auto_contrast_pill=True, id='title')\n"
                "    result.align_to(t.id, anchor=Anchor.BOTTOM_CENTER, margin=24.0)\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="P2",
            category="Photoshop & Canva",
            title="Non-Destructive Clipped GradientMap & LayerStyle",
            prompt=(
                "Create a 500x360 Canvas named `result` with a styled glowing badge, "
                "clipped GradientMapAdjustment, and global CurvesAdjustment."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=3) and None,
            turn1_code=(
                "result = Canvas(500, 360, background='#0F172A', id='p2')\n"
                "with result.transaction('grade'):\n"
                "    card = result.add_shape('rect', width=260, height=180, fill='#6366F1', "
                "corner_radius=18.0, layer_style=LayerStyle("
                "outer_glow=OuterGlow(radius=14.0, color='#38BDF8'), "
                "stroke_outline=StrokeOutline(width=3.0, color='#FFFFFF')), id='card')\n"
                "    result.align_to(card.id, anchor=Anchor.CENTER)\n"
                "    result.add_adjustment_layer("
                "GradientMapAdjustment('#0F172A', '#38BDF8'), clip_to_layer_id='card', id='gm')\n"
                "    result.add_adjustment_layer("
                "CurvesAdjustment(rgb_points=((0, 0), (128, 170), (255, 255))), id='crv')\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="P3",
            category="Photoshop & Canva",
            title="Invalid Harmony Self-Repair + ClippingMask Spotlight",
            prompt=(
                "Create a 500x360 Canvas named `result` using SmartPalette and a circular "
                "ClippingMask over a photo, repairing any invalid harmony error."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=2) and None,
            turn1_code=(
                "theme = SmartPalette.from_seed('#38BDF8', harmony='neon_chaos')\n"
                "result = Canvas(500, 360, theme=theme, id='p3')\n"
            ),
            repaired_code=(
                "from PIL import Image\n"
                "theme = SmartPalette.from_seed('#38BDF8', harmony='complementary')\n"
                "result = Canvas(500, 360, theme=theme, id='p3')\n"
                "photo = Image.new('RGBA', (240, 240), (56, 189, 248, 255))\n"
                "with result.transaction('mask'):\n"
                "    m = result.add_shape(\n"
                "        'circle', width=180, height=180, fill='#1E293B', id='m'\n"
                "    )\n"
                "    result.align_to(m.id, anchor=Anchor.CENTER)\n"
                "    img = result.add_image(photo, width=220, height=220, fit='cover', "
                "clip_to='m', id='clipped')\n"
                "    result.align_to(img.id, anchor=Anchor.CENTER)\n"
            ),
        ),
        # --- v2.0 Styles, Alignment & Creative Primitives (4 tasks: S1-S4) ---
        BenchmarkTask(
            task_id="S1",
            category="v2.0 Styles & Primitives",
            title="Per-Line Centered Text Alignment + Self-Centering Pill",
            prompt=(
                "Create a 640x360 Canvas named `result` with centered multi-line headline and pill."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=3) and None,
            turn1_code=(
                "result = Canvas(640, 360, background='#0B1120', id='s1')\n"
                "with result.transaction('s1', validate_bounds=True):\n"
                "    p = result.add_pill('V2.0 ENGINE', id='pill')\n"
                "    result.align_to(p.id, anchor=Anchor.TOP_CENTER, margin=36.0)\n"
                "    t = result.add_text('Centered Multi-Line\\nHeadline Test', font_size=34, "
                "color='#F8FAFC', max_width=520.0, text_align='center', id='ttl')\n"
                "    result.place_below(t.id, p.id, gap=24.0, align='center')\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="S2",
            category="v2.0 Styles & Primitives",
            title="Style.remix() Clash-Guarded Composition + MeshGradient",
            prompt="Create a 640x360 Canvas named `result` using Style.remix() and MeshGradient.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=2) and None,
            turn1_code=(
                "st = Style.get('Synthwave').remix(palette='CyberNeon', name='BenchMix')\n"
                "bg = MeshGradient(\n"
                "    points=((0.1, 0.2, '#0F2942'), (0.9, 0.8, '#31105E')),\n"
                "    base_color='#090D1F',\n"
                ")\n"
                "result = Canvas(640, 360, background=bg, id='s2')\n"
                "with result.transaction('s2', validate_bounds=True):\n"
                "    result.add_surface_shader(SurfaceShader('grain', intensity=0.08), id='gr')\n"
                "    btn = result.add_cta_button('Launch ->', bg_color=st.palette.accent_bright, "
                "text_color=st.palette.bg_primary, id='cta')\n"
                "    result.align_to(btn.id, anchor=Anchor.CENTER)\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="S3",
            category="v2.0 Styles & Primitives",
            title="LaunchPoster Dual-API Archetype Build",
            prompt="Build a LaunchPoster Canvas named `result` using MidnightPro style.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=4) and None,
            turn1_code=(
                "result = LaunchPoster.build(title='OpenStudio v2.0', style='MidnightPro')\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="S4",
            category="v2.0 Styles & Primitives",
            title="Local MeshGradient Contrast Self-Repair (OS-E003)",
            prompt="Place legible text on a bright cyan MeshGradient Canvas named `result`.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "bg = MeshGradient(\n"
                "    points=((0.2, 0.2, '#38BDF8'), (0.8, 0.8, '#67E8F9')),\n"
                "    base_color='#22D3EE',\n"
                ")\n"
                "result = Canvas(520, 260, background=bg, id='s4')\n"
                "with result.transaction('bad'):\n"
                "    t = result.add_text('Low Contrast', font_size=36, color='#FFFFFF', id='t')\n"
                "    result.align_to(t.id, anchor=Anchor.CENTER)\n"
                "result.assert_contrast('t', min_ratio=4.5)\n"
            ),
            repaired_code=(
                "bg = MeshGradient(\n"
                "    points=((0.2, 0.2, '#38BDF8'), (0.8, 0.8, '#67E8F9')),\n"
                "    base_color='#22D3EE',\n"
                ")\n"
                "result = Canvas(520, 260, background=bg, id='s4')\n"
                "with result.transaction('good'):\n"
                "    t = result.add_text('High Contrast', font_size=36, color='#0F172A', id='t')\n"
                "    result.align_to(t.id, anchor=Anchor.CENTER)\n"
                "result.assert_contrast('t', min_ratio=4.5)\n"
            ),
        ),
        # --- v2.0 Hybrid HtmlBlock, LatexBlock, Packs & Directives (4 tasks: H1-H4) ---
        BenchmarkTask(
            task_id="H1",
            category="v2.0 Hybrid & Packs",
            title="HtmlBlock with <os-icon> Expansion",
            prompt="Create a 520x240 Canvas named `result` containing an HtmlBlock with <os-icon>.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "result = Canvas(520, 240, background='#0B1120', id='h1')\n"
                "markup = (\n"
                "    '<div class=\"flex items-center gap-3 p-4 rounded-xl bg-surface\">'\n"
                '    \'<os-icon name="zap" size="24" />\'\n'
                "    '<span class=\"text-primary\">Fast</span></div>'\n"
                ")\n"
                "with result.transaction('h1'):\n"
                "    result.add_html_block(\n"
                "        markup, x=40, y=40, width=440, height=160, style='MidnightPro', id='hb'\n"
                "    )\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="H2",
            category="v2.0 Hybrid & Packs",
            title="LatexBlock Offline-Safe Math Rendering",
            prompt=(
                "Create a 520x200 Canvas named `result` containing a centered LatexBlock equation."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "result = Canvas(520, 200, background='#0B1120', id='h2')\n"
                "with result.transaction('h2'):\n"
                "    eq = result.add_latex_block(\n"
                "        r'E = mc^2', font_size=32, color='#F8FAFC', id='eq'\n"
                "    )\n"
                "    result.align_to(eq.id, anchor=Anchor.CENTER)\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="H3",
            category="v2.0 Hybrid & Packs",
            title="Design Directive Precedence + TelemetryHeroBanner",
            prompt=(
                "Resolve the poster Design Directive and build a TelemetryHeroBanner "
                "named `result`."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=4) and None,
            turn1_code=(
                "brief = get_design_brief('poster')\n"
                "assert len(brief.rules) >= 3\n"
                "result = TelemetryHeroBanner.build(style='MidnightPro')\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="H4",
            category="v2.0 Hybrid & Packs",
            title="Advisory verify_visual() Offline Skip Check",
            prompt="Build an EventFlyer named `result` and run offline-safe verify_visual().",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=4) and None,
            turn1_code=(
                "result = EventFlyer.build(style='MidnightPro')\n"
                "qa = verify_visual(result, endpoint_url='', api_key='')\n"
                "assert qa.status == 'skipped_offline'\n"
            ),
            repaired_code="",
        ),
        # --- v2.0 Charts, ML & Manim Motion (4 tasks: M1-M4) ---
        BenchmarkTask(
            task_id="M1",
            category="v2.0 Charts & Manim",
            title="Style-Locked BarChart from NumPy Matrix",
            prompt="Render a BarChart from a NumPy array into a Canvas named `result`.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=4) and None,
            turn1_code=(
                "import numpy as np\n"
                "arr = np.array([[10.0, 15.0], [22.0, 28.0]])\n"
                "chart = BarChart.from_df(arr, title='Bench', style='MidnightPro')\n"
                "result = chart.render_canvas()\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="M2",
            category="v2.0 Charts & Manim",
            title="ConfusionMatrix & RocCurve ML Visualizer",
            prompt="Render a ConfusionMatrix into a Canvas named `result`.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=4) and None,
            turn1_code=(
                "cm = ConfusionMatrix(\n"
                "    y_true=[0, 0, 1, 1], y_pred=[0, 1, 1, 1], class_names=['A', 'B']\n"
                ")\n"
                "result = cm.render_canvas()\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="M3",
            category="v2.0 Charts & Manim",
            title="ManimClip + Beat-Synced Audio Timeline",
            prompt=(
                "Create a 1s Timeline named `result` with ManimClip and beat-synced pulse audio."
            ),
            verifier=lambda ns: _verify_timeline(ns, min_frames=4) and None,
            turn1_code=(
                "mc = ManimClip(\n"
                "    'class S: pass', scene_class='S', duration=1.0, fps=8,\n"
                "    width=320, height=180, style='Synthwave',\n"
                ")\n"
                "pa = AudioClip.pulse(bpm=120.0, duration=1.0)\n"
                "result = Timeline(320, 180, fps=8, background='#0B1120', id='m3')\n"
                "with result.transaction('m3'):\n"
                "    result.add_clip('main', mc, start=0.0, duration=1.0, id='mc1')\n"
                "    result.add_audio_clip(pa)\n"
                "    pulse_on_beats(result, detect_beats(pa))\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="M4",
            category="v2.0 Charts & Manim",
            title="ProductTeaserMotion Archetype Build",
            prompt="Build a ProductTeaserMotion Timeline named `result`.",
            verifier=lambda ns: _verify_timeline(ns, min_frames=4) and None,
            turn1_code=(
                "result = ProductTeaserMotion.build(duration=1.0, fps=8, style='MidnightPro')\n"
            ),
            repaired_code="",
        ),
        # --- v2.0 Unified Markdown, Multi-Aspect Reformat & QA (4 tasks: Q1-Q4) ---
        BenchmarkTask(
            task_id="Q1",
            category="v2.0 Markdown & QA",
            title="Unified Markdown with Code, Callout & Display Math",
            prompt=(
                "Compile Markdown with fenced code, > callout, and $$math$$ into Document `result`."
            ),
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=1) and None,
            turn1_code=(
                "md = '# Brief\\n\\n> [!TIP] Verified.\\n\\n'\n"
                "md += '```python\\nx = 1\\n```\\n\\n$$E = mc^2$$\\n'\n"
                "result = Document.from_markdown(md)\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="Q2",
            category="v2.0 Markdown & QA",
            title="ExecutiveBrief Template + Direct ndarray Table",
            prompt="Build an ExecutiveBrief Document named `result` with an appended NumPy table.",
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=1) and None,
            turn1_code=(
                "import numpy as np\n"
                "result = ExecutiveBrief.build(style='MidnightPro')\n"
                "with result.transaction('nd'):\n"
                "    result.add_table(np.array([[1, 2], [3, 4]]))\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="Q3",
            category="v2.0 Markdown & QA",
            title="Single-Source Multi-Aspect reformat() to 16:9",
            prompt="Reformat a LaunchPoster into a 16:9 Canvas named `result`.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "p = LaunchPoster.build(title='Multi-Aspect', style='MidnightPro')\n"
                "result = reformat(p, targets=('16:9',))['16:9']\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="Q4",
            category="v2.0 Markdown & QA",
            title="Visual QA Contact Sheet & Pixel Diff Regression",
            prompt=(
                "Create a 320x200 Canvas named `result` and verify diff_visual() + "
                "render_contact_sheet()."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "result = Canvas(320, 200, background='#0F172A', id='q4')\n"
                "with result.transaction('q4'):\n"
                "    result.add_shape('rect', x=40, y=40, width=120, height=120, fill='#38BDF8')\n"
                "assert diff_visual(result, result).passed is True\n"
                "assert render_contact_sheet([result], columns=1, thumb_width=160).mode == 'RGBA'\n"
            ),
            repaired_code="",
        ),
        # --- v3.0 Spatial Compiler, Typst, Blocks, SVG Charts & Motion (6 tasks: V3_1-V3_6) ---
        BenchmarkTask(
            task_id="V3_1",
            category="v3.0 Spatial Compiler & Blocks",
            title="plan_design() + Inline <os-motif> & <os-chart> Bridge",
            prompt=(
                "Call plan_design() for a technical poster and render an HtmlBlock with "
                "<os-motif> and <os-chart> into Canvas `result`."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "from openstudio import plan_design\n"
                "plan = plan_design('technical launch poster', medium='poster')\n"
                "result = Canvas(720, 520, background=plan.style.palette.bg_primary, id='v3_1')\n"
                "with result.transaction('v3_1'):\n"
                "    result.add_html_block(\n"
                '        \'<div class="p-6"><os-motif kind="orbital" width="240" '
                'height="120" /><h1>V3 Bridge</h1></div>\',\n'
                "        x=20, y=20, width=680, height=480, id='card',\n"
                "    )\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V3_2",
            category="v3.0 Spatial Compiler & Blocks",
            title="Transactional Canvas.auto_fix() Contrast & Bounds Repair",
            prompt=(
                "Build a Canvas with a low-contrast headline, run result.auto_fix(max_passes=3), "
                "and verify zero remaining OS-E003 errors."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "result = Canvas(640, 360, background='#0B1120', id='v3_2')\n"
                "with result.transaction('low_contrast', validate_bounds=False):\n"
                "    result.add_text('Auto Fix Me', x=48, y=120, font_size=40, "
                "color='#1E293B', id='headline')\n"
                "report = result.auto_fix(max_passes=3)\n"
                "assert report.passed is True\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V3_3",
            category="v3.0 Spatial Compiler & Blocks",
            title="Native typst-py + Offline MiTeX PDF Compilation",
            prompt=(
                "Compile a Markdown whitepaper with GitHub alert callout and $$math$$ into "
                "Document `result` using backend='typst'."
            ),
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=1) and None,
            turn1_code=(
                "md = '# Typst Brief\\n\\n> [!TIP] Offline MiTeX.\\n\\n$$E = mc^2$$\\n'\n"
                "result = Document.from_markdown(md, style='SwissEditorial')\n"
                "assert result.render_pdf_bytes(backend='typst').startswith(b'%PDF-')\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V3_4",
            category="v3.0 Spatial Compiler & Blocks",
            title="Declarative Scene.from_spec() Semantic Block Poster",
            prompt="Compile a declarative Scene.from_spec() poster into Canvas `result`.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "from openstudio import Scene\n"
                "result = Scene.from_spec({\n"
                "    'style': 'MidnightPro', 'width': 800, 'height': 600,\n"
                "    'blocks': [\n"
                "        {'type': 'SplitHero', 'headline': 'Semantic Blocks', 'eyebrow': 'V3'},\n"
                "        {'type': 'MetricRow', 'metrics': [('FPS', '60', '+12%')]},\n"
                "    ],\n"
                "}).render_canvas()\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V3_5",
            category="v3.0 Spatial Compiler & Blocks",
            title="Vector SVG LineChart with Confidence Band & FacetGrid",
            prompt=(
                "Build a vector SVG LineChart with confidence bands and a 2-panel FacetGrid "
                "into Canvas `result`."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "from openstudio.charts import FacetGrid\n"
                "c = LineChart.from_df(\n"
                "    {'x': ['A', 'B', 'C'], 'y': [80.0, 90.0, 96.0]},\n"
                "    x='x', y=['y'], band_low=[77.0, 87.0, 93.0], band_high=[83.0, 93.0, 99.0],\n"
                "    title='Vector SVG Band', width=480, height=280,\n"
                ")\n"
                "assert '<svg' in c.to_svg()\n"
                "fg = FacetGrid([c, c], columns=2, title='Small Multiples')\n"
                "assert '<svg' in fg.to_svg()\n"
                "assert fg.render_image().size[0] > 0\n"
                "result = c.render_canvas()\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V3_6",
            category="v3.0 Spatial Compiler & Blocks",
            title="Choreographed Motion Timeline with Spring Stagger",
            prompt=(
                "Create a Timeline `result` using openstudio.motion spring stagger + "
                "AnimatedHtmlClip."
            ),
            verifier=lambda ns: _verify_timeline(ns, min_frames=4) and None,
            turn1_code=(
                "from openstudio import AnimatedHtmlClip\n"
                "from openstudio.motion import (\n"
                "    compose_motion_vars, reveal_lines, stagger_children\n"
                ")\n"
                "result = Timeline(480, 270, fps=8, background='#0B1120', id='v3_6')\n"
                "clip = AnimatedHtmlClip(\n"
                "    '<div style=\"opacity:var(--line-0-opacity);\">Spring Motion</div>',\n"
                "    duration=1.0,\n"
                "    css_vars_fn=lambda t, p, b: compose_motion_vars(\n"
                "        reveal_lines(t, 1), stagger_children(t, 2)\n"
                "    ),\n"
                "    quantize_steps=4,\n"
                ")\n"
                "with result.transaction('v3_6'):\n"
                "    result.add_clip('main', clip, start=0.0, duration=1.0, id='m')\n"
            ),
            repaired_code="",
        ),
        # --- v3.5 Craft, Determinism, Illustrations & Editorial Charts (10 tasks: V35_1-V35_10) ---
        BenchmarkTask(
            task_id="V35_1",
            category="v3.5 Craft & Determinism",
            title="Cross-Canvas id='main_html' Cache Isolation",
            prompt=(
                "Render two distinct Canvas instances sharing id='main_html' and return Canvas 2."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "c1 = Canvas(480, 280, background='#0B1120', id='iso_1')\n"
                "with c1.transaction('1'):\n"
                "    c1.add_html_block('<div style=\"color:#38BDF8;\">ALPHA</div>', "
                "x=0, y=0, width=480, height=280, id='main_html')\n"
                "img1 = c1.render_image()\n"
                "result = Canvas(480, 280, background='#FFFBEB', id='iso_2')\n"
                "with result.transaction('2'):\n"
                '    result.add_html_block(\'<div style="background:#FEF3C7;color:#92400E;">'
                "BETA</div>', x=0, y=0, width=480, height=280, id='main_html')\n"
                "assert diff_visual(img1, result.render_image()).diff_ratio > 0.10\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V35_2",
            category="v3.5 Craft & Determinism",
            title="Non-Negative Y-Axis Clamping & <os-chart> Inner JSON",
            prompt="Verify non-negative LineChart clamping and inner-HTML <os-chart> JSON.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "from openstudio.canvas.html_tags import expand_os_tags\n"
                'out = expand_os_tags(\'<os-chart type="line" title="A &amp; B | C" '
                'y-auto="true">{"x":["Q1","Q2"],"v":[0.0,100.0],}</os-chart>\')\n'
                "assert '<svg' in out and '>-0.0<' not in out\n"
                "lc = LineChart.from_df({'x':['A','B'],'v':[0.0,200.0]}, x='x', y=['v'], "
                "y_auto_domain=True)\n"
                "result = lc.render_canvas()\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V35_3",
            category="v3.5 Craft & Determinism",
            title="tag_schema_summary(), 40+ Offline Icons & OS-W206",
            prompt="Verify tag_schema_summary(), distinct trending-down icon, and OS-W206 warning.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "from openstudio.canvas.html_tags import (\n"
                "    collect_unknown_icon_warnings, tag_schema_summary\n"
                ")\n"
                "s = tag_schema_summary()\n"
                "assert len(s['valid_icons']) >= 35 and len(s['valid_illustrations']) >= 22\n"
                "assert collect_unknown_icon_warnings('<os-icon name=\"no_such_icon\" />')[0]"
                "['code'] == 'OS-W206'\n"
                "result = Canvas(480, 260, background='#0B1120', id='v35_3')\n"
                "with result.transaction('3'):\n"
                '    result.add_html_block(\'<div><os-icon name="trending-down" size="28" />'
                "</div>', x=0, y=0, width=480, height=260, id='i')\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V35_4",
            category="v3.5 Craft & Determinism",
            title="Foreground-Motif OS-E002 Detection & auto_fix() Softening",
            prompt="Heal a foreground motif colliding with a headline via Canvas.auto_fix().",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=2) and None,
            turn1_code=(
                "result = Canvas(640, 360, background='#0B1120', id='v35_4')\n"
                "with result.transaction('4', validate_bounds=False):\n"
                "    result.add_shape('rect', x=40, y=40, width=300, height=120, "
                "fill='#38BDF8', opacity=0.9, id='deco_motif')\n"
                "    result.add_text(\n"
                "        'Headline', x=56, y=60, font_size=40, color='#F8FAFC', id='h'\n"
                "    )\n"
                "log = result.auto_fix(max_passes=3)\n"
                "assert log.passed is True and result.get_layer('deco_motif').opacity <= 0.30\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V35_5",
            category="v3.5 Craft & Determinism",
            title="Warm Multi-Canvas render_batch() Execution",
            prompt="Render 2 canvases via render_batch() in one warm lifecycle.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "import tempfile\n"
                "from openstudio import render_batch\n"
                "result = Canvas(400, 240, background='#0B1120', id='v35_5')\n"
                "with result.transaction('5'):\n"
                "    result.add_shape('rect', x=20, y=20, width=120, height=120, fill='#38BDF8')\n"
                "with tempfile.TemporaryDirectory() as td:\n"
                "    rep = render_batch({'a': result, 'b': result}, out_dir=td)\n"
                "    assert len(rep.items) == 2\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V35_6",
            category="v3.5 Craft & Determinism",
            title="Parametric Hero <os-illustration> Rendering",
            prompt="Render a black_hole_lensing <os-illustration> into Canvas `result`.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "result = Canvas(520, 380, background='#0B1120', id='v35_6')\n"
                "with result.transaction('6'):\n"
                '    result.add_html_block(\'<os-illustration kind="black_hole_lensing" '
                'width="480" height="340" />\', x=20, y=20, width=480, height=340, id=\'bh\')\n'
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V35_7",
            category="v3.5 Craft & Determinism",
            title="Bundled SIL OFL Display Fonts & Optical fit-text",
            prompt="Verify Space Grotesk, Barlow Condensed, Playfair Display, and data-os-fit.",
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "from openstudio.core.fonts import FontRegistry, FontStyle\n"
                "for fam in ('display_geo', 'display_condensed', 'display_serif'):\n"
                "    assert FontRegistry.resolve_ttf_path(fam, FontStyle.BOLD).is_file()\n"
                "result = Canvas(520, 240, background='#0B1120', id='v35_7')\n"
                "with result.transaction('7'):\n"
                "    result.add_html_block('<h1 data-os-fit=\"true\">Fitted Display Title</h1>', "
                "x=0, y=0, width=520, height=240, id='fit')\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V35_8",
            category="v3.5 Craft & Determinism",
            title="Editorial Chart hlines, vlines, vspans & Unit Formatting",
            prompt=(
                "Build a LineChart with hlines, vspans, and dollar y_format into Canvas `result`."
            ),
            verifier=lambda ns: _verify_canvas_non_uniform(ns, min_layers=1) and None,
            turn1_code=(
                "lc = LineChart.from_df(\n"
                "    {'x': ['2022', '2024', '2026'], 'c': [140.0, 95.0, 70.0]},\n"
                "    x='x', y=['c'], y_auto_domain=True, y_format='${v:.0f}',\n"
                "    hlines=[{'y': 100.0, 'label': '$100 Parity'}],\n"
                "    vspans=[{'x0': '2024', 'x1': '2026', 'label': 'Post-Parity'}],\n"
                "    width=600, height=320,\n"
                ")\n"
                "assert '$100 Parity' in lc.to_svg() and 'Post-Parity' in lc.to_svg()\n"
                "result = lc.render_canvas()\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V35_9",
            category="v3.5 Craft & Determinism",
            title="SlopeChart & Heatmap Editorial Vector Charts",
            prompt="Build a SlopeChart and Heatmap and embed both in a Typst Document `result`.",
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=1) and None,
            turn1_code=(
                "from openstudio.charts import Heatmap, SlopeChart\n"
                "sl = SlopeChart(['A', 'B'], [40.0, 60.0], [90.0, 82.0], title='Lift')\n"
                "hm = Heatmap([[0.9, 0.2], [0.3, 0.8]], ['X', 'Y'], ['R1', 'R2'], title='Map')\n"
                "assert '<svg' in sl.to_svg() and '<svg' in hm.to_svg()\n"
                "result = Document.from_markdown('# Editorial\\n', style='SwissEditorial')\n"
                "with result.transaction('add'):\n"
                "    result.add_canvas_embed(sl, width=380.0)\n"
                "    result.add_canvas_embed(hm, width=380.0)\n"
                "assert result.render_pdf_bytes(backend='typst').startswith(b'%PDF-')\n"
            ),
            repaired_code="",
        ),
        BenchmarkTask(
            task_id="V35_10",
            category="v3.5 Craft & Determinism",
            title="Scene.from_spec() 2.0 (17 Blocks) + Spec-to-Typst Bridge",
            prompt="Compile a Scene.from_spec() 2.0 spec with DraftingFrame to Document `result`.",
            verifier=lambda ns: _verify_document_pdf(ns, min_pages=1) and None,
            turn1_code=(
                "from openstudio import Scene\n"
                "sc = Scene.from_spec({\n"
                "    'style': 'MidnightPro', 'width': 800, 'height': 1000,\n"
                "    'blocks': [\n"
                "        {'type': 'DraftingFrame', 'title_block': 'V3.5'},\n"
                "        {'type': 'SplitHero', 'title': 'Spec 2.0', 'subtitle': 'Unified'},\n"
                "        {'type': 'HeroIllustrationBlock', 'kind': 'geometric_prism'},\n"
                "    ],\n"
                "})\n"
                "result = sc.to_document(size='A4', title='Spec 2.0 Brief')\n"
                "assert result.render_pdf_bytes(backend='typst').startswith(b'%PDF-')\n"
            ),
            repaired_code="",
        ),
    ]


__all__ = ["BenchmarkTask", "get_benchmark_tasks"]
