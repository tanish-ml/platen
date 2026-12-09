"""Kinetic subtitle/caption overlays, SRT export, and audio sync cue models."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from PIL import Image, ImageDraw

from openstudio.core.fonts import FontRegistry, FontStyle

_CAPTION_STYLES: frozenset[str] = frozenset({"pill_dark", "bold_outline", "minimal"})


def _default_cue_id() -> str:
    """Generate a fallback audio cue identifier."""
    return f"audio_{uuid4().hex[:8]}"


@dataclass(slots=True)
class Caption:
    """Represent a timed subtitle/caption segment with optional kinetic word highlight.

    Parameters
    ----------
    start : float
        Caption start timestamp in seconds (``>= 0.0``).
    end : float
        Caption end timestamp in seconds (must be ``> start``).
    text : str
        Caption text displayed on screen.
    highlight_word : str or None, default=None
        Optional word inside ``text`` rendered in an accent highlight color.
    """

    start: float
    end: float
    text: str
    highlight_word: str | None = None

    def __post_init__(self) -> None:
        """Validate non-negative start and strictly increasing end timestamps."""
        if self.start < 0.0:
            raise ValueError(f"Caption start must be >= 0.0, got {self.start}.")
        if self.end <= self.start:
            raise ValueError(f"Caption end ({self.end}) must be > start ({self.start}).")

    def is_active(self, t: float) -> bool:
        """Return ``True`` when timestamp ``t`` falls inside ``[start, end)``."""
        return self.start <= t < self.end

    def to_dict(self) -> dict[str, Any]:
        """Serialize caption timing and text into a JSON-compatible dictionary."""
        return {
            "start": self.start,
            "end": self.end,
            "text": self.text,
            "highlight_word": self.highlight_word,
        }


@dataclass(slots=True)
class AudioCue:
    """Represent a timed audio track cue for timeline synchronization checks.

    Parameters
    ----------
    id : str, optional
        Unique audio cue identifier; auto-generated if omitted.
    start : float, default=0.0
        Cue start timestamp in seconds (``>= 0.0``).
    duration : float, default=1.0
        Cue duration in seconds (``> 0.0``).
    label : str, default=""
        Human-readable label (for example ``"voiceover_intro"`` or ``"sfx_whoosh"``).
    gain_db : float, default=0.0
        Nominal gain offset in decibels.
    """

    id: str = field(default_factory=_default_cue_id)
    start: float = 0.0
    duration: float = 1.0
    label: str = ""
    gain_db: float = 0.0

    def __post_init__(self) -> None:
        """Validate non-negative start and positive duration."""
        if self.start < 0.0:
            raise ValueError(f"AudioCue start must be >= 0.0, got {self.start}.")
        if self.duration <= 0.0:
            raise ValueError(f"AudioCue duration must be > 0.0, got {self.duration}.")

    @property
    def end(self) -> float:
        """Return audio cue end timestamp in seconds."""
        return self.start + self.duration

    def to_dict(self) -> dict[str, Any]:
        """Serialize audio cue metadata into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "start": self.start,
            "duration": self.duration,
            "end": self.end,
            "label": self.label,
            "gain_db": self.gain_db,
        }


def _format_srt_timestamp(seconds: float) -> str:
    """Format a non-negative float timestamp as ``HH:MM:SS,mmm`` for SRT files."""
    total_ms = max(0, round(seconds * 1000.0))
    ms = total_ms % 1000
    total_s = total_ms // 1000
    sec = total_s % 60
    total_m = total_s // 60
    minute = total_m % 60
    hour = total_m // 60
    return f"{hour:02d}:{minute:02d}:{sec:02d},{ms:03d}"


def format_srt(captions: Sequence[Caption]) -> str:
    """Serialize an ordered sequence of ``Caption`` segments into SubRip (``.srt``) text.

    Parameters
    ----------
    captions : Sequence[Caption]
        Timed caption segments.

    Returns
    -------
    str
        Standard SubRip (``.srt``) formatted string.
    """
    ordered = sorted(captions, key=lambda c: (c.start, c.end))
    blocks: list[str] = []
    for idx, cap in enumerate(ordered, start=1):
        start_ts = _format_srt_timestamp(cap.start)
        end_ts = _format_srt_timestamp(cap.end)
        blocks.append(f"{idx}\n{start_ts} --> {end_ts}\n{cap.text}\n")
    return "\n".join(blocks)


def render_caption_overlay(
    frame: Image.Image,
    caption: Caption,
    *,
    style: str = "pill_dark",
    accent_color: tuple[int, int, int, int] = (56, 189, 248, 255),
) -> Image.Image:
    """Render a safe-area-checked kinetic caption onto an RGBA video ``frame``.

    Parameters
    ----------
    frame : PIL.Image.Image
        Target RGBA video frame (composited onto a copy if modified).
    caption : Caption
        Active ``Caption`` segment to draw.
    style : str, default="pill_dark"
        Visual caption style (``"pill_dark"``, ``"bold_outline"``, or ``"minimal"``).
    accent_color : tuple[int, int, int, int], default=(56, 189, 248, 255)
        RGBA highlight color for ``caption.highlight_word``.

    Returns
    -------
    PIL.Image.Image
        RGBA frame with the caption overlay composited cleanly in the lower safe area.
    """
    if style not in _CAPTION_STYLES:
        raise ValueError(
            f"Unknown caption style {style!r}. Expected one of {sorted(_CAPTION_STYLES)}"
        )

    w, h = frame.size
    font_size = max(16, min(48, round(h * 0.045)))
    safe_margin_x = round(w * 0.08)
    safe_margin_bottom = round(h * 0.08)
    max_text_w = max(80.0, float(w - 2 * safe_margin_x))

    lines, text_w, text_h = FontRegistry.wrap_and_measure_text(
        caption.text,
        family="sans",
        style=FontStyle.BOLD,
        font_size=float(font_size),
        max_width=max_text_w,
        line_height=1.25,
    )
    font = FontRegistry.get_pil_font("sans", FontStyle.BOLD, font_size)

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    pad_x = round(font_size * 0.75)
    pad_y = round(font_size * 0.42)
    box_w = min(w - 2 * safe_margin_x, round(text_w) + 2 * pad_x)
    box_h = round(text_h) + 2 * pad_y
    box_x = round((w - box_w) / 2.0)
    box_y = max(safe_margin_bottom, h - safe_margin_bottom - box_h)

    if style == "pill_dark":
        draw.rounded_rectangle(
            [box_x, box_y, box_x + box_w, box_y + box_h],
            radius=round(font_size * 0.45),
            fill=(15, 23, 42, 215),
        )

    line_step = round(font_size * 1.25)
    cursor_y = box_y + pad_y
    hl = caption.highlight_word.lower() if caption.highlight_word else None
    stroke_w = 2 if style == "bold_outline" else 0
    stroke_fill = (0, 0, 0, 255) if style == "bold_outline" else None

    for line in lines:
        line_w = FontRegistry.measure_text(
            line, family="sans", style=FontStyle.BOLD, font_size=float(font_size)
        )[0]
        cursor_x = round((w - line_w) / 2.0)
        words = line.split(" ")
        for w_idx, word in enumerate(words):
            token = word if w_idx == len(words) - 1 else f"{word} "
            is_hl = hl is not None and word.strip(".,!?:;\"'").lower() == hl
            fill = accent_color if is_hl else (248, 250, 252, 255)
            draw.text(
                (cursor_x, cursor_y),
                token,
                font=font,
                fill=fill,
                stroke_width=stroke_w,
                stroke_fill=stroke_fill,
            )
            token_w = FontRegistry.measure_text(
                token, family="sans", style=FontStyle.BOLD, font_size=float(font_size)
            )[0]
            cursor_x += round(token_w)
        cursor_y += line_step

    out = frame.copy()
    out.alpha_composite(overlay)
    return out


__all__ = ["AudioCue", "Caption", "format_srt", "render_caption_overlay"]
