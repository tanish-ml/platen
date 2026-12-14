"""Tests for Phase 4: Turn-1 Performance Budget (< 1.5s warm) & Progressive MCP Ergonomics."""

from __future__ import annotations

import asyncio
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import pytest

from openstudio.cli import main as cli_main
from openstudio.core.fonts import FontRegistry
from openstudio.core.perf import TURN1_WARM_BUDGET_MS, benchmark_turn1_render
from openstudio.mcp_server import WorkspaceRuntime, create_mcp_server
from openstudio.sandbox import SandboxPolicy


def test_turn1_warm_render_budget_and_css_font_face_memoization() -> None:
    """Verify @font-face rules memoize per process and warm Turn-1 render stays < 1500ms."""
    css_a = FontRegistry.css_font_face_rules()
    css_b = FontRegistry.css_font_face_rules()
    assert css_a is css_b

    perf = benchmark_turn1_render()
    assert perf["warm_ms"] < TURN1_WARM_BUDGET_MS
    assert perf["within_1500ms_budget"] is True
    assert perf["cache_hits"] >= 1


def test_mcp_plan_design_and_render_and_audit_zero_stdout_leakage(tmp_path: Path) -> None:
    """Verify MCP plan_design & render_and_audit run cleanly in asyncio with zero stdout leak."""
    out_png = tmp_path / "mcp_v3_probe.png"
    runtime = WorkspaceRuntime(
        preview_dir=tmp_path,
        enable_ipc=False,
        sandbox_policy=SandboxPolicy(allowed_root=tmp_path),
    )
    server = create_mcp_server(runtime=runtime)
    tools: dict[str, Any] = server._tool_manager._tools  # type: ignore[attr-defined]
    assert "plan_design" in tools
    assert "render_and_audit" in tools

    async def _run() -> tuple[dict[str, Any], dict[str, Any]]:
        plan_raw = await server.call_tool(
            "plan_design",
            {"intent": "Deep space satellite telemetry dossier", "medium": "poster"},
        )
        plan_text = _extract_tool_text(plan_raw)
        plan_data = json.loads(plan_text)

        script = (
            "from openstudio import Canvas\n"
            "print('isolated subprocess stdout')\n"
            "c = Canvas(480, 240, background='#0B1120', id='mcp_v3')\n"
            "with c.transaction('draw', validate_bounds=False):\n"
            '    c.add_html_block(\'<div class="p-6 bg-surface rounded-2xl">'
            '<os-icon name="zap" size="20" /><span>OK</span></div>\', '
            "x=0, y=0, width=480, height=240, style='MidnightPro')\n"
            f"c.export_png({str(out_png)!r})\n"
        )
        render_raw = await server.call_tool(
            "render_and_audit",
            {"script": script, "output_path": str(out_png), "contact_sheet": True},
        )
        render_data = json.loads(_extract_tool_text(render_raw))
        return plan_data, render_data

    stdout_buf = io.StringIO()
    with redirect_stdout(stdout_buf):
        plan_data, render_data = asyncio.run(_run())

    assert stdout_buf.getvalue() == "", f"MCP process leaked to stdout: {stdout_buf.getvalue()!r}"
    assert plan_data["medium"] == "poster"
    assert len(plan_data["idioms"]) == 3
    assert render_data["ok"] is True
    assert out_png.is_file()
    assert render_data["contact_sheet_path"] is not None
    assert Path(render_data["contact_sheet_path"]).is_file()


@pytest.mark.slow
def test_openstudio_doctor_reports_turn1_perf() -> None:
    """Verify openstudio doctor includes turn1_perf cold/warm timings and passes."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli_main(["doctor"])
    data = json.loads(buf.getvalue())
    assert rc == 0
    assert data["status"] == "OK"
    assert "turn1_perf" in data
    assert data["turn1_perf"]["within_1500ms_budget"] is True


def _extract_tool_text(raw: Any) -> str:
    """Normalize FastMCP call_tool return shape across mcp SDK versions."""
    if hasattr(raw, "content"):
        raw = raw.content
    if isinstance(raw, tuple):
        raw = raw[0]
    if isinstance(raw, list) and raw:
        item = raw[0]
        return str(getattr(item, "text", item))
    return str(getattr(raw, "text", raw))
