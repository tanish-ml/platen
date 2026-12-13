"""Isolated child-process worker executing sandboxed OpenStudio MCP scripts.

Runs as ``python -m openstudio._mcp_worker`` with headless backends forced before any
library import and OS file descriptor 1 redirected to ``stderr`` so user ``print()``,
Chromium, Tectonic, Matplotlib, or Rust output can never corrupt the parent MCP
server's ``stdio`` JSON-RPC framing.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")

import contextlib
import io
import json
import sys
from pathlib import Path
from typing import Any, TextIO

import openstudio
from openstudio.canvas.project import Canvas
from openstudio.core.errors import OpenStudioError
from openstudio.core.protocols import StatefulArtifact
from openstudio.core.session import Session
from openstudio.document.doc import Document
from openstudio.sandbox import SafeScriptExecutor, SandboxPolicy
from openstudio.timeline.sequence import Timeline

_REPO_ROOT: Path = Path(__file__).resolve().parents[1]


class _InProcessWorkerRuntime:
    """Stateful execution runtime living strictly inside the isolated worker process."""

    def __init__(
        self,
        *,
        preview_dir: Path,
        enable_ipc: bool,
        allowed_root: Path,
        extra_allowed_roots: tuple[Path, ...],
        timeout_seconds: float,
        max_memory_mb: int,
    ) -> None:
        self._preview_dir = preview_dir
        self._enable_ipc = enable_ipc
        self._session = Session(enable_ipc=enable_ipc)
        self._namespace: dict[str, Any] = self._build_base_namespace()
        policy = SandboxPolicy(
            allowed_root=allowed_root,
            extra_allowed_roots=extra_allowed_roots,
            timeout_seconds=timeout_seconds,
            max_memory_mb=max_memory_mb,
        )
        self._executor = SafeScriptExecutor(policy)

    def _build_base_namespace(self) -> dict[str, Any]:
        ns: dict[str, Any] = {"openstudio": openstudio, "session": self._session}
        for export_name in openstudio.advanced.__all__:
            ns[export_name] = getattr(openstudio.advanced, export_name)
        for export_name in openstudio.__all__:
            ns[export_name] = getattr(openstudio, export_name)
        return ns

    def reset(self) -> dict[str, Any]:
        """Close the active ``Session`` and rebuild a clean execution namespace."""
        self._session.close()
        self._session = Session(enable_ipc=self._enable_ipc)
        self._namespace = self._build_base_namespace()
        return {"ok": True, "workspace": self._session.inspect_state()}

    def execute_script(self, code: str, *, reset_session: bool = False) -> dict[str, Any]:
        """Run ``code`` inside the sandboxed namespace and capture previews and diagnostics."""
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
        except BaseException as exc:  # noqa: BLE001
            ok = False
            error_payload = {"error_type": type(exc).__name__, "message": str(exc)}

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
                    try:
                        with contextlib.redirect_stdout(stdout_buf):
                            out_png = value.export_png(self._preview_dir / f"{value.id}.png")
                        preview_paths.append(str(out_png))
                    except OpenStudioError as exc:
                        ok = False
                        error_payload = exc.to_dict()
                    except Exception as exc:  # noqa: BLE001
                        ok = False
                        error_payload = {"error_type": type(exc).__name__, "message": str(exc)}
                elif ok and isinstance(value, Document):
                    try:
                        with contextlib.redirect_stdout(stdout_buf):
                            pngs = value.export_pages_png(
                                self._preview_dir, prefix=f"{value.id}_page", dpi=96
                            )
                        preview_paths.extend(str(p) for p in pngs)
                    except OpenStudioError as exc:
                        ok = False
                        error_payload = exc.to_dict()
                    except Exception as exc:  # noqa: BLE001
                        ok = False
                        error_payload = {"error_type": type(exc).__name__, "message": str(exc)}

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
        """Return the active ``Session`` workspace snapshot."""
        return self._session.inspect_state()

    def export_artifact(
        self,
        artifact_id: str,
        fmt: str,
        output_path: str,
    ) -> dict[str, Any]:
        """Export a registered Canvas, Document, or Timeline artifact to ``fmt``."""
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
        stdout_buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(stdout_buf):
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
                                        f"[OS-E006] [CanvasOcclusion] Render sanity check failed "
                                        f"for canvas {artifact_id!r}: 0 visible foreground pixels "
                                        f"across {len(visible_fg)} visible layer(s) (image matches "
                                        "pure background). Check z-order, clip_to masks, and "
                                        "layer colors."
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
                        return {
                            "ok": False,
                            "error": f"Canvas does not support export format {fmt!r}.",
                        }
                elif isinstance(target, Document):
                    if key == "pdf":
                        written = target.export_pdf(out)
                    elif key == "docx":
                        written = target.export_docx(out)
                    elif key == "png":
                        written_list = target.export_pages_png(out.parent, prefix=out.stem)
                        written = written_list[0] if written_list else out
                    else:
                        return {
                            "ok": False,
                            "error": f"Document does not support export format {fmt!r}.",
                        }
                elif isinstance(target, Timeline):
                    if key == "gif":
                        written = target.export_gif(out)
                    elif key == "mp4":
                        written = target.export_mp4(out)
                    elif key == "srt":
                        written = target.export_srt(out)
                    else:
                        return {
                            "ok": False,
                            "error": f"Timeline does not support export format {fmt!r}.",
                        }
                else:
                    return {
                        "ok": False,
                        "error": f"Unsupported artifact type {type(target).__name__}.",
                    }
        except OpenStudioError as exc:
            return {"ok": False, "error": str(exc), "diagnostics": exc.to_dict()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

        return {"ok": True, "artifact_id": artifact_id, "format": key, "path": str(written)}

    def close(self) -> None:
        """Close the active ``Session`` and release resources."""
        self._session.close()


def _detach_protocol_stdout() -> TextIO:
    """Duplicate OS fd 1 for private JSON-lines IPC and redirect real stdout to stderr."""
    sys.stdout.flush()
    proto_fd = os.dup(1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return os.fdopen(proto_fd, "w", encoding="utf-8", buffering=1)


def _write_response(proto_out: TextIO, payload: dict[str, Any]) -> None:
    """Write a single newline-delimited JSON response frame to the private protocol pipe."""
    proto_out.write(json.dumps(payload, default=str) + "\n")
    proto_out.flush()


def main() -> int:
    """Run the isolated MCP worker request/response loop until stdin closes or shutdown."""
    proto_out = _detach_protocol_stdout()
    runtime: _InProcessWorkerRuntime | None = None
    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                req: dict[str, Any] = json.loads(line)
            except json.JSONDecodeError as exc:
                _write_response(
                    proto_out,
                    {"ok": False, "error": {"error_type": "JSONDecodeError", "message": str(exc)}},
                )
                continue

            op = str(req.get("op", ""))
            if op == "init":
                if runtime is not None:
                    runtime.close()
                runtime = _InProcessWorkerRuntime(
                    preview_dir=Path(
                        str(req.get("preview_dir", _REPO_ROOT / "workspace" / "mcp_previews"))
                    ),
                    enable_ipc=bool(req.get("enable_ipc", False)),
                    allowed_root=Path(str(req.get("allowed_root", _REPO_ROOT / "workspace"))),
                    extra_allowed_roots=tuple(
                        Path(str(p)) for p in req.get("extra_allowed_roots", [])
                    ),
                    timeout_seconds=float(req.get("timeout_seconds", 15.0)),
                    max_memory_mb=int(req.get("max_memory_mb", 512)),
                )
                _write_response(proto_out, {"ok": True})
            elif op == "shutdown":
                if runtime is not None:
                    runtime.close()
                    runtime = None
                _write_response(proto_out, {"ok": True})
                return 0
            elif runtime is None:
                _write_response(
                    proto_out,
                    {
                        "ok": False,
                        "error": {
                            "error_type": "WorkerNotInitialized",
                            "message": "Worker received command before init.",
                        },
                    },
                )
            elif op == "execute_script":
                res = runtime.execute_script(
                    str(req.get("code", "")),
                    reset_session=bool(req.get("reset_session", False)),
                )
                _write_response(proto_out, res)
            elif op == "inspect_workspace":
                _write_response(proto_out, runtime.inspect_workspace())
            elif op == "export_artifact":
                res = runtime.export_artifact(
                    str(req.get("artifact_id", "")),
                    str(req.get("fmt", "")),
                    str(req.get("output_path", "")),
                )
                _write_response(proto_out, res)
            elif op == "reset":
                _write_response(proto_out, runtime.reset())
            else:
                _write_response(
                    proto_out,
                    {
                        "ok": False,
                        "error": {"error_type": "UnknownOp", "message": f"Unknown op {op!r}."},
                    },
                )
    finally:
        if runtime is not None:
            runtime.close()
        proto_out.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
