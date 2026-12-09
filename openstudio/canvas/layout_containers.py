"""Auto-layout ``FlexContainer`` engine for declarative flexbox positioning on ``Canvas``."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from openstudio.core.geometry import Padding, Rect

if TYPE_CHECKING:
    from openstudio.canvas.project import Canvas

_VALID_DIRECTIONS: frozenset[str] = frozenset({"row", "column"})
_VALID_JUSTIFY: frozenset[str] = frozenset({"start", "center", "end", "space_between"})
_VALID_ALIGN_ITEMS: frozenset[str] = frozenset({"start", "center", "end"})


@dataclass(slots=True)
class FlexContainer:
    """Manage automatic flexbox row/column layout and reflow of child ``Canvas`` layers.

    Parameters
    ----------
    id : str
        Unique container identifier within its parent ``Canvas``.
    direction : str, default="row"
        Main layout axis (``"row"`` or ``"column"``).
    x : float, default=0.0
        Container top-left X coordinate in canvas pixels.
    y : float, default=0.0
        Container top-left Y coordinate in canvas pixels.
    width : float or None, default=None
        Optional fixed container width in pixels (auto-sized from children when ``None``).
    height : float or None, default=None
        Optional fixed container height in pixels (auto-sized from children when ``None``).
    gap : float, default=16.0
        Spacing in pixels between adjacent child layers along both main and wrap axes.
    padding : Padding or float, default=0.0
        Interior padding in pixels around child layers.
    justify : str, default="start"
        Main-axis distribution (``"start"``, ``"center"``, ``"end"``, or ``"space_between"``).
    align_items : str, default="start"
        Cross-axis alignment (``"start"``, ``"center"``, or ``"end"``).
    wrap : bool, default=False
        Wrap overflowing children onto additional flex lines when main-axis size is bounded.
    children : list[str], optional
        Ordered list of managed child layer IDs.
    """

    id: str
    direction: str = "row"
    x: float = 0.0
    y: float = 0.0
    width: float | None = None
    height: float | None = None
    gap: float = 16.0
    padding: Padding = field(default_factory=lambda: Padding.uniform(0.0))
    justify: str = "start"
    align_items: str = "start"
    wrap: bool = False
    children: list[str] = field(default_factory=list)
    _canvas: Canvas | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Validate flex direction, justification, alignment, and padding."""
        if self.direction not in _VALID_DIRECTIONS:
            raise ValueError(
                f"FlexContainer direction must be 'row' or 'column', got {self.direction!r}."
            )
        if self.justify not in _VALID_JUSTIFY:
            raise ValueError(
                f"FlexContainer justify must be one of {sorted(_VALID_JUSTIFY)}, "
                f"got {self.justify!r}."
            )
        if self.align_items not in _VALID_ALIGN_ITEMS:
            raise ValueError(
                f"FlexContainer align_items must be one of {sorted(_VALID_ALIGN_ITEMS)}, "
                f"got {self.align_items!r}."
            )

    def add(self, layer_id: str) -> FlexContainer:
        """Register ``layer_id`` in this container and immediately reflow all children.

        Parameters
        ----------
        layer_id : str
            Identifier of an existing layer on the parent ``Canvas``.

        Returns
        -------
        FlexContainer
            This container instance for fluent chaining.
        """
        if layer_id not in self.children:
            self.children.append(layer_id)
        if self._canvas is not None:
            self.reflow()
        return self

    def remove(self, layer_id: str) -> FlexContainer:
        """Remove ``layer_id`` from this container and reflow remaining children."""
        if layer_id in self.children:
            self.children.remove(layer_id)
        if self._canvas is not None:
            self.reflow()
        return self

    def reflow(self) -> Rect:
        """Recompute and apply deterministic ``(x, y)`` positions for all child layers.

        Returns
        -------
        Rect
            Resolved outer bounding box of the flex container after layout.
        """
        if self._canvas is None:
            return Rect(
                x=self.x,
                y=self.y,
                width=self.width or 0.0,
                height=self.height or 0.0,
            )

        canvas = self._canvas
        layers = [canvas.get_layer(cid) for cid in self.children if cid in canvas._layers_dict()]
        pad = self.padding
        is_row = self.direction == "row"

        if not layers:
            w = self.width if self.width is not None else (pad.left + pad.right)
            h = self.height if self.height is not None else (pad.top + pad.bottom)
            return Rect(self.x, self.y, w, h)

        max_main: float | None = None
        if is_row and self.width is not None:
            max_main = max(0.0, self.width - pad.left - pad.right)
        elif not is_row and self.height is not None:
            max_main = max(0.0, self.height - pad.top - pad.bottom)

        # Partition children into flex lines (single line when wrap=False or unbounded).
        lines: list[list[Any]] = []
        current_line: list[Any] = []
        current_main = 0.0
        for layer in layers:
            b = layer.bounds
            item_main = b.width if is_row else b.height
            added = item_main if not current_line else self.gap + item_main
            if (
                self.wrap
                and max_main is not None
                and current_line
                and current_main + added > max_main + 1e-6
            ):
                lines.append(current_line)
                current_line = [layer]
                current_main = item_main
            else:
                current_line.append(layer)
                current_main += added
        if current_line:
            lines.append(current_line)

        line_mains: list[float] = []
        line_crosses: list[float] = []
        for line in lines:
            m_sum = sum(
                (ly.bounds.width if is_row else ly.bounds.height) for ly in line
            ) + self.gap * max(0, len(line) - 1)
            c_max = max((ly.bounds.height if is_row else ly.bounds.width) for ly in line)
            line_mains.append(m_sum)
            line_crosses.append(c_max)

        content_main = max(line_mains, default=0.0)
        content_cross = sum(line_crosses) + self.gap * max(0, len(lines) - 1)
        inner_main = max_main if max_main is not None else content_main

        if is_row:
            outer_w = self.width if self.width is not None else (pad.left + inner_main + pad.right)
            outer_h = (
                self.height if self.height is not None else (pad.top + content_cross + pad.bottom)
            )
            inner_cross_total = max(0.0, outer_h - pad.top - pad.bottom)
        else:
            outer_w = (
                self.width if self.width is not None else (pad.left + content_cross + pad.right)
            )
            outer_h = (
                self.height if self.height is not None else (pad.top + inner_main + pad.bottom)
            )
            inner_cross_total = max(0.0, outer_w - pad.left - pad.right)

        cross_cursor = (self.y + pad.top) if is_row else (self.x + pad.left)
        for line_idx, line in enumerate(lines):
            l_main = line_mains[line_idx]
            l_cross = (
                line_crosses[line_idx]
                if len(lines) > 1
                else max(line_crosses[line_idx], inner_cross_total)
            )
            free_main = max(0.0, inner_main - l_main)

            if self.justify == "center":
                main_start = free_main / 2.0
                step_gap = self.gap
            elif self.justify == "end":
                main_start = free_main
                step_gap = self.gap
            elif self.justify == "space_between" and len(line) > 1:
                main_start = 0.0
                raw_items = sum((ly.bounds.width if is_row else ly.bounds.height) for ly in line)
                step_gap = max(0.0, (inner_main - raw_items) / float(len(line) - 1))
            else:
                main_start = 0.0
                step_gap = self.gap

            main_cursor = ((self.x + pad.left) if is_row else (self.y + pad.top)) + main_start
            for layer in line:
                b = layer.bounds
                item_main = b.width if is_row else b.height
                item_cross = b.height if is_row else b.width
                if self.align_items == "center":
                    cross_offset = (l_cross - item_cross) / 2.0
                elif self.align_items == "end":
                    cross_offset = l_cross - item_cross
                else:
                    cross_offset = 0.0

                target_x = main_cursor if is_row else (cross_cursor + cross_offset)
                target_y = (cross_cursor + cross_offset) if is_row else main_cursor
                dx = target_x - b.x
                dy = target_y - b.y
                layer.x += dx
                layer.y += dy
                main_cursor += item_main + step_gap

            cross_cursor += l_cross + self.gap

        return Rect(x=self.x, y=self.y, width=outer_w, height=outer_h)

    @property
    def bounds(self) -> Rect:
        """Return the current resolved bounding box of the flex container."""
        return self.reflow()

    def to_dict(self) -> dict[str, Any]:
        """Serialize flex container configuration and child IDs into a JSON-compatible dict."""
        return {
            "id": self.id,
            "direction": self.direction,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "gap": self.gap,
            "padding": self.padding.to_dict(),
            "justify": self.justify,
            "align_items": self.align_items,
            "wrap": self.wrap,
            "children": list(self.children),
        }


__all__ = ["FlexContainer"]
