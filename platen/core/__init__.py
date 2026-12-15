"""Core primitives, compiler-style errors, geometry, fonts, protocols, and state graph."""

from __future__ import annotations

from platen.core import errors
from platen.core.accel import accel_backend
from platen.core.cache import GLOBAL_RENDER_CACHE, RenderCache, compute_content_key
from platen.core.errors import (
    CanvasOcclusionError,
    ContrastError,
    InvalidAssetError,
    InvalidTransactionError,
    LayerNotFoundError,
    LayerOverlapError,
    LayoutOverflowError,
    OpenStudioError,
    PackIntegrityError,
    PlatenError,
    SandboxSecurityError,
    SparseLayoutError,
    SpatialBoundsError,
    TimelineOverlapError,
    TimelineSyncError,
    UnsupportedGlyphError,
)
from platen.core.fonts import FontRegistry, FontStyle
from platen.core.geometry import Anchor, Padding, Rect
from platen.core.graph import StateDiff, TransactionRecord, VersionedStateGraph
from platen.core.ipc import IPCBroadcaster, LocalWebSocketHub, ViewportEvent
from platen.core.probe import (
    HostEnvironmentReport,
    HostToolStatus,
    probe_browser,
    probe_ffmpeg,
    probe_host_environment,
    probe_latex,
    probe_manim,
    probe_sklearn,
)
from platen.core.protocols import RenderableCanvas, StatefulArtifact
from platen.core.session import Session
from platen.core.theme import BrandTheme

__all__ = [
    "Anchor",
    "BrandTheme",
    "CanvasOcclusionError",
    "ContrastError",
    "FontRegistry",
    "FontStyle",
    "GLOBAL_RENDER_CACHE",
    "HostEnvironmentReport",
    "HostToolStatus",
    "IPCBroadcaster",
    "InvalidAssetError",
    "InvalidTransactionError",
    "LayerNotFoundError",
    "LayerOverlapError",
    "LayoutOverflowError",
    "LocalWebSocketHub",
    "OpenStudioError",
    "PlatenError",
    "PackIntegrityError",
    "Padding",
    "Rect",
    "RenderCache",
    "RenderableCanvas",
    "SandboxSecurityError",
    "Session",
    "SparseLayoutError",
    "SpatialBoundsError",
    "StateDiff",
    "StatefulArtifact",
    "TimelineOverlapError",
    "TimelineSyncError",
    "TransactionRecord",
    "UnsupportedGlyphError",
    "VersionedStateGraph",
    "ViewportEvent",
    "accel_backend",
    "compute_content_key",
    "errors",
    "probe_browser",
    "probe_ffmpeg",
    "probe_host_environment",
    "probe_latex",
    "probe_manim",
    "probe_sklearn",
]
