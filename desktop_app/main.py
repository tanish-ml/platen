"""PySide6 read-only live viewport window for inspecting OpenStudio executions."""

from __future__ import annotations

from collections.abc import Sequence


def launch_viewport(
    argv: Sequence[str] | None = None,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> int:
    """Launch the optional PySide6 live preview and scene-tree inspector window.

    Parameters
    ----------
    argv : Sequence[str] or None, default=None
        Optional CLI arguments forwarded to ``QApplication``.
    host : str, default="127.0.0.1"
        WebSocket IPC host interface to listen on or connect to.
    port : int, default=8765
        WebSocket IPC port.

    Returns
    -------
    int
        Qt application process exit code.
    """
    raise NotImplementedError("Phase 0 stub: launch_viewport is implemented in Phase 4.")


__all__ = ["launch_viewport"]
