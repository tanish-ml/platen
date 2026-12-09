"""Automated publishing preflight quality auditor for OpenStudio ``Document`` objects."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from openstudio.canvas.effects import parse_hex_color
from openstudio.canvas.renderer import _contrast_ratio
from openstudio.document.blocks import (
    Block,
    BulletList,
    Callout,
    CanvasEmbed,
    Footnote,
    Grid,
    Heading,
    MetricStrip,
    Paragraph,
    Table,
)
from openstudio.document.layout import DocumentLayoutSolver, resolve_embed_dimensions

if TYPE_CHECKING:
    from openstudio.document.doc import Document

_SLOT_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}")


def _extract_block_strings(block: Block) -> list[str]:
    """Collect all user-visible text strings inside ``block`` for slot scanning."""
    if isinstance(block, (Heading, Paragraph)):
        return [block.text]
    if isinstance(block, BulletList):
        return list(block.items)
    if isinstance(block, Table):
        return [*block.headers, *(cell for row in block.rows for cell in row)]
    if isinstance(block, Callout):
        return [block.title, block.body]
    if isinstance(block, MetricStrip):
        return [part for triple in block.metrics for part in triple]
    if isinstance(block, Footnote):
        return [block.text]
    if isinstance(block, CanvasEmbed) and block.caption:
        return [block.caption]
    if isinstance(block, Grid):
        out: list[str] = []
        for child in block.blocks:
            out.extend(_extract_block_strings(child))
        return out
    return []


def run_preflight_audit(doc: Document) -> dict[str, Any]:
    """Run automated publishing QA checks on ``doc`` and return a scored preflight report.

    Checks performed:
    - ``OS-W101``: Unfilled ``{{slot}}`` template placeholders.
    - ``OS-W102``: Low-resolution ``CanvasEmbed`` figures (``< 150`` effective DPI on page).
    - ``OS-W103``: Tight page margins (``< 24pt``).
    - ``OS-W104``: Low text-to-background WCAG contrast (``< 4.5:1`` body / ``< 3.0:1`` heading).
    - ``OS-W105``: Empty pages or trailing orphan headings at the bottom of a solved page.

    Parameters
    ----------
    doc : Document
        Target OpenStudio ``Document`` instance.

    Returns
    -------
    dict[str, Any]
        Structured QA dictionary with ``score`` (``0..100``), ``passed`` (``bool``),
        ``warning_count`` (``int``), and ``warnings`` (``list[dict[str, str]]``).
    """
    warnings: list[dict[str, str]] = []
    penalty = 0

    def _warn(code: str, severity: str, message: str, remediation: str, points: int) -> None:
        nonlocal penalty
        penalty += points
        warnings.append(
            {
                "code": code,
                "severity": severity,
                "message": message,
                "remediation": remediation,
            }
        )

    # 1. OS-W103: Tight page margins (< 24pt)
    m = doc.margins
    min_margin = min(m.top, m.right, m.bottom, m.left)
    if min_margin < 24.0:
        _warn(
            "OS-W103",
            "medium",
            f"Document minimum page margin ({min_margin:.1f}pt) is below recommended 24.0pt.",
            "Increase Document margins to >= 24.0pt (48.0pt recommended for A4/LETTER).",
            15,
        )

    # 2. OS-W101: Unfilled {{slot}} placeholders in title/header/footer/blocks
    unfilled_slots: set[str] = set(_SLOT_RE.findall(doc.title))
    if doc._header is not None:
        unfilled_slots.update(_SLOT_RE.findall(doc._header[0]))
    if doc._footer is not None:
        unfilled_slots.update(_SLOT_RE.findall(doc._footer[0]))
    for page in doc.pages:
        for blk in page.blocks:
            for text in _extract_block_strings(blk):
                unfilled_slots.update(_SLOT_RE.findall(text))
    if unfilled_slots:
        sorted_slots = sorted(unfilled_slots)
        _warn(
            "OS-W101",
            "high",
            f"Unfilled template placeholder(s) detected: {sorted_slots}.",
            "Call doc.fill_slots({...}) with values for every placeholder before exporting.",
            25,
        )

    # 3. Solve pages for OS-W102, OS-W104, OS-W105 checks
    solved_pages, backgrounds = DocumentLayoutSolver.solve_with_backgrounds(
        doc.pages,
        doc.size,
        doc.margins,
        auto_paginate=doc.auto_paginate,
        has_header=doc._header is not None,
        has_footer=doc._footer is not None,
    )

    for p_idx, boxes in enumerate(solved_pages):
        bg_hex = backgrounds[p_idx] if p_idx < len(backgrounds) else "#FFFFFF"
        bg_rgb = parse_hex_color(bg_hex)[:3]
        bg_f = (float(bg_rgb[0]), float(bg_rgb[1]), float(bg_rgb[2]))

        if not boxes:
            _warn(
                "OS-W105",
                "medium",
                f"Page {p_idx + 1} is completely empty.",
                "Remove trailing empty add_page() or PageBreak blocks.",
                15,
            )
            continue

        # Check trailing orphan heading on page
        non_fn = [b for b in boxes if not isinstance(b.block, Footnote)]
        if non_fn and isinstance(non_fn[-1].block, Heading):
            _warn(
                "OS-W105",
                "medium",
                f"Trailing orphan heading {non_fn[-1].block.text!r} at bottom of page {p_idx + 1}.",
                "Add body content below the heading or enable Heading.keep_with_next=True.",
                10,
            )

        for box in boxes:
            blk = box.block
            if isinstance(blk, CanvasEmbed) and blk.canvas is not None:
                disp_w, disp_h = resolve_embed_dimensions(blk, box.rect.width, p_idx)
                eff_dpi_x = (float(blk.canvas.width) / (disp_w / 72.0)) if disp_w > 0.0 else 300.0
                eff_dpi_y = (float(blk.canvas.height) / (disp_h / 72.0)) if disp_h > 0.0 else 300.0
                eff_dpi = min(eff_dpi_x, eff_dpi_y)
                if eff_dpi < 150.0:
                    _warn(
                        "OS-W102",
                        "medium",
                        f"CanvasEmbed {blk.id!r} on page {p_idx + 1} has low effective resolution "
                        f"({eff_dpi:.1f} DPI < 150 DPI).",
                        "Increase source Canvas pixel dimensions or reduce embed display width.",
                        15,
                    )
            elif isinstance(blk, Heading):
                fg_rgb = parse_hex_color(blk.color)[:3]
                ratio = _contrast_ratio(
                    (float(fg_rgb[0]), float(fg_rgb[1]), float(fg_rgb[2])), bg_f
                )
                if ratio < 3.0:
                    _warn(
                        "OS-W104",
                        "high",
                        f"Heading {blk.id!r} on page {p_idx + 1} has low contrast "
                        f"({ratio:.2f}:1 < 3.0:1) against {bg_hex}.",
                        "Use a darker heading color on light pages or '#F8FAFC' on dark pages.",
                        20,
                    )
            elif isinstance(blk, (Paragraph, BulletList)):
                fg_rgb = parse_hex_color(blk.color)[:3]
                ratio = _contrast_ratio(
                    (float(fg_rgb[0]), float(fg_rgb[1]), float(fg_rgb[2])), bg_f
                )
                if ratio < 4.5:
                    _warn(
                        "OS-W104",
                        "high",
                        f"{type(blk).__name__} {blk.id!r} on page {p_idx + 1} has low contrast "
                        f"({ratio:.2f}:1 < 4.5:1) against {bg_hex}.",
                        "Update text color to achieve >= 4.5:1 WCAG AA contrast.",
                        20,
                    )

    score = max(0, 100 - penalty)
    has_high = any(w["severity"] == "high" for w in warnings)
    return {
        "score": score,
        "passed": score >= 80 and not has_high,
        "warning_count": len(warnings),
        "warnings": warnings,
    }


__all__ = ["run_preflight_audit"]
