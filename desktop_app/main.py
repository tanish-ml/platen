"""PySide6 Bidirectional Studio Workstation for Canvas, Document, and Timeline co-editing."""

from __future__ import annotations

import argparse
import base64
import io
import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QMouseEvent, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from desktop_app.code_emitter import emit_python_code
from desktop_app.ws_client import ViewportHubClient
from openstudio.canvas.layers import TextLayer
from openstudio.canvas.project import Canvas
from openstudio.core.geometry import Rect
from openstudio.core.ipc import ViewportEvent
from openstudio.core.theme import BrandTheme
from openstudio.document.doc import Document
from openstudio.timeline.sequence import Timeline

_REPO_ROOT: Path = Path(__file__).resolve().parents[1]
_EXPORT_FORMATS: tuple[str, ...] = ("PNG", "SVG", "PDF", "DOCX", "GIF", "MP4")


class _EventBridge(QObject):
    """Thread-safe Qt signal bridge forwarding ``ViewportEvent`` objects to the UI thread."""

    event_received = Signal(object)


class _InteractivePreviewLabel(QLabel):
    """Interactive stage label emitting canvas drag events for bidirectional co-editing."""

    def __init__(
        self,
        text: str,
        *,
        on_drag_finished: Callable[[QPoint, QPoint], None] | None = None,
    ) -> None:
        super().__init__(text)
        self._drag_start: QPoint | None = None
        self._on_drag_finished = on_drag_finished

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """Record drag origin on left mouse press."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """Emit drag delta to the Studio Workstation on left mouse release."""
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._drag_start is not None
            and self._on_drag_finished is not None
        ):
            end_pt = event.position().toPoint()
            if (end_pt - self._drag_start).manhattanLength() >= 2:
                self._on_drag_finished(self._drag_start, end_pt)
        self._drag_start = None
        super().mouseReleaseEvent(event)


def _format_node_snippet(kind: str, node: dict[str, Any]) -> str:
    """Build a copyable Python snippet and property summary for a selected node."""
    node_id = str(node.get("id", "node"))
    node_type = str(node.get("type", "Node"))
    bounds = node.get("bounds") or {}
    lines = [
        f"# {node_type}: {node_id}",
        f"# Rect: x={bounds.get('x', 0):.1f}, y={bounds.get('y', 0):.1f}, "
        f"w={bounds.get('width', 0):.1f}, h={bounds.get('height', 0):.1f}",
    ]
    if "font_size" in node:
        lines.append(
            f"# Typography: size={node.get('font_size')}px, "
            f"family={node.get('font_family', 'sans')}, color={node.get('color', '#0F172A')}"
        )
    if "start" in node and "end" in node:
        lines.append(f"# Timing: {node.get('start', 0.0):.2f}s .. {node.get('end', 0.0):.2f}s")

    if kind == "canvas":
        lines.append(f'canvas.update_layer("{node_id}", opacity={node.get("opacity", 1.0)})')
    elif kind == "document":
        lines.append(f'# Document block "{node_id}" ({node_type})')
        lines.append(f'state = doc.inspect_state()  # inspect "{node_id}" bounds')
    elif kind == "timeline":
        lines.append(f'# Timeline clip "{node_id}"')
        lines.append("frame = timeline.render_frame(0.5)")
    return "\n".join(lines)


class OpenStudioViewportWindow(QMainWindow):
    """Bidirectional PySide6 Studio Workstation for Canvas, Document, and Timeline co-editing.

    Features live WebSocket observation, direct click-and-drag layer manipulation with snap
    guides, editable property spinboxes (``X``, ``Y``, ``Width``, ``Height``, ``Opacity``,
    ``Font Size``, ``Color``), Undo/Redo history navigation, BrandTheme live switcher,
    Recipe Launcher (``01``–``05``), a live **Copy Python Code** generator panel, and
    multi-format export (``PNG``, ``SVG``, ``PDF``, ``DOCX``, ``GIF``, ``MP4``).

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
        self.setWindowTitle("OpenStudio Studio Workstation (Bidirectional Co-Editor)")
        self.resize(1560, 920)

        self._page_pixmaps: list[QPixmap] = []
        self._page_index: int = 0
        self._event_count: int = 0
        self._event_history: list[ViewportEvent] = []
        self._history_cursor: int = -1
        self._last_event: ViewportEvent | None = None
        self._node_index: dict[str, dict[str, Any]] = {}
        self._selected_node_id: str | None = None
        self._attached_artifact: Canvas | Document | Timeline | None = None
        self._zoom_mode: str = "Fit"
        self._playing: bool = False
        self._active_theme_name: str = "midnight_pro"

        self._play_timer = QTimer(self)
        self._play_timer.setInterval(120)
        self._play_timer.timeout.connect(self._advance_playback_frame)

        self._bridge = _EventBridge(self)
        self._bridge.event_received.connect(self.apply_event)

        self._hub = ViewportHubClient(
            host=host,
            port=port,
            on_event=self._bridge.event_received.emit,
        )

        # Left pane: Scene / Document / Timeline Tree
        self.tree_widget = QTreeWidget()
        self.tree_widget.setHeaderLabels(["Node / ID", "Type", "Geometry / Timing"])
        self.tree_widget.itemSelectionChanged.connect(self._on_tree_selection_changed)

        # Center pane: Interactive Toolbar + Interactive Preview Stage + Scrubber
        center_container = QWidget()
        center_layout = QVBoxLayout(center_container)

        toolbar = QHBoxLayout()
        self.undo_btn = QPushButton("Undo")
        self.redo_btn = QPushButton("Redo")
        self.undo_btn.clicked.connect(self.undo_history)
        self.redo_btn.clicked.connect(self.redo_history)

        self.theme_combo = QComboBox()
        self.theme_combo.addItems(list(BrandTheme.list_presets()))
        self.theme_combo.currentTextChanged.connect(self.apply_brand_theme)

        self.recipe_combo = QComboBox()
        self.recipe_combo.addItems(self._discover_recipes())
        self.run_recipe_btn = QPushButton("Run Recipe")
        self.run_recipe_btn.clicked.connect(self._run_selected_recipe)

        self.zoom_combo = QComboBox()
        self.zoom_combo.addItems(["Fit", "100%", "200%"])
        self.zoom_combo.currentTextChanged.connect(self.set_zoom_mode)

        self.export_format_combo = QComboBox()
        self.export_format_combo.addItems(list(_EXPORT_FORMATS))
        self.export_btn = QPushButton("Export Artifact")
        self.export_btn.clicked.connect(self._export_via_dialog)

        toolbar.addWidget(self.undo_btn)
        toolbar.addWidget(self.redo_btn)
        toolbar.addWidget(QLabel("Theme:"))
        toolbar.addWidget(self.theme_combo)
        toolbar.addWidget(QLabel("Recipe:"))
        toolbar.addWidget(self.recipe_combo)
        toolbar.addWidget(self.run_recipe_btn)
        toolbar.addStretch(1)
        toolbar.addWidget(QLabel("Zoom:"))
        toolbar.addWidget(self.zoom_combo)
        toolbar.addWidget(self.export_format_combo)
        toolbar.addWidget(self.export_btn)

        self.status_label = QLabel("Waiting for headless OpenStudio transactions...")

        self.preview_label = _InteractivePreviewLabel(
            "No preview frame yet", on_drag_finished=self._handle_stage_drag
        )
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumSize(480, 320)
        self.preview_label.setStyleSheet("background-color: #020617; padding: 8px;")

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setWidget(self.preview_label)

        nav_row = QHBoxLayout()
        self.prev_btn = QPushButton("Prev Page")
        self.play_btn = QPushButton("Play")
        self.next_btn = QPushButton("Next Page")
        self.frame_slider = QSlider(Qt.Orientation.Horizontal)
        self.frame_slider.setMinimum(0)
        self.frame_slider.setMaximum(0)
        self.page_label = QLabel("Frame 0 / 0")
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.prev_btn.clicked.connect(self._prev_page)
        self.play_btn.clicked.connect(self.toggle_playback)
        self.next_btn.clicked.connect(self._next_page)
        self.frame_slider.valueChanged.connect(self.set_frame_index)

        nav_row.addWidget(self.prev_btn)
        nav_row.addWidget(self.play_btn)
        nav_row.addWidget(self.frame_slider, 1)
        nav_row.addWidget(self.page_label)
        nav_row.addWidget(self.next_btn)

        center_layout.addLayout(toolbar)
        center_layout.addWidget(self.status_label)
        center_layout.addWidget(self.scroll_area, 1)
        center_layout.addLayout(nav_row)

        # Right pane: Editable Properties + Copy Python Code + Self-Repair Diff Console
        right_splitter = QSplitter(Qt.Orientation.Vertical)

        prop_panel = QWidget()
        prop_layout = QVBoxLayout(prop_panel)
        form = QFormLayout()
        self.prop_x = QDoubleSpinBox()
        self.prop_x.setRange(-4000.0, 8000.0)
        self.prop_y = QDoubleSpinBox()
        self.prop_y.setRange(-4000.0, 8000.0)
        self.prop_w = QDoubleSpinBox()
        self.prop_w.setRange(1.0, 8000.0)
        self.prop_h = QDoubleSpinBox()
        self.prop_h.setRange(1.0, 8000.0)
        self.prop_opacity = QDoubleSpinBox()
        self.prop_opacity.setRange(0.0, 1.0)
        self.prop_opacity.setSingleStep(0.05)
        self.prop_font_size = QSpinBox()
        self.prop_font_size.setRange(6, 256)
        self.prop_color = QLineEdit("#F8FAFC")
        self.apply_props_btn = QPushButton("Apply Property Edits")
        self.apply_props_btn.clicked.connect(self.apply_property_edits)

        form.addRow("X:", self.prop_x)
        form.addRow("Y:", self.prop_y)
        form.addRow("Width:", self.prop_w)
        form.addRow("Height:", self.prop_h)
        form.addRow("Opacity:", self.prop_opacity)
        form.addRow("Font Size:", self.prop_font_size)
        form.addRow("Color:", self.prop_color)
        prop_layout.addLayout(form)
        prop_layout.addWidget(self.apply_props_btn)

        self.property_inspector = QPlainTextEdit()
        self.property_inspector.setReadOnly(True)
        self.property_inspector.setPlaceholderText(
            "Property & Code Inspector: select any layer, block, or clip..."
        )
        prop_layout.addWidget(self.property_inspector, 1)

        code_panel = QWidget()
        code_layout = QVBoxLayout(code_panel)
        self.copy_code_btn = QPushButton("Copy Python Code")
        self.copy_code_btn.clicked.connect(self._copy_python_code_to_clipboard)
        self.code_view = QPlainTextEdit()
        self.code_view.setReadOnly(True)
        self.code_view.setPlaceholderText("Live generated OpenStudio Python SDK code...")
        code_layout.addWidget(self.copy_code_btn)
        code_layout.addWidget(self.code_view, 1)

        self.diff_console = QPlainTextEdit()
        self.diff_console.setReadOnly(True)
        self.diff_console.setPlaceholderText(
            "Self-Repair Diff Inspector: transaction commits, diffs, and caught exceptions..."
        )

        right_splitter.addWidget(prop_panel)
        right_splitter.addWidget(code_panel)
        right_splitter.addWidget(self.diff_console)
        right_splitter.setSizes([340, 260, 240])

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.tree_widget)
        splitter.addWidget(center_container)
        splitter.addWidget(right_splitter)
        splitter.setSizes([280, 820, 460])
        self.setCentralWidget(splitter)

        self.apply_brand_theme(self._active_theme_name)

        if auto_start_hub:
            self._hub.start()
            self.status_label.setText(f"Listening on {self._hub.uri} (Bidirectional Studio)")

    @staticmethod
    def _discover_recipes() -> list[str]:
        recipes_dir = _REPO_ROOT / "agent_kit" / "recipes"
        if not recipes_dir.exists():
            return []
        return sorted(p.name for p in recipes_dir.glob("*.py") if p.name != "__init__.py")

    @property
    def bound_port(self) -> int:
        """Return the active TCP port bound by the embedded WebSocket hub."""
        return self._hub.bound_port

    @property
    def event_count(self) -> int:
        """Return total number of ``ViewportEvent`` frames applied to the window."""
        return self._event_count

    @property
    def zoom_mode(self) -> str:
        """Return the active preview zoom mode (``'Fit'``, ``'100%'``, or ``'200%'``)."""
        return self._zoom_mode

    @property
    def active_theme_name(self) -> str:
        """Return the active ``BrandTheme`` preset name applied to the workstation UI."""
        return self._active_theme_name

    @property
    def is_playing(self) -> bool:
        """Return ``True`` while timeline frame playback is active."""
        return self._playing

    @property
    def preview_pixmap(self) -> QPixmap:
        """Return the currently displayed preview ``QPixmap`` (or a null pixmap)."""
        if 0 <= self._page_index < len(self._page_pixmaps):
            return self._page_pixmaps[self._page_index]
        return QPixmap()

    def attach_artifact(self, artifact: Canvas | Document | Timeline) -> None:
        """Bind a live in-memory ``Canvas``, ``Document``, or ``Timeline`` for co-editing."""
        self._attached_artifact = artifact
        self._sync_from_attached_artifact("attach")

    def _sync_from_attached_artifact(self, label: str) -> None:
        art = self._attached_artifact
        if art is None:
            return
        state = art.inspect_state()
        kind = str(state.get("kind", "canvas"))
        pages_b64: list[str] = []
        if isinstance(art, Canvas):
            buf = io.BytesIO()
            art.render_image().save(buf, format="PNG")
            pages_b64 = [base64.b64encode(buf.getvalue()).decode("ascii")]
        elif isinstance(art, Document):
            for img in art.render_pages_images(dpi=96):
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                pages_b64.append(base64.b64encode(buf.getvalue()).decode("ascii"))
        elif isinstance(art, Timeline):
            buf = io.BytesIO()
            art.render_image().save(buf, format="PNG")
            pages_b64 = [base64.b64encode(buf.getvalue()).decode("ascii")]

        event = ViewportEvent(
            event_type="state_committed",
            artifact_id=art.id,
            artifact_kind=kind,
            version=art.version,
            timestamp=0.0,
            label=label,
            state=state,
            preview_png_b64=pages_b64[0] if pages_b64 else None,
            pages_png_b64=pages_b64,
        )
        self.apply_event(event)
        if self._selected_node_id and self._selected_node_id in self._node_index:
            self.inspect_node(self._selected_node_id)

    def drag_layer(
        self,
        layer_id: str,
        dx: float,
        dy: float,
        *,
        snap_grid: float = 8.0,
    ) -> Rect:
        """Move ``layer_id`` on the attached ``Canvas`` inside an undoable transaction."""
        if not isinstance(self._attached_artifact, Canvas):
            raise RuntimeError("drag_layer requires an attached openstudio.Canvas.")
        canvas = self._attached_artifact
        layer = canvas.get_layer(layer_id)
        raw_x = layer.x + float(dx)
        raw_y = layer.y + float(dy)
        new_x = round(raw_x / snap_grid) * snap_grid if snap_grid > 0.0 else raw_x
        new_y = round(raw_y / snap_grid) * snap_grid if snap_grid > 0.0 else raw_y
        with canvas.transaction("drag_layer", validate_bounds=False):
            canvas.update_layer(layer_id, x=new_x, y=new_y)
        self._selected_node_id = layer_id
        self._sync_from_attached_artifact("drag_layer")
        self.status_label.setText(f"Snapped '{layer_id}' -> ({new_x:.1f}, {new_y:.1f})")
        return canvas.get_layer(layer_id).bounds

    def _handle_stage_drag(self, start_pt: QPoint, end_pt: QPoint) -> None:
        if not isinstance(self._attached_artifact, Canvas):
            return
        dx = float(end_pt.x() - start_pt.x())
        dy = float(end_pt.y() - start_pt.y())
        target_id = self._selected_node_id
        if target_id is None and self._attached_artifact.layers:
            target_id = self._attached_artifact.layers[-1].id
        if target_id is not None:
            self.drag_layer(target_id, dx, dy)

    def apply_property_edits(self) -> bool:
        """Apply spinbox property edits to the selected layer on the attached ``Canvas``."""
        if not isinstance(self._attached_artifact, Canvas) or self._selected_node_id is None:
            return False
        canvas = self._attached_artifact
        layer = canvas.get_layer(self._selected_node_id)
        changes: dict[str, Any] = {
            "x": float(self.prop_x.value()),
            "y": float(self.prop_y.value()),
            "opacity": float(self.prop_opacity.value()),
        }
        if isinstance(layer, TextLayer):
            changes["font_size"] = int(self.prop_font_size.value())
            if self.prop_color.text().strip().startswith("#"):
                changes["color"] = self.prop_color.text().strip()
        else:
            changes["width"] = float(self.prop_w.value())
            changes["height"] = float(self.prop_h.value())
            if hasattr(layer, "fill") and self.prop_color.text().strip().startswith("#"):
                changes["fill"] = self.prop_color.text().strip()
        with canvas.transaction("inspector_edit", validate_bounds=False):
            canvas.update_layer(layer.id, **changes)
        self._sync_from_attached_artifact("inspector_edit")
        return True

    def generated_python_code(self) -> str:
        """Return the live runnable Python SDK script emitted for the current state."""
        return self.code_view.toPlainText()

    def _copy_python_code_to_clipboard(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.code_view.toPlainText())
            self.status_label.setText("Copied runnable OpenStudio Python code to clipboard.")

    def apply_brand_theme(self, theme_name: str) -> BrandTheme:
        """Apply a built-in ``BrandTheme`` preset to the Studio Workstation chrome."""
        theme = BrandTheme.resolve(theme_name)
        self._active_theme_name = theme.name
        self.setStyleSheet(
            f"QMainWindow, QWidget {{ background-color: {theme.background}; "
            f"color: {theme.text_primary}; }}"
            f"QTreeWidget, QPlainTextEdit, QScrollArea {{ "
            f"background-color: {theme.surface}; border: 1px solid {theme.secondary}; }}"
            f"QPushButton, QComboBox {{ background-color: {theme.surface}; padding: 5px 10px; "
            f"border: 1px solid {theme.primary}; border-radius: 4px; "
            f"color: {theme.text_primary}; }}"
            f"QPushButton:hover {{ background-color: {theme.primary}; color: #FFFFFF; }}"
        )
        return theme

    def undo_history(self) -> bool:
        """Step backward through attached artifact undo stack or received event history."""
        if self._attached_artifact is not None and self._attached_artifact.undo():
            self._sync_from_attached_artifact("undo")
            return True
        if self._history_cursor <= 0:
            return False
        self._history_cursor -= 1
        self._render_event_snapshot(self._event_history[self._history_cursor])
        return True

    def redo_history(self) -> bool:
        """Step forward through attached artifact redo stack or received event history."""
        if self._attached_artifact is not None and self._attached_artifact.redo():
            self._sync_from_attached_artifact("redo")
            return True
        if self._history_cursor + 1 >= len(self._event_history):
            return False
        self._history_cursor += 1
        self._render_event_snapshot(self._event_history[self._history_cursor])
        return True

    def inspect_node(self, node_id: str) -> str:
        """Populate the Property & Code Inspector and spinboxes for ``node_id``."""
        self._selected_node_id = node_id
        node = self._node_index.get(node_id)
        if node is None:
            text = f"# Node {node_id!r} not found in current state snapshot."
        else:
            kind = self._last_event.artifact_kind if self._last_event is not None else "canvas"
            text = _format_node_snippet(kind, node)
            bounds = node.get("bounds") or {}
            self.prop_x.setValue(float(node.get("x", bounds.get("x", 0.0))))
            self.prop_y.setValue(float(node.get("y", bounds.get("y", 0.0))))
            self.prop_w.setValue(max(1.0, float(node.get("width", bounds.get("width", 100.0)))))
            self.prop_h.setValue(max(1.0, float(node.get("height", bounds.get("height", 100.0)))))
            self.prop_opacity.setValue(float(node.get("opacity", 1.0)))
            self.prop_font_size.setValue(int(node.get("font_size", 24)))
            col = node.get("color") or (
                node.get("fill") if isinstance(node.get("fill"), str) else "#F8FAFC"
            )
            self.prop_color.setText(str(col))
        self.property_inspector.setPlainText(text)
        return text

    def _on_tree_selection_changed(self) -> None:
        items = self.tree_widget.selectedItems()
        if not items:
            return
        node_id = items[0].text(0)
        if node_id in self._node_index:
            self.inspect_node(node_id)

    def launch_recipe(self, recipe_name: str) -> Path:
        """Launch a golden recipe script in a background subprocess and return its path."""
        recipe_path = _REPO_ROOT / "agent_kit" / "recipes" / recipe_name
        if not recipe_path.exists():
            raise FileNotFoundError(f"Recipe script not found: {recipe_path}")
        subprocess.Popen([sys.executable, str(recipe_path)], cwd=str(_REPO_ROOT))  # noqa: S603
        self.status_label.setText(f"Launched recipe: {recipe_name}")
        return recipe_path

    def _run_selected_recipe(self) -> None:
        name = self.recipe_combo.currentText()
        if name:
            self.launch_recipe(name)

    def set_zoom_mode(self, mode: str) -> None:
        """Switch preview scaling mode between ``'Fit'``, ``'100%'``, and ``'200%'``."""
        if mode in {"Fit", "100%", "200%"}:
            self._zoom_mode = mode
            self._render_active_page()

    def toggle_playback(self) -> bool:
        """Toggle timeline frame playback on/off and return the new playing state."""
        if self._playing:
            self._playing = False
            self._play_timer.stop()
            self.play_btn.setText("Play")
        else:
            self._playing = True
            self._play_timer.start()
            self.play_btn.setText("Pause")
        return self._playing

    def _advance_playback_frame(self) -> None:
        if not self._page_pixmaps:
            return
        next_idx = (self._page_index + 1) % len(self._page_pixmaps)
        self.set_frame_index(next_idx)

    def set_frame_index(self, index: int) -> None:
        """Jump to a specific document page or timeline frame index."""
        if not self._page_pixmaps:
            return
        clamped = max(0, min(len(self._page_pixmaps) - 1, int(index)))
        self._page_index = clamped
        if self.frame_slider.value() != clamped:
            self.frame_slider.blockSignals(True)
            self.frame_slider.setValue(clamped)
            self.frame_slider.blockSignals(False)
        self._render_active_page()

    def export_current_frame(self, path: str | Path) -> Path:
        """Save the currently visible preview pixmap to ``path`` as a PNG file."""
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        pix = self.preview_pixmap
        if pix.isNull():
            raise RuntimeError("No preview frame available to export.")
        pix.save(str(out), "PNG")
        return out.resolve()

    def export_artifact(self, path: str | Path, fmt: str = "PNG") -> Path:
        """Export the current preview frame or attached artifact in ``fmt``."""
        key = fmt.strip().upper()
        if key not in _EXPORT_FORMATS:
            raise ValueError(f"Unsupported format {fmt!r}. Expected one of {_EXPORT_FORMATS}.")
        if isinstance(self._attached_artifact, Canvas):
            if key == "PNG":
                return self._attached_artifact.export_png(path)
            if key == "SVG":
                return self._attached_artifact.export_svg(path)
        elif isinstance(self._attached_artifact, Document):
            if key == "PDF":
                return self._attached_artifact.export_pdf(path)
            if key == "DOCX":
                return self._attached_artifact.export_docx(path)
        elif isinstance(self._attached_artifact, Timeline):
            if key == "GIF":
                return self._attached_artifact.export_gif(path)
            if key == "MP4":
                return self._attached_artifact.export_mp4(path)
        if key == "PNG":
            return self.export_current_frame(path)
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "export_format": key,
            "artifact_id": self._last_event.artifact_id if self._last_event else None,
            "state": self._last_event.state if self._last_event else {},
        }
        out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return out.resolve()

    def _export_via_dialog(self) -> None:
        fmt = self.export_format_combo.currentText() or "PNG"
        ext = fmt.lower()
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            f"Export OpenStudio Artifact ({fmt})",
            f"openstudio_export.{ext}",
            f"{fmt} Files (*.{ext})",
        )
        if file_path:
            self.export_artifact(file_path, fmt=fmt)

    def apply_event(self, event: ViewportEvent) -> None:
        """Apply an incoming ``ViewportEvent`` to the preview, tree, code view, and diff panes."""
        self._event_count += 1
        if self._history_cursor + 1 < len(self._event_history):
            del self._event_history[self._history_cursor + 1 :]
        self._event_history.append(event)
        self._history_cursor = len(self._event_history) - 1
        self._render_event_snapshot(event)
        self._append_diff_log(event)

    def _render_event_snapshot(self, event: ViewportEvent) -> None:
        self._last_event = event
        self.status_label.setText(
            f"{event.artifact_kind.upper()} '{event.artifact_id}' | "
            f"v{event.version} | {event.event_type} ({event.label})"
        )
        self._populate_tree(event.state)
        self._update_preview_frames(event)
        self.code_view.setPlainText(emit_python_code(event.state))

    def _populate_tree(self, state: dict[str, Any]) -> None:
        self.tree_widget.clear()
        self._node_index.clear()
        kind = state.get("kind", "artifact")
        root = QTreeWidgetItem(
            [str(state.get("id", "unknown")), str(kind), f"v{state.get('version', 0)}"]
        )
        self.tree_widget.addTopLevelItem(root)

        if kind == "canvas":
            for layer in state.get("layers", []):
                lid = str(layer.get("id"))
                self._node_index[lid] = layer
                bounds = layer.get("bounds", {})
                geom = (
                    f"({bounds.get('x', 0):.0f}, {bounds.get('y', 0):.0f}, "
                    f"{bounds.get('width', 0):.0f}x{bounds.get('height', 0):.0f})"
                )
                QTreeWidgetItem(root, [lid, str(layer.get("type")), geom])
        elif kind == "document":
            for page in state.get("pages", []):
                page_item = QTreeWidgetItem(
                    root,
                    [f"Page {int(page.get('index', 0)) + 1}", "Page", str(page.get("background"))],
                )
                for block in page.get("blocks", []):
                    bid = str(block.get("id"))
                    self._node_index[bid] = block
                    bounds = block.get("bounds") or {}
                    geom = (
                        f"({bounds.get('x', 0):.0f}, {bounds.get('y', 0):.0f}, "
                        f"{bounds.get('width', 0):.0f}x{bounds.get('height', 0):.0f})"
                        if bounds
                        else "unsolved"
                    )
                    QTreeWidgetItem(page_item, [bid, str(block.get("type")), geom])
        elif kind == "timeline":
            for track in state.get("tracks", []):
                tr_item = QTreeWidgetItem(
                    root, [str(track.get("id")), "Track", f"z={track.get('z_index', 0)}"]
                )
                for clip in track.get("clips", []):
                    cid = str(clip.get("id"))
                    self._node_index[cid] = clip
                    timing = f"{clip.get('start', 0):.2f}s..{clip.get('end', 0):.2f}s"
                    QTreeWidgetItem(tr_item, [cid, "Clip", timing])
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
            self.frame_slider.blockSignals(True)
            self.frame_slider.setMaximum(max(0, len(frames) - 1))
            self.frame_slider.setValue(self._page_index)
            self.frame_slider.blockSignals(False)
            self._render_active_page()

    def _render_active_page(self) -> None:
        if not self._page_pixmaps:
            self.page_label.setText("Frame 0 / 0")
            return
        pix = self._page_pixmaps[self._page_index]
        if self._zoom_mode == "100%":
            shown = pix
        elif self._zoom_mode == "200%":
            shown = pix.scaled(
                pix.width() * 2,
                pix.height() * 2,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        else:
            shown = pix.scaled(
                self.scroll_area.viewport().size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        self.preview_label.setPixmap(shown)
        unit = (
            "Frame"
            if (self._last_event and self._last_event.artifact_kind == "timeline")
            else "Page"
        )
        self.page_label.setText(f"{unit} {self._page_index + 1} / {len(self._page_pixmaps)}")

    def _prev_page(self) -> None:
        if self._page_index > 0:
            self.set_frame_index(self._page_index - 1)

    def _next_page(self) -> None:
        if self._page_index + 1 < len(self._page_pixmaps):
            self.set_frame_index(self._page_index + 1)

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
                f"  !SELF-REPAIR DIAGNOSTIC [{event.diagnostics.get('code', 'ERR')}]: "
                f"{event.diagnostics.get('message', '')}"
            )
            if event.diagnostics.get("remediation"):
                lines.append(f"  -> Fix: {event.diagnostics['remediation']}")
        self.diff_console.appendPlainText("\n".join(lines))

    def shutdown(self) -> None:
        """Stop playback timer and embedded WebSocket hub cleanly."""
        self._play_timer.stop()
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
    """Launch the optional PySide6 Studio Workstation window."""
    app_args = list(argv) if argv is not None else sys.argv
    app = QApplication.instance() or QApplication(app_args)
    assert isinstance(app, QApplication)
    window = OpenStudioViewportWindow(host=host, port=port)
    window.show()
    return int(app.exec())


def _main() -> int:
    parser = argparse.ArgumentParser(description="OpenStudio Studio Workstation")
    parser.add_argument("--host", default="127.0.0.1", help="WebSocket bind host")
    parser.add_argument("--port", type=int, default=8765, help="WebSocket bind port")
    args = parser.parse_args()
    return launch_viewport(host=args.host, port=args.port)


if __name__ == "__main__":
    raise SystemExit(_main())

__all__ = ["OpenStudioViewportWindow", "launch_viewport"]
