"""Offline-safe sandboxed ``LatexBlock`` with ``OS-E601`` macro guard and ``RenderCache``."""

from __future__ import annotations

import importlib.util
import io
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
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
    r"\varepsilon": "\u03b5",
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
    r"\le": "\u2264",
    r"\geq": "\u2265",
    r"\ge": "\u2265",
    r"\neq": "\u2260",
    r"\approx": "\u2248",
    r"\in": "\u2208",
    r"\notin": "\u2209",
    r"\forall": "\u2200",
    r"\exists": "\u2203",
    r"\nabla": "\u2207",
    r"\partial": "\u2202",
    r"\subset": "\u2282",
    r"\subseteq": "\u2286",
    r"\cup": "\u222a",
    r"\cap": "\u2229",
    r"\Vert": "\u2016",
    r"\|": "\u2016",
    r"\qquad": "    ",
    r"\quad": "  ",
    r"\;": " ",
    r"\:": " ",
    r"\,": " ",
}

_BLACKBOARD_MAP: dict[str, str] = {
    "R": "\u211d",
    "Z": "\u2124",
    "N": "\u2115",
    "C": "\u2102",
    "Q": "\u211a",
    "E": "\U0001d53c",
    "P": "\u2119",
    "H": "\u210d",
}

_SUPERSCRIPT_MAP: dict[int, int] = str.maketrans("0123456789+-=()inT", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁱⁿᵀ")
_SUBSCRIPT_MAP: dict[int, int] = str.maketrans(
    "0123456789+-=()aeijkmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑᵢⱼₖₘₙₒₚᵣₛₜᵤᵥₓ"
)


def validate_latex_source(tex: str) -> None:
    """Reject dangerous TeX shell-escape and path-traversal macros with ``OS-E601``."""
    for pattern, msg in _BLOCKED_TEX_PATTERNS:
        if re.search(pattern, tex, flags=re.IGNORECASE):
            raise SandboxSecurityError(
                msg,
                remediation="Use pure mathematical LaTeX expressions without shell/file macros.",
                details={"pattern": pattern, "tex_preview": tex[:120]},
            )


def normalize_mathtext_expr(tex: str) -> str:
    """Pre-normalize LaTeX macros unsupported by ``matplotlib.mathtext`` before parsing."""
    expr = tex.strip().strip("$").strip()
    expr = expr.replace(r"\qquad", r"\;\;\;\;")
    expr = expr.replace(r"\quad", r"\;\;")
    expr = expr.replace(r"\|", r"\Vert ")
    expr = expr.replace(r"\varepsilon", r"\epsilon")
    expr = re.sub(r"\\text\{([^{}]*)\}", r"\\mathrm{\1}", expr)
    expr = re.sub(r"\\operatorname\{([^{}]*)\}", r"\\mathrm{\1}", expr)
    return expr


def _tex_to_unicode_math(tex: str) -> str:
    """Convert LaTeX math into clean Unicode without ever leaking raw backslash commands."""
    out = tex.strip().strip("$")
    out = re.sub(
        r"\\mathbb\{([A-Za-z]+)\}",
        lambda m: "".join(_BLACKBOARD_MAP.get(ch, ch) for ch in m.group(1)),
        out,
    )
    out = re.sub(r"\\sqrt\{([^{}]+)\}", "\u221a(\\1)", out)
    out = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", out)
    out = re.sub(r"\\(?:text|mathrm|mathbf|mathcal|mathfrak|operatorname)\{([^{}]*)\}", r"\1", out)
    for cmd, sym in _TEX_SYMBOL_MAP.items():
        out = out.replace(cmd, sym)
    out = re.sub(r"\^\{([^{}]+)\}", lambda m: m.group(1).translate(_SUPERSCRIPT_MAP), out)
    out = re.sub(r"\^([A-Za-z0-9])", lambda m: m.group(1).translate(_SUPERSCRIPT_MAP), out)
    out = re.sub(r"_\{([^{}]+)\}", lambda m: m.group(1).translate(_SUBSCRIPT_MAP), out)
    out = re.sub(r"_([A-Za-z0-9])", lambda m: m.group(1).translate(_SUBSCRIPT_MAP), out)
    out = out.replace("{", "").replace("}", "")
    # Strip any remaining unmapped TeX command backslashes so raw \foo never appears on canvas.
    out = re.sub(r"\\([A-Za-z]+)", r"\1", out)
    out = out.replace("\\", "")
    return re.sub(r"[ \t]{3,}", "  ", out).strip()


def _tint_pdf_to_rgba(pdf_path: Path, font_size: int, color: str) -> Image.Image:
    """Rasterize a single-page math PDF with ``pypdfium2`` into a tight-cropped tinted RGBA."""
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        page = pdf[0]
        # Base LaTeX standalone math is ~10pt; scale proportionally to requested font_size.
        scale = max(2.2, float(font_size) / 7.5)
        pil_img = page.render(scale=scale).to_pil().convert("RGB")
    finally:
        pdf.close()

    arr = np.array(pil_img, dtype=np.float32)
    # Luminance of white-paper black-ink render -> alpha mask.
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    alpha = np.clip(np.round(255.0 - gray), 0, 255).astype(np.uint8)

    r, g, b, a = parse_hex_color(color)
    out = np.zeros((arr.shape[0], arr.shape[1], 4), dtype=np.uint8)
    out[:, :, 0] = r
    out[:, :, 1] = g
    out[:, :, 2] = b
    out[:, :, 3] = np.clip(np.round(alpha.astype(np.float32) * (a / 255.0)), 0, 255).astype(
        np.uint8
    )

    rgba_img = Image.fromarray(out, mode="RGBA")
    bbox = rgba_img.getbbox()
    if bbox is None:
        return rgba_img
    pad = max(6, font_size // 5)
    x0 = max(0, bbox[0] - pad)
    y0 = max(0, bbox[1] - pad)
    x1 = min(rgba_img.width, bbox[2] + pad)
    y1 = min(rgba_img.height, bbox[3] + pad)
    return rgba_img.crop((x0, y0, x1, y1))


def _render_tex_engine_pdf(
    tex: str,
    font_size: int,
    color: str,
) -> tuple[Image.Image, str] | None:
    """Compile LaTeX math via ``tectonic --only-cached`` or host ``xelatex``/``pdflatex``."""
    expr = tex.strip().strip("$").strip()
    if not expr:
        return None

    engine_name: str | None = None
    engine_bin: str | None = None
    for candidate in ("tectonic", "xelatex", "pdflatex"):
        found = shutil.which(candidate)
        if found:
            engine_name = candidate
            engine_bin = found
            break
    if engine_name is None or engine_bin is None:
        return None

    document = (
        "\\documentclass[border=4pt]{standalone}\n"
        "\\usepackage{amsmath,amssymb}\n"
        "\\begin{document}\n"
        f"$\\displaystyle {expr}$\n"
        "\\end{document}\n"
    )
    try:
        with tempfile.TemporaryDirectory(prefix="os_tex_") as tmpdir:
            tex_path = Path(tmpdir) / "eq.tex"
            pdf_path = Path(tmpdir) / "eq.pdf"
            tex_path.write_text(document, encoding="utf-8")
            if engine_name == "tectonic":
                cmd = [engine_bin, "--only-cached", "--outdir", tmpdir, str(tex_path)]
            else:
                cmd = [
                    engine_bin,
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    "-no-shell-escape",
                    f"-output-directory={tmpdir}",
                    str(tex_path),
                ]
            proc = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=12.0,
                check=False,
            )
            if proc.returncode == 0 and pdf_path.is_file():
                return _tint_pdf_to_rgba(pdf_path, font_size, color), engine_name
    except Exception:  # noqa: BLE001
        return None
    return None


def _render_mathtext_matplotlib(tex: str, font_size: int, color: str) -> Image.Image | None:
    """Render LaTeX math via ``matplotlib.mathtext`` with macro pre-normalization."""
    if importlib.util.find_spec("matplotlib") is None:
        return None
    try:
        os.environ.setdefault("MPLBACKEND", "Agg")
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        normalized = normalize_mathtext_expr(tex)
        fig = plt.figure(figsize=(0.1, 0.1), dpi=144)
        fig.patch.set_alpha(0.0)
        fig.text(0.0, 0.0, f"${normalized}$", fontsize=font_size, color=color)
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
    last_render_backend: str = field(default="unrendered", init=False)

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
                    "kind": "latex_block_v2",
                    "tex": self.tex,
                    "font_size": self.font_size,
                    "color": fg_color,
                    "style_hash": st.style_hash(),
                }
            )
            cached = cache.get(cache_key)
            if (
                isinstance(cached, tuple)
                and len(cached) == 2
                and isinstance(cached[0], Image.Image)
            ):
                self.last_render_backend = str(cached[1])
                return cached[0].copy()

        rendered: Image.Image | None = None
        backend = "unicode_fallback"

        tex_result = _render_tex_engine_pdf(self.tex, self.font_size, fg_color)
        if tex_result is not None:
            rendered, backend = tex_result

        if rendered is None:
            rendered = _render_mathtext_matplotlib(self.tex, self.font_size, fg_color)
            if rendered is not None:
                backend = "mathtext"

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

        self.last_render_backend = backend
        if self.use_cache and cache is not None and cache_key is not None:
            cache.put(cache_key, (rendered, backend))
        return rendered.copy()


__all__ = ["LatexBlock", "normalize_mathtext_expr", "validate_latex_source"]
