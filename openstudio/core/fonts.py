"""Deterministic cross-OS TrueType font registry shared by Pillow and ReportLab."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import ClassVar

import reportlab
from PIL import ImageFont
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

_FONTS_DIR = Path(reportlab.__file__).resolve().parent / "fonts"


class FontStyle(StrEnum):
    """Enumerate logical font weight and posture variants."""

    REGULAR = "regular"
    BOLD = "bold"
    ITALIC = "italic"
    BOLD_ITALIC = "bold_italic"


# Ordered candidate file names per family/style; the first existing file wins.
# ReportLab bundles only Bitstream Vera Sans, so serif/mono deterministically fall back to it.
_SANS: dict[FontStyle, str] = {
    FontStyle.REGULAR: "Vera.ttf",
    FontStyle.BOLD: "VeraBd.ttf",
    FontStyle.ITALIC: "VeraIt.ttf",
    FontStyle.BOLD_ITALIC: "VeraBI.ttf",
}
_FAMILY_CANDIDATES: dict[str, dict[FontStyle, tuple[str, ...]]] = {
    "sans": {style: (name,) for style, name in _SANS.items()},
    "mono": {
        FontStyle.REGULAR: ("VeraMono.ttf", "VeraMo.ttf", "Vera.ttf"),
        FontStyle.BOLD: ("VeraMoBd.ttf", "VeraBd.ttf"),
        FontStyle.ITALIC: ("VeraMoIt.ttf", "VeraIt.ttf"),
        FontStyle.BOLD_ITALIC: ("VeraMoBI.ttf", "VeraBI.ttf"),
    },
    "serif": {
        FontStyle.REGULAR: ("VeraSe.ttf", "Vera.ttf"),
        FontStyle.BOLD: ("VeraSeBd.ttf", "VeraSe.ttf", "VeraBd.ttf"),
        FontStyle.ITALIC: ("VeraSeIt.ttf", "VeraSe.ttf", "VeraIt.ttf"),
        FontStyle.BOLD_ITALIC: ("VeraSeBI.ttf", "VeraSeBd.ttf", "VeraBI.ttf"),
    },
}


class FontRegistry:
    """Resolve logical font families and styles to deterministic TrueType font binaries.

    Notes
    -----
    Uses bundled Bitstream Vera TrueType binaries shipped with ReportLab so that
    Pillow raster text metrics and ReportLab PDF vector typography remain identical
    across Windows, macOS, and Linux. Families without a bundled binary fall back
    deterministically to the nearest bundled Vera variant.
    """

    _pil_cache: ClassVar[dict[tuple[str, int], ImageFont.FreeTypeFont]] = {}

    @classmethod
    def resolve_ttf_path(
        cls,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
    ) -> Path:
        """Resolve a logical font family and style to an existing ``.ttf`` file path.

        Parameters
        ----------
        family : str, default="sans"
            Logical font family name (``"sans"``, ``"serif"``, or ``"mono"``) or an
            explicit filesystem path to a ``.ttf`` file.
        style : FontStyle or str, default=FontStyle.REGULAR
            Font weight/posture variant.

        Returns
        -------
        Path
            Filesystem path to the resolved TrueType ``.ttf`` binary.

        Raises
        ------
        ValueError
            If the family or style is unknown and ``family`` is not an existing ``.ttf`` path.
        """
        font_style = FontStyle(style)
        key = family.lower()
        if key in _FAMILY_CANDIDATES:
            for name in _FAMILY_CANDIDATES[key][font_style]:
                candidate = _FONTS_DIR / name
                if candidate.is_file():
                    return candidate
            raise ValueError(f"No bundled TrueType file found for {family!r}/{font_style.value}.")
        path = Path(family)
        if path.suffix.lower() == ".ttf" and path.is_file():
            return path.resolve()
        valid = ", ".join(sorted(_FAMILY_CANDIDATES))
        raise ValueError(
            f"Unknown font family {family!r}; use one of {valid} or an existing .ttf path."
        )

    @classmethod
    def get_pil_font(
        cls,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
        font_size: float = 16,
    ) -> ImageFont.FreeTypeFont:
        """Return a cached Pillow ``FreeTypeFont`` for the resolved TrueType file.

        Parameters
        ----------
        family : str, default="sans"
            Logical family name or explicit ``.ttf`` path.
        style : FontStyle or str, default=FontStyle.REGULAR
            Font weight/posture variant.
        font_size : int or float, default=16
            Pixel size, rounded to the nearest integer (minimum 1).

        Returns
        -------
        ImageFont.FreeTypeFont
            Loaded Pillow font.
        """
        path = cls.resolve_ttf_path(family, style)
        size = int(round(max(1.0, font_size)))
        cache_key = (str(path), size)
        font = cls._pil_cache.get(cache_key)
        if font is None:
            font = ImageFont.truetype(str(path), size)
            cls._pil_cache[cache_key] = font
        return font

    @classmethod
    def get_pillow_font(
        cls,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
        size: int = 16,
    ) -> ImageFont.FreeTypeFont:
        """Alias of :meth:`get_pil_font` matching the architecture blueprint.

        Parameters
        ----------
        family : str, default="sans"
            Logical family name or explicit ``.ttf`` path.
        style : FontStyle or str, default=FontStyle.REGULAR
            Font weight/posture variant.
        size : int, default=16
            Pixel size.

        Returns
        -------
        ImageFont.FreeTypeFont
            Loaded Pillow font.
        """
        return cls.get_pil_font(family, style, size)

    @classmethod
    def resolve_reportlab_name(
        cls,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
    ) -> str:
        """Register (if needed) and return the ReportLab PostScript/TTF font identifier.

        Parameters
        ----------
        family : str, default="sans"
            Logical font family name or explicit ``.ttf`` path.
        style : FontStyle or str, default=FontStyle.REGULAR
            Font weight/posture variant.

        Returns
        -------
        str
            Registered ReportLab font name backed by the identical ``.ttf`` binary.
        """
        path = cls.resolve_ttf_path(family, style)
        font_key = f"OS-{path.stem}" if path.parent == _FONTS_DIR else f"OS-{path.resolve()}"
        if font_key not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_key, str(path)))
        return font_key

    @classmethod
    def measure_text(
        cls,
        text: str,
        *,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
        font_size: float = 12.0,
    ) -> tuple[float, float]:
        """Measure single-line text width and height using deterministic TrueType metrics.

        Parameters
        ----------
        text : str
            Single-line string to measure.
        family : str, default="sans"
            Logical font family name.
        style : FontStyle or str, default=FontStyle.REGULAR
            Font weight/posture variant.
        font_size : float, default=12.0
            Font size in pixels or typographic points.

        Returns
        -------
        tuple[float, float]
            Measured ``(width, height)`` tuple; height equals ``font_size``.
        """
        name = cls.resolve_reportlab_name(family, style)
        width = float(pdfmetrics.stringWidth(text, name, font_size))
        return (width, float(font_size))

    @classmethod
    def wrap_and_measure_text(
        cls,
        text: str,
        *,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
        font_size: float = 12.0,
        max_width: float | None = None,
        line_height: float = 1.25,
    ) -> tuple[list[str], float, float]:
        r"""Wrap text greedily within ``max_width`` and measure the result.

        Parameters
        ----------
        text : str
            Text possibly containing explicit ``\\n`` line breaks.
        family : str, default="sans"
            Logical font family name.
        style : FontStyle or str, default=FontStyle.REGULAR
            Font weight/posture variant.
        font_size : float, default=12.0
            Font size in pixels or typographic points.
        max_width : float or None, default=None
            Maximum line width; ``None`` disables wrapping.
        line_height : float, default=1.25
            Line height multiplier.

        Returns
        -------
        tuple[list[str], float, float]
            ``(lines, measured_max_line_width, total_height)`` where
            ``total_height = len(lines) * font_size * line_height``.
        """

        def width_of(s: str) -> float:
            return cls.measure_text(s, family=family, style=style, font_size=font_size)[0]

        lines: list[str] = []
        for paragraph in text.split("\n"):
            if max_width is None:
                lines.append(paragraph)
                continue
            if not paragraph.strip():
                lines.append("")
                continue
            current = ""
            for word in paragraph.split():
                candidate = word if not current else f"{current} {word}"
                if width_of(candidate) <= max_width:
                    current = candidate
                    continue
                if current:
                    lines.append(current)
                    current = ""
                if width_of(word) <= max_width:
                    current = word
                    continue
                chunk = ""
                for ch in word:
                    if chunk and width_of(chunk + ch) > max_width:
                        lines.append(chunk)
                        chunk = ch
                    else:
                        chunk += ch
                current = chunk
            lines.append(current)
        measured = max((width_of(line) for line in lines), default=0.0)
        return (lines, measured, len(lines) * font_size * line_height)


__all__ = ["FontRegistry", "FontStyle"]
