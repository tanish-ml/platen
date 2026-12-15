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


_ANCHOR_FACTORS: dict[Anchor, tuple[float, float]] = {
    Anchor.TOP_LEFT: (0.0, 0.0),
    Anchor.TOP_CENTER: (0.5, 0.0),
    Anchor.TOP_RIGHT: (1.0, 0.0),
    Anchor.CENTER_LEFT: (0.0, 0.5),
    Anchor.CENTER: (0.5, 0.5),
    Anchor.CENTER_RIGHT: (1.0, 0.5),
    Anchor.BOTTOM_LEFT: (0.0, 1.0),
    Anchor.BOTTOM_CENTER: (0.5, 1.0),
    Anchor.BOTTOM_RIGHT: (1.0, 1.0),
}

_HORIZONTAL_ALIGN: dict[str, float] = {"left": 0.0, "center": 0.5, "right": 1.0}
_VERTICAL_ALIGN: dict[str, float] = {"top": 0.0, "center": 0.5, "bottom": 1.0}


def _anchor_factors(anchor: Anchor | str) -> tuple[float, float]:
    """Resolve an anchor identifier into normalized ``(alpha_x, alpha_y)`` factors."""
    try:
        return _ANCHOR_FACTORS[Anchor(anchor)]
    except ValueError:
        valid = ", ".join(a.value for a in Anchor)
        raise ValueError(f"Unknown anchor {anchor!r}; expected one of: {valid}.") from None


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
        v = float(value)
        return cls(top=v, right=v, bottom=v, left=v)

    @classmethod
    def symmetric(cls, vertical: float = 0.0, horizontal: float = 0.0) -> Padding:
        """Create padding symmetric on the vertical and horizontal axes.

        Parameters
        ----------
        vertical : float, default=0.0
            Inset applied to top and bottom.
        horizontal : float, default=0.0
            Inset applied to left and right.

        Returns
        -------
        Padding
            Axis-symmetric ``Padding`` instance.
        """
        v = float(vertical)
        h = float(horizontal)
        return cls(top=v, right=h, bottom=v, left=h)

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
        if isinstance(value, Padding):
            return value
        return cls.uniform(value)

    @property
    def horizontal(self) -> float:
        """Return the combined left and right padding."""
        return self.left + self.right

    @property
    def vertical(self) -> float:
        """Return the combined top and bottom padding."""
        return self.top + self.bottom

    def to_dict(self) -> dict[str, float]:
        """Serialize the padding into a JSON-friendly dictionary.

        Returns
        -------
        dict[str, float]
            Mapping with ``top``, ``right``, ``bottom``, and ``left`` keys.
        """
        return {"top": self.top, "right": self.right, "bottom": self.bottom, "left": self.left}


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

    Raises
    ------
    ValueError
        If ``width`` or ``height`` is negative.
    """

    x: float
    y: float
    width: float
    height: float

    def __post_init__(self) -> None:
        """Validate that dimensions are non-negative."""
        if self.width < 0.0 or self.height < 0.0:
            raise ValueError(
                f"Rect dimensions must be non-negative, got width={self.width}, "
                f"height={self.height}."
            )

    @property
    def left(self) -> float:
        """Return the left X coordinate of the rectangle."""
        return self.x

    @property
    def right(self) -> float:
        """Return the right X coordinate (``x + width``) of the rectangle."""
        return self.x + self.width

    @property
    def top(self) -> float:
        """Return the top Y coordinate of the rectangle."""
        return self.y

    @property
    def bottom(self) -> float:
        """Return the bottom Y coordinate (``y + height``) of the rectangle."""
        return self.y + self.height

    @property
    def center_x(self) -> float:
        """Return the horizontal midpoint X coordinate of the rectangle."""
        return self.x + self.width / 2.0

    @property
    def center_y(self) -> float:
        """Return the vertical midpoint Y coordinate of the rectangle."""
        return self.y + self.height / 2.0

    @property
    def center(self) -> tuple[float, float]:
        """Return the ``(center_x, center_y)`` midpoint of the rectangle."""
        return (self.center_x, self.center_y)

    @property
    def area(self) -> float:
        """Return the area (``width * height``) of the rectangle."""
        return self.width * self.height

    def contains(self, other: Rect, *, tolerance: float = 1e-6) -> bool:
        """Determine whether ``other`` lies completely inside this rectangle.

        Parameters
        ----------
        other : Rect
            Candidate inner bounding rectangle.
        tolerance : float, default=1e-6
            Slack permitted on each edge.

        Returns
        -------
        bool
            ``True`` if every edge of ``other`` lies within or on this rectangle's edges.
        """
        return (
            other.left >= self.left - tolerance
            and other.top >= self.top - tolerance
            and other.right <= self.right + tolerance
            and other.bottom <= self.bottom + tolerance
        )

    def intersects(self, other: Rect, *, tolerance: float = 1e-6) -> bool:
        """Determine whether ``other`` shares positive area with this rectangle.

        Parameters
        ----------
        other : Rect
            Candidate colliding rectangle.
        tolerance : float, default=1e-6
            Minimum overlap extent on each axis; edge-touching rectangles do not intersect.

        Returns
        -------
        bool
            ``True`` if the intersection of both rectangles has strictly positive area.
        """
        dx = min(self.right, other.right) - max(self.left, other.left)
        dy = min(self.bottom, other.bottom) - max(self.top, other.top)
        return dx > tolerance and dy > tolerance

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
        left = max(self.left, other.left)
        top = max(self.top, other.top)
        right = min(self.right, other.right)
        bottom = min(self.bottom, other.bottom)
        if right - left <= 0.0 or bottom - top <= 0.0:
            return None
        return Rect(left, top, right - left, bottom - top)

    def inset(self, padding: Padding | float) -> Rect:
        """Return a new rectangle shrunk inward by ``padding``.

        Parameters
        ----------
        padding : Padding or float
            Uniform scalar inset or four-edge ``Padding``.

        Returns
        -------
        Rect
            Inset bounding rectangle with dimensions clamped to be non-negative.
        """
        p = Padding.from_value(padding)
        return Rect(
            self.x + p.left,
            self.y + p.top,
            max(0.0, self.width - p.horizontal),
            max(0.0, self.height - p.vertical),
        )

    def outset(self, padding: Padding | float) -> Rect:
        """Return a new rectangle grown outward by ``padding``.

        Parameters
        ----------
        padding : Padding or float
            Uniform scalar outset or four-edge ``Padding``.

        Returns
        -------
        Rect
            Expanded bounding rectangle.
        """
        p = Padding.from_value(padding)
        return Rect(
            self.x - p.left,
            self.y - p.top,
            max(0.0, self.width + p.horizontal),
            max(0.0, self.height + p.vertical),
        )

    def translate(self, dx: float, dy: float) -> Rect:
        """Return a copy shifted by ``(dx, dy)``.

        Parameters
        ----------
        dx : float
            Horizontal displacement.
        dy : float
            Vertical displacement.

        Returns
        -------
        Rect
            Translated rectangle.
        """
        return Rect(self.x + dx, self.y + dy, self.width, self.height)

    def with_position(self, x: float, y: float) -> Rect:
        """Return a copy with the top-left corner moved to ``(x, y)``.

        Parameters
        ----------
        x : float
            New left coordinate.
        y : float
            New top coordinate.

        Returns
        -------
        Rect
            Repositioned rectangle.
        """
        return Rect(x, y, self.width, self.height)

    def with_size(self, width: float, height: float) -> Rect:
        """Return a copy with new dimensions and the same top-left corner.

        Parameters
        ----------
        width : float
            New non-negative width.
        height : float
            New non-negative height.

        Returns
        -------
        Rect
            Resized rectangle.
        """
        return Rect(self.x, self.y, width, height)

    def overflow_deltas(self, bounds: Rect) -> dict[str, float]:
        """Compute how far this rectangle extends beyond ``bounds`` on each edge.

        Parameters
        ----------
        bounds : Rect
            Container rectangle.

        Returns
        -------
        dict[str, float]
            Non-negative ``left``, ``top``, ``right``, ``bottom`` overflow amounts.
        """
        return {
            "left": max(0.0, bounds.left - self.left),
            "top": max(0.0, bounds.top - self.top),
            "right": max(0.0, self.right - bounds.right),
            "bottom": max(0.0, self.bottom - bounds.bottom),
        }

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

        Raises
        ------
        ValueError
            If ``anchor`` is not a valid anchor identifier.
        """
        ax, ay = _anchor_factors(anchor)
        return (self.x + ax * self.width, self.y + ay * self.height)

    def to_dict(self) -> dict[str, float]:
        """Serialize the rectangle into a JSON-friendly dictionary.

        Returns
        -------
        dict[str, float]
            Mapping with ``x``, ``y``, ``width``, and ``height`` keys.
        """
        return {"x": self.x, "y": self.y, "width": self.width, "height": self.height}


def align_rect(
    subject: Rect,
    target: Rect,
    anchor: Anchor | str = Anchor.CENTER,
    *,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    margin: float = 0.0,
) -> Rect:
    """Align ``subject``'s anchor point to the matching anchor of ``target``.

    Parameters
    ----------
    subject : Rect
        Rectangle to move.
    target : Rect
        Rectangle to align against.
    anchor : Anchor or str, default=Anchor.CENTER
        Anchor point used on both rectangles.
    offset_x : float, default=0.0
        Extra horizontal translation applied after alignment.
    offset_y : float, default=0.0
        Extra vertical translation applied after alignment.
    margin : float, default=0.0
        Uniform inset applied to ``target`` before alignment.

    Returns
    -------
    Rect
        Repositioned copy of ``subject``.
    """
    inner = target.inset(margin)
    tx, ty = inner.anchor_point(anchor)
    sx, sy = subject.with_position(0.0, 0.0).anchor_point(anchor)
    return subject.with_position(tx - sx + offset_x, ty - sy + offset_y)


def _horizontal_factor(align: str) -> float:
    try:
        return _HORIZONTAL_ALIGN[align]
    except KeyError:
        raise ValueError(
            f"align must be one of 'left', 'center', 'right'; got {align!r}."
        ) from None


def _vertical_factor(align: str) -> float:
    try:
        return _VERTICAL_ALIGN[align]
    except KeyError:
        raise ValueError(
            f"align must be one of 'top', 'center', 'bottom'; got {align!r}."
        ) from None


def place_rect_below(
    subject: Rect, reference: Rect, *, gap: float = 16.0, align: str = "left"
) -> Rect:
    """Place ``subject`` directly below ``reference``.

    Parameters
    ----------
    subject : Rect
        Rectangle to move.
    reference : Rect
        Rectangle to place below.
    gap : float, default=16.0
        Vertical separation.
    align : {"left", "center", "right"}, default="left"
        Horizontal cross-axis alignment.

    Returns
    -------
    Rect
        Repositioned copy of ``subject``.
    """
    bx = _horizontal_factor(align)
    return subject.with_position(
        reference.x + bx * (reference.width - subject.width), reference.bottom + gap
    )


def place_rect_above(
    subject: Rect, reference: Rect, *, gap: float = 16.0, align: str = "left"
) -> Rect:
    """Place ``subject`` directly above ``reference``.

    Parameters
    ----------
    subject : Rect
        Rectangle to move.
    reference : Rect
        Rectangle to place above.
    gap : float, default=16.0
        Vertical separation.
    align : {"left", "center", "right"}, default="left"
        Horizontal cross-axis alignment.

    Returns
    -------
    Rect
        Repositioned copy of ``subject``.
    """
    bx = _horizontal_factor(align)
    return subject.with_position(
        reference.x + bx * (reference.width - subject.width), reference.y - subject.height - gap
    )


def place_rect_right_of(
    subject: Rect, reference: Rect, *, gap: float = 16.0, align: str = "top"
) -> Rect:
    """Place ``subject`` directly to the right of ``reference``.

    Parameters
    ----------
    subject : Rect
        Rectangle to move.
    reference : Rect
        Rectangle to place beside.
    gap : float, default=16.0
        Horizontal separation.
    align : {"top", "center", "bottom"}, default="top"
        Vertical cross-axis alignment.

    Returns
    -------
    Rect
        Repositioned copy of ``subject``.
    """
    by = _vertical_factor(align)
    return subject.with_position(
        reference.right + gap, reference.y + by * (reference.height - subject.height)
    )


def place_rect_left_of(
    subject: Rect, reference: Rect, *, gap: float = 16.0, align: str = "top"
) -> Rect:
    """Place ``subject`` directly to the left of ``reference``.

    Parameters
    ----------
    subject : Rect
        Rectangle to move.
    reference : Rect
        Rectangle to place beside.
    gap : float, default=16.0
        Horizontal separation.
    align : {"top", "center", "bottom"}, default="top"
        Vertical cross-axis alignment.

    Returns
    -------
    Rect
        Repositioned copy of ``subject``.
    """
    by = _vertical_factor(align)
    return subject.with_position(
        reference.x - subject.width - gap, reference.y + by * (reference.height - subject.height)
    )


__all__ = [
    "Anchor",
    "Padding",
    "Rect",
    "align_rect",
    "place_rect_above",
    "place_rect_below",
    "place_rect_left_of",
    "place_rect_right_of",
]
