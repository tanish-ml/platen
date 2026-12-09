"""Security tests for the AST sandbox, path jail, timeout, LRU MCP sessions, and init-mcp CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from openstudio import SafeScriptExecutor, SandboxPolicy, SandboxSecurityError
from openstudio.cli import main as cli_main
from openstudio.mcp_server import SessionManager, WorkspaceRuntime


def test_sandbox_blocks_dangerous_imports_and_builtins(tmp_path: Path) -> None:
    """Verify AST validator rejects subprocess, socket, eval, and dunder escapes with OS-E601."""
    policy = SandboxPolicy(allowed_root=tmp_path, timeout_seconds=2.0)
    executor = SafeScriptExecutor(policy)

    for bad_code in (
        "import subprocess\nsubprocess.run(['echo', 'hi'])",
        "from socket import socket\ns = socket()",
        "x = eval('1 + 1')",
        "y = ().__class__.__base__.__subclasses__()",
    ):
        with pytest.raises(SandboxSecurityError) as exc_info:
            executor.execute(bad_code, {})
        assert exc_info.value.code == "OS-E601"
        assert "line" in exc_info.value.details


def test_sandbox_enforces_path_jail_and_allows_workspace_files(tmp_path: Path) -> None:
    """Verify path-jailed open() blocks traversal outside allowed_root and permits inside."""
    jail = tmp_path / "workspace"
    jail.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("top-secret", encoding="utf-8")

    policy = SandboxPolicy(allowed_root=jail, timeout_seconds=2.0)
    executor = SafeScriptExecutor(policy)

    # Path traversal via relative ../secret.txt must fail with OS-E601.
    with pytest.raises(SandboxSecurityError) as exc_info:
        executor.execute("open('../secret.txt', 'r').read()", {})
    assert exc_info.value.code == "OS-E601"

    # Reading/writing strictly inside allowed_root succeeds.
    ns: dict[str, object] = {}
    executor.execute(
        "with open('notes.txt', 'w', encoding='utf-8') as f:\n"
        "    f.write('safe')\n"
        "with open('notes.txt', 'r', encoding='utf-8') as f:\n"
        "    content = f.read()\n",
        ns,
    )
    assert ns["content"] == "safe"


def test_sandbox_enforces_wall_clock_timeout(tmp_path: Path) -> None:
    """Verify infinite loops abort cleanly after policy.timeout_seconds with OS-E601."""
    policy = SandboxPolicy(allowed_root=tmp_path, timeout_seconds=0.25)
    executor = SafeScriptExecutor(policy)
    with pytest.raises(SandboxSecurityError) as exc_info:
        executor.execute("while True:\n    pass\n", {})
    assert exc_info.value.code == "OS-E601"
    assert exc_info.value.details["timeout_seconds"] == pytest.approx(0.25)


def test_mcp_runtime_sandbox_and_lru_session_manager(tmp_path: Path) -> None:
    """Verify WorkspaceRuntime returns OS-E601 on unsafe code and SessionManager evicts LRU."""
    rt = WorkspaceRuntime(preview_dir=tmp_path / "previews", enable_ipc=False)
    try:
        blocked = rt.execute_script("import subprocess\n")
        assert blocked["ok"] is False
        assert blocked["error"]["code"] == "OS-E601"
    finally:
        rt.close()

    mgr = SessionManager(max_sessions=2, enable_ipc=False)
    try:
        s1 = mgr.get("agent_a")
        res1 = s1.execute_script("c = Canvas(200, 120, id='a_canvas')\n")
        assert res1["ok"] is True
        # Second turn on same session_id retains `c` in namespace.
        res2 = mgr.get("agent_a").execute_script(
            "with c.transaction('t'):\n    c.add_shape('rect', x=10, y=10, width=40, height=40)\n"
        )
        assert res2["ok"] is True
        assert mgr.get("agent_a").inspect_workspace()["artifact_count"] == 1

        # Creating agent_b and agent_c evicts LRU (agent_a or agent_b).
        mgr.get("agent_b")
        mgr.get("agent_a")  # refresh agent_a as MRU
        mgr.get("agent_c")  # should evict agent_b
        assert mgr.session_ids == ("agent_a", "agent_c")
    finally:
        mgr.close_all()


def test_cli_init_mcp_outputs_and_writes_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify ``openstudio init-mcp`` outputs valid JSON config and supports ``--write``."""
    assert cli_main(["init-mcp", "--client", "claude"]) == 0
    stdout_payload = json.loads(capsys.readouterr().out)
    assert "openstudio" in stdout_payload["mcpServers"]
    assert stdout_payload["mcpServers"]["openstudio"]["args"] == ["-m", "openstudio.cli", "mcp"]

    out_file = tmp_path / "cursor_mcp.json"
    assert cli_main(["init-mcp", "--client", "cursor", "--write", "--output", str(out_file)]) == 0
    assert out_file.exists()
    disk_payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert disk_payload["mcpServers"]["openstudio"]["args"] == ["-m", "openstudio.cli", "mcp"]
