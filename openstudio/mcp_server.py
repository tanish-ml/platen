"""Native Model Context Protocol (MCP) stdio server exposing OpenStudio tools and resources."""

from __future__ import annotations

import ast
import contextlib
import io
import json
from collections import OrderedDict
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

import openstudio
from openstudio.canvas.project import Canvas
from openstudio.core.errors import OpenStudioError
from openstudio.core.protocols import StatefulArtifact
from openstudio.core.session import Session
from openstudio.core.theme import BrandTheme
from openstudio.document.doc import Document
from openstudio.sandbox import SafeScriptExecutor, SandboxPolicy
from openstudio.timeline.sequence import Timeline

_REPO_ROOT: Path = Path(__file__).resolve().parents[1]


class WorkspaceRuntime:
    """Manage a persistent or resettable Python execution namespace backed by ``Session``.

    Parameters
    ----------
    preview_dir : Path or None, default=None
        Directory where rendered preview PNGs are written after ``execute_script``.
    enable_ipc : bool, default=True
        Whether to enable live WebSocket IPC broadcasts on the underlying ``Session``.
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
        self._session: Session = Session(enable_ipc=enable_ipc)
        self._namespace: dict[str, Any] = self._build_base_namespace()
        policy = (
            sandbox_policy
            if sandbox_policy is not None
            else SandboxPolicy(
                allowed_root=_REPO_ROOT / "workspace",
                extra_allowed_roots=(_REPO_ROOT / "agent_kit", self._preview_dir),
            )
        )
        self._executor: SafeScriptExecutor = SafeScriptExecutor(policy)

    def _build_base_namespace(self) -> dict[str, Any]:
        ns: dict[str, Any] = {"openstudio": openstudio, "session": self._session}
        for export_name in openstudio.__all__:
            ns[export_name] = getattr(openstudio, export_name)
        return ns

    def reset(self) -> None:
        """Close the current ``Session`` and start a fresh execution namespace."""
        self._session.close()
        self._session = Session(enable_ipc=self._enable_ipc)
        self._namespace = self._build_base_namespace()

    def execute_script(self, code: str, *, reset_session: bool = False) -> dict[str, Any]:
        """Execute a Python snippet against the OpenStudio runtime and return diagnostics.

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
        if reset_session:
            self.reset()

        stdout_buf = io.StringIO()
        error_payload: dict[str, Any] | None = None
        ok = True

        try:
            with contextlib.redirect_stdout(stdout_buf):
                self._executor.execute(code, self._namespace)
        except OpenStudioError as exc:
            ok = False
            error_payload = exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            ok = False
            error_payload = {"error_type": type(exc).__name__, "message": str(exc)}

        # Register any newly created StatefulArtifact instances in the namespace.
        preview_paths: list[str] = []
        self._preview_dir.mkdir(parents=True, exist_ok=True)
        seen_ids: set[str] = set()
        for value in list(self._namespace.values()):
            if (
                not isinstance(value, type)
                and isinstance(value, StatefulArtifact)
                and value.id not in seen_ids
            ):
                seen_ids.add(value.id)
                self._session.register(value)
                if ok and isinstance(value, Canvas):
                    out_png = value.export_png(self._preview_dir / f"{value.id}.png")
                    preview_paths.append(str(out_png))
                elif ok and isinstance(value, Document):
                    pngs = value.export_pages_png(
                        self._preview_dir, prefix=f"{value.id}_page", dpi=96
                    )
                    preview_paths.extend(str(p) for p in pngs)

        result: dict[str, Any] = {
            "ok": ok,
            "stdout": stdout_buf.getvalue(),
            "preview_paths": preview_paths,
            "workspace": self._session.inspect_state(),
        }
        if error_payload is not None:
            result["error"] = error_payload
        return result

    def inspect_workspace(self) -> dict[str, Any]:
        """Return the current ``Session`` workspace snapshot."""
        return self._session.inspect_state()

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
        target: Any = None
        for value in self._namespace.values():
            if (
                not isinstance(value, type)
                and isinstance(value, StatefulArtifact)
                and value.id == artifact_id
            ):
                target = value
                break
        if target is None:
            registered = getattr(self._session, "_projects", None)
            if isinstance(registered, dict):
                target = registered.get(artifact_id)
        if target is None:
            return {
                "ok": False,
                "error": f"Artifact {artifact_id!r} not found in active workspace.",
            }

        key = fmt.strip().lower().lstrip(".")
        out = Path(output_path)
        if isinstance(target, Canvas):
            try:
                target.assert_no_full_occlusion()
                target.assert_glyphs_supported()
            except OpenStudioError as exc:
                return {
                    "ok": False,
                    "error": str(exc),
                    "diagnostics": exc.to_dict(),
                }
            if key == "png":
                written = target.export_png(out)
                # Post-render sanity check: verify visible foreground layers painted pixels.
                visible_fg = [
                    layer
                    for layer in target.layers
                    if layer.visible
                    and type(layer).__name__ not in {"GroupLayer", "AdjustmentLayer"}
                    and layer.opacity > 0.0
                ]
                if visible_fg:
                    import numpy as np

                    from openstudio.canvas.effects import render_fill_image

                    rendered_arr = np.array(target.render_image(), dtype=np.uint8)
                    bg_arr = np.array(
                        render_fill_image(target.width, target.height, target.background),
                        dtype=np.uint8,
                    )
                    if np.array_equal(rendered_arr, bg_arr):
                        return {
                            "ok": False,
                            "error": (
                                f"[OS-E006] [CanvasOcclusion] Render sanity check failed for "
                                f"canvas {artifact_id!r}: 0 visible foreground pixels across "
                                f"{len(visible_fg)} visible layer(s) (image matches pure "
                                "background). Check z-order, clip_to masks, and layer colors."
                            ),
                            "diagnostics": {
                                "code": "OS-E006",
                                "slug": "CanvasOcclusion",
                                "artifact_id": artifact_id,
                                "visible_layers": len(visible_fg),
                            },
                        }
            elif key == "svg":
                written = target.export_svg(out)
            else:
                return {"ok": False, "error": f"Canvas does not support export format {fmt!r}."}
        elif isinstance(target, Document):
            if key == "pdf":
                written = target.export_pdf(out)
            elif key == "docx":
                written = target.export_docx(out)
            elif key == "png":
                written_list = target.export_pages_png(out.parent, prefix=out.stem)
                written = written_list[0] if written_list else out
            else:
                return {"ok": False, "error": f"Document does not support export format {fmt!r}."}
        elif isinstance(target, Timeline):
            if key == "gif":
                written = target.export_gif(out)
            elif key == "mp4":
                written = target.export_mp4(out)
            elif key == "srt":
                written = target.export_srt(out)
            else:
                return {"ok": False, "error": f"Timeline does not support export format {fmt!r}."}
        else:
            return {"ok": False, "error": f"Unsupported artifact type {type(target).__name__}."}

        return {"ok": True, "artifact_id": artifact_id, "format": key, "path": str(written)}

    def close(self) -> None:
        """Close the runtime session and release IPC resources."""
        self._session.close()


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
        self._sessions: OrderedDict[str, WorkspaceRuntime] = OrderedDict()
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
    mcp = MCPServer("openstudio")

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

    @mcp.resource("openstudio://docs/agents")
    def resource_agents_manual() -> str:
        """Expose ``AGENTS.md`` as an MCP resource."""
        return read_agents_manual()

    @mcp.resource("openstudio://schemas/canvas")
    def resource_canvas_schema() -> str:
        """Expose ``canvas_api.json`` as an MCP resource."""
        return read_api_schema_text("canvas")

    @mcp.resource("openstudio://schemas/document")
    def resource_document_schema() -> str:
        """Expose ``document_api.json`` as an MCP resource."""
        return read_api_schema_text("document")

    @mcp.resource("openstudio://schemas/timeline")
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
