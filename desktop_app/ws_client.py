"""WebSocket IPC listener and event hub bridging headless scripts to the Qt6 viewport."""

from __future__ import annotations

from collections.abc import Callable

from openstudio.core.ipc import ViewportEvent


class ViewportHubClient:
    """Host or subscribe to ``ws://host:port`` and forward ``ViewportEvent`` updates.

    Parameters
    ----------
    host : str, default="127.0.0.1"
        Localhost bind/connect address.
    port : int, default=8765
        TCP port for WebSocket IPC communication.
    on_event : Callable[[ViewportEvent], None] or None, default=None
        Callback invoked whenever a validated ``ViewportEvent`` frame arrives.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        *,
        on_event: Callable[[ViewportEvent], None] | None = None,
    ) -> None:
        self.host: str = host
        self.port: int = port
        self._on_event: Callable[[ViewportEvent], None] | None = on_event

    def start(self) -> None:
        """Start the background WebSocket hub/listener worker thread."""
        raise NotImplementedError(
            "Phase 0 stub: ViewportHubClient.start is implemented in Phase 4."
        )

    def stop(self) -> None:
        """Stop the background WebSocket hub/listener and close active connections."""
        raise NotImplementedError("Phase 0 stub: ViewportHubClient.stop is implemented in Phase 4.")


__all__ = ["ViewportHubClient"]
