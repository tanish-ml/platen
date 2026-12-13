"""Offline-safe sandboxed ``LatexBlock`` with ``OS-E601`` macro guard and ``RenderCache``."""

from __future__ import annotations

import importlib.util
import io
import re
from dataclasses import dataclass

from PIL import Image, ImageDraw

from openstudio.canvas.effects import parse_hex_color
from openstudio.core.cache import GLOBAL_RENDER_CACHE, RenderCache, compute_content_key
from openstudio.core.errors import SandboxSecurityError
from openstudio.core.fonts import FontRegistry, FontStyle
from openstudio.styles.core import Style

_BLOCKED_TEX_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\\write18\b", r"\write18 shell-escape is blocked inside LatexBlock."),
    (r"\\immediate\s*\\write", r"\immediate\write file writes are blocked inside LatexBlock."),
    (r"\\openin\b|\\openout\b", r"TeX file I/O primitives (\openin/\openout) are blocked."),
    (
        r"\\(?:input|include)\s*\{[^}]*(?:\.\.|/|\\|:)[^}]*\}",
        r"Path-traversal or absolute \input/\include macros are blocked inside LatexBlock.",
    ),
)

_TEX_SYMBOL_MAP: dict[str, str] = {
    r"\alpha": "\u03b1",
    r"\beta": "\u03b2",
    r"\gamma": "\u03b3",
    r"\delta": "\u03b4",
    r"\Delta": "\u0394",
    r"\epsilon": "\u03b5",
    r"\theta": "\u03b8",
    r"\lambda": "\u03bb",
    r"\mu": "\u03bc",
    r"\pi": "\u03c0",
    r"\sigma": "\u03c3",
    r"\Sigma": "\u03a3",
    r"\omega": "\u03c9",
    r"\Omega": "\u03a9",
    r"\infty": "\u221e",
    r"\sum": "\u2211",
    r"\int": "\u222b",
    r"\sqrt": "\u221a",
    r"\to": "\u2192",
    r"\rightarrow": "\u2192",
    r"\leftarrow": "\u2190",
    r"\Rightarrow": "\u21d2",
    r"\pm": "\u00b1",
    r"\times": "\u00d7",
    r"\cdot": "\u00b7",
    r"\leq": "\u2264",
    r"\geq": "\u2265",
    r"\neq": "\u2260",
    r"\approx": "\u2248",
}


def validate_latex_source(tex: str) -> None:
    """Reject dangerous TeX shell-escape and path-traversal macros with ``OS-E601``."""
    for pattern, msg in _BLOCKED_TEX_PATTERNS:
        if re.search(pattern, tex, flags=re.IGNORECASE):
            raise SandboxSecurityError(
                msg,
                remediation="Use pure mathematical LaTeX expressions without shell/file macros.",
                details={"pattern": pattern, "tex_preview": tex[:120]},
            )


def _tex_to_unicode_math(tex: str) -> str:
    """Convert common LaTeX math commands into clean Unicode for pure-Python fallback."""
    out = tex.strip().strip("$")
    out = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", out)
    for cmd, sym in _TEX_SYMBOL_MAP.items():
        out = out.replace(cmd, sym)
    out = out.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", out).strip()


def _render_mathtext_matplotlib(tex: str, font_size: int, color: str) -> Image.Image | None:
    """Render LaTeX math via ``matplotlib.mathtext`` if the optional extra is installed."""
    if importlib.util.find_spec("matplotlib") is None:
        return None
    try:
        import os

        os.environ.setdefault("MPLBACKEND", "Agg")
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig = plt.figure(figsize=(0.1, 0.1), dpi=144)
        fig.patch.set_alpha(0.0)
        expr = tex if tex.strip().startswith("$") else f"${tex}$"
        fig.text(0.0, 0.0, expr, fontsize=font_size, color=color)
        buf = io.BytesIO()
        fig.savefig(
            buf, format="png", dpi=144, transparent=True, bbox_inches="tight", pad_inches=0.1
        )
        plt.close(fig)
        buf.seek(0)
        with Image.open(buf) as opened:
            return opened.convert("RGBA")
    except Exception:  # noqa: BLE001
        return None


@dataclass(slots=True)
class LatexBlock:
    r"""Render offline-safe LaTeX mathematical expressions to cached transparent RGBA images.

    Parameters
    ----------
    tex : str
        LaTeX mathematical expression (for example ``r"E = mc^2"`` or ``r"\\sum_{i=1}^n x_i"``).
    font_size : int, default=36
        Base typographic size in pixels.
    color : str or None, default=None
        Foreground hex color; inherits ``style.palette.text_primary`` when ``None``.
    style : Style or str or None, default=None
        Optional ``Style`` preset supplying foreground ink and cache hash.
    use_cache : bool, default=True
        Memoize rendered RGBA images in ``GLOBAL_RENDER_CACHE``.
    """

    tex: str
    font_size: int = 36
    color: str | None = None
    style: Style | str | None = None
    use_cache: bool = True

    def _resolved_style(self) -> Style:
        if isinstance(self.style, Style):
            return self.style
        if isinstance(self.style, str):
            return Style.get(self.style)
        return Style.get("MidnightPro")

    def render_image(self, *, cache: RenderCache | None = GLOBAL_RENDER_CACHE) -> Image.Image:
        """Validate ``tex`` against ``OS-E601`` and render to a transparent RGBA Pillow image."""
        validate_latex_source(self.tex)
        st = self._resolved_style()
        fg_color = self.color or st.palette.text_primary

        cache_key: str | None = None
        if self.use_cache and cache is not None:
            cache_key = compute_content_key(
                {
                    "kind": "latex_block",
                    "tex": self.tex,
                    "font_size": self.font_size,
                    "color": fg_color,
                    "style_hash": st.style_hash(),
                }
            )
            cached = cache.get(cache_key)
            if isinstance(cached, Image.Image):
                return cached.copy()

        rendered = _render_mathtext_matplotlib(self.tex, self.font_size, fg_color)
        if rendered is None:
            unicode_math = _tex_to_unicode_math(self.tex)
            font_family = "symbol" if FontRegistry.resolve_symbol_fallback_path() else "serif"
            font = FontRegistry.get_pil_font(font_family, FontStyle.REGULAR, self.font_size)
            tw, th = FontRegistry.measure_text(
                unicode_math,
                family=font_family,
                style=FontStyle.REGULAR,
                font_size=float(self.font_size),
            )
            pad = max(8, self.font_size // 4)
            w = max(16, int(round(tw)) + 2 * pad)
            h = max(16, int(round(th * 1.35)) + 2 * pad)
            rendered = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(rendered)
            draw.text((pad, pad), unicode_math, font=font, fill=parse_hex_color(fg_color))

        if self.use_cache and cache is not None and cache_key is not None:
            cache.put(cache_key, rendered)
        return rendered.copy()


__all__ = ["LatexBlock", "validate_latex_source"]
