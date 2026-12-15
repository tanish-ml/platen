"""Pluggable ``HtmlBlock`` with offline Tailwind-Lite CSS, DOM auditor, and ``RenderCache``."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from PIL import Image

from platen.canvas.backend import BackendKind, resolve_backend
from platen.canvas.browser_pool import GLOBAL_BROWSER_POOL, BrowserPool
from platen.canvas.effects import parse_hex_color
from platen.canvas.renderer import _contrast_ratio
from platen.core.cache import GLOBAL_RENDER_CACHE, RenderCache, compute_content_key
from platen.core.errors import ContrastError, SpatialBoundsError
from platen.core.fonts import FontRegistry
from platen.styles.core import Style

TAILWIND_LITE_CSS: str = """
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  background: transparent !important;
  margin: 0;
  padding: 0;
  width: 100%;
  height: 100%;
  color: var(--os-text-primary, #F8FAFC);
  font-family: var(--os-font-body, 'Inter', sans-serif);
  font-size: var(--os-base-size, 18px);
  overflow: hidden;
  -webkit-font-smoothing: antialiased;
}
.w-full { width: 100%; }
.h-full { height: 100%; }
.relative { position: relative; }
.absolute { position: absolute; }
.overflow-hidden { overflow: hidden; }
.flex { display: flex; }
.flex-col { flex-direction: column; }
.items-center { align-items: center; }
.items-start { align-items: flex-start; }
.justify-center { justify-content: center; }
.justify-between { justify-content: space-between; }
.grid { display: grid; }
.grid-cols-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.grid-cols-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.gap-2 { gap: 8px; }
.gap-3 { gap: 12px; }
.gap-4 { gap: 16px; }
.gap-5 { gap: 20px; }
.gap-6 { gap: 24px; }
.gap-8 { gap: 32px; }
.p-2 { padding: 8px; }
.p-3 { padding: 12px; }
.p-4 { padding: 16px; }
.p-5 { padding: 20px; }
.p-6 { padding: 24px; }
.p-8 { padding: 32px; }
.px-3 { padding-left: 12px; padding-right: 12px; }
.px-4 { padding-left: 16px; padding-right: 16px; }
.px-6 { padding-left: 24px; padding-right: 24px; }
.py-2 { padding-top: 8px; padding-bottom: 8px; }
.py-3 { padding-top: 12px; padding-bottom: 12px; }
.py-4 { padding-top: 16px; padding-bottom: 16px; }
.mb-1 { margin-bottom: 4px; }
.mb-2 { margin-bottom: 8px; }
.mb-3 { margin-bottom: 12px; }
.mb-4 { margin-bottom: 16px; }
.mt-1 { margin-top: 4px; }
.mt-2 { margin-top: 8px; }
.mt-3 { margin-top: 12px; }
.bg-primary { background: var(--os-bg-primary, #0B1120); }
.bg-elevated { background: var(--os-bg-elevated, #111C33); }
.bg-surface { background: var(--os-surface, #1E293B); }
.text-primary { color: var(--os-text-primary, #F8FAFC); }
.text-secondary { color: var(--os-text-secondary, #CBD5E1); }
.text-accent { color: var(--os-accent-bright, #38BDF8); }
.text-xs { font-size: 12px; line-height: 1.4; }
.text-sm { font-size: 14px; line-height: 1.45; }
.text-base { font-size: 16px; line-height: 1.5; }
.text-lg { font-size: 20px; line-height: 1.35; }
.text-xl { font-size: 24px; line-height: 1.25; }
.text-2xl { font-size: 30px; line-height: 1.2; }
.font-heading { font-family: var(--os-font-heading, 'Inter', sans-serif); font-weight: 700; }
.font-body { font-family: var(--os-font-body, 'Inter', sans-serif); }
.font-mono { font-family: var(--os-font-mono, 'JetBrains Mono', monospace); }
.font-semibold { font-weight: 600; }
.font-bold { font-weight: 700; }
.uppercase { text-transform: uppercase; }
.tracking-wider { letter-spacing: 0.06em; }
.tracking-widest { letter-spacing: 0.12em; }
.leading-tight { line-height: 1.2; }
.leading-snug { line-height: 1.35; }
.leading-relaxed { line-height: 1.55; }
.rounded { border-radius: 6px; }
.rounded-lg { border-radius: 12px; }
.rounded-xl { border-radius: 16px; }
.rounded-2xl { border-radius: 22px; }
.rounded-card { border-radius: var(--os-radius, 16px); }
.rounded-pill { border-radius: 9999px; }
.rounded-full { border-radius: 9999px; }
.border { border: 1px solid var(--os-border-subtle, #334155); }
.border-subtle { border: var(--os-border-width, 1.5px) solid var(--os-border-subtle, #334155); }
.shadow-card { box-shadow: var(--os-shadow-card, 0 10px 24px rgba(0, 0, 0, 0.3)); }
h1, h2, .font-heading { text-wrap: balance; }
.display-tight { letter-spacing: -0.025em; }
.tabular-nums, table, td, th, .os-kpi-value { font-variant-numeric: tabular-nums; }
""".strip()


def _measure_max_run_width(tree: dict[str, Any]) -> float:
    """Return the widest horizontal extent across all shaped ``runs`` in a Takumi tree."""
    max_w = 0.0
    for run in tree.get("runs", []):
        max_w = max(max_w, float(run.get("x", 0.0)) + float(run.get("width", 0.0)))
    for child in tree.get("children", []):
        max_w = max(max_w, _measure_max_run_width(child))
    return max_w


def apply_fit_text(markup: str, *, container_width: int, family: str = "sans") -> str:
    """Auto-size ``data-pl-fit="true"`` or ``.fit-text`` headings to fill ``container_width``.

    Uses deterministic binary search powered by ``takumi::measure()`` (~5-6 layout passes)
    when ``platen._takumi`` is available, falling back to Pillow font metrics otherwise.
    """
    import re

    from platen.canvas.backend import get_takumi_engine, takumi_available
    from platen.core.fonts import FontStyle

    use_takumi = takumi_available()
    eng = get_takumi_engine() if use_takumi else None
    family_css_map = {
        "sans": "'Inter', sans-serif",
        "serif": "'Playfair Display', serif",
        "mono": "'JetBrains Mono', monospace",
        "display_geo": "'Space Grotesk', sans-serif",
        "display_condensed": "'Barlow Condensed', sans-serif",
        "display_serif": "'Playfair Display', serif",
    }
    font_css = family_css_map.get(family.strip().lower(), f"'{family}', sans-serif")

    fit_re = re.compile(
        r"<(h[1-6]|div|p|span)\b([^>]*(?:data-(?:pl|os)-fit\s*=\s*['\"]true['\"]|fit-text)[^>]*)>(.*?)</\1>",
        flags=re.IGNORECASE | re.DOTALL,
    )

    def _fit_match(m: re.Match[str]) -> str:
        tag, attrs, inner = m.group(1), m.group(2), m.group(3)
        plain = re.sub(r"<[^>]+>", "", inner).strip()
        if not plain:
            return m.group(0)
        min_m = re.search(
            r"""data-(?:pl|os)-fit-min\s*=\s*['"](\d+)['"]""", attrs, flags=re.IGNORECASE
        )
        max_m = re.search(
            r"""data-(?:pl|os)-fit-max\s*=\s*['"](\d+)['"]""", attrs, flags=re.IGNORECASE
        )
        lo = int(min_m.group(1)) if min_m else 18
        hi = int(max_m.group(1)) if max_m else 96
        target_w = max(80.0, float(container_width) - 96.0)
        best = lo
        while lo <= hi:
            mid = (lo + hi) // 2
            if eng is not None:
                probe_html = (
                    "<!DOCTYPE html><html><head><style>"
                    f"body{{margin:0;padding:0;font-family:{font_css};}}"
                    "</style></head><body>"
                    f'<div style="width:{int(target_w * 4)}px;white-space:nowrap;'
                    f'font-size:{mid}px;font-weight:700;line-height:1.0;">'
                    f"{plain}</div></body></html>"
                )
                measured = eng.measure_html(probe_html, max(800, int(target_w * 4)), 400)
                w_px = _measure_max_run_width(measured["tree"])
            else:
                w_px = FontRegistry.measure_pil_text_width(
                    plain, family=family, style=FontStyle.BOLD, font_size=float(mid)
                )
            if w_px <= target_w:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        tracking = "-0.025em" if best >= 48 else "-0.01em"
        fit_css = f"font-size:{best}px;letter-spacing:{tracking};text-wrap:balance;"
        if re.search(r"""\bstyle\s*=\s*['"]""", attrs, flags=re.IGNORECASE):
            new_attrs = re.sub(
                r"""(\bstyle\s*=\s*['"])([^'"]*)(['"])""",
                rf"\1\2;{fit_css}\3",
                attrs,
                count=1,
                flags=re.IGNORECASE,
            )
        else:
            new_attrs = f'{attrs} style="{fit_css}"'
        return f"<{tag}{new_attrs}>{inner}</{tag}>"

    return fit_re.sub(_fit_match, markup)


def audit_dom_nodes(
    dom_nodes: list[dict[str, Any]],
    *,
    width: int,
    height: int,
    min_contrast: float = 4.5,
) -> None:
    """Bridge extracted DOM rects & computed colors into ``PL-E001`` and ``PL-E003``."""
    for node in dom_nodes:
        rect = node.get("rect", {})
        x = float(rect.get("x", 0.0))
        y = float(rect.get("y", 0.0))
        w = float(rect.get("width", 0.0))
        h = float(rect.get("height", 0.0))
        if x < -1.0 or y < -1.0 or (x + w) > width + 2.0 or (y + h) > height + 2.0:
            raise SpatialBoundsError(
                f"HtmlBlock DOM node {node.get('id')!r} overflows block bounds "
                f"({width}x{height}px): rect=({x:.1f}, {y:.1f}, {w:.1f}, {h:.1f}).",
                remediation="Increase HtmlBlock width/height or shorten text inside the markup.",
                details={"node_id": node.get("id"), "rect": rect, "width": width, "height": height},
            )
        fg = node.get("color")
        bg = node.get("background")
        if isinstance(fg, str) and isinstance(bg, str):
            fr, fg_c, fb, _ = parse_hex_color(fg)
            br, bg_c, bb, _ = parse_hex_color(bg)
            ratio = _contrast_ratio(
                (float(fr), float(fg_c), float(fb)),
                (float(br), float(bg_c), float(bb)),
            )
            if ratio < min_contrast:
                raise ContrastError(
                    f"HtmlBlock DOM node {node.get('id')!r} contrast {ratio:.2f}:1 is below "
                    f"{min_contrast:.2f}:1 (fg={fg}, bg={bg}).",
                    remediation="Use Style CSS tokens (.text-primary / .bg-surface) for WCAG AA.",
                    details={"node_id": node.get("id"), "ratio": round(ratio, 2)},
                )


@dataclass(slots=True)
class HtmlBlock:
    """Render sandboxed HTML/CSS + Tailwind-Lite markup into a cached transparent RGBA image.

    Parameters
    ----------
    markup : str
        HTML fragment or document body markup.
    width : int, default=800
        Block width in pixels.
    height : int, default=450
        Block height in pixels.
    style : Style or str or None, default=None
        Optional ``Style`` (or preset name) injecting CSS variables and typography.
    css_vars : dict[str, str] or None, default=None
        Optional per-frame CSS custom properties (``--frame``, ``--progress``, ``--scale``).
    audit_dom : bool, default=True
        Run the DOM-to-Auditor bridge for ``PL-E001`` and ``PL-E003``.
    use_cache : bool, default=True
        Memoize rendered RGBA images in ``GLOBAL_RENDER_CACHE``.
    """

    markup: str
    width: int = 800
    height: int = 450
    style: Style | str | None = None
    css_vars: dict[str, str] = field(default_factory=dict)
    datasets: dict[str, Any] = field(default_factory=dict)
    autofix_css: str = ""
    audit_dom: bool = True
    use_cache: bool = True
    backend: BackendKind = "auto"
    last_render_backend: str = field(default="unrendered", init=False)
    last_render_warnings: list[dict[str, Any]] = field(default_factory=list, init=False)

    def _resolved_style(self) -> Style:
        if isinstance(self.style, Style):
            return self.style
        if isinstance(self.style, str):
            return Style.get(self.style)
        return Style.get("MidnightPro")

    def build_document(self) -> str:
        """Assemble the complete offline HTML document with ``@font-face`` and ``<os-*>`` tags."""
        from platen.canvas.html_tags import expand_os_tags

        st = self._resolved_style()
        expanded_markup = expand_os_tags(
            self.markup,
            style=st,
            width=self.width,
            height=self.height,
            datasets=self.datasets,
        )
        low_exp = expanded_markup.lower()
        if "data-pl-fit" in low_exp or "data-os-fit" in low_exp or "fit-text" in low_exp:
            expanded_markup = apply_fit_text(
                expanded_markup, container_width=self.width, family=st.typography.heading_font
            )
        extra_vars = "\n".join(f"  {k}: {v};" for k, v in sorted(self.css_vars.items()))
        extra_block = f":root {{\n{extra_vars}\n}}\n" if extra_vars else ""
        autofix_tag = (
            f"\n<style data-pl-autofix>\n{self.autofix_css}\n</style>"
            if self.autofix_css.strip()
            else ""
        )
        return (
            "<!DOCTYPE html>\n<html>\n<head>\n<meta charset='utf-8'>\n<style>\n"
            f"{FontRegistry.css_font_face_rules()}\n"
            f"{st.to_css_vars()}\n"
            f"{extra_block}"
            f"{TAILWIND_LITE_CSS}\n"
            f"</style>{autofix_tag}\n</head>\n<body>\n"
            f"{expanded_markup}\n"
            "</body>\n</html>\n"
        )

    def render_image(
        self,
        *,
        pool: BrowserPool | None = None,
        cache: RenderCache | None = GLOBAL_RENDER_CACHE,
        backend: BackendKind | None = None,
    ) -> Image.Image:
        """Render this ``HtmlBlock`` into an RGBA Pillow image with ``RenderCache`` memoization."""
        import time

        from platen.canvas.backend import detect_unsupported_takumi_css
        from platen.compiler.diagnostics import pre_render_audit_html

        t0 = time.perf_counter()
        st = self._resolved_style()
        active_pool = pool if pool is not None else GLOBAL_BROWSER_POOL
        full_html = self.build_document()
        # Always enforce PL-E601 sandbox validation before cache lookup.
        active_pool.policy.validate_html_markup(full_html)
        pre_render_audit_html(
            full_html,
            width=self.width,
            height=self.height,
            workspace_root=active_pool.policy.workspace_root,
            packs_root=active_pool.policy.packs_root,
        )
        resolved = resolve_backend(
            backend if backend is not None else self.backend,
            html=full_html,
            pool=active_pool,
        )
        self.last_render_warnings = []
        if resolved.name == "takumi":
            for prop in detect_unsupported_takumi_css(full_html):
                self.last_render_warnings.append(
                    {
                        "code": "PL-W215",
                        "slug": "UnsupportedTakumiCSS",
                        "property": prop,
                        "message": (
                            f"PL-W215 [UnsupportedTakumiCSS]: CSS/SVG feature {prop!r} is "
                            "not natively accelerated by Takumi; use backend='chromium' if needed."
                        ),
                    }
                )
        unknown_icons = full_html.count("data-pl-unknown-icon=")

        cache_key: str | None = None
        if self.use_cache and cache is not None:
            import hashlib

            cache_key = compute_content_key(
                {
                    "kind": "html_block",
                    "full_html_sha256": hashlib.sha256(full_html.encode("utf-8")).hexdigest(),
                    "style_hash": st.style_hash(),
                    "width": self.width,
                    "height": self.height,
                    "css_vars": self.css_vars,
                    "autofix_css": self.autofix_css,
                    "backend": resolved.name,
                    "prefer_host_browser": active_pool.prefer_host_browser,
                }
            )
            cached = cache.get(cache_key)
            if (
                isinstance(cached, tuple)
                and len(cached) == 2
                and isinstance(cached[0], Image.Image)
            ):
                self.last_render_backend = str(cached[1])
                from platen.core.perf import GLOBAL_TELEMETRY

                GLOBAL_TELEMETRY.record(
                    render_ms=(time.perf_counter() - t0) * 1000.0,
                    cache_hits=1,
                    unknown_icon_warnings=unknown_icons,
                )
                return cached[0].copy()

        img, dom_nodes = resolved.render_rgba(
            full_html,
            width=self.width,
            height=self.height,
            bg_hex=st.palette.bg_primary,
            fg_hex=st.palette.text_primary,
            accent_hex=st.palette.accent_bright,
        )
        self.last_render_backend = (
            "takumi" if resolved.name == "takumi" else active_pool.last_render_backend
        )
        if self.audit_dom:
            audit_dom_nodes(dom_nodes, width=self.width, height=self.height)
        if self.use_cache and cache is not None and cache_key is not None:
            cache.put(cache_key, (img, self.last_render_backend))
        from platen.core.perf import GLOBAL_TELEMETRY

        GLOBAL_TELEMETRY.record(
            render_ms=(time.perf_counter() - t0) * 1000.0,
            cache_misses=1,
            unknown_icon_warnings=unknown_icons,
        )
        return img.copy()


__all__ = ["HtmlBlock", "TAILWIND_LITE_CSS", "audit_dom_nodes"]
