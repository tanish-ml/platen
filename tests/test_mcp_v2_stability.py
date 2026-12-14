"""Regression tests for MCP stdio stability and subprocess crash isolation on v2.0-alpha APIs."""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import os
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from openstudio.mcp_server import WorkspaceRuntime, create_mcp_server
from openstudio.sandbox import SandboxPolicy

pytestmark = pytest.mark.slow


def _extract_tool_json(call_result: Any) -> dict[str, Any]:
    """Decode the JSON string returned by ``MCPServer.call_tool(...)``."""
    if hasattr(call_result, "content"):
        blocks = call_result.content
    elif isinstance(call_result, tuple):
        blocks = call_result[0]
    else:
        blocks = call_result
    text = blocks[0].text
    parsed: dict[str, Any] = json.loads(text)
    return parsed


def test_mcp_forces_headless_env_vars() -> None:
    """Verify ``openstudio.mcp_server`` forces headless Qt and Matplotlib backends."""
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("MPLBACKEND") == "Agg"


def test_mcp_v2_alpha_stability_asyncio_zero_stdout_and_crash_recovery(
    tmp_path: Path,
) -> None:
    """Verify v2.0-alpha APIs run cleanly via MCP inside asyncio with zero stdout leakage."""
    smoke_png = tmp_path / "v2_alpha_smoke.png"
    policy = SandboxPolicy(
        allowed_root=tmp_path,
        extra_allowed_roots=(tmp_path / "previews",),
        timeout_seconds=15.0,
    )
    rt = WorkspaceRuntime(
        preview_dir=tmp_path / "previews",
        enable_ipc=False,
        sandbox_policy=policy,
    )
    server = create_mcp_server(runtime=rt)

    script = f"""
from openstudio import Canvas, MeshGradient, Style, SurfaceShader

st = Style.get("MidnightPro")
bg = MeshGradient(
    points=((0.0, 0.0, "#0B1120"), (1.0, 0.0, "#1E293B"), (0.5, 1.0, "#0F172A")),
    base_color="#0F172A",
)
c = Canvas(1080, 1350, background=bg, id="v2_smoke")
with c.transaction("build_v2_smoke", validate_bounds=True):
    c.add_surface_shader(SurfaceShader("grain", intensity=0.04, seed=7), id="grain")
    c.add_pill("V2.0 ALPHA", x=80, y=80, id="pill_badge")
    c.add_html_block(
        '<div class="p-4"><h2>OpenStudio v2</h2><p>Sandboxed HTML block</p></div>',
        x=80,
        y=180,
        width=520,
        height=160,
        style=st,
        id="html_card",
    )
    c.add_latex_block(r"E = mc^2", x=80, y=380, width=280, style=st, id="latex_eq")

report = c.audit_proportions()
c.export_png({str(smoke_png)!r})
print("SMOKE_OK", len(report.get("warnings", [])))
"""

    async def _run_mcp_sequence() -> tuple[
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
    ]:
        res_ok = _extract_tool_json(await server.call_tool("execute_script", {"code": script}))
        ws_after_ok = _extract_tool_json(await server.call_tool("inspect_workspace", {}))

        # Deliberate Python exception inside script must not break MCP server or workspace.
        res_err = _extract_tool_json(
            await server.call_tool(
                "execute_script",
                {"code": 'print("before boom")\nraise RuntimeError("deliberate boom")\n'},
            )
        )
        ws_after_err = _extract_tool_json(await server.call_tool("inspect_workspace", {}))

        # Deliberate SystemExit inside script must be caught cleanly by the worker.
        res_sysexit = _extract_tool_json(
            await server.call_tool("execute_script", {"code": "raise SystemExit(2)\n"})
        )

        # Simulate a hard native worker crash (process killed mid-session) and verify recovery.
        if rt._proc is not None:
            rt._proc.kill()
            rt._proc.wait(timeout=3.0)
        ws_after_crash = _extract_tool_json(await server.call_tool("inspect_workspace", {}))
        return res_ok, ws_after_ok, res_err, ws_after_err, res_sysexit, ws_after_crash

    parent_stdout = io.StringIO()
    try:
        with contextlib.redirect_stdout(parent_stdout):
            res_ok, ws_after_ok, res_err, ws_after_err, res_sysexit, ws_after_crash = asyncio.run(
                _run_mcp_sequence()
            )
    finally:
        rt.close()

    # (a) Zero raw stdout leakage on the MCP server process.
    assert parent_stdout.getvalue() == ""

    # (b) v2_alpha_smoke.png exported cleanly and script output was captured inside JSON.
    assert res_ok["ok"] is True, res_ok
    assert "SMOKE_OK" in res_ok["stdout"]
    assert smoke_png.is_file()
    with Image.open(smoke_png) as img:
        assert img.size == (1080, 1350)

    # (c) inspect_workspace succeeded immediately after v2 smoke script.
    assert ws_after_ok["artifact_count"] == 1
    assert "v2_smoke" in ws_after_ok["artifacts"]

    # (d) Deliberate failure, SystemExit, and hard worker kill all leave MCP alive & responsive.
    assert res_err["ok"] is False
    assert res_err["error"]["error_type"] == "RuntimeError"
    assert ws_after_err["artifact_count"] == 1

    assert res_sysexit["ok"] is False
    assert res_sysexit["error"]["error_type"] == "SystemExit"

    assert isinstance(ws_after_crash, dict)
    assert "artifact_count" in ws_after_crash
