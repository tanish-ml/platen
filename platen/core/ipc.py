"""Non-blocking WebSocket IPC protocol models, localhost event broadcaster, and relay hub."""

from __future__ import annotations

import asyncio
import contextlib
import queue
import threading
import time
from collections.abc import Callable
from types import TracebackType
from typing import Any

from pydantic import BaseModel, Field
from websockets.asyncio.server import Server, ServerConnection, broadcast, serve
from websockets.exceptions import WebSocketException
from websockets.sync.client import ClientConnection, connect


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
    diagnostics : dict[str, Any] or None, default=None
        Optional transaction rollback diagnostics (error code, message, details).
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
    diagnostics: dict[str, Any] | None = Field(default=None)


_QUEUE_MAXSIZE = 64


class IPCBroadcaster:
    """Publish ``ViewportEvent`` payloads non-blockingly over ``ws://host:port``.

    Events are queued and sent from a background daemon thread, so ``publish`` never
    blocks even when no viewport is listening.

    Parameters
    ----------
    host : str, default="127.0.0.1"
        Localhost interface address for WebSocket IPC.
    port : int, default=8765
        TCP port for WebSocket IPC hub/server communication.
    enabled : bool, default=True
        Whether network IPC publishing is active.
    connect_timeout_s : float, default=0.15
        Fast-fail connection timeout ensuring headless execution is never blocked.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        *,
        enabled: bool = True,
        connect_timeout_s: float = 0.15,
    ) -> None:
        self.host: str = host
        self.port: int = port
        self.enabled: bool = enabled
        self.connect_timeout_s: float = connect_timeout_s
        self._queue: queue.Queue[ViewportEvent | None] = queue.Queue(maxsize=_QUEUE_MAXSIZE)
        self._cond = threading.Condition()
        self._pending: int = 0
        self._sent: int = 0
        self._dropped: int = 0
        self._closed: bool = False
        self._thread: threading.Thread | None = None
        self._conn: ClientConnection | None = None
        self._cm: Any = None

    @property
    def uri(self) -> str:
        """Return the ``ws://host:port`` WebSocket endpoint URI."""
        return f"ws://{self.host}:{self.port}"

    @property
    def sent_count(self) -> int:
        """Return the number of events successfully sent over the socket."""
        return self._sent

    @property
    def dropped_count(self) -> int:
        """Return the number of events dropped (queue overflow or no listener)."""
        return self._dropped

    def _ensure_thread(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(
                target=self._run, name="openstudio-ipc-broadcaster", daemon=True
            )
            self._thread.start()

    def publish(self, event: ViewportEvent) -> bool:
        """Enqueue a ``ViewportEvent`` without blocking the caller.

        Parameters
        ----------
        event : ViewportEvent
            Validated viewport event payload to transmit.

        Returns
        -------
        bool
            ``True`` if the event was accepted for dispatch, ``False`` when disabled/closed.
        """
        if not self.enabled or self._closed:
            return False
        with self._cond:
            self._ensure_thread()
            while True:
                try:
                    self._queue.put_nowait(event)
                    self._pending += 1
                    break
                except queue.Full:
                    try:
                        dropped = self._queue.get_nowait()
                    except queue.Empty:
                        continue
                    if dropped is not None:
                        self._pending -= 1
                        self._dropped += 1
        return True

    def _finish_one(self) -> None:
        with self._cond:
            self._pending -= 1
            self._cond.notify_all()

    def _drop_connection(self) -> None:
        cm = getattr(self, "_cm", None)
        conn, self._conn = self._conn, None
        self._cm = None
        if cm is not None:
            with contextlib.suppress(Exception):
                cm.__exit__(None, None, None)
        elif conn is not None:
            with contextlib.suppress(Exception):
                conn.close()

    def _send(self, event: ViewportEvent) -> None:
        payload = event.model_dump_json()
        try:
            if self._conn is None:
                cm = connect(
                    self.uri,
                    open_timeout=self.connect_timeout_s,
                    close_timeout=0.05,
                )
                self._cm = cm
                self._conn = cm.__enter__()
            self._conn.send(payload)
            self._sent += 1
        except (OSError, TimeoutError, WebSocketException):
            self._drop_connection()
            self._dropped += 1

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                break
            try:
                self._send(item)
            except Exception:
                self._drop_connection()
                self._dropped += 1
            finally:
                self._finish_one()
        self._drop_connection()

    def flush(self, timeout: float = 0.5) -> bool:
        """Wait until all currently queued events have been processed.

        Parameters
        ----------
        timeout : float, default=0.5
            Maximum seconds to wait.

        Returns
        -------
        bool
            ``True`` when the queue drained within ``timeout``.
        """
        deadline = time.monotonic() + timeout
        with self._cond:
            while self._pending > 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._cond.wait(remaining)
        return True

    def close(self) -> None:
        """Shut down the background worker and release socket resources (idempotent)."""
        if self._closed:
            return
        self._closed = True
        thread = self._thread
        if thread is not None:
            with self._cond:
                try:
                    self._queue.put_nowait(None)
                except queue.Full:
                    with contextlib.suppress(queue.Empty):
                        self._queue.get_nowait()
                        self._pending -= 1
                    with contextlib.suppress(queue.Full):
                        self._queue.put_nowait(None)
            thread.join(timeout=1.0)
        self._drop_connection()


class LocalWebSocketHub:
    """Run a headless localhost WebSocket relay that stores and rebroadcasts viewport events.

    Parameters
    ----------
    host : str, default="127.0.0.1"
        Interface to bind.
    port : int, default=8765
        TCP port to bind; ``0`` selects an ephemeral port (see ``bound_port``).
    on_event : Callable[[ViewportEvent], None] or None, default=None
        Optional callback invoked (on the hub thread) for every received event.
    max_events : int, default=256
        Maximum number of recent events retained.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        *,
        on_event: Callable[[ViewportEvent], None] | None = None,
        max_events: int = 256,
    ) -> None:
        self.host: str = host
        self.port: int = port
        self.on_event: Callable[[ViewportEvent], None] | None = on_event
        self.max_events: int = max_events
        self.bound_port: int = port
        self._events: list[ViewportEvent] = []
        self._lock = threading.Lock()
        self._clients: set[ServerConnection] = set()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_event: asyncio.Event | None = None
        self._ready = threading.Event()
        self._start_error: BaseException | None = None

    @property
    def uri(self) -> str:
        """Return the ``ws://host:bound_port`` endpoint URI."""
        return f"ws://{self.host}:{self.bound_port}"

    def recent_events(self) -> list[ViewportEvent]:
        """Return a copy of the retained events, oldest first."""
        with self._lock:
            return list(self._events)

    async def _handler(self, ws: ServerConnection) -> None:
        self._clients.add(ws)
        try:
            async for message in ws:
                text = message if isinstance(message, str) else message.decode("utf-8")
                try:
                    event = ViewportEvent.model_validate_json(text)
                except ValueError:
                    continue
                with self._lock:
                    self._events.append(event)
                    del self._events[: -self.max_events]
                if self.on_event is not None:
                    with contextlib.suppress(Exception):
                        self.on_event(event)
                others = [c for c in self._clients if c is not ws]
                if others:
                    broadcast(others, text)
        except WebSocketException:
            pass
        finally:
            self._clients.discard(ws)

    async def _serve(self) -> None:
        self._stop_event = asyncio.Event()
        server: Server = await serve(self._handler, self.host, self.port)
        try:
            sockets = server.sockets
            self.bound_port = int(sockets[0].getsockname()[1])
            self._ready.set()
            await self._stop_event.wait()
        finally:
            server.close()
            await server.wait_closed()

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        try:
            loop.run_until_complete(self._serve())
        except BaseException as exc:
            self._start_error = exc
            self._ready.set()
        finally:
            loop.close()

    def start(self) -> LocalWebSocketHub:
        """Start the relay server in a background daemon thread.

        Returns
        -------
        LocalWebSocketHub
            This hub, once it is listening.
        """
        if self._thread is not None:
            return self
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="openstudio-ipc-hub", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=5.0)
        if self._start_error is not None:
            raise self._start_error
        return self

    def stop(self) -> None:
        """Stop the relay server and join its thread (idempotent)."""
        thread, self._thread = self._thread, None
        loop = self._loop
        if thread is None or loop is None:
            return
        stop_event = self._stop_event
        if stop_event is not None and not loop.is_closed():
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(stop_event.set)
        thread.join(timeout=2.0)

    def __enter__(self) -> LocalWebSocketHub:
        """Start the hub when entering a ``with`` block."""
        return self.start()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Stop the hub when leaving a ``with`` block."""
        self.stop()


__all__ = ["IPCBroadcaster", "LocalWebSocketHub", "ViewportEvent"]
