"""Compiler-style exception hierarchy for OpenStudio spatial, layout, and state validation."""

from __future__ import annotations

from typing import Any


class OpenStudioError(Exception):
    """Represent a structured, actionable OpenStudio SDK exception.

    Parameters
    ----------
    message : str
        Human- and LLM-readable explanation of the failure including concrete metrics.
    code : str, default="OS-E000"
        Stable compiler-style diagnostic code (for example ``"OS-E001"``).
    remediation : str or None, default=None
        Concrete programmatic SDK call or parameter adjustment to fix the issue.
    suggestion : str or None, default=None
        Optional alias for ``remediation`` when constructing diagnostic errors.
    details : dict[str, Any] or None, default=None
        Machine-readable diagnostic payload containing exact coordinates or deltas.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str = "OS-E000",
        remediation: str | None = None,
        suggestion: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        resolved_remediation = remediation if remediation is not None else suggestion
        self.message: str = message
        self.code: str = code
        self.remediation: str | None = resolved_remediation
        self.details: dict[str, Any] = details if details is not None else {}

    @property
    def suggestion(self) -> str | None:
        """Return the programmatic remediation suggestion alias for ``remediation``."""
        return self.remediation

    def __str__(self) -> str:
        """Render a compiler-style diagnostic string with optional remediation."""
        text = f"[{self.code}] {type(self).__name__}: {self.message}"
        if self.remediation:
            text += f"\n  Remediation: {self.remediation}"
        return text

    def to_dict(self) -> dict[str, Any]:
        """Serialize the diagnostic into a structured dictionary.

        Returns
        -------
        dict[str, Any]
            Mapping with ``error_type``, ``code``, ``message``, ``remediation``, ``details``.
        """
        return {
            "error_type": type(self).__name__,
            "code": self.code,
            "message": self.message,
            "remediation": self.remediation,
            "details": self.details,
        }


class SpatialBoundsError(OpenStudioError):
    """Signal that one or more canvas layers extend beyond permitted canvas boundaries.

    Parameters
    ----------
    message : str
        Diagnostic message detailing pixel overflow deltas per edge.
    remediation : str or None, default=None
        Suggested ``align_to`` or ``update_layer`` remediation snippet.
    suggestion : str or None, default=None
        Optional alias for ``remediation`` when constructing diagnostic errors.
    details : dict[str, Any] or None, default=None
        Structured overflow payload with layer IDs, bounding boxes, and deltas.
    """

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        suggestion: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code="OS-E001",
            remediation=remediation,
            suggestion=suggestion,
            details=details,
        )


class LayerOverlapError(OpenStudioError):
    """Signal an unintended bounding-box intersection between canvas layers.

    Parameters
    ----------
    message : str
        Diagnostic message naming colliding layers and intersection area.
    remediation : str or None, default=None
        Suggested ``place_below`` or ``place_right_of`` call to resolve collision.
    suggestion : str or None, default=None
        Optional alias for ``remediation`` when constructing diagnostic errors.
    details : dict[str, Any] or None, default=None
        Structured collision payload with colliding layer IDs and intersection rect.
    """

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        suggestion: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code="OS-E002",
            remediation=remediation,
            suggestion=suggestion,
            details=details,
        )


class ContrastError(OpenStudioError):
    """Signal that a text layer violates WCAG relative luminance contrast thresholds.

    Parameters
    ----------
    message : str
        Diagnostic message reporting measured contrast ratio versus required minimum.
    remediation : str or None, default=None
        Suggested foreground or background color adjustment to meet WCAG contrast.
    suggestion : str or None, default=None
        Optional alias for ``remediation`` when constructing diagnostic errors.
    details : dict[str, Any] or None, default=None
        Structured contrast payload containing ``layer_id``, ``ratio``, and ``min_ratio``.
    """

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        suggestion: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code="OS-E003",
            remediation=remediation,
            suggestion=suggestion,
            details=details,
        )


class LayerNotFoundError(OpenStudioError):
    """Signal that a requested layer identifier does not exist in the canvas scene graph.

    Parameters
    ----------
    message : str
        Diagnostic message listing the missing ID and available layer IDs.
    remediation : str or None, default=None
        Suggested lookup via ``canvas.inspect_state()``.
    suggestion : str or None, default=None
        Optional alias for ``remediation`` when constructing diagnostic errors.
    details : dict[str, Any] or None, default=None
        Structured payload containing ``layer_id`` and ``available_ids``.
    """

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        suggestion: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code="OS-E004",
            remediation=remediation,
            suggestion=suggestion,
            details=details,
        )


class UnsupportedGlyphError(OpenStudioError):
    """Signal that a text layer contains Unicode characters unsupported by the active font.

    Parameters
    ----------
    message : str
        Diagnostic message naming the layer ID and unsupported characters.
    remediation : str or None, default=None
        Suggested font registration (``FontRegistry.register_font(...)``) or fallback fix.
    suggestion : str or None, default=None
        Optional alias for ``remediation``.
    details : dict[str, Any] or None, default=None
        Structured payload containing ``layer_id``, ``font_family``, and ``missing_chars``.
    """

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        suggestion: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code="OS-E005",
            remediation=remediation,
            suggestion=suggestion,
            details=details,
        )


class LayoutOverflowError(OpenStudioError):
    """Signal that document blocks overflow page printable bounds when pagination is disabled.

    Parameters
    ----------
    message : str
        Diagnostic message reporting point overflow delta and offending block ID.
    remediation : str or None, default=None
        Suggested layout adjustment (for example enabling ``auto_paginate`` or shrinking spacing).
    suggestion : str or None, default=None
        Optional alias for ``remediation`` when constructing diagnostic errors.
    details : dict[str, Any] or None, default=None
        Structured overflow payload with page index, block ID, and overflow points.
    """

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        suggestion: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code="OS-E101",
            remediation=remediation,
            suggestion=suggestion,
            details=details,
        )


class InvalidTransactionError(OpenStudioError):
    """Signal an invalid state transaction operation such as nested or unopen commit/rollback.

    Parameters
    ----------
    message : str
        Diagnostic explanation of the transaction lifecycle violation.
    remediation : str or None, default=None
        Suggested ``with project.transaction():`` usage pattern.
    suggestion : str or None, default=None
        Optional alias for ``remediation`` when constructing diagnostic errors.
    details : dict[str, Any] or None, default=None
        Structured transaction state context.
    """

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        suggestion: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code="OS-E201",
            remediation=remediation,
            suggestion=suggestion,
            details=details,
        )


class TimelineOverlapError(OpenStudioError):
    """Signal overlapping clips on the same ``Timeline`` track or duration bound violation.

    Parameters
    ----------
    message : str
        Diagnostic message detailing overlapping clip IDs and time range in seconds.
    remediation : str or None, default=None
        Suggested clip ``start`` adjustment or separate track placement.
    suggestion : str or None, default=None
        Optional alias for ``remediation``.
    details : dict[str, Any] or None, default=None
        Structured timing payload with track ID, clip IDs, and overlap duration.
    """

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        suggestion: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code="OS-E301",
            remediation=remediation,
            suggestion=suggestion,
            details=details,
        )


class TimelineSyncError(OpenStudioError):
    """Signal audio-video synchronization drift or audio cue overrun on a ``Timeline``.

    Parameters
    ----------
    message : str
        Diagnostic message detailing the cue ID and timing drift in seconds.
    remediation : str or None, default=None
        Suggested cue timing trim or timeline duration extension.
    suggestion : str or None, default=None
        Optional alias for ``remediation``.
    details : dict[str, Any] or None, default=None
        Structured timing payload with cue ID, cue end, and timeline duration.
    """

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        suggestion: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code="OS-E302",
            remediation=remediation,
            suggestion=suggestion,
            details=details,
        )


class SandboxSecurityError(OpenStudioError):
    """Signal a blocked import, unsafe builtin, path traversal, or timeout in sandboxed code.

    Parameters
    ----------
    message : str
        Diagnostic message explaining the blocked AST node, path, or timeout.
    remediation : str or None, default=None
        Safe alternative guidance for the calling LLM agent.
    suggestion : str or None, default=None
        Optional alias for ``remediation``.
    details : dict[str, Any] or None, default=None
        Structured security payload (for example ``line``, ``symbol``, or ``path``).
    """

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        suggestion: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code="OS-E601",
            remediation=remediation,
            suggestion=suggestion,
            details=details,
        )


__all__ = [
    "ContrastError",
    "InvalidTransactionError",
    "LayerNotFoundError",
    "LayerOverlapError",
    "LayoutOverflowError",
    "OpenStudioError",
    "SandboxSecurityError",
    "SpatialBoundsError",
    "TimelineOverlapError",
    "TimelineSyncError",
    "UnsupportedGlyphError",
]
