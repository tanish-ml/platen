"""Integration tests for non-blocking WebSocket IPC and ``desktop_app`` PySide6 viewport."""

from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from desktop_app.main import OpenStudioViewportWindow
from desktop_app.ws_client import ViewportHubClient
from openstudio import Anchor, Canvas, Document, Session, SpatialBoundsError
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


def test_offscreen_qt_viewport_receives_live_canvas_and_document_snapshots() -> None:
    """Verify headless Canvas & Document commits stream into PySide6 offscreen window."""
    app = _ensure_qapp()
    window = OpenStudioViewportWindow(host="127.0.0.1", port=0, auto_start_hub=True)
    try:
        assert window.bound_port > 0
        with Session(port=window.bound_port, enable_ipc=True) as session:
            canvas = Canvas(400, 240, background="#0F172A", id="live_banner", session=session)
            with canvas.transaction("draw_card"):
                card = canvas.add_shape("rect", width=320, height=160, fill="#38BDF8", id="card")
                canvas.align_to(card.id, anchor=Anchor.CENTER)

            # Trigger a rollback diagnostic as well.
            with pytest.raises(SpatialBoundsError), canvas.transaction("bad_box"):
                canvas.add_shape("rect", x=380, y=10, width=100, height=40, id="overflow_box")

            doc = Document(size="16:9", margins=36.0, id="live_deck", session=session)
            with doc.transaction("slide_one"):
                doc.add_heading("Live Viewport Slide", level=1, id="h1")
                doc.add_canvas_embed(canvas, width=320.0, caption="Embedded Canvas")

            assert session.flush_ipc(timeout=2.0)

        deadline = time.perf_counter() + 2.0
        while window.event_count < 4 and time.perf_counter() < deadline:
            app.processEvents()
            time.sleep(0.01)

        assert window.event_count >= 4
        assert not window.preview_pixmap.isNull()
        assert window.tree_widget.topLevelItemCount() == 1
        console_text = window.diff_console.toPlainText()
        assert "live_banner" in console_text
        assert "live_deck" in console_text
        assert "OS-E001" in console_text
    finally:
        window.shutdown()
        window.close()
