"""Headless multi-page ``Document`` engine supporting reports, decks, and canvas embeds."""

from __future__ import annotations

import base64
import copy
import io
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from openstudio.core.errors import OpenStudioError
from openstudio.core.geometry import Padding
from openstudio.core.graph import StateDiff, TransactionRecord, VersionedStateGraph
from openstudio.core.ipc import ViewportEvent
from openstudio.core.protocols import RenderableCanvas
from openstudio.core.session import Session
from openstudio.document.blocks import (
    Block,
    BulletList,
    CanvasEmbed,
    Divider,
    Grid,
    Heading,
    Page,
    PageSize,
    Paragraph,
    Spacer,
    Table,
)
from openstudio.document.exporter import DocumentExporter
from openstudio.document.layout import DocumentLayoutSolver


def _clone_block(block: Block) -> Block:
    """Clone a block while preserving live ``RenderableCanvas`` references without deep-copying."""
    if isinstance(block, CanvasEmbed):
        return CanvasEmbed(
            canvas=block.canvas,
            width=block.width,
            height=block.height,
            caption=block.caption,
            align=block.align,
            id=block.id,
            space_after=block.space_after,
            bounds=block.bounds,
        )
    if isinstance(block, Grid):
        return Grid(
            blocks=[_clone_block(child) for child in block.blocks],
            columns=block.columns if isinstance(block.columns, int) else list(block.columns),
            gap=block.gap,
            id=block.id,
            space_after=block.space_after,
            bounds=block.bounds,
        )
    return copy.deepcopy(block)


def _clone_pages(pages: list[Page]) -> list[Page]:
    """Deep-copy page lists and block dataclasses while keeping ``CanvasEmbed`` zero-copy."""
    return [
        Page(
            index=p.index,
            size=p.size,
            margins=p.margins,
            background=p.background,
            blocks=[_clone_block(b) for b in p.blocks],
        )
        for p in pages
    ]


def _diff_pages(before: list[Page], after: list[Page]) -> StateDiff:
    """Compute added, modified, and removed block IDs between two page lists."""
    before_map = {b.id: b.to_dict() for p in before for b in p.blocks}
    after_map = {b.id: b.to_dict() for p in after for b in p.blocks}
    added = tuple(sorted(k for k in after_map if k not in before_map))
    removed = tuple(sorted(k for k in before_map if k not in after_map))
    modified = tuple(
        sorted(k for k in after_map if k in before_map and before_map[k] != after_map[k])
    )
    return StateDiff(added=added, modified=modified, removed=removed)


def _encode_png_b64(image: Image.Image, max_dim: int = 800) -> str:
    """Encode a Pillow page image into a compact base64 PNG string for IPC preview."""
    preview = image
    if max(image.width, image.height) > max_dim:
        scale = max_dim / float(max(image.width, image.height))
        preview = image.resize(
            (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
            Image.Resampling.BILINEAR,
        )
    buf = io.BytesIO()
    preview.save(buf, format="PNG", compress_level=1)
    return base64.b64encode(buf.getvalue()).decode("ascii")


class Document:
    """Manage a transactional multi-page document or slide deck with deterministic layout.

    Parameters
    ----------
    size : str or PageSize, default="A4"
        Page size preset (``"A4"``, ``"LETTER"``, ``"16:9"``) or custom ``PageSize``.
    margins : Padding or float, default=48.0
        Uniform margin in points or four-edge ``Padding``.
    title : str, default="Untitled Document"
        Document metadata title.
    auto_paginate : bool or None, default=None
        Enable automatic page breaks when blocks exceed page height; defaults to ``True``
        for portrait report sizes (``"A4"``, ``"LETTER"``) and ``False`` for ``"16:9"`` slides.
    id : str or None, default=None
        Optional stable identifier; auto-generated when omitted.
    session : Session or None, default=None
        Optional workspace ``Session`` for automatic registration and live IPC updates.

    Examples
    --------
    >>> doc = Document(size="A4", title="Q4 Summary")
    >>> with doc.transaction("draft_intro"):
    ...     doc.add_heading("Executive Summary", level=1)
    ...     doc.add_paragraph("Key performance highlights across product lines.")
    """

    def __init__(
        self,
        size: str | PageSize = "A4",
        margins: Padding | float = 48.0,
        *,
        title: str = "Untitled Document",
        auto_paginate: bool | None = None,
        id: str | None = None,
        session: Session | None = None,
    ) -> None:
        self._id: str = id if id is not None else f"doc_{uuid4().hex[:8]}"
        self._size: PageSize = PageSize.resolve(size)
        self._margins: Padding = Padding.from_value(margins)
        self._title: str = title
        if auto_paginate is None:
            self._auto_paginate: bool = self._size.name != "16:9"
        else:
            self._auto_paginate = bool(auto_paginate)
        self._session: Session | None = session

        initial_page = Page(index=0, size=self._size, margins=self._margins, background="#FFFFFF")
        self._graph: VersionedStateGraph[list[Page]] = VersionedStateGraph(
            [initial_page],
            clone_fn=_clone_pages,
            diff_fn=_diff_pages,
        )
        if session is not None:
            session.register(self)

    @property
    def id(self) -> str:
        """Return the unique identifier of this document."""
        return self._id

    @property
    def title(self) -> str:
        """Return the document title."""
        return self._title

    @property
    def size(self) -> PageSize:
        """Return the resolved ``PageSize`` of the document."""
        return self._size

    @property
    def margins(self) -> Padding:
        """Return the four-edge page margins in points."""
        return self._margins

    @property
    def auto_paginate(self) -> bool:
        """Return ``True`` when automatic page breaks are enabled."""
        return self._auto_paginate

    @property
    def version(self) -> int:
        """Return the current committed transaction version number."""
        return self._graph.version

    @property
    def pages(self) -> tuple[Page, ...]:
        """Return the logical pages of the document."""
        return tuple(self._graph.state)

    def _active_page(self) -> Page:
        if not self._graph.state:
            self._graph.state.append(
                Page(index=0, size=self._size, margins=self._margins, background="#FFFFFF")
            )
        return self._graph.state[-1]

    def _broadcast_commit(self, record: TransactionRecord, _state: list[Page]) -> None:
        if self._session is None or not self._session.enable_ipc:
            return
        page_imgs = self.render_pages_images(dpi=96)
        encoded_pages = [_encode_png_b64(img) for img in page_imgs]
        event = ViewportEvent(
            event_type="state_committed",
            artifact_id=self._id,
            artifact_kind="document",
            version=record.version,
            timestamp=record.timestamp,
            label=record.label,
            state=self.inspect_state(),
            diff=record.diff.to_dict(),
            preview_png_b64=encoded_pages[0] if encoded_pages else None,
            pages_png_b64=encoded_pages,
        )
        self._session.broadcast(event)

    def _broadcast_rollback(self, exc: BaseException, _state: list[Page]) -> None:
        if self._session is None or not self._session.enable_ipc:
            return
        diagnostics = (
            exc.to_dict()
            if isinstance(exc, OpenStudioError)
            else {"error_type": type(exc).__name__, "message": str(exc)}
        )
        event = ViewportEvent(
            event_type="transaction_rolled_back",
            artifact_id=self._id,
            artifact_kind="document",
            version=self._graph.version,
            timestamp=time.time(),
            label="rollback",
            state=self.inspect_state(),
            diagnostics=diagnostics,
        )
        self._session.broadcast(event)

    @contextmanager
    def transaction(
        self,
        label: str = "document_edit",
        *,
        validate_layout: bool = True,
    ) -> Iterator[Document]:
        """Open an atomic copy-on-write mutation transaction on the document.

        Parameters
        ----------
        label : str, default="document_edit"
            Human- or agent-readable description of the edit batch.
        validate_layout : bool, default=True
            Run ``verify_layout()`` automatically on exit and roll back on overflow.

        Yields
        ------
        Document
            This ``Document`` instance ready for transactional block mutations.

        Raises
        ------
        LayoutOverflowError
            Raised on commit if ``validate_layout=True`` and blocks overflow bounds.
        InvalidTransactionError
            Raised if transactions are nested on the same document.
        """

        def _validate(_state: list[Page]) -> None:
            if validate_layout:
                self.verify_layout()

        with self._graph.transaction(
            label=label,
            validator=_validate,
            on_commit=self._broadcast_commit,
            on_rollback=self._broadcast_rollback,
        ):
            yield self

    def add_page(self, background: str = "#FFFFFF") -> Page:
        """Append a new explicit ``Page`` to the document and make it the active target.

        Parameters
        ----------
        background : str, default="#FFFFFF"
            Hex background fill color for the new page.

        Returns
        -------
        Page
            Newly appended ``Page`` container.
        """
        new_page = Page(
            index=len(self._graph.state),
            size=self._size,
            margins=self._margins,
            background=background,
        )
        self._graph.state.append(new_page)
        return new_page

    def _append_block(self, block: Block) -> None:
        self._active_page().blocks.append(block)

    def add_heading(
        self,
        text: str,
        *,
        level: int = 1,
        color: str = "#0F172A",
        align: str = "left",
        space_after: float = 12.0,
        id: str | None = None,
    ) -> Heading:
        """Append a hierarchical ``Heading`` block to the active page.

        Parameters
        ----------
        text : str
            Heading text string.
        level : int, default=1
            Semantic heading level in ``[1, 6]``.
        color : str, default="#0F172A"
            Foreground hex color string.
        align : str, default="left"
            Horizontal alignment (``"left"``, ``"center"``, or ``"right"``).
        space_after : float, default=12.0
            Trailing vertical space below the heading in points.
        id : str or None, default=None
            Optional deterministic block ID.

        Returns
        -------
        Heading
            Created ``Heading`` block.
        """
        block = Heading(
            text=text,
            level=level,
            color=color,
            align=align,
            space_after=space_after,
            id=id if id is not None else f"heading_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_paragraph(
        self,
        text: str,
        *,
        font_size: float = 11.0,
        line_height: float = 1.45,
        color: str = "#334155",
        align: str = "left",
        space_after: float = 10.0,
        id: str | None = None,
    ) -> Paragraph:
        """Append a wrapped ``Paragraph`` block to the active page.

        Parameters
        ----------
        text : str
            Paragraph body text.
        font_size : float, default=11.0
            Font size in typographic points.
        line_height : float, default=1.45
            Line-spacing multiplier relative to ``font_size``.
        color : str, default="#334155"
            Foreground hex color string.
        align : str, default="left"
            Horizontal alignment (``"left"``, ``"center"``, or ``"right"``).
        space_after : float, default=10.0
            Trailing vertical space below the paragraph in points.
        id : str or None, default=None
            Optional deterministic block ID.

        Returns
        -------
        Paragraph
            Created ``Paragraph`` block.
        """
        block = Paragraph(
            text=text,
            font_size=font_size,
            line_height=line_height,
            color=color,
            align=align,
            space_after=space_after,
            id=id if id is not None else f"para_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_bullet_list(
        self,
        items: list[str],
        *,
        font_size: float = 11.0,
        color: str = "#334155",
        indent: float = 18.0,
        item_gap: float = 6.0,
        space_after: float = 12.0,
        id: str | None = None,
    ) -> BulletList:
        """Append an indented ``BulletList`` block to the active page.

        Parameters
        ----------
        items : list[str]
            Non-empty list of bullet text items.
        font_size : float, default=11.0
            Font size in typographic points.
        color : str, default="#334155"
            Foreground hex color string.
        indent : float, default=18.0
            Hanging bullet indent in points.
        item_gap : float, default=6.0
            Vertical spacing between bullet items in points.
        space_after : float, default=12.0
            Trailing vertical space below the list in points.
        id : str or None, default=None
            Optional deterministic block ID.

        Returns
        -------
        BulletList
            Created ``BulletList`` block.
        """
        block = BulletList(
            items=list(items),
            font_size=font_size,
            color=color,
            indent=indent,
            item_gap=item_gap,
            space_after=space_after,
            id=id if id is not None else f"bullets_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_grid(
        self,
        blocks: list[Block],
        *,
        columns: int | list[float] = 2,
        gap: float = 16.0,
        space_after: float = 14.0,
        id: str | None = None,
    ) -> Grid:
        """Append a multi-column ``Grid`` block arranging ``blocks`` horizontally.

        Parameters
        ----------
        blocks : list[Block]
            Child flow blocks placed into grid cells in row-major order.
        columns : int or list[float], default=2
            Number of equal columns or explicit relative column width weights.
        gap : float, default=16.0
            Gutter spacing between columns and rows in points.
        space_after : float, default=14.0
            Trailing vertical space below the grid in points.
        id : str or None, default=None
            Optional deterministic block ID.

        Returns
        -------
        Grid
            Created ``Grid`` block.
        """
        block = Grid(
            blocks=list(blocks),
            columns=columns if isinstance(columns, int) else list(columns),
            gap=gap,
            space_after=space_after,
            id=id if id is not None else f"grid_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_table(
        self,
        headers: list[str],
        rows: list[list[str]],
        *,
        col_widths: list[float] | None = None,
        header_bg: str = "#1E293B",
        header_fg: str = "#FFFFFF",
        zebra_bg: str = "#F8FAFC",
        font_size: float = 10.0,
        cell_padding: float = 8.0,
        space_after: float = 14.0,
        id: str | None = None,
    ) -> Table:
        """Append a formatted ``Table`` block with header styling and zebra rows.

        Parameters
        ----------
        headers : list[str]
            Column header titles.
        rows : list[list[str]]
            Data rows matching the column count of ``headers``.
        col_widths : list[float] or None, default=None
            Optional proportional or explicit column widths in points.
        header_bg : str, default="#1E293B"
            Header background fill hex color.
        header_fg : str, default="#FFFFFF"
            Header foreground text hex color.
        zebra_bg : str, default="#F8FAFC"
            Alternating row fill hex color.
        font_size : float, default=10.0
            Table cell font size in points.
        cell_padding : float, default=8.0
            Four-edge interior cell padding in points.
        space_after : float, default=14.0
            Trailing vertical space below the table in points.
        id : str or None, default=None
            Optional deterministic block ID.

        Returns
        -------
        Table
            Created ``Table`` block.
        """
        block = Table(
            headers=list(headers),
            rows=[list(row) for row in rows],
            col_widths=list(col_widths) if col_widths is not None else None,
            header_bg=header_bg,
            header_fg=header_fg,
            zebra_bg=zebra_bg,
            font_size=font_size,
            cell_padding=cell_padding,
            space_after=space_after,
            id=id if id is not None else f"table_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_canvas_embed(
        self,
        canvas: RenderableCanvas,
        *,
        width: float | None = None,
        height: float | None = None,
        caption: str | None = None,
        align: str = "center",
        space_after: float = 14.0,
        id: str | None = None,
    ) -> CanvasEmbed:
        """Embed a live ``RenderableCanvas`` in memory without temporary disk files.

        Parameters
        ----------
        canvas : RenderableCanvas
            In-memory ``Canvas`` instance satisfying ``RenderableCanvas``.
        width : float or None, default=None
            Display width in points; defaults to available content width when omitted.
        height : float or None, default=None
            Display height in points; computed from canvas aspect ratio when omitted.
        caption : str or None, default=None
            Optional figure caption rendered directly under the embedded graphic.
        align : str, default="center"
            Horizontal alignment (``"left"``, ``"center"``, or ``"right"``).
        space_after : float, default=14.0
            Trailing vertical space below the figure in points.
        id : str or None, default=None
            Optional deterministic block ID.

        Returns
        -------
        CanvasEmbed
            Created ``CanvasEmbed`` block.
        """
        block = CanvasEmbed(
            canvas=canvas,
            width=width,
            height=height,
            caption=caption,
            align=align,
            space_after=space_after,
            id=id if id is not None else f"embed_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_spacer(self, height: float = 16.0, *, id: str | None = None) -> Spacer:
        """Append an explicit vertical ``Spacer`` block to the active page.

        Parameters
        ----------
        height : float, default=16.0
            Vertical whitespace height in points.
        id : str or None, default=None
            Optional deterministic block ID.

        Returns
        -------
        Spacer
            Created ``Spacer`` block.
        """
        block = Spacer(
            height=height,
            space_after=0.0,
            id=id if id is not None else f"spacer_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_divider(
        self,
        *,
        thickness: float = 1.0,
        color: str = "#CBD5E1",
        space_after: float = 12.0,
        id: str | None = None,
    ) -> Divider:
        """Append a horizontal rule ``Divider`` block across the printable width.

        Parameters
        ----------
        thickness : float, default=1.0
            Line thickness in typographic points.
        color : str, default="#CBD5E1"
            Rule hex color string.
        space_after : float, default=12.0
            Trailing vertical space below the divider in points.
        id : str or None, default=None
            Optional deterministic block ID.

        Returns
        -------
        Divider
            Created ``Divider`` block.
        """
        block = Divider(
            thickness=thickness,
            color=color,
            space_after=space_after,
            id=id if id is not None else f"divider_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def verify_layout(self) -> None:
        """Run the two-pass layout solver and assert zero page or column overflows.

        Raises
        ------
        LayoutOverflowError
            Raised with exact point overflow delta and remediation instructions when
            blocks exceed printable boundaries.
        """
        DocumentLayoutSolver.solve(
            self._graph.state,
            self._size,
            self._margins,
            auto_paginate=self._auto_paginate,
        )

    def render_pdf_bytes(self) -> bytes:
        """Solve layout and generate a complete vector PDF byte buffer in memory.

        Returns
        -------
        bytes
            In-memory PDF binary content.
        """
        solved_pages, backgrounds = DocumentLayoutSolver.solve_with_backgrounds(
            self._graph.state,
            self._size,
            self._margins,
            auto_paginate=self._auto_paginate,
        )
        return DocumentExporter.render_pdf_bytes(
            solved_pages,
            backgrounds,
            self._size,
            title=self._title,
        )

    def export_pdf(self, path: str | Path) -> Path:
        """Render the document and write the resulting vector PDF to ``path``.

        Parameters
        ----------
        path : str or Path
            Destination filesystem path for the ``.pdf`` output.

        Returns
        -------
        Path
            Resolved ``Path`` to the written PDF file.
        """
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(self.render_pdf_bytes())
        return out_path.resolve()

    def render_pages_images(self, *, dpi: int = 144) -> list[Image.Image]:
        """Render all document pages into RGBA ``PIL.Image.Image`` previews via ``pypdfium2``.

        Parameters
        ----------
        dpi : int, default=144
            Rasterization DPI for visual self-critique previews.

        Returns
        -------
        list[Image.Image]
            Ordered list of RGBA Pillow images, one per rendered page.
        """
        return DocumentExporter.render_pages_images(self.render_pdf_bytes(), dpi=dpi)

    def render_pages_arrays(self, *, dpi: int = 144) -> list[NDArray[np.uint8]]:
        """Render all document pages into ``(H, W, 4)`` RGBA ``uint8`` NumPy arrays.

        Parameters
        ----------
        dpi : int, default=144
            Rasterization DPI.

        Returns
        -------
        list[NDArray[np.uint8]]
            Ordered list of RGBA NumPy arrays, one per rendered page.
        """
        return DocumentExporter.render_pages_arrays(self.render_pdf_bytes(), dpi=dpi)

    def export_pages_png(
        self,
        output_dir: str | Path,
        *,
        prefix: str = "page",
        dpi: int = 144,
    ) -> list[Path]:
        """Rasterize and save every page of the document as a numbered PNG file.

        Parameters
        ----------
        output_dir : str or Path
            Target directory where ``<prefix>_01.png`` files are written.
        prefix : str, default="page"
            Filename stem prefix for exported PNG files.
        dpi : int, default=144
            Rasterization DPI.

        Returns
        -------
        list[Path]
            Ordered list of resolved ``Path`` objects for all exported PNG pages.
        """
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        images = self.render_pages_images(dpi=dpi)
        written: list[Path] = []
        for idx, img in enumerate(images, start=1):
            target = out_dir / f"{prefix}_{idx:02d}.png"
            img.save(target, format="PNG")
            written.append(target.resolve())
        return written

    def inspect_state(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of solved pages, blocks, and bounds.

        Returns
        -------
        dict[str, Any]
            Structured document tree and solved ``Rect`` metrics for LLM inspection.
        """
        return {
            "id": self._id,
            "kind": "document",
            "title": self._title,
            "version": self._graph.version,
            "size": self._size.to_dict(),
            "margins": self._margins.to_dict(),
            "auto_paginate": self._auto_paginate,
            "page_count": len(self._graph.state),
            "pages": [page.to_dict() for page in self._graph.state],
        }


__all__ = ["Document"]
