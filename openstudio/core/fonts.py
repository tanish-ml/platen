"""Deterministic cross-OS TrueType font registry shared by Pillow and ReportLab."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path


class FontStyle(StrEnum):
    """Enumerate logical font weight and posture variants."""

    REGULAR = "regular"
    BOLD = "bold"
    ITALIC = "italic"
    BOLD_ITALIC = "bold_italic"


class FontRegistry:
    """Resolve logical font families and styles to deterministic TrueType font binaries.

    Notes
    -----
    Uses bundled Bitstream Vera TrueType binaries shipped with ReportLab so that
    Pillow raster text metrics and ReportLab PDF vector typography remain identical
    across Windows, macOS, and Linux.
    """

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
            Logical font family name (``"sans"``, ``"serif"``, or ``"mono"``).
        style : FontStyle or str, default=FontStyle.REGULAR
            Font weight/posture variant.

        Returns
        -------
        Path
            Filesystem path to the resolved TrueType ``.ttf`` binary.
        """
        raise NotImplementedError(
            "Phase 0 stub: FontRegistry.resolve_ttf_path is implemented in Phase 1."
        )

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
            Logical font family name (``"sans"``, ``"serif"``, or ``"mono"``).
        style : FontStyle or str, default=FontStyle.REGULAR
            Font weight/posture variant.

        Returns
        -------
        str
            Registered ReportLab font name backed by the identical ``.ttf`` binary.
        """
        raise NotImplementedError(
            "Phase 0 stub: FontRegistry.resolve_reportlab_name is implemented in Phase 1."
        )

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
            Measured ``(width, height)`` tuple.
        """
        raise NotImplementedError(
            "Phase 0 stub: FontRegistry.measure_text is implemented in Phase 1."
        )


__all__ = ["FontRegistry", "FontStyle"]
