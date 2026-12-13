"""Visual QA contact-sheet grid builder and pixel-diff regression engine."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from openstudio.canvas.effects import parse_hex_color
from openstudio.canvas.project import Canvas
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.document.doc import Document
from openstudio.timeline.sequence import Timeline


def _to_rgba_image(item: Image.Image | Canvas | Path | str) -> Image.Image:
    if isinstance(item, Image.Image):
        return item.convert("RGBA")
    if isinstance(item, Canvas):
        return item.render_image().convert("RGBA")
    with Image.open(Path(item)) as opened:
        return opened.convert("RGBA")


def render_contact_sheet(
    source: Document | Timeline | Sequence[Image.Image | Canvas | Path | str],
    *,
    columns: int = 2,
    thumb_width: int = 480,
    padding: int = 16,
    bg_color: str = "#0F172A",
    num_keyframes: int = 6,
    dpi: int = 96,
    output_path: str | Path | None = None,
) -> Image.Image:
    """Tile multi-page PDFs, Timeline keyframes, or Canvas lists into a single QA contact sheet.

    Parameters
    ----------
    source : Document, Timeline, or Sequence[Image.Image | Canvas | Path | str]
        Source artifact or collection of frames to tile.
    columns : int, default=2
        Number of grid columns.
    thumb_width : int, default=480
        Width of each scaled thumbnail cell in pixels.
    padding : int, default=16
        Outer and inter-cell padding in pixels.
    bg_color : str, default="#0F172A"
        Background hex color of the contact sheet.
    num_keyframes : int, default=6
        Number of evenly spaced keyframes sampled when ``source`` is a ``Timeline``.
    dpi : int, default=96
        Rasterization DPI when ``source`` is a ``Document``.
    output_path : str or Path or None, default=None
        Optional destination PNG path to save the contact sheet.

    Returns
    -------
    Image.Image
        Composite RGBA contact-sheet image.
    """
    frames: list[tuple[str, Image.Image]] = []
    if isinstance(source, Document):
        for idx, page_img in enumerate(source.render_pages_images(dpi=dpi), start=1):
            frames.append((f"Page {idx:02d}", page_img.convert("RGBA")))
    elif isinstance(source, Timeline):
        dur = max(0.0, source.duration)
        last_t = max(0.0, dur - 1.0 / float(max(1, source.fps)))
        count = max(1, int(num_keyframes))
        for idx in range(count):
            t = 0.0 if count == 1 else (idx / float(count - 1)) * last_t
            frames.append((f"t={t:.2f}s", source.render_frame(t).convert("RGBA")))
    else:
        for idx, item in enumerate(source, start=1):
            frames.append((f"Frame {idx:02d}", _to_rgba_image(item)))

    if not frames:
        sheet = Image.new("RGBA", (max(64, thumb_width), 120), parse_hex_color(bg_color))
        if output_path is not None:
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            sheet.save(output_path, format="PNG")
        return sheet

    cols = max(1, min(int(columns), len(frames)))
    rows = int(math.ceil(len(frames) / float(cols)))
    tw = max(64, int(thumb_width))
    scaled: list[tuple[str, Image.Image]] = []
    for lbl, im in frames:
        th = max(32, int(round(tw * (im.height / max(1, im.width)))))
        resized = im.resize((tw, th), Image.Resampling.LANCZOS)
        scaled.append((lbl, resized))

    header_h = 26
    row_heights: list[int] = []
    for r in range(rows):
        row_items = scaled[r * cols : (r + 1) * cols]
        row_max_h = max((im.height for _, im in row_items), default=64)
        row_heights.append(row_max_h + header_h)

    sheet_w = padding + cols * (tw + padding)
    sheet_h = padding + sum(h + padding for h in row_heights)
    sheet = Image.new("RGBA", (sheet_w, sheet_h), parse_hex_color(bg_color))
    draw = ImageDraw.Draw(sheet)
    font = FontRegistry.get_pil_font("mono", FontStyle.BOLD, 13)

    row_y_offsets: list[int] = []
    cursor_y = padding
    for rh in row_heights:
        row_y_offsets.append(cursor_y)
        cursor_y += rh + padding

    for idx, (lbl, thumb) in enumerate(scaled):
        r = idx // cols
        c = idx % cols
        x0 = padding + c * (tw + padding)
        y0 = row_y_offsets[r]
        draw.text((x0 + 4, y0 + 4), lbl, font=font, fill=(248, 250, 252, 255))
        sheet.alpha_composite(thumb, dest=(x0, y0 + header_h))

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out, format="PNG")
    return sheet


@dataclass(frozen=True, slots=True)
class VisualDiffReport:
    """Pixel-diff regression summary and highlighted RGBA diff image."""

    changed_pixels: int
    total_pixels: int
    diff_ratio: float
    max_channel_delta: int
    passed: bool
    diff_image: Image.Image

    def to_dict(self) -> dict[str, Any]:
        """Serialize scalar pixel-diff metrics to a JSON-compatible dictionary."""
        return {
            "changed_pixels": self.changed_pixels,
            "total_pixels": self.total_pixels,
            "diff_ratio": round(self.diff_ratio, 6),
            "max_channel_delta": self.max_channel_delta,
            "passed": self.passed,
        }


def diff_visual(
    image_a: Image.Image | Canvas | Path | str,
    image_b: Image.Image | Canvas | Path | str,
    *,
    threshold: int = 8,
    max_diff_ratio: float = 0.0,
    output_path: str | Path | None = None,
) -> VisualDiffReport:
    """Compute a pixel-level visual diff and highlight changed pixels in magenta.

    Parameters
    ----------
    image_a : Image.Image, Canvas, Path, or str
        Baseline reference image or ``Canvas``.
    image_b : Image.Image, Canvas, Path, or str
        Candidate image or ``Canvas`` to compare against ``image_a``.
    threshold : int, default=8
        Per-channel uint8 delta threshold above which a pixel counts as changed.
    max_diff_ratio : float, default=0.0
        Maximum allowed fraction of changed pixels for ``passed=True``.
    output_path : str or Path or None, default=None
        Optional destination PNG path to write the highlighted diff image.

    Returns
    -------
    VisualDiffReport
        Structured diff statistics and highlighted RGBA ``diff_image``.
    """
    a = _to_rgba_image(image_a)
    b = _to_rgba_image(image_b)
    if b.size != a.size:
        b = b.resize(a.size, Image.Resampling.LANCZOS)

    arr_a = np.array(a, dtype=np.int16)
    arr_b = np.array(b, dtype=np.int16)
    delta = np.abs(arr_a - arr_b)
    max_per_px = np.max(delta, axis=2)
    changed_mask = max_per_px > int(threshold)

    changed_pixels = int(np.sum(changed_mask))
    total_pixels = int(arr_a.shape[0] * arr_a.shape[1])
    diff_ratio = float(changed_pixels) / float(max(1, total_pixels))
    max_delta = int(np.max(max_per_px)) if total_pixels > 0 else 0

    # Dim baseline image and highlight differing pixels in bright magenta.
    vis = (arr_a[:, :, :3].astype(np.float32) * 0.35).astype(np.uint8)
    out = np.zeros((arr_a.shape[0], arr_a.shape[1], 4), dtype=np.uint8)
    out[:, :, :3] = vis
    out[:, :, 3] = 255
    out[changed_mask] = np.array([255, 0, 128, 255], dtype=np.uint8)
    diff_img = Image.fromarray(out, mode="RGBA")

    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        diff_img.save(out_p, format="PNG")

    return VisualDiffReport(
        changed_pixels=changed_pixels,
        total_pixels=total_pixels,
        diff_ratio=diff_ratio,
        max_channel_delta=max_delta,
        passed=diff_ratio <= max_diff_ratio,
        diff_image=diff_img,
    )


__all__ = ["VisualDiffReport", "diff_visual", "render_contact_sheet"]
