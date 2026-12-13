"""Phase 11 tests: collision-free uvx packaging, openstudio setup CLI, and Studio GUI UX polish."""

from __future__ import annotations

import base64
import io
import os
import tomllib
from pathlib import Path

from PIL import Image

from openstudio.cli import build_mcp_client_config, run_setup
from openstudio.cli import main as cli_main
from openstudio.core.ipc import ViewportEvent

_REPO_ROOT = Path(__file__).resolve().parents[1]


def test_pyproject_uvx_packaging_and_core_footprint() -> None:
    """Verify collision-free openstudio-design metadata, entry points, and <= 150 MB core size."""
    data = tomllib.loads((_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]
    assert project["name"] == "openstudio-design"
    scripts = project["scripts"]
    assert scripts["openstudio"] == "openstudio.cli:main"
    assert scripts["openstudio-mcp"] == "openstudio.mcp_server:run_stdio_server"
    assert scripts["openstudio-design-mcp"] == "openstudio.mcp_server:run_stdio_server"

    core_deps = " ".join(project["dependencies"]).lower()
    assert "pyside6" not in core_deps
    assert "playwright" not in core_deps
    assert "pyside6" in " ".join(project["optional-dependencies"]["desktop"]).lower()

    # Core openstudio/ source + bundled assets footprint must stay <= 150 MB
    total_bytes = sum(
        p.stat().st_size for p in (_REPO_ROOT / "openstudio").rglob("*") if p.is_file()
    )
    assert total_bytes / (1024 * 1024) <= 150.0


def test_openstudio_setup_check_and_uvx_mcp_config(capsys: object) -> None:
    """Verify `openstudio setup --check` and `init-mcp --uvx` emit valid structured JSON."""
    report = run_setup(check=True, install_browser=False)
    assert report["package_name"] == "openstudio-design"
    assert report["import_name"] == "openstudio"
    assert report["typst_ready"] is True
    assert report["mitex_vendored"] is True
    assert report["bundled_fonts_ready"] is True
    assert report["uvx_mcp_command"] == "uvx openstudio-design-mcp"

    rc = cli_main(["setup", "--check"])
    assert rc == 0

    cfg = build_mcp_client_config("claude", use_uvx=True)
    server = cfg["mcpServers"]["openstudio"]  # type: ignore[index]
    assert server["command"] == "uvx"
    assert server["args"] == ["openstudio-design-mcp"]


def test_studio_gui_v3_ux_buckets_pipeline_shortcuts_and_peak_end(tmp_path: Path) -> None:
    """Smoke-test Miller's 4 buckets, pipeline bar, shortcuts, and contact-sheet export."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from desktop_app.main import OpenStudioViewportWindow

    app = QApplication.instance() or QApplication([])
    assert app is not None
    win = OpenStudioViewportWindow(auto_start_hub=False)
    try:
        # Miller's Law: 4 curated buckets
        editorial = win.filter_styles_by_bucket("Editorial")
        tech = win.filter_styles_by_bucket("Tech/Data")
        assert "SwissEditorial" in editorial
        assert "MidnightPro" in tech
        assert len(editorial) <= 5

        # Jakob's Law: keyboard shortcuts + zoom stepping
        assert len(win._shortcuts) >= 6
        assert win.zoom_in() == "100%"
        assert win.zoom_in() == "200%"
        assert win.zoom_out() == "100%"

        # Goal-Gradient pipeline advances on events
        assert win.pipeline_stage == "1. Plan"
        buf = io.BytesIO()
        Image.new("RGBA", (320, 180), (15, 23, 42, 255)).save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        diag_event = ViewportEvent(
            event_type="rollback",
            artifact_kind="canvas",
            artifact_id="demo",
            version=1,
            label="contrast_fix",
            timestamp=1700000000.0,
            state={"kind": "canvas", "id": "demo", "version": 1, "layers": []},
            preview_png_b64=b64,
            diagnostics={"code": "OS-E003", "message": "LowContrast"},
        )
        win.apply_event(diag_event)
        assert win.pipeline_stage == "3. auto_fix()"

        clean_event = ViewportEvent(
            event_type="commit",
            artifact_kind="canvas",
            artifact_id="demo",
            version=2,
            label="ready",
            timestamp=1700000001.0,
            state={"kind": "canvas", "id": "demo", "version": 2, "layers": []},
            preview_png_b64=b64,
        )
        win.apply_event(clean_event)
        assert win.pipeline_stage == "4. Ready"

        # Peak-End: Copy to Clipboard & Export Contact Sheet
        assert win.copy_preview_to_clipboard() is True
        sheet = win.export_contact_sheet_png(tmp_path / "studio_sheet.png")
        assert sheet.exists() and sheet.stat().st_size > 1000
    finally:
        win.shutdown()
        win.close()
