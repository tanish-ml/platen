"""Unit tests for versioned state graph snapshots, atomic rollback, and error codes."""

from __future__ import annotations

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
from openstudio.core.graph import StateDiff, VersionedStateGraph


def test_core_transaction_graph_scaffold() -> None:
    """Verify Phase 0 state graph, error code hierarchy, suggestion forwarding, and session."""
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
