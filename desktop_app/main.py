"""PySide6 read-only live viewport window for inspecting OpenStudio executions."""

from __future__ import annotations

import argparse
import base64
import sys
from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QCloseEvent, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from desktop_app.ws_client import ViewportHubClient
from openstudio.core.ipc import ViewportEvent


class _EventBridge(QObject):
    """Thread-safe Qt signal bridge forwarding ``ViewportEvent`` objects to the UI thread."""

    event_received = Signal(object)


class OpenStudioViewportWindow(QMainWindow):
    """Read-only PySide6 live observer rendering previews, scene trees, and diffs.

    Parameters
    ----------
    host : str, default="127.0.0.1"
        Localhost WebSocket bind address.
    port : int, default=8765
        TCP port for incoming headless script broadcasts (``0`` picks an ephemeral port).
    auto_start_hub : bool, default=True
        Start the embedded ``ViewportHubClient`` immediately upon window creation.
    """

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 8765,
        auto_start_hub: bool = True,
    ) -> None:
        super().__init__()
        self.setWindowTitle("OpenStudio Live Viewport (Read-Only Observer)")
        self.resize(1360, 820)
        self.setStyleSheet(
            "QMainWindow, QWidget { background-color: #0F172A; color: #E2E8F0; }"
            "QTreeWidget, QPlainTextEdit { background-color: #1E293B; border: 1px solid #334155; }"
            "QPushButton { background-color: #334155; padding: 6px 12px; border-radius: 4px; }"
            "QPushButton:hover { background-color: #475569; }"
        )

        self._page_pixmaps: list[QPixmap] = []
        self._page_index: int = 0
        self._event_count: int = 0
        self._last_event: ViewportEvent | None = None

        self._bridge = _EventBridge(self)
        self._bridge.event_received.connect(self.apply_event)

        self._hub = ViewportHubClient(
            host=host,
            port=port,
            on_event=self._bridge.event_received.emit,
        )

        # Left pane: Scene / Document Tree
        self.tree_widget = QTreeWidget()
        self.tree_widget.setHeaderLabels(["Node / ID", "Type", "Geometry"])

        # Center pane: Live Preview Stage + Page Switcher
        center_container = QWidget()
        center_layout = QVBoxLayout(center_container)
        self.status_label = QLabel("Waiting for headless OpenStudio transactions...")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.preview_label = QLabel("No preview frame yet")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumSize(480, 320)
        self.preview_label.setStyleSheet(
            "background-color: #020617; border: 1px solid #334155; padding: 8px;"
        )

        nav_row = QHBoxLayout()
        self.prev_btn = QPushButton("Previous Page")
        self.next_btn = QPushButton("Next Page")
        self.page_label = QLabel("Page 0 / 0")
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.prev_btn.clicked.connect(self._prev_page)
        self.next_btn.clicked.connect(self._next_page)
        nav_row.addWidget(self.prev_btn)
        nav_row.addWidget(self.page_label, 1)
        nav_row.addWidget(self.next_btn)

        center_layout.addWidget(self.status_label)
        center_layout.addWidget(self.preview_label, 1)
        center_layout.addLayout(nav_row)

        # Right pane: Transaction Diff & Diagnostics Log
        self.diff_console = QPlainTextEdit()
        self.diff_console.setReadOnly(True)
        self.diff_console.setPlaceholderText("Transaction diffs and rollback diagnostics...")

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.tree_widget)
        splitter.addWidget(center_container)
        splitter.addWidget(self.diff_console)
        splitter.setSizes([320, 680, 360])
        self.setCentralWidget(splitter)

        if auto_start_hub:
            self._hub.start()
            self.status_label.setText(f"Listening on {self._hub.uri} (Read-Only)")

    @property
    def bound_port(self) -> int:
        """Return the active TCP port bound by the embedded WebSocket hub."""
        return self._hub.bound_port

    @property
    def event_count(self) -> int:
        """Return total number of ``ViewportEvent`` frames applied to the window."""
        return self._event_count

    @property
    def preview_pixmap(self) -> QPixmap:
        """Return the currently displayed preview ``QPixmap`` (or a null pixmap)."""
        if 0 <= self._page_index < len(self._page_pixmaps):
            return self._page_pixmaps[self._page_index]
        return QPixmap()

    def apply_event(self, event: ViewportEvent) -> None:
        """Apply an incoming ``ViewportEvent`` to the preview, tree, and diff panes.

        Parameters
        ----------
        event : ViewportEvent
            Validated IPC payload emitted by ``Canvas``, ``Document``, or ``Session``.
        """
        self._event_count += 1
        self._last_event = event
        self.status_label.setText(
            f"{event.artifact_kind.upper()} '{event.artifact_id}' | "
            f"v{event.version} | {event.event_type} ({event.label})"
        )
        self._populate_tree(event.state)
        self._update_preview_frames(event)
        self._append_diff_log(event)

    def _populate_tree(self, state: dict[str, Any]) -> None:
        self.tree_widget.clear()
        kind = state.get("kind", "artifact")
        root = QTreeWidgetItem(
            [
                str(state.get("id", "unknown")),
                str(kind),
                f"v{state.get('version', 0)}",
            ]
        )
        self.tree_widget.addTopLevelItem(root)

        if kind == "canvas":
            for layer in state.get("layers", []):
                bounds = layer.get("bounds", {})
                geom = (
                    f"({bounds.get('x', 0):.0f}, {bounds.get('y', 0):.0f}, "
                    f"{bounds.get('width', 0):.0f}x{bounds.get('height', 0):.0f})"
                )
                QTreeWidgetItem(root, [str(layer.get("id")), str(layer.get("type")), geom])
        elif kind == "document":
            for page in state.get("pages", []):
                page_item = QTreeWidgetItem(
                    root,
                    [f"Page {int(page.get('index', 0)) + 1}", "Page", str(page.get("background"))],
                )
                for block in page.get("blocks", []):
                    bounds = block.get("bounds") or {}
                    geom = (
                        f"({bounds.get('x', 0):.0f}, {bounds.get('y', 0):.0f}, "
                        f"{bounds.get('width', 0):.0f}x{bounds.get('height', 0):.0f})"
                        if bounds
                        else "unsolved"
                    )
                    QTreeWidgetItem(page_item, [str(block.get("id")), str(block.get("type")), geom])
        self.tree_widget.expandAll()

    def _decode_pixmap(self, b64_data: str) -> QPixmap:
        raw = base64.b64decode(b64_data)
        pixmap = QPixmap()
        pixmap.loadFromData(raw, "PNG")
        return pixmap

    def _update_preview_frames(self, event: ViewportEvent) -> None:
        frames: list[QPixmap] = []
        if event.pages_png_b64:
            frames = [self._decode_pixmap(item) for item in event.pages_png_b64]
        elif event.preview_png_b64:
            frames = [self._decode_pixmap(event.preview_png_b64)]
        if frames:
            self._page_pixmaps = frames
            self._page_index = min(self._page_index, len(frames) - 1)
            self._render_active_page()

    def _render_active_page(self) -> None:
        if not self._page_pixmaps:
            self.page_label.setText("Page 0 / 0")
            return
        pix = self._page_pixmaps[self._page_index]
        scaled = pix.scaled(
            self.preview_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.preview_label.setPixmap(scaled)
        self.page_label.setText(f"Page {self._page_index + 1} / {len(self._page_pixmaps)}")

    def _prev_page(self) -> None:
        if self._page_index > 0:
            self._page_index -= 1
            self._render_active_page()

    def _next_page(self) -> None:
        if self._page_index + 1 < len(self._page_pixmaps):
            self._page_index += 1
            self._render_active_page()

    def _append_diff_log(self, event: ViewportEvent) -> None:
        header = (
            f"[{event.event_type}] {event.artifact_kind}:{event.artifact_id} "
            f"v{event.version} ({event.label})"
        )
        lines = [header]
        if event.diff:
            lines.append(
                f"  +added={event.diff.get('added', [])} "
                f"~modified={event.diff.get('modified', [])} "
                f"-removed={event.diff.get('removed', [])}"
            )
        if event.diagnostics:
            lines.append(
                f"  !DIAGNOSTIC [{event.diagnostics.get('code', 'ERR')}]: "
                f"{event.diagnostics.get('message', '')}"
            )
        self.diff_console.appendPlainText("\n".join(lines))

    def shutdown(self) -> None:
        """Stop the embedded WebSocket hub cleanly."""
        self._hub.stop()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        """Ensure background IPC hub stops when the window closes."""
        self.shutdown()
        super().closeEvent(event)


def launch_viewport(
    argv: Sequence[str] | None = None,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> int:
    """Launch the optional PySide6 live preview and scene-tree inspector window.

    Parameters
    ----------
    argv : Sequence[str] or None, default=None
        Optional CLI arguments forwarded to ``QApplication``.
    host : str, default="127.0.0.1"
        WebSocket IPC host interface to listen on or connect to.
    port : int, default=8765
        WebSocket IPC port.

    Returns
    -------
    int
        Qt application process exit code.
    """
    app_args = list(argv) if argv is not None else sys.argv
    app = QApplication.instance() or QApplication(app_args)
    assert isinstance(app, QApplication)
    window = OpenStudioViewportWindow(host=host, port=port)
    window.show()
    return int(app.exec())


def _main() -> int:
    parser = argparse.ArgumentParser(description="OpenStudio Read-Only Live Desktop Viewport")
    parser.add_argument("--host", default="127.0.0.1", help="WebSocket bind host")
    parser.add_argument("--port", type=int, default=8765, help="WebSocket bind port")
    args = parser.parse_args()
    return launch_viewport(host=args.host, port=args.port)


if __name__ == "__main__":
    raise SystemExit(_main())

__all__ = ["OpenStudioViewportWindow", "launch_viewport"]
