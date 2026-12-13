"""Headless multi-page ``Document`` engine supporting reports, decks, charts, and embeds."""

from __future__ import annotations

import base64
import copy
import io
import json
import re
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from openstudio.canvas.project import Canvas
from openstudio.core.errors import OpenStudioError
from openstudio.core.geometry import Padding
from openstudio.core.graph import StateDiff, TransactionRecord, VersionedStateGraph
from openstudio.core.ipc import ViewportEvent
from openstudio.core.protocols import RenderableCanvas
from openstudio.core.session import Session
from openstudio.core.theme import BrandTheme
from openstudio.document.blocks import (
    Block,
    BulletList,
    Callout,
    CanvasEmbed,
    Chart,
    Divider,
    Footnote,
    Grid,
    Heading,
    MetricStrip,
    Page,
    PageBreak,
    PageSize,
    Paragraph,
    Spacer,
    Table,
    TableOfContents,
)
from openstudio.document.docx_exporter import DocxExporter
from openstudio.document.docx_importer import import_docx_to_document
from openstudio.document.exporter import DocumentExporter
from openstudio.document.layout import DocumentLayoutSolver
from openstudio.document.preflight import run_preflight_audit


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


def _serialize_block_for_project(block: Block) -> dict[str, Any]:
    """Serialize a document block into a lossless ``.osproj`` dictionary."""
    data = block.to_dict()
    if isinstance(block, Grid):
        data["blocks"] = [_serialize_block_for_project(c) for c in block.blocks]
    elif isinstance(block, CanvasEmbed) and isinstance(block.canvas, Canvas):
        data["embedded_canvas_project"] = block.canvas.to_project_dict()
    return data


def _deserialize_block_from_project(data: dict[str, Any]) -> Block:
    """Reconstruct a typed ``Block`` from a ``.osproj`` dictionary."""
    btype = data["type"]
    bid = str(data["id"])
    space_after = float(data.get("space_after", 12.0))
    if btype == "Heading":
        return Heading(
            text=str(data.get("text", "")),
            level=int(data.get("level", 1)),
            color=str(data.get("color", "#0F172A")),
            align=str(data.get("align", "left")),
            keep_with_next=bool(data.get("keep_with_next", True)),
            id=bid,
            space_after=space_after,
        )
    if btype == "Paragraph":
        return Paragraph(
            text=str(data.get("text", "")),
            font_size=float(data.get("font_size", 11.0)),
            line_height=float(data.get("line_height", 1.45)),
            color=str(data.get("color", "#334155")),
            align=str(data.get("align", "left")),
            link_url=data.get("link_url"),
            id=bid,
            space_after=space_after,
        )
    if btype == "BulletList":
        return BulletList(
            items=[str(item) for item in data.get("items", [])],
            font_size=float(data.get("font_size", 11.0)),
            color=str(data.get("color", "#334155")),
            indent=float(data.get("indent", 18.0)),
            item_gap=float(data.get("item_gap", 6.0)),
            id=bid,
            space_after=space_after,
        )
    if btype == "Grid":
        cols_raw = data.get("columns", 2)
        cols: int | list[float] = (
            int(cols_raw) if isinstance(cols_raw, int) else [float(c) for c in cols_raw]
        )
        return Grid(
            blocks=[_deserialize_block_from_project(c) for c in data.get("blocks", [])],
            columns=cols,
            gap=float(data.get("gap", 16.0)),
            id=bid,
            space_after=space_after,
        )
    if btype == "Table":
        cw_raw = data.get("col_widths")
        return Table(
            headers=[str(h) for h in data.get("headers", [])],
            rows=[[str(c) for c in r] for r in data.get("rows", [])],
            col_widths=[float(w) for w in cw_raw] if cw_raw is not None else None,
            header_bg=str(data.get("header_bg", "#1E293B")),
            header_fg=str(data.get("header_fg", "#FFFFFF")),
            zebra_bg=str(data.get("zebra_bg", "#F8FAFC")),
            font_size=float(data.get("font_size", 10.0)),
            cell_padding=float(data.get("cell_padding", 8.0)),
            repeat_header=bool(data.get("repeat_header", True)),
            id=bid,
            space_after=space_after,
        )
    if btype == "Chart":
        series_raw = data.get("series", {})
        return Chart(
            kind=str(data.get("kind", "bar")),
            labels=[str(lbl) for lbl in data.get("labels", [])],
            series={str(k): [float(v) for v in vals] for k, vals in series_raw.items()},
            title=data.get("title"),
            colors=[str(c) for c in data["colors"]] if data.get("colors") is not None else None,
            height=float(data.get("height", 180.0)),
            id=bid,
            space_after=space_after,
        )
    if btype == "Callout":
        return Callout(
            title=str(data.get("title", "")),
            body=str(data.get("body", "")),
            variant=str(data.get("variant", "info")),
            font_size=float(data.get("font_size", 10.5)),
            padding=float(data.get("padding", 12.0)),
            link_url=data.get("link_url"),
            id=bid,
            space_after=space_after,
        )
    if btype == "CanvasEmbed":
        embedded = data.get("embedded_canvas_project")
        canvas_obj = Canvas.from_project_dict(embedded) if embedded is not None else None
        return CanvasEmbed(
            canvas=canvas_obj,
            width=float(data["width"]) if data.get("width") is not None else None,
            height=float(data["height"]) if data.get("height") is not None else None,
            caption=data.get("caption"),
            align=str(data.get("align", "center")),
            id=bid,
            space_after=space_after,
        )
    if btype == "Spacer":
        return Spacer(height=float(data.get("height", 16.0)), id=bid, space_after=0.0)
    if btype == "Divider":
        return Divider(
            thickness=float(data.get("thickness", 1.0)),
            color=str(data.get("color", "#CBD5E1")),
            id=bid,
            space_after=space_after,
        )
    if btype == "PageBreak":
        return PageBreak(id=bid, space_after=0.0)
    if btype == "TableOfContents":
        raw_entries = data.get("entries", [])
        entries = [
            (int(e["level"]), str(e["text"]), int(e["page"]))
            for e in raw_entries
            if isinstance(e, dict)
        ]
        return TableOfContents(
            title=str(data.get("title", "Table of Contents")),
            font_size=float(data.get("font_size", 10.5)),
            max_level=int(data.get("max_level", 3)),
            entries=entries,
            id=bid,
            space_after=space_after,
        )
    if btype == "MetricStrip":
        raw_metrics = data.get("metrics", [])
        metrics = [(str(m[0]), str(m[1]), str(m[2])) for m in raw_metrics if len(m) >= 3]
        return MetricStrip(
            metrics=metrics,
            accent_color=str(data.get("accent_color", "#0284C7")),
            bg_color=str(data.get("bg_color", "#F8FAFC")),
            height=float(data.get("height", 68.0)),
            id=bid,
            space_after=space_after,
        )
    if btype == "Footnote":
        return Footnote(
            ref_id=str(data.get("ref_id", "1")),
            text=str(data.get("text", "")),
            font_size=float(data.get("font_size", 8.5)),
            id=bid,
            space_after=space_after,
        )
    raise ValueError(f"Unsupported serialized block type {btype!r}.")


def _is_table_separator(line: str) -> bool:
    """Return ``True`` if ``line`` is a GFM Markdown table separator row."""
    stripped = line.strip().strip("|")
    if not stripped:
        return False
    cells = [cell.strip() for cell in stripped.split("|")]
    return all(bool(re.fullmatch(r":?-{3,}:?", cell)) for cell in cells)


def _split_md_table_row(line: str) -> list[str]:
    """Split a GFM Markdown pipe-delimited table row into trimmed cell strings."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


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
        theme: BrandTheme | str | None = None,
    ) -> None:
        self._id: str = id if id is not None else f"doc_{uuid4().hex[:8]}"
        self._size: PageSize = PageSize.resolve(size)
        self._margins: Padding = Padding.from_value(margins)
        self._title: str = title
        self._auto_paginate: bool = (
            self._size.name != "16:9" if auto_paginate is None else bool(auto_paginate)
        )
        self._session: Session | None = session
        self._theme: BrandTheme | None = BrandTheme.resolve(theme) if theme is not None else None
        self._header: tuple[str, str] | None = None
        self._footer: tuple[str, str] | None = None

        bg = self._theme.background if self._theme is not None else "#FFFFFF"
        initial_page = Page(index=0, size=self._size, margins=self._margins, background=bg)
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
        """Open an atomic copy-on-write mutation transaction on the document."""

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

    def undo(self) -> bool:
        """Revert the document page tree to the previous committed snapshot."""
        return self._graph.undo()

    def redo(self) -> bool:
        """Re-apply the most recently undone document snapshot."""
        return self._graph.redo()

    def history(self) -> list[dict[str, Any]]:
        """Return serialized transaction history records for this document."""
        return self._graph.inspect_history()

    def diff_versions(self, v1: int, v2: int) -> StateDiff:
        """Compute added, modified, and removed block IDs between versions ``v1`` and ``v2``."""
        return self._graph.diff_versions(v1, v2)

    def set_header(self, text: str, *, align: str = "right") -> None:
        """Configure a running page header (supports ``{page}`` and ``{total}`` placeholders).

        Parameters
        ----------
        text : str
            Header template string rendered at the top of every page.
        align : str, default="right"
            Horizontal alignment (``"left"``, ``"center"``, or ``"right"``).
        """
        if align not in {"left", "center", "right"}:
            raise ValueError(f"align must be 'left', 'center', or 'right', got {align!r}.")
        self._header = (text, align)

    def set_footer(self, text: str = "Page {page} of {total}", *, align: str = "center") -> None:
        """Configure a running page footer (supports ``{page}`` and ``{total}`` placeholders).

        Parameters
        ----------
        text : str, default="Page {page} of {total}"
            Footer template string rendered at the bottom of every page.
        align : str, default="center"
            Horizontal alignment (``"left"``, ``"center"``, or ``"right"``).
        """
        if align not in {"left", "center", "right"}:
            raise ValueError(f"align must be 'left', 'center', or 'right', got {align!r}.")
        self._footer = (text, align)

    def add_page(self, background: str = "#FFFFFF") -> Page:
        """Append a new explicit ``Page`` to the document and make it the active target."""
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
        keep_with_next: bool = True,
        space_after: float = 12.0,
        id: str | None = None,
    ) -> Heading:
        """Append a hierarchical ``Heading`` block to the active page."""
        block = Heading(
            text=text,
            level=level,
            color=color,
            align=align,
            keep_with_next=keep_with_next,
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
        link_url: str | None = None,
        space_after: float = 10.0,
        id: str | None = None,
    ) -> Paragraph:
        """Append a wrapped ``Paragraph`` block (with optional hyperlink) to the active page."""
        block = Paragraph(
            text=text,
            font_size=font_size,
            line_height=line_height,
            color=color,
            align=align,
            link_url=link_url,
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
        ordered: bool = False,
        start_index: int = 1,
        space_after: float = 12.0,
        id: str | None = None,
    ) -> BulletList:
        """Append an indented unordered or numbered ``BulletList`` block to the active page."""
        block = BulletList(
            items=list(items),
            font_size=font_size,
            color=color,
            indent=indent,
            item_gap=item_gap,
            ordered=ordered,
            start_index=start_index,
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
        """Append a multi-column ``Grid`` block arranging ``blocks`` horizontally."""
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
        headers: list[str] | Any,
        rows: list[list[str]] | None = None,
        *,
        col_widths: list[float] | None = None,
        header_bg: str = "#1E293B",
        header_fg: str = "#FFFFFF",
        zebra_bg: str = "#F8FAFC",
        font_size: float = 10.0,
        cell_padding: float = 8.0,
        repeat_header: bool = True,
        space_after: float = 14.0,
        id: str | None = None,
    ) -> Table:
        """Append a formatted ``Table`` block from ``(headers, rows)``, a DataFrame, or ndarray."""
        resolved_headers: list[str]
        resolved_rows: list[list[str]]
        if rows is None:
            if hasattr(headers, "columns") and hasattr(headers, "values"):
                resolved_headers = [str(c) for c in list(headers.columns)]
                raw_vals = (
                    headers.values.tolist()
                    if hasattr(headers.values, "tolist")
                    else list(headers.values)
                )
                resolved_rows = [[str(cell) for cell in r] for r in raw_vals]
            elif isinstance(headers, np.ndarray):
                arr = np.asarray(headers)
                if arr.ndim == 1:
                    resolved_headers = ["Value"]
                    resolved_rows = [[str(v)] for v in arr.tolist()]
                else:
                    resolved_headers = [f"Col {i + 1}" for i in range(arr.shape[1])]
                    resolved_rows = [[str(cell) for cell in row] for row in arr.tolist()]
            else:
                raise TypeError(
                    "add_table(data) with rows=None requires a DataFrame or numpy.ndarray."
                )
        else:
            resolved_headers = [str(h) for h in headers]
            resolved_rows = [[str(cell) for cell in row] for row in rows]

        block = Table(
            headers=resolved_headers,
            rows=resolved_rows,
            col_widths=list(col_widths) if col_widths is not None else None,
            header_bg=header_bg,
            header_fg=header_fg,
            zebra_bg=zebra_bg,
            font_size=font_size,
            cell_padding=cell_padding,
            repeat_header=repeat_header,
            space_after=space_after,
            id=id if id is not None else f"table_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_chart(
        self,
        kind: str = "bar",
        labels: list[str] | None = None,
        series: dict[str, list[float]] | None = None,
        *,
        title: str | None = None,
        colors: list[str] | None = None,
        height: float = 180.0,
        space_after: float = 14.0,
        id: str | None = None,
    ) -> Chart:
        """Append a native vector ``Chart`` (bar, line, or donut) to the active page.

        Parameters
        ----------
        kind : str, default="bar"
            Chart visualization kind (``"bar"``, ``"line"``, or ``"donut"``).
        labels : list[str] or None, default=None
            Category labels along the X-axis or donut slices.
        series : dict[str, list[float]] or None, default=None
            Mapping from series name to numeric values.
        title : str or None, default=None
            Optional chart heading.
        colors : list[str] or None, default=None
            Optional custom hex color palette.
        height : float, default=180.0
            Chart height in typographic points.
        space_after : float, default=14.0
            Trailing vertical space below the chart in points.
        id : str or None, default=None
            Optional deterministic block ID.

        Returns
        -------
        Chart
            Created ``Chart`` block.
        """
        block = Chart(
            kind=kind,
            labels=list(labels) if labels is not None else [],
            series={k: list(v) for k, v in series.items()} if series is not None else {},
            title=title,
            colors=list(colors) if colors is not None else None,
            height=height,
            space_after=space_after,
            id=id if id is not None else f"chart_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_callout(
        self,
        title: str,
        body: str,
        *,
        variant: str = "info",
        font_family: str = "sans",
        font_size: float = 10.5,
        padding: float = 12.0,
        link_url: str | None = None,
        space_after: float = 14.0,
        id: str | None = None,
    ) -> Callout:
        """Append a semantic ``Callout`` highlight card to the active page.

        Parameters
        ----------
        title : str
            Callout heading text.
        body : str
            Callout body text.
        variant : str, default="info"
            Semantic color variant (``"info"``, ``"success"``, ``"warning"``, or ``"accent"``).
        font_size : float, default=10.5
            Body copy font size in points.
        padding : float, default=12.0
            Interior card padding in points.
        link_url : str or None, default=None
            Optional clickable hyperlink URI for PDF and DOCX export.
        space_after : float, default=14.0
            Trailing vertical space below the callout in points.
        id : str or None, default=None
            Optional deterministic block ID.

        Returns
        -------
        Callout
            Created ``Callout`` block.
        """
        block = Callout(
            title=title,
            body=body,
            variant=variant,
            font_family=font_family,
            font_size=font_size,
            padding=padding,
            link_url=link_url,
            space_after=space_after,
            id=id if id is not None else f"callout_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_metric_strip(
        self,
        metrics: list[tuple[str, str, str]],
        *,
        accent_color: str = "#0284C7",
        bg_color: str = "#F8FAFC",
        height: float = 68.0,
        space_after: float = 14.0,
        id: str | None = None,
    ) -> MetricStrip:
        """Append a horizontal KPI ``MetricStrip`` card banner to the active page.

        Parameters
        ----------
        metrics : list[tuple[str, str, str]]
            Ordered KPI cards as ``(label, value, delta)`` tuples.
        accent_color : str, default="#0284C7"
            Accent hex color for KPI card top border and non-positive delta text.
        bg_color : str, default="#F8FAFC"
            Card background tint hex color.
        height : float, default=68.0
            Strip height in typographic points.
        space_after : float, default=14.0
            Trailing vertical spacing in points.
        id : str or None, default=None
            Optional stable block identifier.

        Returns
        -------
        MetricStrip
            Created KPI metric strip block.
        """
        block = MetricStrip(
            metrics=[(str(m[0]), str(m[1]), str(m[2])) for m in metrics],
            accent_color=accent_color,
            bg_color=bg_color,
            height=height,
            space_after=space_after,
            id=id if id is not None else f"metrics_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_footnote(
        self,
        ref_id: str,
        text: str,
        *,
        font_size: float = 8.5,
        id: str | None = None,
    ) -> Footnote:
        """Attach a page ``Footnote`` rendered above the running footer on the active page.

        Parameters
        ----------
        ref_id : str
            Footnote reference marker (for example ``"1"`` or ``"*"``).
        text : str
            Footnote explanatory text.
        font_size : float, default=8.5
            Footnote text size in points.
        id : str or None, default=None
            Optional stable block identifier.

        Returns
        -------
        Footnote
            Created footnote block.
        """
        block = Footnote(
            ref_id=ref_id,
            text=text,
            font_size=font_size,
            id=id if id is not None else f"footnote_{uuid4().hex[:8]}",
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
        """Embed a live ``RenderableCanvas`` in memory without temporary disk files."""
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
        """Append an explicit vertical ``Spacer`` block to the active page."""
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
        """Append a horizontal rule ``Divider`` block across the printable width."""
        block = Divider(
            thickness=thickness,
            color=color,
            space_after=space_after,
            id=id if id is not None else f"divider_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def add_page_break(self, *, id: str | None = None) -> PageBreak:
        """Append an explicit ``PageBreak`` block forcing subsequent blocks onto a new page.

        Parameters
        ----------
        id : str or None, default=None
            Optional stable block identifier.

        Returns
        -------
        PageBreak
            Created page break block.
        """
        block = PageBreak(id=id if id is not None else f"pagebreak_{uuid4().hex[:8]}")
        self._append_block(block)
        return block

    def add_toc(
        self,
        title: str = "Table of Contents",
        *,
        font_size: float = 10.5,
        max_level: int = 3,
        space_after: float = 14.0,
        id: str | None = None,
    ) -> TableOfContents:
        """Append an auto-numbered ``TableOfContents`` block resolved during layout.

        Parameters
        ----------
        title : str, default="Table of Contents"
            Heading text rendered above the table of contents entries.
        font_size : float, default=10.5
            Font size in points for entries.
        max_level : int, default=3
            Maximum heading level (``1..6``) included in the table of contents.
        space_after : float, default=14.0
            Trailing vertical spacing in points.
        id : str or None, default=None
            Optional stable block identifier.

        Returns
        -------
        TableOfContents
            Created table of contents block whose ``entries`` are populated on layout solve.
        """
        block = TableOfContents(
            title=title,
            font_size=font_size,
            max_level=max_level,
            space_after=space_after,
            id=id if id is not None else f"toc_{uuid4().hex[:8]}",
        )
        self._append_block(block)
        return block

    def fill_slots(self, values: Mapping[str, str | RenderableCanvas]) -> Document:
        """Hydrate ``{{slot_name}}`` template placeholders across all pages and blocks.

        String values replace ``{{slot_name}}`` occurrences inside headings, paragraphs,
        bullet items, tables, callouts, captions, running headers/footers, and document title.
        When a ``Paragraph`` contains solely ``{{slot_name}}`` and ``values[slot_name]`` is a
        ``RenderableCanvas``, the paragraph is replaced in-place by a ``CanvasEmbed``.

        Parameters
        ----------
        values : Mapping[str, str or RenderableCanvas]
            Mapping from slot name (without braces) to replacement string or live canvas.

        Returns
        -------
        Document
            This ``Document`` instance after in-place slot hydration.
        """
        str_slots: dict[str, str] = {k: v for k, v in values.items() if isinstance(v, str)}
        canvas_slots: dict[str, RenderableCanvas] = {
            k: v for k, v in values.items() if not isinstance(v, str)
        }

        def _sub(text: str) -> str:
            result = text
            for key, val in str_slots.items():
                result = result.replace(f"{{{{{key}}}}}", val)
            return result

        def _hydrate_block(blk: Block) -> Block:
            if isinstance(blk, Paragraph):
                m = re.fullmatch(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}", blk.text.strip())
                if m and m.group(1) in canvas_slots:
                    return CanvasEmbed(
                        canvas=canvas_slots[m.group(1)],
                        align=blk.align,
                        space_after=blk.space_after,
                        id=blk.id,
                    )
                blk.text = _sub(blk.text)
                return blk
            if isinstance(blk, Heading):
                blk.text = _sub(blk.text)
                return blk
            if isinstance(blk, BulletList):
                blk.items = [_sub(item) for item in blk.items]
                return blk
            if isinstance(blk, Table):
                blk.headers = [_sub(h) for h in blk.headers]
                blk.rows = [[_sub(c) for c in row] for row in blk.rows]
                return blk
            if isinstance(blk, Callout):
                blk.title = _sub(blk.title)
                blk.body = _sub(blk.body)
                return blk
            if isinstance(blk, MetricStrip):
                blk.metrics = [(_sub(m[0]), _sub(m[1]), _sub(m[2])) for m in blk.metrics]
                return blk
            if isinstance(blk, Footnote):
                blk.text = _sub(blk.text)
                return blk
            if isinstance(blk, CanvasEmbed) and blk.caption is not None:
                blk.caption = _sub(blk.caption)
                return blk
            if isinstance(blk, Grid):
                blk.blocks = [_hydrate_block(child) for child in blk.blocks]
                return blk
            return blk

        self._title = _sub(self._title)
        if self._header is not None:
            self._header = (_sub(self._header[0]), self._header[1])
        if self._footer is not None:
            self._footer = (_sub(self._footer[0]), self._footer[1])

        for page in self._graph.state:
            page.blocks = [_hydrate_block(blk) for blk in page.blocks]
        return self

    @classmethod
    def from_docx(
        cls,
        path: str | Path,
        *,
        size: str | PageSize = "A4",
        margins: Padding | float = 48.0,
        session: Session | None = None,
    ) -> Document:
        """Ingest an existing Microsoft Word ``.docx`` file into an editable ``Document``.

        Parameters
        ----------
        path : str or Path
            Filesystem path to an existing ``.docx`` file.
        size : str or PageSize, default="A4"
            Target page size preset.
        margins : Padding or float, default=48.0
            Page margins in points.
        session : Session or None, default=None
            Optional ``Session`` coordinator.

        Returns
        -------
        Document
            Parsed, layout-verified ``Document`` ready for editing, ``fill_slots()``,
            and re-export to PDF or ``.docx``.
        """
        return import_docx_to_document(cls, path, size=size, margins=margins, session=session)

    def add_markdown(
        self,
        md_text: str,
        *,
        style: Any = None,
    ) -> list[Block]:
        """Parse Markdown into styled ``Document`` blocks on the active page flow.

        Supports ``#``..``######`` headings, GFM pipe tables, fenced code blocks
        (`` ``` ``), ``> callouts``, ``-``/``*`` bullet lists, ``---`` dividers,
        and display/inline ``$math$`` (rendered via ``LatexBlock``).

        Parameters
        ----------
        md_text : str
            Markdown source text.
        style : Style or str or None, default=None
            Optional ``Style`` preset guiding heading/callout/math colors.

        Returns
        -------
        list[Block]
            Ordered list of ``Block`` instances appended to the document.
        """
        from openstudio.canvas.latex_block import _tex_to_unicode_math
        from openstudio.canvas.project import Canvas
        from openstudio.core.geometry import Anchor

        def _clean_inline_md(text: str) -> str:
            out = re.sub(
                r"\$([^$\n]+)\$",
                lambda m: _tex_to_unicode_math(m.group(1)),
                text,
            )
            out = re.sub(r"\*\*([^*]+)\*\*", r"\1", out)
            out = re.sub(r"__([^_]+)__", r"\1", out)
            out = re.sub(r"`([^`]+)`", r"\1", out)
            return out

        added: list[Block] = []
        lines = md_text.splitlines()
        idx = 0
        while idx < len(lines):
            raw = lines[idx]
            stripped = raw.strip()
            if not stripped:
                idx += 1
                continue

            # 1. Fenced code blocks: ```lang ... ```
            if stripped.startswith("```"):
                lang = stripped[3:].strip()
                idx += 1
                code_lines: list[str] = []
                while idx < len(lines) and not lines[idx].strip().startswith("```"):
                    code_lines.append(lines[idx])
                    idx += 1
                if idx < len(lines) and lines[idx].strip().startswith("```"):
                    idx += 1
                label = f"Code ({lang})" if lang else "Code"
                body = "\n".join(code_lines).strip() or " "
                added.append(
                    self.add_callout(
                        label, body, variant="accent", font_family="mono", font_size=9.5
                    )
                )
                continue

            # 2. Display math blocks: $$ ... $$
            if stripped.startswith("$$"):
                if stripped.endswith("$$") and len(stripped) > 4:
                    tex = stripped[2:-2].strip()
                    idx += 1
                else:
                    idx += 1
                    math_lines: list[str] = []
                    while idx < len(lines) and not lines[idx].strip().endswith("$$"):
                        math_lines.append(lines[idx].strip())
                        idx += 1
                    if idx < len(lines):
                        tail = lines[idx].strip()
                        if tail != "$$":
                            math_lines.append(tail[:-2].strip())
                        idx += 1
                    tex = " ".join(ln for ln in math_lines if ln)
                if tex:
                    # Render at >= 240 effective DPI (1440px across 420pt) to satisfy OS-W102.
                    eq_canvas = Canvas(
                        1440, 280, background="#FFFFFF", id=f"md_math_{uuid4().hex[:6]}"
                    )
                    with eq_canvas.transaction("md_math", validate_bounds=False):
                        eq_layer = eq_canvas.add_latex_block(
                            tex,
                            x=0.0,
                            y=0.0,
                            font_size=52,
                            color="#0F172A",
                            style=style,
                            id="eq",
                        )
                        if eq_layer.width > 1360.0:
                            scale = 1360.0 / eq_layer.width
                            eq_layer.width = 1360.0
                            eq_layer.height = max(48.0, eq_layer.height * scale)
                        if eq_layer.height > 250.0:
                            scale = 250.0 / eq_layer.height
                            eq_layer.height = 250.0
                            eq_layer.width = max(64.0, eq_layer.width * scale)
                        eq_canvas.align_to(eq_layer.id, anchor=Anchor.CENTER)
                    added.append(self.add_canvas_embed(eq_canvas, width=420.0, align="center"))
                continue

            # 3. Horizontal rule dividers
            if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
                added.append(self.add_divider())
                idx += 1
                continue

            # 4. Headings (#..######)
            heading_match = re.match(r"^(#{1,6})\s+(.*)$", stripped)
            if heading_match:
                level = len(heading_match.group(1))
                added.append(
                    self.add_heading(_clean_inline_md(heading_match.group(2).strip()), level=level)
                )
                idx += 1
                continue

            # 5. Blockquotes / Callouts (> ...)
            if stripped.startswith(">"):
                quote_lines: list[str] = []
                while idx < len(lines) and lines[idx].strip().startswith(">"):
                    quote_lines.append(lines[idx].strip().lstrip(">").strip())
                    idx += 1
                variant = "info"
                callout_title = "Note"
                if quote_lines and quote_lines[0].startswith("[!"):
                    tag_m = re.match(r"^\[!([A-Za-z]+)\]\s*(.*)$", quote_lines[0])
                    if tag_m:
                        tag_low = tag_m.group(1).lower()
                        callout_title = tag_m.group(1).title()
                        variant = (
                            "warning"
                            if tag_low in {"warning", "caution"}
                            else ("success" if tag_low == "tip" else "info")
                        )
                        rest = tag_m.group(2).strip()
                        quote_lines = ([rest] if rest else []) + quote_lines[1:]
                body_text = _clean_inline_md(" ".join(ln for ln in quote_lines if ln)) or " "
                added.append(self.add_callout(callout_title, body_text, variant=variant))
                continue

            # 6. GFM Pipe Tables (parsing inline **bold**, `code`, and $math$ inside cells)
            if "|" in stripped and idx + 1 < len(lines) and _is_table_separator(lines[idx + 1]):
                headers = [_clean_inline_md(cell) for cell in _split_md_table_row(stripped)]
                idx += 2
                rows: list[list[str]] = []
                while idx < len(lines) and "|" in lines[idx] and lines[idx].strip():
                    rows.append(
                        [_clean_inline_md(cell) for cell in _split_md_table_row(lines[idx])]
                    )
                    idx += 1
                added.append(self.add_table(headers=headers, rows=rows))
                continue

            # 7a. Ordered Lists (1. ... 2. ... 3. ...)
            ordered_first = re.match(r"^(\d+)\.\s+", stripped)
            if ordered_first:
                start_num = int(ordered_first.group(1))
                ordered_items: list[str] = []
                while idx < len(lines) and re.match(r"^\d+\.\s+", lines[idx].strip()):
                    item_txt = _clean_inline_md(re.sub(r"^\d+\.\s+", "", lines[idx].strip()))
                    ordered_items.append(item_txt)
                    idx += 1
                added.append(
                    self.add_bullet_list(
                        ordered_items,
                        indent=22.0,
                        ordered=True,
                        start_index=start_num,
                    )
                )
                continue

            # 7b. Bullet Lists (- / *)
            if re.match(r"^[-*]\s+", stripped):
                bullets: list[str] = []
                while idx < len(lines) and re.match(r"^[-*]\s+", lines[idx].strip()):
                    item_txt = _clean_inline_md(re.sub(r"^[-*]\s+", "", lines[idx].strip()))
                    bullets.append(item_txt)
                    idx += 1
                added.append(self.add_bullet_list(bullets))
                continue

            # 8. Paragraphs (normalizing inline $math$ and Markdown emphasis cleanly)
            para_lines: list[str] = []
            while idx < len(lines):
                cur = lines[idx].strip()
                if (
                    not cur
                    or cur.startswith(("#", ">", "```", "$$"))
                    or re.match(r"^[-*]\s+", cur)
                    or re.match(r"^\d+\.\s+", cur)
                    or re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", cur)
                    or ("|" in cur and idx + 1 < len(lines) and _is_table_separator(lines[idx + 1]))
                ):
                    break
                para_lines.append(cur)
                idx += 1
            if para_lines:
                added.append(self.add_paragraph(_clean_inline_md(" ".join(para_lines))))
        return added

    @classmethod
    def from_markdown(
        cls,
        md_text: str,
        *,
        size: str | PageSize = "A4",
        margins: Padding | float = 48.0,
        title: str = "Untitled Document",
        style: Any = None,
        session: Session | None = None,
    ) -> Document:
        """Compile Markdown text into a structured, validated ``Document``.

        Thin wrapper around :meth:`add_markdown` so both APIs share one unified compiler.
        """
        doc = cls(size=size, margins=margins, title=title, session=session)
        with doc.transaction("from_markdown", validate_layout=True):
            doc.add_markdown(md_text, style=style)
        return doc

    def verify_layout(self) -> None:
        """Run the two-pass layout solver and assert zero page or column overflows."""
        DocumentLayoutSolver.solve(
            self._graph.state,
            self._size,
            self._margins,
            auto_paginate=self._auto_paginate,
            has_header=self._header is not None,
            has_footer=self._footer is not None,
        )

    def preflight_audit(self) -> dict[str, Any]:
        """Run automated publishing QA checks and return a scored preflight audit report.

        Checks unfilled ``{{slot}}`` placeholders (``OS-W101``), low-DPI embedded figures
        (``OS-W102``), tight margins (``OS-W103``), low WCAG text contrast (``OS-W104``),
        and empty pages or trailing orphan headings (``OS-W105``).

        Returns
        -------
        dict[str, Any]
            Dictionary containing ``score`` (``0..100``), ``passed`` (``bool``),
            ``warning_count`` (``int``), and ``warnings`` (``list[dict[str, str]]``).
        """
        return run_preflight_audit(self)

    def render_pdf_bytes(self, *, backend: str = "reportlab") -> bytes:
        """Solve layout and generate a complete vector PDF byte buffer in memory.

        Parameters
        ----------
        backend : str, default="reportlab"
            PDF compilation engine: ``"typst"`` (byte-deterministic ``typst-py`` + offline
            ``mitex``) or ``"reportlab"`` (legacy ReportLab backend).
        """
        if backend.strip().lower() == "typst":
            from openstudio.document.typst_backend import compile_document_pdf

            self.verify_layout()
            return compile_document_pdf(self)
        solved_pages, backgrounds = DocumentLayoutSolver.solve_with_backgrounds(
            self._graph.state,
            self._size,
            self._margins,
            auto_paginate=self._auto_paginate,
            has_header=self._header is not None,
            has_footer=self._footer is not None,
        )
        return DocumentExporter.render_pdf_bytes(
            solved_pages,
            backgrounds,
            self._size,
            title=self._title,
            margins=self._margins,
            header=self._header,
            footer=self._footer,
        )

    def export_pdf(self, path: str | Path, *, backend: str = "reportlab") -> Path:
        """Render the document and write the resulting vector PDF to ``path``."""
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(self.render_pdf_bytes(backend=backend))
        return out_path.resolve()

    def export_docx(self, path: str | Path) -> Path:
        """Compile the document into an editable Microsoft Word ``.docx`` file at ``path``.

        Parameters
        ----------
        path : str or Path
            Destination ``.docx`` file path.

        Returns
        -------
        Path
            Resolved filesystem path of the written ``.docx`` file.
        """
        self.verify_layout()
        return DocxExporter.export_docx(
            [page.blocks for page in self._graph.state],
            self._size,
            self._margins,
            path,
            title=self._title,
            header=self._header,
            footer=self._footer,
        )

    def render_pages_images(
        self,
        *,
        dpi: int = 144,
        backend: str = "reportlab",
    ) -> list[Image.Image]:
        """Render all document pages into RGBA ``PIL.Image.Image`` previews via ``pypdfium2``."""
        return DocumentExporter.render_pages_images(self.render_pdf_bytes(backend=backend), dpi=dpi)

    def render_pages_arrays(
        self,
        *,
        dpi: int = 144,
        backend: str = "reportlab",
    ) -> list[NDArray[np.uint8]]:
        """Render all document pages into ``(H, W, 4)`` RGBA ``uint8`` NumPy arrays."""
        return DocumentExporter.render_pages_arrays(self.render_pdf_bytes(backend=backend), dpi=dpi)

    def export_pages_png(
        self,
        output_dir: str | Path,
        *,
        prefix: str = "page",
        dpi: int = 144,
        backend: str = "reportlab",
    ) -> list[Path]:
        """Rasterize and save every page of the document as a numbered PNG file."""
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        images = self.render_pages_images(dpi=dpi, backend=backend)
        written: list[Path] = []
        for idx, img in enumerate(images, start=1):
            target = out_dir / f"{prefix}_{idx:02d}.png"
            img.save(target, format="PNG")
            written.append(target.resolve())
        return written

    def to_project_dict(self) -> dict[str, Any]:
        """Serialize the document into a portable ``.osproj`` dictionary."""
        return {
            "format": "openstudio.osproj",
            "schema_version": "1.0",
            "kind": "document",
            "id": self._id,
            "title": self._title,
            "version": self._graph.version,
            "size": self._size.to_dict(),
            "margins": self._margins.to_dict(),
            "auto_paginate": self._auto_paginate,
            "header": list(self._header) if self._header is not None else None,
            "footer": list(self._footer) if self._footer is not None else None,
            "pages": [
                {
                    "index": page.index,
                    "background": page.background,
                    "blocks": [_serialize_block_for_project(b) for b in page.blocks],
                }
                for page in self._graph.state
            ],
        }

    @classmethod
    def from_project_dict(
        cls,
        data: dict[str, Any],
        *,
        session: Session | None = None,
    ) -> Document:
        """Reconstruct a ``Document`` from a portable ``.osproj`` dictionary."""
        size_d = data["size"]
        page_size = PageSize(
            width=float(size_d["width"]),
            height=float(size_d["height"]),
            name=str(size_d.get("name", "custom")),
        )
        m_d = data["margins"]
        margins = Padding(
            top=float(m_d["top"]),
            right=float(m_d["right"]),
            bottom=float(m_d["bottom"]),
            left=float(m_d["left"]),
        )
        doc = cls(
            size=page_size,
            margins=margins,
            title=str(data.get("title", "Untitled Document")),
            auto_paginate=bool(data.get("auto_paginate", True)),
            id=str(data["id"]),
            session=session,
        )
        if data.get("header") is not None:
            doc.set_header(str(data["header"][0]), align=str(data["header"][1]))
        if data.get("footer") is not None:
            doc.set_footer(str(data["footer"][0]), align=str(data["footer"][1]))

        restored_pages: list[Page] = []
        for idx, p_data in enumerate(data.get("pages", [])):
            restored_pages.append(
                Page(
                    index=idx,
                    size=page_size,
                    margins=margins,
                    background=str(p_data.get("background", "#FFFFFF")),
                    blocks=[_deserialize_block_from_project(b) for b in p_data.get("blocks", [])],
                )
            )
        if restored_pages:
            doc._graph._state = restored_pages
        return doc

    def save_project(self, path: str | Path) -> Path:
        """Save the document state to a portable deterministic ``.osproj`` JSON file."""
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(self.to_project_dict(), indent=2) + "\n", encoding="utf-8")
        return out_path.resolve()

    @classmethod
    def load_project(cls, path: str | Path, *, session: Session | None = None) -> Document:
        """Load a ``Document`` from a portable ``.osproj`` JSON file."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("kind") != "document":
            raise ValueError(f"Expected document .osproj file, got kind={data.get('kind')!r}.")
        return cls.from_project_dict(data, session=session)

    def inspect_state(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of solved pages, blocks, and bounds."""
        return {
            "id": self._id,
            "kind": "document",
            "title": self._title,
            "version": self._graph.version,
            "size": self._size.to_dict(),
            "margins": self._margins.to_dict(),
            "auto_paginate": self._auto_paginate,
            "header": list(self._header) if self._header is not None else None,
            "footer": list(self._footer) if self._footer is not None else None,
            "page_count": len(self._graph.state),
            "pages": [page.to_dict() for page in self._graph.state],
        }


__all__ = ["Document"]
