"""Integration tests for non-blocking WebSocket IPC and ``desktop_app`` Studio Inspector."""

from __future__ import annotations

import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from desktop_app.main import OpenStudioViewportWindow
from desktop_app.ws_client import ViewportHubClient
from openstudio import Anchor, Canvas, Document, Session, SpatialBoundsError, Timeline
from openstudio.core.ipc import IPCBroadcaster, ViewportEvent


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    assert isinstance(app, QApplication)
    return app


def test_desktop_ipc_models_and_client_scaffold() -> None:
    """Verify ``ViewportEvent``, ``IPCBroadcaster``, and ``ViewportHubClient`` wiring."""
    event = ViewportEvent(
        artifact_id="canvas_1",
        artifact_kind="canvas",
        version=1,
        timestamp=1700000000.0,
        state={"id": "canvas_1"},
    )
    broadcaster = IPCBroadcaster(enabled=False)
    hub = ViewportHubClient(host="127.0.0.1", port=8765)
    assert event.artifact_id == "canvas_1"
    assert broadcaster.uri == "ws://127.0.0.1:8765"
    assert hub.port == 8765


def test_offscreen_qt_viewport_receives_live_canvas_document_and_timeline(tmp_path: Path) -> None:
    """Verify Canvas, Document, and Timeline stream into the upgraded PySide6 Studio Inspector."""
    app = _ensure_qapp()
    window = OpenStudioViewportWindow(host="127.0.0.1", port=0, auto_start_hub=True)
    try:
        assert window.bound_port > 0
        with Session(port=window.bound_port, enable_ipc=True) as session:
            canvas = Canvas(400, 240, background="#0F172A", id="live_banner", session=session)
            with canvas.transaction("draw_card"):
                card = canvas.add_shape("rect", width=320, height=160, fill="#38BDF8", id="card")
                canvas.align_to(card.id, anchor=Anchor.CENTER)

            with pytest.raises(SpatialBoundsError), canvas.transaction("bad_box"):
                canvas.add_shape("rect", x=380, y=10, width=100, height=40, id="overflow_box")

            doc = Document(size="16:9", margins=36.0, id="live_deck", session=session)
            with doc.transaction("slide_one"):
                doc.add_heading("Live Viewport Slide", level=1, id="h1")
                doc.add_canvas_embed(canvas, width=320.0, caption="Embedded Canvas")

            tl = Timeline(width=320, height=180, fps=6, id="live_tl", session=session)
            with tl.transaction("clip_one"):
                tl.add_clip("main", canvas, start=0.0, duration=0.5, id="c1")

            assert session.flush_ipc(timeout=2.0)

        deadline = time.perf_counter() + 2.5
        while window.event_count < 5 and time.perf_counter() < deadline:
            app.processEvents()
            time.sleep(0.01)

        assert window.event_count >= 5
        assert not window.preview_pixmap.isNull()
        assert window.tree_widget.topLevelItemCount() == 1

        # Verify zoom controls, timeline scrubbing, playback toggle, and artifact export.
        window.set_zoom_mode("100%")
        assert window.zoom_mode == "100%"
        window.set_zoom_mode("200%")
        assert window.zoom_mode == "200%"
        window.set_zoom_mode("Fit")

        assert window.toggle_playback() is True
        assert window.is_playing is True
        assert window.toggle_playback() is False
        window.set_frame_index(0)

        exported = window.export_current_frame(tmp_path / "exported_frame.png")
        assert exported.exists()
        assert exported.stat().st_size > 100

        # Verify Phase 14 Workstation controls: Property Inspector, Undo/Redo, BrandTheme,
        # Recipe dropdown, and Multi-Format Export.
        snippet = window.inspect_node("c1")
        assert "c1" in snippet
        assert "timeline.render_frame" in snippet

        assert window.undo_history() is True
        assert window.redo_history() is True

        theme = window.apply_brand_theme("swiss_grid")
        assert window.active_theme_name == "swiss_grid"
        assert theme.name == "swiss_grid"

        assert window.recipe_combo.count() >= 4
        assert window.export_format_combo.count() == 6
        svg_meta = window.export_artifact(tmp_path / "artifact.svg", fmt="SVG")
        assert svg_meta.exists()

        console_text = window.diff_console.toPlainText()
        assert "live_banner" in console_text
        assert "live_deck" in console_text
        assert "live_tl" in console_text
        assert "OS-E001" in console_text
    finally:
        window.shutdown()
        window.close()


def test_phase18_bidirectional_coediting_drag_properties_and_code_emitter(tmp_path: Path) -> None:
    """Verify click-drag snap, property spinbox edits, undo/redo, and runnable code emitter."""
    _ensure_qapp()
    from desktop_app.code_emitter import emit_python_code

    canvas = Canvas(640, 360, background="#0F172A", id="coedit_canvas")
    with canvas.transaction("init"):
        canvas.add_shape("rect", x=40.0, y=40.0, width=160.0, height=90.0, fill="#38BDF8", id="box")
        canvas.add_text("Hello Co-Edit", x=60.0, y=180.0, font_size=28, color="#FFFFFF", id="title")

    window = OpenStudioViewportWindow(host="127.0.0.1", port=0, auto_start_hub=False)
    try:
        window.attach_artifact(canvas)
        assert not window.preview_pixmap.isNull()

        # Drag layer with 8px snap grid -> records undoable TransactionRecord.
        moved = window.drag_layer("box", 35.0, 21.0, snap_grid=8.0)
        assert moved.x == pytest.approx(72.0)  # round(75 / 8) * 8
        assert moved.y == pytest.approx(64.0)  # round(61 / 8) * 8

        # Edit layer properties via spinboxes & apply.
        window.inspect_node("title")
        window.prop_x.setValue(96.0)
        window.prop_font_size.setValue(36)
        window.prop_color.setText("#22C55E")
        assert window.apply_property_edits() is True
        assert canvas.get_layer("title").x == pytest.approx(96.0)

        # Undo reverts inspector edit cleanly.
        assert window.undo_history() is True
        assert canvas.get_layer("title").x == pytest.approx(60.0)
        assert window.redo_history() is True
        assert canvas.get_layer("title").x == pytest.approx(96.0)

        # Live emitted Python code is valid, runnable Python!
        emitted_code = window.generated_python_code()
        assert "Canvas(width=640, height=360" in emitted_code
        assert "add_shape('rect'" in emitted_code
        assert "add_text('Hello Co-Edit'" in emitted_code
        assert emit_python_code(canvas) == emitted_code

        # Execute the emitted code (redirecting export path to tmp_path) to verify 100% runnability.
        runnable = emitted_code.replace("workspace/", f"{tmp_path.as_posix()}/")
        ns: dict[str, object] = {}
        exec(compile(runnable, "<emitted>", "exec"), ns)  # noqa: S102
        assert (tmp_path / "coedit_canvas.png").exists()
    finally:
        window.shutdown()
        window.close()
