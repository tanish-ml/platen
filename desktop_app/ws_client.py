"""WebSocket IPC listener and event hub bridging headless scripts to the Qt6 viewport."""

from __future__ import annotations

from collections.abc import Callable
from types import TracebackType

from openstudio.core.ipc import LocalWebSocketHub, ViewportEvent


class ViewportHubClient:
    """Host or subscribe to ``ws://host:port`` and forward ``ViewportEvent`` updates.

    Parameters
    ----------
    host : str, default="127.0.0.1"
        Localhost bind/connect address.
    port : int, default=8765
        TCP port for WebSocket IPC communication (``0`` selects an ephemeral port).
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
        self._hub: LocalWebSocketHub = LocalWebSocketHub(
            host=host,
            port=port,
            on_event=self._handle_event,
        )

    @property
    def bound_port(self) -> int:
        """Return the active bound TCP port (resolves ephemeral ``port=0`` after start)."""
        return self._hub.bound_port

    @property
    def uri(self) -> str:
        """Return the active ``ws://host:bound_port`` WebSocket URI."""
        return self._hub.uri

    def _handle_event(self, event: ViewportEvent) -> None:
        if self._on_event is not None:
            self._on_event(event)

    def recent_events(self) -> list[ViewportEvent]:
        """Return recent ``ViewportEvent`` frames received by the hub."""
        return self._hub.recent_events()

    def start(self) -> None:
        """Start the background WebSocket hub/listener worker thread."""
        self._hub.start()
        self.port = self._hub.bound_port

    def stop(self) -> None:
        """Stop the background WebSocket hub/listener and close active connections."""
        self._hub.stop()

    def __enter__(self) -> ViewportHubClient:
        """Start the viewport hub when entering a ``with`` block."""
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Stop the viewport hub when exiting a ``with`` block."""
        self.stop()


__all__ = ["ViewportHubClient"]
