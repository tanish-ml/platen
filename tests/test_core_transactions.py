"""Unit tests for versioned state graph snapshots, atomic rollback, IPC, and error codes."""

from __future__ import annotations

import socket
import threading
import time
from typing import Any

import pytest

from openstudio import (
    ContrastError,
    InvalidTransactionError,
    LayerNotFoundError,
    LayerOverlapError,
    LayoutOverflowError,
    OpenStudioError,
    Session,
    SpatialBoundsError,
)
from openstudio.core.graph import StateDiff, TransactionRecord, VersionedStateGraph
from openstudio.core.ipc import IPCBroadcaster, LocalWebSocketHub, ViewportEvent


def _event(label: str = "edit", version: int = 1) -> ViewportEvent:
    return ViewportEvent(
        artifact_id="a1",
        artifact_kind="canvas",
        version=version,
        timestamp=time.time(),
        label=label,
    )


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _new_graph() -> VersionedStateGraph[dict[str, Any]]:
    return VersionedStateGraph({"a": {"items": [1, 2]}, "b": 1})


def test_core_transaction_graph_scaffold() -> None:
    """Verify state graph, error code hierarchy, suggestion forwarding, and session."""
    graph: VersionedStateGraph[dict[str, int]] = VersionedStateGraph({"count": 0})
    diff = StateDiff(added=("layer_1",))
    errors_under_test = [
        (SpatialBoundsError("Out of bounds.", suggestion="align_to"), "OS-E001"),
        (LayerOverlapError("Overlapping.", suggestion="place_below"), "OS-E002"),
        (ContrastError("Low contrast.", suggestion="update_layer"), "OS-E003"),
        (LayerNotFoundError("Unknown layer.", suggestion="inspect_state"), "OS-E004"),
        (LayoutOverflowError("Page overflow.", suggestion="add_page"), "OS-E101"),
        (InvalidTransactionError("Nested tx.", suggestion="flatten"), "OS-E201"),
    ]
    session = Session(enable_ipc=False)
    assert graph.version == 0
    assert diff.added == ("layer_1",)
    for err, expected_code in errors_under_test:
        assert isinstance(err, OpenStudioError)
        assert err.code == expected_code
        assert err.suggestion is not None
        assert err.remediation == err.suggestion
    assert session.enable_ipc is False


def test_commit_increments_version_and_history() -> None:
    """Verify committing a transaction increments version and records history."""
    graph = _new_graph()
    with graph.transaction("first") as state:
        state["b"] = 2
    assert graph.version == 1
    assert graph.state["b"] == 2
    assert graph.history[0].label == "first"
    assert not graph.in_transaction


def test_version_monotonic() -> None:
    """Verify sequential commits produce strictly increasing versions and timestamps."""
    graph = _new_graph()
    for i in range(5):
        with graph.transaction(f"t{i}") as state:
            state["b"] = i + 10
    assert [r.version for r in graph.history] == [1, 2, 3, 4, 5]
    stamps = [r.timestamp for r in graph.history]
    assert stamps == sorted(stamps)


def test_diff_added_modified_removed() -> None:
    """Verify automatic mapping diff tracks added, modified, and removed keys."""
    graph = _new_graph()
    with graph.transaction("mix") as state:
        state["c"] = 3
        state["b"] = 99
        del state["a"]
    diff = graph.history[-1].diff
    assert diff.added == ("c",)
    assert diff.modified == ("b",)
    assert diff.removed == ("a",)
    assert not diff.is_empty


def test_diff_empty_and_to_dict() -> None:
    """Verify empty no-op diff flags is_empty and serializes cleanly."""
    graph = _new_graph()
    with graph.transaction("noop"):
        pass
    diff = graph.history[-1].diff
    assert diff.is_empty
    assert diff.to_dict() == {"added": [], "modified": [], "removed": []}
    assert StateDiff(added=("x",), removed=("y",)).to_dict()["added"] == ["x"]


def test_diff_nested_modification_detected() -> None:
    """Verify nested container mutations mark the parent key as modified."""
    graph = _new_graph()
    with graph.transaction("nested") as state:
        state["a"]["items"].append(3)
    assert graph.history[-1].diff.modified == ("a",)


def test_non_mapping_state_yields_empty_diff() -> None:
    """Verify non-mapping state graphs default to an empty StateDiff."""
    graph: VersionedStateGraph[list[int]] = VersionedStateGraph([1])
    with graph.transaction("append") as state:
        state.append(2)
    assert graph.state == [1, 2]
    assert graph.history[-1].diff.is_empty


def test_custom_clone_fn_used() -> None:
    """Verify custom clone_fn is called for snapshotting and rollback."""
    calls: list[int] = []

    def clone(state: dict[str, int]) -> dict[str, int]:
        calls.append(1)
        return dict(state)

    graph: VersionedStateGraph[dict[str, int]] = VersionedStateGraph({"n": 1}, clone_fn=clone)
    with pytest.raises(RuntimeError), graph.transaction() as state:
        state["n"] = 5
        raise RuntimeError("boom")
    assert calls == [1]
    assert graph.state == {"n": 1}


def test_custom_diff_fn_used() -> None:
    """Verify custom diff_fn overrides default mapping diff computation."""

    def diff_fn(before: dict[str, int], after: dict[str, int]) -> StateDiff:
        return StateDiff(modified=("custom",))

    graph: VersionedStateGraph[dict[str, int]] = VersionedStateGraph({"n": 1}, diff_fn=diff_fn)
    with graph.transaction("x") as state:
        state["n"] = 2
    assert graph.history[-1].diff.modified == ("custom",)


def test_inspect_history_serializes() -> None:
    """Verify inspect_history returns JSON-serializable TransactionRecord dicts."""
    graph = _new_graph()
    with graph.transaction("one") as state:
        state["z"] = 1
    history = graph.inspect_history()
    assert history[0]["version"] == 1
    assert history[0]["label"] == "one"
    assert history[0]["diff"]["added"] == ["z"]
    record = graph.history[0]
    assert isinstance(record, TransactionRecord)
    assert record.to_dict() == history[0]


def test_on_commit_callback_receives_record() -> None:
    """Verify on_commit hook receives the committed TransactionRecord."""
    graph = _new_graph()
    seen: list[tuple[int, str]] = []
    with graph.transaction("cb", on_commit=lambda rec, st: seen.append((rec.version, rec.label))):
        pass
    assert seen == [(1, "cb")]


def test_body_exception_rolls_back_fully() -> None:
    """Verify exceptions inside a transaction restore nested state atomically."""
    graph = _new_graph()
    with pytest.raises(ValueError, match="bad"), graph.transaction("fail") as state:
        state["a"]["items"].append(99)
        state["new"] = {"k": [1]}
        del state["b"]
        raise ValueError("bad")
    assert graph.state == {"a": {"items": [1, 2]}, "b": 1}
    assert graph.version == 0
    assert graph.history == ()
    assert not graph.in_transaction


def test_validator_spatial_bounds_error_rolls_back() -> None:
    """Verify SpatialBoundsError raised by validator rolls back cleanly."""
    graph = _new_graph()

    def validator(state: dict[str, Any]) -> None:
        if len(state["a"]["items"]) > 2:
            raise SpatialBoundsError("overflow", suggestion="align_to")

    with pytest.raises(SpatialBoundsError) as excinfo, graph.transaction(validator=validator) as s:
        s["a"]["items"].append(3)
    assert excinfo.value.code == "OS-E001"
    assert graph.state["a"]["items"] == [1, 2]
    assert graph.version == 0


def test_validator_layout_overflow_error_rolls_back() -> None:
    """Verify LayoutOverflowError raised by validator rolls back cleanly."""
    graph = _new_graph()

    def validator(state: dict[str, Any]) -> None:
        if "extra" in state:
            raise LayoutOverflowError("too tall")

    with pytest.raises(LayoutOverflowError), graph.transaction(validator=validator) as s:
        s["extra"] = [1]
        s["b"] = 7
    assert graph.state == {"a": {"items": [1, 2]}, "b": 1}
    assert graph.version == 0


def test_graph_usable_after_rollback() -> None:
    """Verify subsequent transactions commit normally after a rollback."""
    graph = _new_graph()
    with pytest.raises(ValueError, match="x"), graph.transaction():
        raise ValueError("x")
    with graph.transaction("ok") as state:
        state["b"] = 5
    assert graph.version == 1
    assert graph.state["b"] == 5


def test_on_rollback_called_and_errors_suppressed() -> None:
    """Verify on_rollback receives the original error and cannot mask it."""
    graph = _new_graph()
    captured: list[BaseException] = []

    def on_rollback(exc: BaseException, state: dict[str, Any]) -> None:
        captured.append(exc)
        assert state["b"] == 1
        raise RuntimeError("telemetry failure")

    with pytest.raises(ValueError, match="orig"), graph.transaction(on_rollback=on_rollback) as s:
        s["b"] = 2
        raise ValueError("orig")
    assert isinstance(captured[0], ValueError)


def test_nested_transaction_raises_e201() -> None:
    """Verify nested transactions on the same graph raise InvalidTransactionError."""
    graph = _new_graph()
    with (
        graph.transaction("outer") as state,
        pytest.raises(InvalidTransactionError) as excinfo,
        graph.transaction("inner"),
    ):
        pass
    assert excinfo.value.code == "OS-E201"
    assert excinfo.value.remediation is not None
    assert "Do not nest" in excinfo.value.remediation
    state["b"] = 3
    assert graph.version == 1
    assert graph.state["b"] == 3


def test_ipc_event_model_diagnostics_field() -> None:
    """Verify ViewportEvent diagnostics field roundtrips through JSON."""
    event = _event()
    assert event.diagnostics is None
    event2 = ViewportEvent(
        artifact_id="a",
        artifact_kind="canvas",
        version=0,
        timestamp=1.0,
        diagnostics={"code": "OS-E001"},
    )
    assert ViewportEvent.model_validate_json(event2.model_dump_json()) == event2


def test_ipc_disabled_publish_returns_false() -> None:
    """Verify disabled IPCBroadcaster drops events and returns False."""
    broadcaster = IPCBroadcaster(enabled=False)
    assert broadcaster.publish(_event()) is False
    broadcaster.close()


def test_ipc_offline_publish_is_fast_and_flush_clean() -> None:
    """Verify offline publish never blocks and flush drains cleanly."""
    broadcaster = IPCBroadcaster(port=_free_port())
    try:
        start = time.perf_counter()
        assert broadcaster.publish(_event()) is True
        elapsed = time.perf_counter() - start
        assert elapsed < 0.010
        assert isinstance(broadcaster.flush(timeout=3.0), bool)
        assert broadcaster.sent_count == 0
    finally:
        broadcaster.close()


def test_ipc_queue_overflow_never_blocks() -> None:
    """Verify publishing past queue capacity drops oldest events without blocking."""
    broadcaster = IPCBroadcaster(port=_free_port(), connect_timeout_s=0.15)
    try:
        start = time.perf_counter()
        for i in range(200):
            broadcaster.publish(_event(version=i))
        assert (time.perf_counter() - start) / 200 < 0.005
    finally:
        broadcaster.close()


def test_ipc_close_idempotent() -> None:
    """Verify IPCBroadcaster.close is idempotent and stops further publishing."""
    broadcaster = IPCBroadcaster(port=_free_port())
    broadcaster.publish(_event())
    broadcaster.close()
    broadcaster.close()
    assert broadcaster.publish(_event()) is False


def test_hub_roundtrip_latency_under_50ms() -> None:
    """Verify steady-state IPC broadcast to LocalWebSocketHub completes in <50ms."""
    arrived = threading.Event()
    with LocalWebSocketHub(port=0, on_event=lambda e: arrived.set()) as hub:
        assert hub.bound_port > 0
        session = Session(port=hub.bound_port, enable_ipc=True)
        try:
            session.broadcast(_event("warmup"))
            for _ in range(50):
                if hub.recent_events():
                    break
                time.sleep(0.02)
            assert hub.recent_events(), "warm-up event never reached the hub"
            arrived.clear()
            start = time.perf_counter()
            session.broadcast(_event("measured"))
            assert arrived.wait(timeout=1.0)
            latency = time.perf_counter() - start
            assert latency < 0.050, f"IPC latency {latency * 1000:.1f} ms"
            assert [e.label for e in hub.recent_events()] == ["warmup", "measured"]
        finally:
            session.close()


def test_hub_relays_to_observers_and_session_registers() -> None:
    """Verify Session.register broadcasts artifact_registered to hub observers."""
    from websockets.sync.client import connect

    class Art:
        id = "art1"

        def inspect_state(self) -> dict[str, Any]:
            return {"version": 3, "id": "art1"}

    with LocalWebSocketHub(port=0) as hub, connect(hub.uri, open_timeout=2.0) as observer:
        time.sleep(0.05)
        session = Session(port=hub.bound_port, enable_ipc=True)
        try:
            session.register(Art())
            assert session.flush_ipc(timeout=2.0)
            message = observer.recv(timeout=2.0)
            event = ViewportEvent.model_validate_json(str(message))
            assert event.event_type == "artifact_registered"
            assert event.artifact_id == "art1"
            assert event.version == 3
        finally:
            session.close()


def test_session_registry_and_inspect_state() -> None:
    """Verify Session artifact registration, lookup, inspection, and unregistration."""

    class Art:
        id = "x"

        def inspect_state(self) -> dict[str, Any]:
            return {"n": 1}

    session = Session(enable_ipc=False)
    art = Art()
    assert session.register(art) is art
    assert session.get_artifact("x") is art
    snapshot = session.inspect_state()
    assert snapshot["artifact_count"] == 1
    assert snapshot["artifacts"] == {"x": {"n": 1}}
    assert snapshot["enable_ipc"] is False
    assert session.broadcast(_event()) is False
    session.unregister("x")
    with pytest.raises(KeyError):
        session.get_artifact("x")
    session.close()
    session.close()


def test_graph_undo_redo_and_diff_versions() -> None:
    """Verify time-travel undo/redo branching and diff_versions across snapshots."""
    graph = _new_graph()
    assert graph.undo() is False
    assert graph.redo() is False

    with graph.transaction("v1") as state:
        state["c"] = 10
    with graph.transaction("v2") as state:
        state["b"] = 42
        del state["a"]

    assert graph.version == 2
    diff_0_2 = graph.diff_versions(0, 2)
    assert diff_0_2.added == ("c",)
    assert diff_0_2.modified == ("b",)
    assert diff_0_2.removed == ("a",)

    assert graph.undo() is True
    assert graph.version == 1
    assert "a" in graph.state and graph.state["b"] == 1 and graph.state["c"] == 10

    assert graph.redo() is True
    assert graph.version == 2
    assert "a" not in graph.state and graph.state["b"] == 42

    # Undo then commit a new branch clears redo stack.
    assert graph.undo() is True
    with graph.transaction("branch") as state:
        state["d"] = 99
    assert graph.redo() is False
    assert graph.state["d"] == 99
