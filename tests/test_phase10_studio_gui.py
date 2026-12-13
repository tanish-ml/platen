"""Offscreen PySide6 smoke tests for Phase 10 Single-Window Human + AI Studio GUI."""

from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from desktop_app.main import OpenStudioViewportWindow
from openstudio import Style, probe_host_environment


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    assert isinstance(app, QApplication)
    return app


def test_phase10_single_window_studio_two_modes_catalog_directives_and_style_save(
    tmp_path: Path,
) -> None:
    """Verify Phase 10 Studio GUI modes, catalog, Pack Manager, style save, and directives."""
    _ensure_qapp()
    window = OpenStudioViewportWindow(host="127.0.0.1", port=0, auto_start_hub=False)
    try:
        # 1. Left Rail: 15 Signature Styles, 8 Archetype Templates, and Pack Manager.
        assert window.style_catalog_list.count() == 15
        assert window.template_catalog_list.count() == 8
        assert window.pack_list.count() >= 4

        code = window.insert_template_starter("LaunchPoster", "Synthwave")
        assert "LaunchPoster" in code
        assert "Synthwave" in code
        assert "LaunchPoster" in window.code_view.toPlainText()

        pack_res = window.install_pack_from_gui(
            "lucide-core", offline=True, packs_dir=tmp_path / "gui_packs"
        )
        assert pack_res["installed"] is True

        # 2. Right Rail Two-Mode Switcher: Desktop App + MCP vs Desktop App + Local AI.
        assert window.ai_mode == "Desktop App + MCP"
        mcp_path = window.sync_mcp_config("antigravity", output_path=tmp_path / "agy_mcp.json")
        assert mcp_path.is_file()
        assert "openstudio" in json.loads(mcp_path.read_text(encoding="utf-8"))["mcpServers"]

        assert window.set_ai_mode("Desktop App + Local AI") == "Desktop App + Local AI"
        payload = window.build_local_ai_payload("Make a launch poster", task_type="poster")
        assert payload["design_brief"] is not None
        assert payload["design_brief"]["task_type"] == "poster"

        # 3. Synthesized Style 1-click saving to custom styles directory.
        remixed = Style.get("Synthwave").remix(palette="CyberNeon", name="GuiCustomMix")
        saved_style = window.save_custom_style(remixed, styles_dir=tmp_path / "styles")
        assert saved_style.is_file()
        assert json.loads(saved_style.read_text(encoding="utf-8"))["name"] == "GuiCustomMix"

        # 4. Directive Editor tab saves custom directive cleanly.
        window.directive_editor.setPlainText("# Custom Poster\n- Use bold Swiss typography.\n")
        saved_dir = window.save_active_directive(custom_dir=tmp_path / "directives")
        assert saved_dir.is_file()
        assert "Swiss typography" in saved_dir.read_text(encoding="utf-8")

        # 5. Confirm v2.0-beta <= 2 GB footprint budget.
        assert probe_host_environment().within_2gb_budget is True
    finally:
        window.shutdown()
        window.close()
