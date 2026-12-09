"""Headless H.264 MP4 video exporter powered by ``imageio`` and ``imageio-ffmpeg``."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import imageio.v2 as iio
import numpy as np
from PIL import Image

if TYPE_CHECKING:
    from openstudio.timeline.sequence import Timeline


def _ensure_even_rgb(frame: Image.Image) -> Any:
    """Convert an RGBA frame to RGB with even ``(width, height)`` for H.264 ``yuv420p``."""
    rgb = frame.convert("RGB")
    w, h = rgb.size
    even_w = w if w % 2 == 0 else w + 1
    even_h = h if h % 2 == 0 else h + 1
    if even_w != w or even_h != h:
        padded = Image.new("RGB", (even_w, even_h), (0, 0, 0))
        padded.paste(rgb, (0, 0))
        rgb = padded
    return np.array(rgb, dtype=np.uint8)


def export_mp4(
    timeline: Timeline,
    path: str | Path,
    *,
    crf: int = 20,
    preset: str = "medium",
) -> Path:
    """Render and encode a ``Timeline`` into an H.264 ``.mp4`` video file headlessly.

    Parameters
    ----------
    timeline : Timeline
        Source ``Timeline`` sequence to render.
    path : str or Path
        Destination ``.mp4`` file path.
    crf : int, default=20
        Constant Rate Factor controlling H.264 visual quality (lower = higher quality).
    preset : str, default="medium"
        x264 speed/compression preset (for example ``"ultrafast"``, ``"fast"``, ``"medium"``).

    Returns
    -------
    Path
        Resolved filesystem path of the written ``.mp4`` video file.
    """
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    writer = iio.get_writer(
        str(out_path),
        format="FFMPEG",
        mode="I",
        fps=timeline.fps,
        codec="libx264",
        pixelformat="yuv420p",
        macro_block_size=1,
        ffmpeg_params=["-crf", str(int(crf)), "-preset", str(preset)],
    )
    try:
        for idx in range(timeline.frame_count):
            t = idx / float(timeline.fps)
            frame = timeline.render_frame(t)
            writer.append_data(_ensure_even_rgb(frame))
    finally:
        writer.close()
    return out_path.resolve()


__all__ = ["export_mp4"]
