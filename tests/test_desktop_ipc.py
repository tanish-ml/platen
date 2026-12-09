"""Integration tests for non-blocking WebSocket IPC and ``desktop_app`` hub client."""

from __future__ import annotations

from desktop_app import ViewportHubClient
from openstudio.core.ipc import IPCBroadcaster, ViewportEvent


def test_desktop_ipc_models_and_client_scaffold() -> None:
    """Verify ``ViewportEvent``, ``IPCBroadcaster``, and ``ViewportHubClient`` stubs."""
    event = ViewportEvent(
        artifact_id="canvas_1",
        artifact_kind="canvas",
        version=1,
        timestamp=1700000000.0,
        state={"id": "canvas_1"},
    )
    broadcaster = IPCBroadcaster(enabled=False)
    hub = ViewportHubClient(host="127.0.0.1", port=8765)
    assert event.artifact_id == "canvas_1"
    assert broadcaster.uri == "ws://127.0.0.1:8765"
    assert hub.port == 8765
