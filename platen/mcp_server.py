"""Native Model Context Protocol (MCP) stdio server exposing OpenStudio tools and resources."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")

import ast
import collections
import concurrent.futures
import contextlib
import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from platen.core.theme import BrandTheme
from platen.sandbox import SandboxPolicy

_REPO_ROOT: Path = Path(__file__).resolve().parents[1]


class WorkspaceRuntime:
    """Manage a crash-isolated, persistent child-process Python execution runtime.

    Each runtime spawns a dedicated ``python -m platen._mcp_worker`` subprocess with
    ``QT_QPA_PLATFORM=offscreen``, ``MPLBACKEND=Agg``, and strict ``stdout``/``stderr`` pipe
    isolation. User scripts, Chromium, Tectonic, Matplotlib, or Rust output can never pollute
    the parent MCP server's ``stdio`` JSON-RPC stream, and a native crash or ``os._exit``
    inside a script cleanly resets the worker without terminating the MCP server.

    Parameters
    ----------
    preview_dir : Path or None, default=None
        Directory where rendered preview PNGs are written after ``execute_script``.
    enable_ipc : bool, default=True
        Whether to enable live WebSocket IPC broadcasts on the underlying ``Session``.
    sandbox_policy : SandboxPolicy or None, default=None
        Optional sandbox policy controlling allowed file roots and script timeout.
    """

    def __init__(
        self,
        *,
        preview_dir: Path | None = None,
        enable_ipc: bool = True,
        sandbox_policy: SandboxPolicy | None = None,
    ) -> None:
        self._preview_dir: Path = (
            preview_dir if preview_dir is not None else _REPO_ROOT / "workspace" / "mcp_previews"
        )
        self._enable_ipc: bool = enable_ipc
        self._policy: SandboxPolicy = (
            sandbox_policy
            if sandbox_policy is not None
            else SandboxPolicy(
                allowed_root=_REPO_ROOT / "workspace",
                extra_allowed_roots=(_REPO_ROOT / "agent_kit", self._preview_dir),
            )
        )
        self._lock: threading.Lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._stderr_tail: collections.deque[str] = collections.deque(maxlen=64)
        self._closed: bool = False

    def _drain_stderr(self, proc: subprocess.Popen[str]) -> None:
        """Continuously drain child stderr so the OS pipe buffer never blocks."""
        stream = proc.stderr
        if stream is None:
            return
        try:
            for line in stream:
                self._stderr_tail.append(line.rstrip())
        except Exception:  # noqa: BLE001
            pass

    def _kill_worker_locked(self) -> None:
        """Terminate and reap the active worker subprocess if present."""
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.stdin is not None and not proc.stdin.closed:
                proc.stdin.close()
        except Exception:  # noqa: BLE001
            pass
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:  # noqa: BLE001
                try:
                    proc.kill()
                    proc.wait(timeout=1.5)
                except Exception:  # noqa: BLE001
                    pass
        for pipe in (proc.stdout, proc.stderr):
            if pipe is not None and not pipe.closed:
                with contextlib.suppress(Exception):
                    pipe.close()

    def _ensure_worker_locked(self) -> subprocess.Popen[str]:
        """Spawn and initialize the child worker subprocess if not already running."""
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        self._kill_worker_locked()
        self._stderr_tail.clear()
        env = dict(os.environ)
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["MPLBACKEND"] = "Agg"
        env["PYTHONUNBUFFERED"] = "1"
        proc = subprocess.Popen(
            [sys.executable, "-m", "platen._mcp_worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
            env=env,
            cwd=str(_REPO_ROOT),
        )
        self._proc = proc
        threading.Thread(
            target=self._drain_stderr,
            args=(proc,),
            daemon=True,
            name="platen-mcp-stderr",
        ).start()
        init_payload = {
            "op": "init",
            "preview_dir": str(self._preview_dir),
            "enable_ipc": self._enable_ipc,
            "allowed_root": str(self._policy.allowed_root),
            "extra_allowed_roots": [str(p) for p in self._policy.extra_allowed_roots],
            "timeout_seconds": self._policy.timeout_seconds,
            "max_memory_mb": self._policy.max_memory_mb,
        }
        init_res = self._rpc_raw_locked(proc, init_payload, timeout=15.0)
        if not init_res.get("ok", False):
            self._kill_worker_locked()
            raise RuntimeError(f"Failed to initialize isolated MCP worker: {init_res}")
        return proc

    def _rpc_raw_locked(
        self,
        proc: subprocess.Popen[str],
        payload: dict[str, Any],
        *,
        timeout: float,
    ) -> dict[str, Any]:
        """Send one JSON-line request to ``proc`` and wait for one JSON-line response."""
        stdin = proc.stdin
        stdout = proc.stdout
        if stdin is None or stdout is None:
            raise BrokenPipeError("Worker stdio pipes are not attached.")
        stdin.write(json.dumps(payload) + "\n")
        stdin.flush()

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(stdout.readline)
            try:
                line = fut.result(timeout=timeout)
            except concurrent.futures.TimeoutError as exc:
                raise TimeoutError(
                    f"Isolated worker exceeded hard timeout of {timeout:.1f}s."
                ) from exc

        if not line:
            rc = proc.poll()
            raise EOFError(f"Isolated worker exited unexpectedly (exit_code={rc}).")
        parsed: dict[str, Any] = json.loads(line)
        return parsed

    def _crash_response(
        self, message: str, *, error_type: str = "WorkerCrashError"
    ) -> dict[str, Any]:
        """Build a clean structured error payload after a worker crash or timeout."""
        return {
            "ok": False,
            "stdout": "",
            "preview_paths": [],
            "workspace": {"artifact_count": 0, "artifacts": {}},
            "error": {
                "code": "PL-E602",
                "error_type": error_type,
                "message": message,
                "stderr": "\n".join(self._stderr_tail),
                "remediation": (
                    "The MCP server stayed alive and automatically reset the isolated worker. "
                    "Inspect the script for native crashes, os._exit calls, or infinite hangs."
                ),
            },
        }

    def reset(self) -> None:
        """Close the current ``Session`` and start a fresh execution namespace."""
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                self._kill_worker_locked()
                return
            try:
                self._rpc_raw_locked(self._proc, {"op": "reset"}, timeout=15.0)
            except Exception:  # noqa: BLE001
                self._kill_worker_locked()

    def execute_script(self, code: str, *, reset_session: bool = False) -> dict[str, Any]:
        """Execute a Python snippet in the isolated worker and return structured diagnostics.

        Parameters
        ----------
        code : str
            Python source code using the ``openstudio`` SDK.
        reset_session : bool, default=False
            Reset the workspace ``Session`` and namespace prior to execution when ``True``.

        Returns
        -------
        dict[str, Any]
            Structured JSON-serializable result containing ``ok``, ``stdout``,
            ``preview_paths``, ``workspace``, and optional ``error`` diagnostics.
        """
        hard_timeout = max(15.0, self._policy.timeout_seconds + 15.0)
        with self._lock:
            try:
                proc = self._ensure_worker_locked()
                return self._rpc_raw_locked(
                    proc,
                    {
                        "op": "execute_script",
                        "code": code,
                        "reset_session": reset_session,
                    },
                    timeout=hard_timeout,
                )
            except TimeoutError as exc:
                self._kill_worker_locked()
                return self._crash_response(str(exc), error_type="WorkerTimeoutError")
            except Exception as exc:  # noqa: BLE001
                self._kill_worker_locked()
                return self._crash_response(str(exc), error_type="WorkerCrashError")

    def inspect_workspace(self) -> dict[str, Any]:
        """Return the current ``Session`` workspace snapshot."""
        with self._lock:
            try:
                proc = self._ensure_worker_locked()
                return self._rpc_raw_locked(proc, {"op": "inspect_workspace"}, timeout=15.0)
            except Exception:  # noqa: BLE001
                self._kill_worker_locked()
                return {"artifact_count": 0, "artifacts": {}}

    def export_artifact(
        self,
        artifact_id: str,
        fmt: str,
        output_path: str | Path,
    ) -> dict[str, Any]:
        """Export a registered Canvas, Document, or Timeline artifact to ``fmt``.

        Parameters
        ----------
        artifact_id : str
            Identifier of an active artifact in the current ``Session``.
        fmt : str
            Target format (``"png"``, ``"svg"``, ``"pdf"``, ``"docx"``, ``"gif"``, ``"mp4"``,
            or ``"srt"``).
        output_path : str or Path
            Destination file path.

        Returns
        -------
        dict[str, Any]
            Export result dictionary containing ``ok``, ``artifact_id``, ``format``, and ``path``.
        """
        with self._lock:
            try:
                proc = self._ensure_worker_locked()
                return self._rpc_raw_locked(
                    proc,
                    {
                        "op": "export_artifact",
                        "artifact_id": artifact_id,
                        "fmt": fmt,
                        "output_path": str(output_path),
                    },
                    timeout=30.0,
                )
            except Exception as exc:  # noqa: BLE001
                self._kill_worker_locked()
                return {
                    "ok": False,
                    "error": f"Isolated worker failed during export_artifact: {exc}",
                }

    def close(self) -> None:
        """Close the isolated worker subprocess and release IPC resources."""
        with self._lock:
            self._closed = True
            proc = self._proc
            if proc is not None and proc.poll() is None:
                with contextlib.suppress(Exception):
                    self._rpc_raw_locked(proc, {"op": "shutdown"}, timeout=3.0)
            self._kill_worker_locked()


class SessionManager:
    """Manage bounded LRU stateful ``WorkspaceRuntime`` sessions keyed by ``session_id``.

    Parameters
    ----------
    max_sessions : int, default=16
        Maximum concurrent sessions retained before evicting the least-recently-used session.
    default_runtime : WorkspaceRuntime or None, default=None
        Optional pre-built runtime bound to ``"default"``.
    enable_ipc : bool, default=True
        IPC setting for newly created sessions.
    """

    def __init__(
        self,
        *,
        max_sessions: int = 16,
        default_runtime: WorkspaceRuntime | None = None,
        enable_ipc: bool = True,
    ) -> None:
        if max_sessions <= 0:
            raise ValueError(f"max_sessions must be >= 1, got {max_sessions}.")
        self._max_sessions = int(max_sessions)
        self._enable_ipc = enable_ipc
        self._sessions: collections.OrderedDict[str, WorkspaceRuntime] = collections.OrderedDict()
        if default_runtime is not None:
            self._sessions["default"] = default_runtime

    @property
    def session_ids(self) -> tuple[str, ...]:
        """Return active session IDs ordered from least-recently to most-recently used."""
        return tuple(self._sessions.keys())

    def get(self, session_id: str = "default") -> WorkspaceRuntime:
        """Return or create the ``WorkspaceRuntime`` for ``session_id``, enforcing LRU bounds."""
        sid = session_id.strip() or "default"
        if sid in self._sessions:
            self._sessions.move_to_end(sid)
            return self._sessions[sid]
        while len(self._sessions) >= self._max_sessions:
            _, evicted = self._sessions.popitem(last=False)
            evicted.close()
        rt = WorkspaceRuntime(enable_ipc=self._enable_ipc)
        self._sessions[sid] = rt
        return rt

    def close_all(self) -> None:
        """Close and clear all active sessions."""
        for rt in self._sessions.values():
            rt.close()
        self._sessions.clear()


def read_agents_manual() -> str:
    """Load the repository root ``AGENTS.md`` control manual."""
    agents_path = _REPO_ROOT / "AGENTS.md"
    return agents_path.read_text(encoding="utf-8") if agents_path.exists() else ""


def read_api_schema_text(domain: str = "canvas") -> str:
    """Read the generated JSON API schema for ``canvas``, ``document``, or ``timeline``.

    Parameters
    ----------
    domain : str, default="canvas"
        Target API schema domain (``"canvas"``, ``"document"``, or ``"timeline"``).

    Returns
    -------
    str
        Pretty-printed JSON schema string.

    Raises
    ------
    ValueError
        Raised when ``domain`` is unknown or its schema file does not exist.
    """
    key = domain.strip().lower()
    schema_path = _REPO_ROOT / "agent_kit" / "schemas" / f"{key}_api.json"
    if not schema_path.exists():
        raise ValueError(
            f"Unknown or ungenerated schema domain {domain!r}; expected file {schema_path}."
        )
    return schema_path.read_text(encoding="utf-8")


def list_recipe_summaries() -> list[dict[str, str]]:
    """List golden runnable OpenStudio recipes with their module docstring summaries."""
    recipes_dir = _REPO_ROOT / "agent_kit" / "recipes"
    if not recipes_dir.exists():
        return []
    entries: list[dict[str, str]] = []
    for py_file in sorted(recipes_dir.glob("*.py")):
        if py_file.name == "__init__.py":
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        doc = ast.get_docstring(tree) or ""
        summary = doc.splitlines()[0].strip() if doc else ""
        entries.append({"name": py_file.name, "path": str(py_file), "summary": summary})
    return entries


def create_mcp_server(*, runtime: WorkspaceRuntime | None = None) -> MCPServer:
    """Create and configure the OpenStudio ``MCPServer`` stdio server instance.

    Parameters
    ----------
    runtime : WorkspaceRuntime or None, default=None
        Optional pre-configured ``WorkspaceRuntime``; creates a new runtime if omitted.

    Returns
    -------
    MCPServer
        Configured MCP server exposing tools and resources.
    """
    manager = SessionManager(
        max_sessions=16,
        default_runtime=runtime if runtime is not None else WorkspaceRuntime(),
    )
    mcp = MCPServer("platen")

    @mcp.tool()
    def execute_script(
        code: str,
        reset_session: bool = False,
        session_id: str = "default",
    ) -> str:
        """Execute a sandboxed OpenStudio Python script in ``session_id`` and return diagnostics."""
        rt = manager.get(session_id)
        return json.dumps(rt.execute_script(code, reset_session=reset_session))

    @mcp.tool()
    def inspect_workspace(session_id: str = "default") -> str:
        """Inspect all active Canvas, Document, and Timeline artifacts in ``session_id``."""
        rt = manager.get(session_id)
        return json.dumps(rt.inspect_workspace())

    @mcp.tool()
    def get_api_schema(domain: str = "canvas") -> str:
        """Return the typed JSON API schema for ``canvas``, ``document``, or ``timeline``."""
        return read_api_schema_text(domain)

    @mcp.tool()
    def list_recipes() -> str:
        """Return the list of golden runnable OpenStudio recipe scripts."""
        return json.dumps(list_recipe_summaries())

    @mcp.tool()
    def export_artifact(
        artifact_id: str,
        format: str,
        path: str,
        session_id: str = "default",
    ) -> str:
        """Export an active artifact to PNG, SVG, PDF, DOCX, GIF, MP4, or SRT."""
        rt = manager.get(session_id)
        return json.dumps(rt.export_artifact(artifact_id, format, path))

    @mcp.tool()
    def list_brand_themes() -> str:
        """Return all built-in ``BrandTheme`` design token presets."""
        presets = {name: BrandTheme.resolve(name).to_dict() for name in BrandTheme.list_presets()}
        return json.dumps(presets)

    @mcp.tool()
    def list_styles() -> str:
        """Return all 15 v2.0 Signature Styles with palette and typography tokens."""
        import dataclasses

        from platen.styles.presets import SIGNATURE_STYLES

        return json.dumps(
            {name: dataclasses.asdict(st) for name, st in sorted(SIGNATURE_STYLES.items())}
        )

    @mcp.tool()
    def compose_style(
        base: str = "MidnightPro",
        palette: str | None = None,
        surface_fx: str | None = None,
        name: str | None = None,
    ) -> str:
        """Synthesize a clash-guarded custom Style via ``Style.get(base).remix(...)``."""
        import dataclasses

        from platen.styles.core import Style

        st = Style.get(base).remix(palette=palette, surface_fx=surface_fx, name=name)
        return json.dumps(dataclasses.asdict(st))

    @mcp.tool()
    def list_packs() -> str:
        """Return all pinned public asset packs and their local cache installation status."""
        from platen.packs import PackManager

        mgr = PackManager()
        return json.dumps([st.to_dict() for st in mgr.list_packs()])

    @mcp.tool()
    def install_pack(name: str, offline: bool = False) -> str:
        """Install a SHA-256 verified public asset pack with offline cache resilience."""
        from platen.packs import PackManager

        mgr = PackManager()
        try:
            status = mgr.install_pack(name, offline=offline)
            return json.dumps({"ok": True, "pack": status.to_dict()})
        except Exception as exc:  # noqa: BLE001
            return json.dumps({"ok": False, "error": str(exc)})

    @mcp.tool()
    def list_templates() -> str:
        """Return metadata for all 8 dual-API archetype templates."""
        from platen.templates import list_templates as _list_templates

        return json.dumps(_list_templates())

    @mcp.tool()
    def get_template_code(name: str, style: str = "MidnightPro") -> str:
        """Return clean starter Python code for template ``name`` styled with ``style``."""
        from platen.templates import get_template_code as _get_template_code

        return _get_template_code(name, style=style)

    @mcp.tool()
    def get_design_brief(task_type: str = "poster") -> str:
        """Return the active Design Directive with User > Custom > Built-in precedence."""
        from platen.directives import get_design_brief as _get_design_brief

        return json.dumps(_get_design_brief(task_type).to_dict())

    @mcp.tool()
    def plan_design(
        intent: str,
        medium: str = "poster",
        style: str | None = None,
    ) -> str:
        """Turn-1 discovery: return resolved Style, Directive, and top 3 Cookbook Idioms."""
        from platen.cookbook import plan_design as _plan_design

        plan = _plan_design(intent, medium=medium, style=style)
        return json.dumps(plan.to_dict())

    @mcp.tool()
    def render_and_audit(
        script: str,
        output_path: str | None = None,
        contact_sheet: bool = False,
        auto_fix: bool = True,
        session_id: str = "default",
    ) -> str:
        """Run a script in an isolated subprocess, audit spatial invariants, and return summary."""
        import time

        from platen.canvas.html_tags import collect_unknown_icon_warnings

        t_total = time.perf_counter()
        rt = manager.get(session_id)
        effective_script = script
        t_compile = time.perf_counter()
        if auto_fix and ".auto_fix(" not in script:
            effective_script = (
                f"{script}\n"
                "if hasattr(session, 'artifacts'):\n"
                "    for _v in list(session.artifacts.values()):\n"
                "        if hasattr(_v, 'auto_fix') and callable(_v.auto_fix):\n"
                "            _v.auto_fix()\n"
            )
        compile_ms = round((time.perf_counter() - t_compile) * 1000.0, 2)

        t_render = time.perf_counter()
        payload = rt.execute_script(effective_script)
        render_ms = round((time.perf_counter() - t_render) * 1000.0, 2)

        t_audit = time.perf_counter()
        warnings: list[dict[str, Any]] = collect_unknown_icon_warnings(script)
        errors: list[dict[str, Any]] = []
        if not payload.get("ok", False) and payload.get("error"):
            errors.append({"message": str(payload.get("error"))})
        ok = bool(payload.get("ok", False))
        status = "ERROR" if not ok else ("WARN" if warnings else "OK")
        audit_ms = round((time.perf_counter() - t_audit) * 1000.0, 2)

        from platen.canvas.backend import resolve_backend, takumi_available
        from platen.core.perf import GLOBAL_TELEMETRY

        unknown_icon_count = sum(1 for w in warnings if w.get("code") == "PL-W206")
        GLOBAL_TELEMETRY.record(
            render_ms=render_ms,
            unknown_icon_warnings=unknown_icon_count,
            os_errors=len(errors),
        )
        result: dict[str, Any] = {
            "ok": ok,
            "status": status,
            "active_backend": resolve_backend("auto").name,
            "takumi_ready": takumi_available(),
            "session_id": session_id,
            "output_path": output_path,
            "contact_sheet_path": None,
            "errors": errors,
            "warnings": warnings,
            "fix_log": payload.get("fix_log"),
            "telemetry": GLOBAL_TELEMETRY.snapshot(),
            "timings": {
                "compile_ms": compile_ms,
                "render_ms": render_ms,
                "audit_ms": audit_ms,
                "total_ms": round((time.perf_counter() - t_total) * 1000.0, 2),
            },
            "stdout": payload.get("stdout", ""),
            "error": payload.get("error"),
            "rendered_files": payload.get("rendered_files", []),
            "state": payload.get("state", {}),
        }
        if result["ok"] and contact_sheet and output_path:
            out_p = Path(output_path)
            if out_p.is_file() and out_p.suffix.lower() == ".png":
                from PIL import Image

                from platen.qa import render_contact_sheet

                sheet_p = out_p.with_name(f"{out_p.stem}_sheet.png")
                with Image.open(out_p) as im:
                    render_contact_sheet({out_p.stem: im.convert("RGBA")}, columns=1).save(sheet_p)
                result["contact_sheet_path"] = str(sheet_p)
        return json.dumps(result)

    @mcp.tool()
    def verify_visual(path: str, refinement_pass: int = 0) -> str:
        """Run advisory post-compile visual critique (capped at 1 pass, skips offline)."""
        from platen.templates import verify_visual as _verify_visual

        report = _verify_visual(path, refinement_pass=refinement_pass, max_refinements=1)
        return json.dumps(report.to_dict())

    @mcp.resource("platen://docs/agents")
    def resource_agents_manual() -> str:
        """Expose ``AGENTS.md`` as an MCP resource."""
        return read_agents_manual()

    @mcp.resource("platen://schemas/golden")
    def resource_golden_schema() -> str:
        """Expose the curated Golden Surface manifest + ``<os-*>`` tag schema as an MCP resource."""
        import platen
        from platen.canvas.html_tags import tag_schema_summary

        manifest = dict(platen.golden_surface_manifest())
        manifest["tag_schema"] = tag_schema_summary()
        return json.dumps(manifest, indent=2)

    @mcp.resource("platen://schemas/canvas")
    def resource_canvas_schema() -> str:
        """Expose ``canvas_api.json`` as an MCP resource."""
        return read_api_schema_text("canvas")

    @mcp.resource("platen://schemas/document")
    def resource_document_schema() -> str:
        """Expose ``document_api.json`` as an MCP resource."""
        return read_api_schema_text("document")

    @mcp.resource("platen://schemas/timeline")
    def resource_timeline_schema() -> str:
        """Expose ``timeline_api.json`` as an MCP resource."""
        return read_api_schema_text("timeline")

    return mcp


def run_stdio_server() -> None:
    """Start the OpenStudio MCP server over standard input/output."""
    server = create_mcp_server()
    server.run(transport="stdio")


__all__ = [
    "SessionManager",
    "WorkspaceRuntime",
    "create_mcp_server",
    "list_recipe_summaries",
    "read_agents_manual",
    "read_api_schema_text",
    "run_stdio_server",
]
