"""Unified 2D geometry primitives, 9-point anchors, and padding structures."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Anchor(StrEnum):
    """Enumerate 9-point cardinal and ordinal spatial alignment anchors."""

    TOP_LEFT = "top_left"
    TOP_CENTER = "top_center"
    TOP_RIGHT = "top_right"
    CENTER_LEFT = "center_left"
    CENTER = "center"
    CENTER_RIGHT = "center_right"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_CENTER = "bottom_center"
    BOTTOM_RIGHT = "bottom_right"


@dataclass(frozen=True, slots=True)
class Padding:
    """Represent four-edge box padding or page margin dimensions.

    Parameters
    ----------
    top : float
        Top edge inset in pixels or typographic points.
    right : float
        Right edge inset in pixels or typographic points.
    bottom : float
        Bottom edge inset in pixels or typographic points.
    left : float
        Left edge inset in pixels or typographic points.
    """

    top: float
    right: float
    bottom: float
    left: float

    @classmethod
    def uniform(cls, value: float) -> Padding:
        """Create uniform padding across all four edges.

        Parameters
        ----------
        value : float
            Inset distance applied identically to top, right, bottom, and left.

        Returns
        -------
        Padding
            Uniform four-edge ``Padding`` instance.
        """
        raise NotImplementedError("Phase 0 stub: Padding.uniform is implemented in Phase 1.")

    @classmethod
    def from_value(cls, value: Padding | float) -> Padding:
        """Normalize a scalar float or existing ``Padding`` into a ``Padding`` object.

        Parameters
        ----------
        value : Padding or float
            Scalar uniform inset or pre-constructed ``Padding``.

        Returns
        -------
        Padding
            Normalized ``Padding`` instance.
        """
        raise NotImplementedError("Phase 0 stub: Padding.from_value is implemented in Phase 1.")


@dataclass(frozen=True, slots=True)
class Rect:
    """Represent an axis-aligned 2D bounding rectangle.

    Parameters
    ----------
    x : float
        Horizontal origin coordinate of the top-left corner.
    y : float
        Vertical origin coordinate of the top-left corner.
    width : float
        Horizontal span of the rectangle (must be non-negative).
    height : float
        Vertical span of the rectangle (must be non-negative).
    """

    x: float
    y: float
    width: float
    height: float

    @property
    def left(self) -> float:
        """Return the left X coordinate of the rectangle."""
        raise NotImplementedError("Phase 0 stub: Rect.left is implemented in Phase 1.")

    @property
    def right(self) -> float:
        """Return the right X coordinate (``x + width``) of the rectangle."""
        raise NotImplementedError("Phase 0 stub: Rect.right is implemented in Phase 1.")

    @property
    def top(self) -> float:
        """Return the top Y coordinate of the rectangle."""
        raise NotImplementedError("Phase 0 stub: Rect.top is implemented in Phase 1.")

    @property
    def bottom(self) -> float:
        """Return the bottom Y coordinate (``y + height``) of the rectangle."""
        raise NotImplementedError("Phase 0 stub: Rect.bottom is implemented in Phase 1.")

    @property
    def center_x(self) -> float:
        """Return the horizontal midpoint X coordinate of the rectangle."""
        raise NotImplementedError("Phase 0 stub: Rect.center_x is implemented in Phase 1.")

    @property
    def center_y(self) -> float:
        """Return the vertical midpoint Y coordinate of the rectangle."""
        raise NotImplementedError("Phase 0 stub: Rect.center_y is implemented in Phase 1.")

    def contains(self, other: Rect) -> bool:
        """Determine whether ``other`` lies completely inside this rectangle.

        Parameters
        ----------
        other : Rect
            Candidate inner bounding rectangle.

        Returns
        -------
        bool
            ``True`` if every edge of ``other`` lies within or on this rectangle's edges.
        """
        raise NotImplementedError("Phase 0 stub: Rect.contains is implemented in Phase 1.")

    def intersects(self, other: Rect) -> bool:
        """Determine whether ``other`` shares positive area with this rectangle.

        Parameters
        ----------
        other : Rect
            Candidate colliding rectangle.

        Returns
        -------
        bool
            ``True`` if the intersection of both rectangles has strictly positive area.
        """
        raise NotImplementedError("Phase 0 stub: Rect.intersects is implemented in Phase 1.")

    def intersection(self, other: Rect) -> Rect | None:
        """Compute the overlapping rectangle shared with ``other``.

        Parameters
        ----------
        other : Rect
            Other axis-aligned rectangle.

        Returns
        -------
        Rect or None
            Overlapping ``Rect`` when areas intersect, otherwise ``None``.
        """
        raise NotImplementedError("Phase 0 stub: Rect.intersection is implemented in Phase 1.")

    def inset(self, padding: Padding | float) -> Rect:
        """Return a new rectangle shrunk inward by ``padding``.

        Parameters
        ----------
        padding : Padding or float
            Uniform scalar inset or four-edge ``Padding``.

        Returns
        -------
        Rect
            Inset bounding rectangle.
        """
        raise NotImplementedError("Phase 0 stub: Rect.inset is implemented in Phase 1.")

    def anchor_point(self, anchor: Anchor | str) -> tuple[float, float]:
        """Resolve the ``(x, y)`` coordinate corresponding to a 9-point ``Anchor``.

        Parameters
        ----------
        anchor : Anchor or str
            Target 9-point anchor position on this rectangle.

        Returns
        -------
        tuple[float, float]
            Resolved ``(x, y)`` coordinate pair.
        """
        raise NotImplementedError("Phase 0 stub: Rect.anchor_point is implemented in Phase 1.")


__all__ = ["Anchor", "Padding", "Rect"]
