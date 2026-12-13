"""Core primitives, compiler-style errors, geometry, fonts, protocols, and state graph."""

from __future__ import annotations

from openstudio.core import errors
from openstudio.core.accel import accel_backend
from openstudio.core.cache import GLOBAL_RENDER_CACHE, RenderCache, compute_content_key
from openstudio.core.errors import (
    CanvasOcclusionError,
    ContrastError,
    InvalidAssetError,
    InvalidTransactionError,
    LayerNotFoundError,
    LayerOverlapError,
    LayoutOverflowError,
    OpenStudioError,
    PackIntegrityError,
    SandboxSecurityError,
    SparseLayoutError,
    SpatialBoundsError,
    TimelineOverlapError,
    TimelineSyncError,
    UnsupportedGlyphError,
)
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.core.geometry import Anchor, Padding, Rect
from openstudio.core.graph import StateDiff, TransactionRecord, VersionedStateGraph
from openstudio.core.ipc import IPCBroadcaster, LocalWebSocketHub, ViewportEvent
from openstudio.core.probe import (
    HostEnvironmentReport,
    HostToolStatus,
    probe_browser,
    probe_ffmpeg,
    probe_host_environment,
    probe_latex,
    probe_manim,
    probe_sklearn,
)
from openstudio.core.protocols import RenderableCanvas, StatefulArtifact
from openstudio.core.session import Session
from openstudio.core.theme import BrandTheme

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
