"""Phase 5 tests: render_batch() warm multi-canvas isolation and render_and_audit() 2.0 MCP tool."""

from __future__ import annotations

import asyncio
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

from openstudio import Canvas, diff_visual
from openstudio.core.perf import render_batch
from openstudio.mcp_server import WorkspaceRuntime, create_mcp_server
from openstudio.sandbox import SandboxPolicy


def test_render_batch_three_distinct_canvases_reusing_main_html_id(tmp_path: Path) -> None:
    """render_batch() must isolate 3 distinct canvases sharing id='main_html' and emit sheet."""
    specs = [
        ("Alpha Dark", "#0B1120", "#38BDF8", "ALPHA TELEMETRY"),
        ("Beta Warm", "#FFFBEB", "#B45309", "BETA EDITORIAL"),
        ("Gamma Emerald", "#064E3B", "#34D399", "GAMMA ANALYTICS"),
    ]
    canvases: dict[str, Canvas] = {}
    for label, bg, fg, heading in specs:
        c = Canvas(520, 320, background=bg, id=label.lower().replace(" ", "_"))
        with c.transaction("build"):
            c.add_html_block(
                f'<div style="width:100%;height:100%;background:{bg};color:{fg};'
                f'padding:28px;font-size:38px;font-weight:800;">{heading}</div>',
                x=0,
                y=0,
                width=520,
                height=320,
                id="main_html",
            )
        canvases[label] = c

    sheet_path = tmp_path / "batch_sheet.png"
    report = render_batch(
        canvases,
        out_dir=tmp_path / "out",
        auto_fix=True,
        contact_sheet_path=sheet_path,
        columns=3,
        thumb_width=320,
    )
    assert len(report.items) == 3
    assert sheet_path.is_file() and sheet_path.stat().st_size > 2000

    p0, p1, p2 = (it.output_path for it in report.items)
    assert diff_visual(p0, p1).diff_ratio > 0.10
    assert diff_visual(p1, p2).diff_ratio > 0.10
    assert diff_visual(p0, p2).diff_ratio > 0.10


def test_render_and_audit_v2_surfaces_os_w206_timings_and_zero_stdout(tmp_path: Path) -> None:
    """Verify render_and_audit() 2.0 returns status, OS-W206 warnings, timings, and 0 stdout."""
    rt = WorkspaceRuntime(sandbox_policy=SandboxPolicy(allowed_root=tmp_path))
    mcp = create_mcp_server(runtime=rt)
    script = (
        "from openstudio import Canvas\n"
        "c = Canvas(520, 280, background='#0B1120', id='audit_demo')\n"
        "with c.transaction('draw'):\n"
        "    c.add_html_block('<div><os-icon name=\"totally_fake_icon\" /><h1>Hi</h1></div>', "
        "x=0, y=0, width=520, height=280, id='main_html')\n"
    )
    buf = io.StringIO()
    with redirect_stdout(buf):
        raw_res: Any = asyncio.run(
            mcp.call_tool("render_and_audit", {"script": script, "auto_fix": True})
        )
    assert buf.getvalue() == "", f"Unexpected stdout leak: {buf.getvalue()!r}"

    if hasattr(raw_res, "content") and raw_res.content:
        text = str(raw_res.content[0].text)
    elif isinstance(raw_res, list) and raw_res:
        text = str(raw_res[0].text)
    else:
        text = str(raw_res)
    data = json.loads(text)
    assert data["ok"] is True
    assert data["status"] == "WARN"
    assert any(w["code"] == "OS-W206" for w in data["warnings"])
    for key in ("compile_ms", "render_ms", "audit_ms", "total_ms"):
        assert key in data["timings"]
        assert float(data["timings"][key]) >= 0.0
