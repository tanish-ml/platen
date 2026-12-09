"""Two-pass deterministic box-model layout and pagination solver for documents."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from openstudio.core.geometry import Padding, Rect
from openstudio.document.blocks import Block, Page, PageSize


@dataclass(frozen=True, slots=True)
class LayoutBox:
    """Represent a solved geometric box placement for a ``Block`` on a specific page.

    Parameters
    ----------
    block : Block
        Source document block measured and positioned by the solver.
    page_index : int
        Zero-based page index where this box is placed.
    rect : Rect
        Solved top-left origin ``(x, y)`` and ``(width, height)`` in page points.
    children : tuple[LayoutBox, ...], default=()
        Nested child layout boxes (for example ``Grid`` cells).
    """

    block: Block
    page_index: int
    rect: Rect
    children: tuple[LayoutBox, ...] = ()


class DocumentLayoutSolver:
    """Solve deterministic block measurements, multi-column grids, and page breaks."""

    @classmethod
    def solve(
        cls,
        pages: Sequence[Page],
        size: PageSize,
        margins: Padding,
        *,
        auto_paginate: bool,
    ) -> list[list[LayoutBox]]:
        """Execute two-pass intrinsic measurement and vertical/grid placement across pages.

        Parameters
        ----------
        pages : Sequence[Page]
            Logical pages and their ordered ``Block`` sequences.
        size : PageSize
            Default page size in points.
        margins : Padding
            Four-edge printable area inset margins in points.
        auto_paginate : bool
            Automatically spill overflowing blocks onto continuation pages when ``True``;
            raise ``LayoutOverflowError`` when ``False``.

        Returns
        -------
        list[list[LayoutBox]]
            Per-page lists of solved ``LayoutBox`` placements.

        Raises
        ------
        LayoutOverflowError
            Raised when a block exceeds printable vertical or horizontal bounds and
            ``auto_paginate`` cannot resolve the overflow.
        """
        raise NotImplementedError(
            "Phase 0 stub: DocumentLayoutSolver.solve is implemented in Phase 3."
        )


__all__ = ["DocumentLayoutSolver", "LayoutBox"]
