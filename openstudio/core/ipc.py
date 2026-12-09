"""Non-blocking WebSocket IPC protocol models and localhost event broadcaster."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ViewportEvent(BaseModel):
    """Represent a JSON-serializable state and preview update sent over WebSocket IPC.

    Parameters
    ----------
    event_type : str
        Event category (for example ``"state_committed"`` or ``"artifact_registered"``).
    artifact_id : str
        Unique identifier of the emitting ``Canvas`` or ``Document``.
    artifact_kind : str
        Artifact domain discriminator (``"canvas"`` or ``"document"``).
    version : int
        Committed state graph version number.
    timestamp : float
        UTC Unix epoch timestamp in seconds.
    label : str, default="edit"
        Transaction label associated with the state update.
    state : dict[str, Any]
        Full JSON-serializable ``inspect_state()`` snapshot.
    diff : dict[str, Any] or None, default=None
        Structural diff dictionary describing added, modified, and removed elements.
    preview_png_b64 : str or None, default=None
        Optional base64-encoded PNG preview frame (or first page preview).
    pages_png_b64 : list[str] or None, default=None
        Optional list of base64-encoded PNG page previews for multi-page documents.
    """

    event_type: str = Field(default="state_committed")
    artifact_id: str
    artifact_kind: str
    version: int
    timestamp: float
    label: str = Field(default="edit")
    state: dict[str, Any] = Field(default_factory=dict)
    diff: dict[str, Any] | None = Field(default=None)
    preview_png_b64: str | None = Field(default=None)
    pages_png_b64: list[str] | None = Field(default=None)


class IPCBroadcaster:
    """Publish ``ViewportEvent`` payloads non-blockingly over ``ws://host:port``.

    Parameters
    ----------
    host : str, default="127.0.0.1"
        Localhost interface address for WebSocket IPC.
    port : int, default=8765
        TCP port for WebSocket IPC hub/server communication.
    enabled : bool, default=True
        Whether network IPC publishing is active.
    connect_timeout_s : float, default=0.02
        Fast-fail connection timeout ensuring headless execution is never blocked.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        *,
        enabled: bool = True,
        connect_timeout_s: float = 0.02,
    ) -> None:
        self.host: str = host
        self.port: int = port
        self.enabled: bool = enabled
        self.connect_timeout_s: float = connect_timeout_s

    @property
    def uri(self) -> str:
        """Return the ``ws://host:port`` WebSocket endpoint URI."""
        return f"ws://{self.host}:{self.port}"

    def publish(self, event: ViewportEvent) -> bool:
        """Enqueue or dispatch a ``ViewportEvent`` without blocking the caller.

        Parameters
        ----------
        event : ViewportEvent
            Validated viewport event payload to transmit.

        Returns
        -------
        bool
            ``True`` if the event was accepted for dispatch, ``False`` when disabled.
        """
        raise NotImplementedError("Phase 0 stub: IPCBroadcaster.publish is implemented in Phase 1.")

    def close(self) -> None:
        """Shut down any background IPC loop and release socket resources."""
        raise NotImplementedError("Phase 0 stub: IPCBroadcaster.close is implemented in Phase 1.")


__all__ = ["IPCBroadcaster", "ViewportEvent"]
