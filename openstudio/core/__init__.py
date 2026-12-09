"""Core primitives, compiler-style errors, geometry, fonts, protocols, and state graph."""

from __future__ import annotations

from openstudio.core import errors
from openstudio.core.errors import (
    ContrastError,
    InvalidTransactionError,
    LayerNotFoundError,
    LayerOverlapError,
    LayoutOverflowError,
    OpenStudioError,
    SpatialBoundsError,
    TimelineOverlapError,
)
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.core.geometry import Anchor, Padding, Rect
from openstudio.core.graph import StateDiff, TransactionRecord, VersionedStateGraph
from openstudio.core.ipc import IPCBroadcaster, LocalWebSocketHub, ViewportEvent
from openstudio.core.protocols import RenderableCanvas, StatefulArtifact
from openstudio.core.session import Session

__all__ = [
    "Anchor",
    "ContrastError",
    "FontRegistry",
    "FontStyle",
    "IPCBroadcaster",
    "InvalidTransactionError",
    "LayerNotFoundError",
    "LayerOverlapError",
    "LayoutOverflowError",
    "LocalWebSocketHub",
    "OpenStudioError",
    "Padding",
    "Rect",
    "RenderableCanvas",
    "Session",
    "SpatialBoundsError",
    "StateDiff",
    "StatefulArtifact",
    "TimelineOverlapError",
    "TransactionRecord",
    "VersionedStateGraph",
    "ViewportEvent",
    "errors",
]
