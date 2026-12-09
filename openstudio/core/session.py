"""Workspace session coordinator managing artifacts and optional live IPC broadcasting."""

from __future__ import annotations

import time
from types import TracebackType
from typing import Any, TypeVar

from openstudio.core.ipc import IPCBroadcaster, ViewportEvent
from openstudio.core.protocols import StatefulArtifact

ArtifactT = TypeVar("ArtifactT", bound=StatefulArtifact)


class Session:
    """Coordinate registered ``Canvas`` and ``Document`` artifacts in a workspace session.

    Parameters
    ----------
    host : str, default="127.0.0.1"
        WebSocket IPC host interface.
    port : int, default=8765
        WebSocket IPC port.
    enable_ipc : bool, default=True
        Enable non-blocking live viewport event broadcasting when ``True``.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        *,
        enable_ipc: bool = True,
    ) -> None:
        self.host: str = host
        self.port: int = port
        self.enable_ipc: bool = enable_ipc
        self._broadcaster: IPCBroadcaster = IPCBroadcaster(
            host=host,
            port=port,
            enabled=enable_ipc,
        )
        self._artifacts: dict[str, StatefulArtifact] = {}

    def register(self, obj: ArtifactT) -> ArtifactT:
        """Register a ``Canvas`` or ``Document`` artifact with this session.

        Parameters
        ----------
        obj : ArtifactT
            Artifact satisfying the ``StatefulArtifact`` protocol.

        Returns
        -------
        ArtifactT
            The registered artifact instance for fluent chaining.
        """
        self._artifacts[obj.id] = obj
        if self.enable_ipc:
            state = obj.inspect_state()
            version = state.get("version", 0)
            self.broadcast(
                ViewportEvent(
                    event_type="artifact_registered",
                    artifact_id=obj.id,
                    artifact_kind=type(obj).__name__.lower(),
                    version=version if isinstance(version, int) else 0,
                    timestamp=time.time(),
                    label="register",
                    state=state,
                )
            )
        return obj

    def unregister(self, artifact_id: str) -> None:
        """Remove an artifact from this session (no-op when unknown).

        Parameters
        ----------
        artifact_id : str
            Identifier of the artifact to remove.
        """
        self._artifacts.pop(artifact_id, None)

    def get_artifact(self, artifact_id: str) -> StatefulArtifact:
        """Return a registered artifact by identifier.

        Parameters
        ----------
        artifact_id : str
            Identifier of the artifact.

        Returns
        -------
        StatefulArtifact
            The registered artifact.

        Raises
        ------
        KeyError
            If no artifact with that identifier is registered.
        """
        try:
            return self._artifacts[artifact_id]
        except KeyError:
            known = sorted(self._artifacts)
            raise KeyError(f"Unknown artifact {artifact_id!r}; registered: {known}") from None

    def flush_ipc(self, timeout: float = 0.5) -> bool:
        """Wait for queued IPC events to be processed.

        Parameters
        ----------
        timeout : float, default=0.5
            Maximum seconds to wait.

        Returns
        -------
        bool
            ``True`` when the IPC queue drained within ``timeout``.
        """
        return self._broadcaster.flush(timeout)

    def broadcast(self, event: ViewportEvent) -> bool:
        """Broadcast a ``ViewportEvent`` through the session's non-blocking IPC channel.

        Parameters
        ----------
        event : ViewportEvent
            Event payload describing a committed transaction or state snapshot.

        Returns
        -------
        bool
            ``True`` when accepted for broadcast, ``False`` when IPC is disabled.
        """
        if not self.enable_ipc:
            return False
        return self._broadcaster.publish(event)

    def inspect_state(self) -> dict[str, Any]:
        """Return a JSON-serializable state snapshot of all registered session artifacts.

        Returns
        -------
        dict[str, Any]
            Aggregated workspace metadata and per-artifact state trees.
        """
        return {
            "host": self.host,
            "port": self.port,
            "enable_ipc": self.enable_ipc,
            "artifact_count": len(self._artifacts),
            "artifacts": {aid: art.inspect_state() for aid, art in self._artifacts.items()},
        }

    def close(self) -> None:
        """Close the session and release background IPC resources."""
        self._broadcaster.close()

    def __enter__(self) -> Session:
        """Enter the session context manager.

        Returns
        -------
        Session
            Active workspace ``Session`` instance.
        """
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Exit the session context manager and close IPC resources."""
        self.close()


__all__ = ["Session"]
