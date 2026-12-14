"""Deterministic cross-OS TrueType font registry shared by Pillow and ReportLab."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import ClassVar

import reportlab
from PIL import ImageFont
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont, TTFOpenFile

from openstudio.core.errors import UnsupportedGlyphError

_BUNDLED_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_FONTS_DIR = Path(reportlab.__file__).resolve().parent / "fonts"
_SYSTEM_FONT_DIRS: tuple[Path, ...] = (
    Path("C:/Windows/Fonts"),
    Path("/usr/share/fonts"),
    Path("/usr/local/share/fonts"),
    Path("/Library/Fonts"),
    Path.home() / "Library" / "Fonts",
)

_ASCII_FALLBACK_MAP: dict[str, str] = {
    "\u2192": "->",  # →
    "\u2190": "<-",  # ←
    "\u2191": "^",  # ↑
    "\u2193": "v",  # ↓
    "\u2194": "<->",  # ↔
    "\u21d2": "=>",  # ⇒
    "\u2014": "--",  # —
    "\u2013": "-",  # –
    "\u2026": "...",  # …
    "\u2022": "*",  # •
    "\u2713": "[ok]",  # ✓
    "\u2714": "[ok]",  # ✔
    "\u2717": "[x]",  # ✗
    "\u2718": "[x]",  # ✘
    "\u00d7": "x",  # ×
    "\u00f7": "/",  # ÷
    "\u00b1": "+/-",  # ±
    "\u2260": "!=",  # ≠
    "\u2264": "<=",  # ≤
    "\u2265": ">=",  # ≥
    "\u2248": "~",  # ≈
    "\u2605": "*",  # ★
    "\u00a9": "(c)",  # ©
    "\u2122": "(TM)",  # ™
}


class FontStyle(StrEnum):
    """Enumerate logical font weight and posture variants."""

    REGULAR = "regular"
    MEDIUM = "medium"
    SEMIBOLD = "semibold"
    BOLD = "bold"
    ITALIC = "italic"
    BOLD_ITALIC = "bold_italic"


# Ordered candidate file names per family/style; bundled SIL OFL triad in
# openstudio/assets/fonts/ takes priority, with ReportLab Vera as a last-resort fallback.
_INTER_MAP: dict[FontStyle, tuple[str, ...]] = {
    FontStyle.REGULAR: ("Inter-Regular.ttf", "Vera.ttf"),
    FontStyle.MEDIUM: ("Inter-Medium.ttf", "Inter-Regular.ttf", "Vera.ttf"),
    FontStyle.SEMIBOLD: ("Inter-SemiBold.ttf", "Inter-Bold.ttf", "VeraBd.ttf"),
    FontStyle.BOLD: ("Inter-Bold.ttf", "VeraBd.ttf"),
    FontStyle.ITALIC: ("Inter-Regular.ttf", "VeraIt.ttf"),
    FontStyle.BOLD_ITALIC: ("Inter-Bold.ttf", "VeraBI.ttf"),
}
_SERIF_MAP: dict[FontStyle, tuple[str, ...]] = {
    FontStyle.REGULAR: ("SourceSerif4-Regular.ttf", "VeraSe.ttf", "Vera.ttf"),
    FontStyle.MEDIUM: ("SourceSerif4-Regular.ttf", "Vera.ttf"),
    FontStyle.SEMIBOLD: ("SourceSerif4-SemiBold.ttf", "SourceSerif4-Bold.ttf", "VeraBd.ttf"),
    FontStyle.BOLD: ("SourceSerif4-Bold.ttf", "VeraSeBd.ttf", "VeraBd.ttf"),
    FontStyle.ITALIC: ("SourceSerif4-Italic.ttf", "VeraSeIt.ttf", "VeraIt.ttf"),
    FontStyle.BOLD_ITALIC: ("SourceSerif4-Bold.ttf", "SourceSerif4-Italic.ttf", "VeraBI.ttf"),
}
_MONO_MAP: dict[FontStyle, tuple[str, ...]] = {
    FontStyle.REGULAR: ("JetBrainsMono-Regular.ttf", "VeraMono.ttf", "Vera.ttf"),
    FontStyle.MEDIUM: ("JetBrainsMono-Medium.ttf", "JetBrainsMono-Regular.ttf", "Vera.ttf"),
    FontStyle.SEMIBOLD: ("JetBrainsMono-Bold.ttf", "JetBrainsMono-Medium.ttf", "VeraBd.ttf"),
    FontStyle.BOLD: ("JetBrainsMono-Bold.ttf", "VeraMoBd.ttf", "VeraBd.ttf"),
    FontStyle.ITALIC: ("JetBrainsMono-Regular.ttf", "VeraMoIt.ttf", "VeraIt.ttf"),
    FontStyle.BOLD_ITALIC: ("JetBrainsMono-Bold.ttf", "VeraMoBI.ttf", "VeraBI.ttf"),
}
_SYMBOL_MAP: dict[FontStyle, tuple[str, ...]] = {
    style: ("DejaVuSans.ttf", "Vera.ttf") for style in FontStyle
}
_DISPLAY_GEO_MAP: dict[FontStyle, tuple[str, ...]] = {
    style: ("SpaceGrotesk-Bold.ttf", "Inter-Bold.ttf", "VeraBd.ttf") for style in FontStyle
}
_DISPLAY_CONDENSED_MAP: dict[FontStyle, tuple[str, ...]] = {
    FontStyle.REGULAR: ("BarlowCondensed-SemiBold.ttf", "Inter-Bold.ttf", "VeraBd.ttf"),
    FontStyle.MEDIUM: ("BarlowCondensed-SemiBold.ttf", "Inter-Bold.ttf", "VeraBd.ttf"),
    FontStyle.SEMIBOLD: ("BarlowCondensed-SemiBold.ttf", "BarlowCondensed-Bold.ttf", "VeraBd.ttf"),
    FontStyle.BOLD: ("BarlowCondensed-Bold.ttf", "BarlowCondensed-SemiBold.ttf", "VeraBd.ttf"),
    FontStyle.ITALIC: ("BarlowCondensed-SemiBold.ttf", "VeraIt.ttf"),
    FontStyle.BOLD_ITALIC: ("BarlowCondensed-Bold.ttf", "VeraBI.ttf"),
}
_DISPLAY_SERIF_MAP: dict[FontStyle, tuple[str, ...]] = {
    FontStyle.REGULAR: ("PlayfairDisplay-Bold.ttf", "SourceSerif4-Bold.ttf", "VeraSeBd.ttf"),
    FontStyle.MEDIUM: ("PlayfairDisplay-Bold.ttf", "SourceSerif4-Bold.ttf", "VeraSeBd.ttf"),
    FontStyle.SEMIBOLD: ("PlayfairDisplay-Bold.ttf", "SourceSerif4-Bold.ttf", "VeraSeBd.ttf"),
    FontStyle.BOLD: ("PlayfairDisplay-Bold.ttf", "SourceSerif4-Bold.ttf", "VeraSeBd.ttf"),
    FontStyle.ITALIC: ("PlayfairDisplay-BoldItalic.ttf", "SourceSerif4-Italic.ttf", "VeraSeIt.ttf"),
    FontStyle.BOLD_ITALIC: (
        "PlayfairDisplay-BoldItalic.ttf",
        "PlayfairDisplay-Bold.ttf",
        "VeraBI.ttf",
    ),
}

_FAMILY_CANDIDATES: dict[str, dict[FontStyle, tuple[str, ...]]] = {
    "sans": _INTER_MAP,
    "inter": _INTER_MAP,
    "serif": _SERIF_MAP,
    "source serif 4": _SERIF_MAP,
    "source_serif_4": _SERIF_MAP,
    "mono": _MONO_MAP,
    "jetbrains mono": _MONO_MAP,
    "jetbrains_mono": _MONO_MAP,
    "symbol": _SYMBOL_MAP,
    "dejavu": _SYMBOL_MAP,
    "dejavu sans": _SYMBOL_MAP,
    "display_geo": _DISPLAY_GEO_MAP,
    "space grotesk": _DISPLAY_GEO_MAP,
    "space_grotesk": _DISPLAY_GEO_MAP,
    "display_condensed": _DISPLAY_CONDENSED_MAP,
    "barlow condensed": _DISPLAY_CONDENSED_MAP,
    "barlow_condensed": _DISPLAY_CONDENSED_MAP,
    "display_serif": _DISPLAY_SERIF_MAP,
    "playfair display": _DISPLAY_SERIF_MAP,
    "playfair_display": _DISPLAY_SERIF_MAP,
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
    _custom_fonts: ClassVar[dict[tuple[str, FontStyle], Path]] = {}
    _cmap_cache: ClassVar[dict[str, frozenset[int]]] = {}
    _css_font_face_cache: ClassVar[dict[tuple[tuple[str, str, str], ...], str]] = {}

    @classmethod
    def register_font(
        cls,
        family: str,
        path: str | Path,
        style: FontStyle | str = FontStyle.REGULAR,
    ) -> Path:
        """Register a custom ``.ttf`` or ``.otf`` font file for Pillow and ReportLab.

        Parameters
        ----------
        family : str
            Logical family name to register (case-insensitive).
        path : str or Path
            Filesystem path to an existing ``.ttf`` or ``.otf`` font file.
        style : FontStyle or str, default=FontStyle.REGULAR
            Font weight/posture variant.

        Returns
        -------
        Path
            Resolved path to the registered font binary.
        """
        font_path = Path(path).resolve()
        if font_path.suffix.lower() not in {".ttf", ".otf"} or not font_path.is_file():
            raise ValueError(f"Font path must be an existing .ttf or .otf file, got {path!r}.")
        font_style = FontStyle(style)
        key = (family.strip().lower(), font_style)
        cls._custom_fonts[key] = font_path
        cls._pil_cache.clear()
        cls._cmap_cache.pop(str(font_path), None)
        cls._css_font_face_cache.clear()
        return font_path

    @classmethod
    def register_font_dir(cls, directory: str | Path) -> list[str]:
        """Scan ``directory`` for ``.ttf``/``.otf`` files and register them by family name.

        Parameters
        ----------
        directory : str or Path
            Directory containing TrueType or OpenType font files.

        Returns
        -------
        list[str]
            Sorted list of registered font family names.
        """
        root = Path(directory)
        if not root.is_dir():
            raise ValueError(f"Font directory does not exist: {directory!r}.")
        registered: set[str] = set()
        for font_file in sorted(root.rglob("*")):
            if font_file.suffix.lower() not in {".ttf", ".otf"} or not font_file.is_file():
                continue
            stem = font_file.stem
            low = stem.lower()
            if "bolditalic" in low or "bold_italic" in low or low.endswith("bi"):
                style = FontStyle.BOLD_ITALIC
            elif "bold" in low or low.endswith("bd"):
                style = FontStyle.BOLD
            elif "italic" in low or low.endswith("it"):
                style = FontStyle.ITALIC
            else:
                style = FontStyle.REGULAR
            family = low.replace("-bolditalic", "").replace("-bold", "").replace("-italic", "")
            family = family.replace("_bold", "").replace("_italic", "").strip("-_ ") or low
            cls.register_font(family, font_file, style=style)
            registered.add(family)
        return sorted(registered)

    @classmethod
    def _discover_system_font(cls, family: str) -> Path | None:
        """Deterministically scan standard OS font directories for a matching ``.ttf``/``.otf``."""
        target = family.strip().lower().replace(" ", "")
        for base in _SYSTEM_FONT_DIRS:
            if not base.is_dir():
                continue
            try:
                for entry in sorted(base.iterdir()):
                    if (
                        entry.is_file()
                        and entry.suffix.lower() in {".ttf", ".otf"}
                        and entry.stem.lower().replace(" ", "") == target
                    ):
                        return entry.resolve()
            except OSError:
                continue
        return None

    @classmethod
    def _load_font_codepoints(cls, font_path: Path) -> frozenset[int]:
        """Extract supported Unicode codepoints from a TrueType/OpenType ``cmap`` table."""
        cache_key = str(font_path)
        cached = cls._cmap_cache.get(cache_key)
        if cached is not None:
            return cached
        codepoints: set[int] = set()
        try:
            _, file_obj = TTFOpenFile(str(font_path))
            try:
                from reportlab.pdfbase.ttfonts import TTFontFile

                ttf = TTFontFile(file_obj, validate=0)
                codepoints.update(int(cp) for cp in ttf.charToGlyph)
            finally:
                file_obj.close()
        except Exception:  # noqa: BLE001
            # Fallback to basic ASCII printable range if OTF CFF table isn't parsed by TTFontFile.
            codepoints.update(range(32, 127))
        result = frozenset(codepoints)
        cls._cmap_cache[cache_key] = result
        return result

    @classmethod
    def resolve_symbol_fallback_path(cls) -> Path | None:
        """Return the bundled ``DejaVuSans.ttf`` symbol fallback font path when present."""
        candidate = _BUNDLED_FONTS_DIR / "DejaVuSans.ttf"
        return candidate if candidate.is_file() else None

    @classmethod
    def check_glyph_coverage(
        cls,
        text: str,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
        *,
        use_fallback: bool = True,
    ) -> list[str]:
        """Return a sorted list of unique non-whitespace characters lacking glyphs in ``family``.

        Parameters
        ----------
        text : str
            Input text string to verify.
        family : str, default="sans"
            Logical font family or registered custom font name.
        style : FontStyle or str, default=FontStyle.REGULAR
            Font weight/posture variant.
        use_fallback : bool, default=True
            Include the bundled ``DejaVuSans.ttf`` symbol fallback at the end of the chain.

        Returns
        -------
        list[str]
            Unique unsupported characters (empty list means 100% glyph coverage).
        """
        font_path = cls.resolve_ttf_path(family, style)
        supported = set(cls._load_font_codepoints(font_path))
        if use_fallback:
            fb_path = cls.resolve_symbol_fallback_path()
            if fb_path is not None and fb_path != font_path:
                supported.update(cls._load_font_codepoints(fb_path))
        missing: list[str] = []
        seen: set[str] = set()
        for ch in text:
            if ch.isspace() or ch in seen:
                continue
            if ord(ch) not in supported:
                seen.add(ch)
                missing.append(ch)
        return missing

    @classmethod
    def suggest_ascii_fallbacks(cls, missing: list[str]) -> dict[str, str]:
        """Return a mapping of unsupported Unicode characters to readable ASCII replacements."""
        return {ch: _ASCII_FALLBACK_MAP[ch] for ch in missing if ch in _ASCII_FALLBACK_MAP}

    @classmethod
    def assert_text_glyphs(
        cls,
        text: str,
        *,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
        layer_id: str = "<text>",
    ) -> None:
        """Raise ``UnsupportedGlyphError`` (``OS-E005``) if ``text`` has missing glyphs.

        Parameters
        ----------
        text : str
            UTF-8 string to validate against the active font's ``cmap`` table.
        family : str, default="sans"
            Logical font family or registered custom font name.
        style : FontStyle or str, default=FontStyle.REGULAR
            Font weight/posture variant.
        layer_id : str, default="<text>"
            Identifier of the layer for compiler-style diagnostics.

        Raises
        ------
        UnsupportedGlyphError
            Raised (``OS-E005``) with missing characters, ASCII fallback hints, and remediation.
        """
        missing = cls.check_glyph_coverage(text, family=family, style=style)
        if not missing:
            return
        fallbacks = cls.suggest_ascii_fallbacks(missing)
        if fallbacks:
            repl_str = ", ".join(f"{ch!r} -> {asc!r}" for ch, asc in fallbacks.items())
            remediation = (
                f"Replace unsupported glyph(s) with ASCII fallbacks ({repl_str}) or "
                f"register a Unicode font via FontRegistry.register_font({family!r}, "
                "'/path/to/unicode.ttf')."
            )
        else:
            remediation = (
                f"Register a Unicode font via FontRegistry.register_font({family!r}, "
                "'/path/to/unicode.ttf') or replace the unsupported characters with ASCII."
            )
        raise UnsupportedGlyphError(
            f"Layer {layer_id!r} contains unsupported glyph(s) {missing!r} "
            f"for font family {family!r}.",
            remediation=remediation,
            details={
                "layer_id": layer_id,
                "font_family": family,
                "missing_chars": missing,
                "ascii_fallbacks": fallbacks,
            },
        )

    @classmethod
    def resolve_ttf_path(
        cls,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
    ) -> Path:
        """Resolve a logical font family and style to an existing ``.ttf``/``.otf`` file path."""
        font_style = FontStyle(style)
        key = family.strip().lower()
        if (key, font_style) in cls._custom_fonts:
            return cls._custom_fonts[(key, font_style)]
        if (key, FontStyle.REGULAR) in cls._custom_fonts:
            return cls._custom_fonts[(key, FontStyle.REGULAR)]
        if key in _FAMILY_CANDIDATES:
            for name in _FAMILY_CANDIDATES[key][font_style]:
                for base_dir in (_BUNDLED_FONTS_DIR, _FONTS_DIR):
                    candidate = base_dir / name
                    if candidate.is_file():
                        return candidate
            raise ValueError(f"No bundled TrueType file found for {family!r}/{font_style.value}.")
        path = Path(family)
        if path.suffix.lower() in {".ttf", ".otf"} and path.is_file():
            return path.resolve()
        sys_font = cls._discover_system_font(family)
        if sys_font is not None:
            return sys_font
        valid = ", ".join(sorted(_FAMILY_CANDIDATES))
        raise ValueError(
            f"Unknown font family {family!r}; use one of {valid}, register_font(), "
            "or an existing .ttf/.otf path."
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
        font_key = (
            f"OS-{path.stem}"
            if path.parent in {_BUNDLED_FONTS_DIR, _FONTS_DIR}
            else f"OS-{path.resolve()}"
        )
        if font_key not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_key, str(path)))
        return font_key

    @classmethod
    def css_font_face_rules(cls) -> str:
        """Generate ``@font-face`` CSS rules pointing to all bundled triad ``.ttf`` fonts.

        Returns
        -------
        str
            CSS stylesheet declaring ``Inter``, ``Source Serif 4``, ``JetBrains Mono``,
            and ``DejaVu Sans`` using local ``file://`` URIs for offline ``HtmlBlock`` rendering.
        """
        cache_sig = tuple(
            (fam, st.value, str(p)) for (fam, st), p in sorted(cls._custom_fonts.items())
        )
        cached_css = cls._css_font_face_cache.get(cache_sig)
        if cached_css is not None:
            return cached_css
        entries: list[tuple[str, str, int, str]] = [
            ("Inter", "Inter-Regular.ttf", 400, "normal"),
            ("Inter", "Inter-Medium.ttf", 500, "normal"),
            ("Inter", "Inter-SemiBold.ttf", 600, "normal"),
            ("Inter", "Inter-Bold.ttf", 700, "normal"),
            ("Source Serif 4", "SourceSerif4-Regular.ttf", 400, "normal"),
            ("Source Serif 4", "SourceSerif4-Italic.ttf", 400, "italic"),
            ("Source Serif 4", "SourceSerif4-SemiBold.ttf", 600, "normal"),
            ("Source Serif 4", "SourceSerif4-Bold.ttf", 700, "normal"),
            ("JetBrains Mono", "JetBrainsMono-Regular.ttf", 400, "normal"),
            ("JetBrains Mono", "JetBrainsMono-Medium.ttf", 500, "normal"),
            ("JetBrains Mono", "JetBrainsMono-Bold.ttf", 700, "normal"),
            ("Space Grotesk", "SpaceGrotesk-Bold.ttf", 500, "normal"),
            ("Space Grotesk", "SpaceGrotesk-Bold.ttf", 700, "normal"),
            ("Barlow Condensed", "BarlowCondensed-SemiBold.ttf", 600, "normal"),
            ("Barlow Condensed", "BarlowCondensed-Bold.ttf", 700, "normal"),
            ("Playfair Display", "PlayfairDisplay-Bold.ttf", 700, "normal"),
            ("Playfair Display", "PlayfairDisplay-BoldItalic.ttf", 700, "italic"),
            ("DejaVu Sans", "DejaVuSans.ttf", 400, "normal"),
        ]
        blocks: list[str] = []
        for css_family, filename, weight, fstyle in entries:
            fpath = _BUNDLED_FONTS_DIR / filename
            if not fpath.is_file():
                continue
            uri = fpath.resolve().as_uri()
            blocks.append(
                "@font-face {\n"
                f"  font-family: '{css_family}';\n"
                f"  src: url('{uri}') format('truetype');\n"
                f"  font-weight: {weight};\n"
                f"  font-style: {fstyle};\n"
                "  font-display: block;\n"
                "}"
            )
        style_to_css: dict[FontStyle, tuple[int, str]] = {
            FontStyle.REGULAR: (400, "normal"),
            FontStyle.BOLD: (700, "normal"),
            FontStyle.ITALIC: (400, "italic"),
            FontStyle.BOLD_ITALIC: (700, "italic"),
        }
        allowed_css_roots = (
            _BUNDLED_FONTS_DIR.resolve(),
            (Path.home() / ".openstudio" / "packs").resolve(),
            (Path.cwd() / "workspace").resolve(),
        )
        for (family_name, font_style), custom_path in sorted(cls._custom_fonts.items()):
            if not custom_path.is_file():
                continue
            resolved_custom = custom_path.resolve()
            if not any(
                resolved_custom == root or root in resolved_custom.parents
                for root in allowed_css_roots
            ):
                continue
            weight, fstyle = style_to_css.get(font_style, (400, "normal"))
            fmt = "opentype" if custom_path.suffix.lower() == ".otf" else "truetype"
            uri = resolved_custom.as_uri()
            blocks.append(
                "@font-face {\n"
                f"  font-family: '{family_name}';\n"
                f"  src: url('{uri}') format('{fmt}');\n"
                f"  font-weight: {weight};\n"
                f"  font-style: {fstyle};\n"
                "  font-display: block;\n"
                "}"
            )
        result_css = "\n".join(blocks)
        cls._css_font_face_cache[cache_sig] = result_css
        return result_css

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
    def measure_pil_text_width(
        cls,
        text: str,
        *,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
        font_size: float = 12.0,
    ) -> float:
        """Measure rendered Pillow glyph advance width (never smaller than ReportLab width)."""
        rl_width, _ = cls.measure_text(text, family=family, style=style, font_size=font_size)
        if not text:
            return rl_width
        pil_font = cls.get_pil_font(family=family, style=style, font_size=font_size)
        pil_advance = float(pil_font.getlength(text))
        pil_bbox = pil_font.getbbox(text)
        pil_right = float(max(0, pil_bbox[2]))
        return max(rl_width, pil_advance, pil_right)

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
        nominal_h = len(lines) * font_size * line_height
        # Ensure wrapped pixel height never underestimates rendered Pillow glyph descenders.
        if lines:
            pil_font = cls.get_pil_font(family=family, style=style, font_size=font_size)
            last_bbox = pil_font.getbbox(lines[-1] or "Ag")
            last_h = float(max(last_bbox[3], font_size))
            rendered_h = (len(lines) - 1) * font_size * line_height + last_h
            total_h = max(nominal_h, rendered_h)
        else:
            total_h = nominal_h
        return (lines, measured, total_h)


__all__ = ["FontRegistry", "FontStyle"]
