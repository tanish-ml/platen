"""Integration tests for ``openstudio.mcp_server`` and the unified ``openstudio`` CLI."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from openstudio.cli import main as cli_main
from openstudio.mcp_server import (
    WorkspaceRuntime,
    create_mcp_server,
    list_recipe_summaries,
    read_agents_manual,
    read_api_schema_text,
)


def test_workspace_runtime_execute_script_success_and_error(tmp_path: Path) -> None:
    """Verify WorkspaceRuntime executes scripts, exports previews, and formats errors."""
    rt = WorkspaceRuntime(preview_dir=tmp_path / "previews", enable_ipc=False)
    try:
        res = rt.execute_script(
            """
c = Canvas(400, 200, background="#0F172A", id="mcp_c")
with c.transaction("hero"):
    t = c.add_text("Hello MCP", font_size=28, color="#FFFFFF", id="t1")
    c.align_to(t.id, anchor=Anchor.CENTER)
print("rendered")
"""
        )
        assert res["ok"] is True
        assert "rendered" in res["stdout"]
        assert len(res["preview_paths"]) == 1
        assert Path(res["preview_paths"][0]).exists()
        assert res["workspace"]["artifact_count"] == 1

        # Verify Phase 14 export_artifact (SVG) from WorkspaceRuntime
        svg_res = rt.export_artifact("mcp_c", "svg", tmp_path / "mcp_c.svg")
        assert svg_res["ok"] is True
        assert Path(svg_res["path"]).exists()
        assert "<svg" in Path(svg_res["path"]).read_text(encoding="utf-8")

        # Trigger compiler-style SpatialBoundsError and verify structured diagnostics.
        err_res = rt.execute_script(
            """
with c.transaction("bad_edit"):
    c.add_shape("rect", x=390, y=10, width=100, height=40, id="oob")
"""
        )
        assert err_res["ok"] is False
        assert err_res["error"]["code"] == "OS-E001"
        assert "remediation" in err_res["error"]

        # Reset session cleanly.
        reset_res = rt.execute_script("print('fresh')", reset_session=True)
        assert reset_res["ok"] is True
        assert reset_res["workspace"]["artifact_count"] == 0
    finally:
        rt.close()


def test_mcp_server_registers_tools_and_resources(tmp_path: Path) -> None:
    """Verify FastMCP server registers all OpenStudio tools and resources."""
    rt = WorkspaceRuntime(preview_dir=tmp_path / "mcp_out", enable_ipc=False)
    try:
        server = create_mcp_server(runtime=rt)
        tools = asyncio.run(server.list_tools())
        tool_names = {tool.name for tool in tools}
        assert {
            "execute_script",
            "inspect_workspace",
            "get_api_schema",
            "list_recipes",
            "export_artifact",
            "list_brand_themes",
            "list_styles",
            "compose_style",
            "list_templates",
            "get_template_code",
            "get_design_brief",
            "install_pack",
            "verify_visual",
        } <= tool_names

        resources = asyncio.run(server.list_resources())
        uris = {str(res.uri) for res in resources}
        assert "openstudio://docs/agents" in uris
        assert "openstudio://schemas/canvas" in uris
        assert "openstudio://schemas/document" in uris

        assert "OpenStudio" in read_agents_manual()
        assert json.loads(read_api_schema_text("canvas"))["domain"] == "canvas"
        assert json.loads(read_api_schema_text("document"))["domain"] == "document"
        recipes = list_recipe_summaries()
        assert len(recipes) >= 3
    finally:
        rt.close()


def test_cli_doctor_schemas_and_run(tmp_path: Path, capsys: object) -> None:
    """Verify ``openstudio doctor``, ``openstudio schemas --verify``, and ``openstudio run``."""
    assert cli_main(["doctor"]) == 0
    assert cli_main(["schemas", "--verify"]) == 0

    script = tmp_path / "hello_os.py"
    script.write_text(
        "from openstudio import Canvas\nc = Canvas(100, 100)\nassert c.width == 100\n",
        encoding="utf-8",
    )
    assert cli_main(["run", str(script)]) == 0
    assert cli_main(["run", str(tmp_path / "missing.py")]) == 1
