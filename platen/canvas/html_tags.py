"""Pluggable ``<os-*>`` HTML-Native Bridge and ``TagRenderer`` Protocol for ``HtmlBlock``.

Enables agents to author native Flexbox/CSS Grid layouts while invoking OpenStudio's
procedural geometry, vector booleans, surface shaders, style-locked charts, LaTeX math,
and tonal-graded images inline before Chromium rasterization.
"""

from __future__ import annotations

import base64
import html as html_lib
import io
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import numpy as np
from PIL import Image, ImageDraw

from platen.canvas.creative import SurfaceShader, render_surface_shader
from platen.canvas.effects import parse_hex_color
from platen.canvas.latex_block import LatexBlock
from platen.canvas.vector import VectorPath
from platen.core.cache import GLOBAL_RENDER_CACHE, RenderCache, compute_content_key
from platen.core.errors import SandboxSecurityError
from platen.core.geometry import Rect
from platen.packs.icons import icon as render_icon_svg
from platen.styles.core import Style
from platen.styles.synthesizer import harmonize_image

_PL_TAG_RE = re.compile(
    r"""<(pl|os)-([a-z][a-z0-9_-]*)\b([^>]*?)(?:/>|>(.*?)</\1-\2>)""",
    flags=re.IGNORECASE | re.DOTALL,
)
_ATTR_RE = re.compile(
    r"""([a-zA-Z_][a-zA-Z0-9_-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')""",
    flags=re.DOTALL,
)


@dataclass(frozen=True, slots=True)
class TagRenderContext:
    """Contextual metadata passed into every ``TagRenderer.render(...)`` call."""

    style: Style
    width: int = 800
    height: int = 450
    workspace_root: Path = field(default_factory=lambda: (Path.cwd() / "workspace").resolve())
    packs_root: Path = field(
        default_factory=lambda: (
            (Path.home() / ".platen" / "packs").resolve()
            if (Path.home() / ".platen" / "packs").exists()
            else (Path.home() / ".openstudio" / "packs").resolve()
        )
    )
    datasets: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class TagRenderResult:
    """Structured output from a ``TagRenderer`` (inline SVG or transparent PNG data URI)."""

    html: str
    width: int | None = None
    height: int | None = None
    kind: str = "svg"
    metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class TagRenderer(Protocol):
    """Pluggable protocol implemented by every ``<os-*>`` custom HTML tag renderer."""

    def render(
        self,
        attrs: Mapping[str, str],
        inner_html: str,
        style: Style,
        context: TagRenderContext,
    ) -> TagRenderResult:
        """Compile an ``<os-*>`` tag into inline HTML/SVG or a base64 PNG ``<img>``."""
        ...


def _img_to_data_uri(img: Image.Image) -> str:
    """Encode an RGBA Pillow image into a deterministic PNG ``data:`` URI."""
    buf = io.BytesIO()
    img.convert("RGBA").save(buf, format="PNG", optimize=False)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _parse_attrs(raw_attrs: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in _ATTR_RE.finditer(raw_attrs):
        key = m.group(1).strip().lower()
        val = m.group(2) if m.group(2) is not None else (m.group(3) or "")
        out[key] = html_lib.unescape(val)
    return out


def _as_int(
    attrs: Mapping[str, str], key: str, default: int, *, lo: int = 1, hi: int = 4096
) -> int:
    try:
        return max(lo, min(hi, int(float(attrs.get(key, default)))))
    except (TypeError, ValueError):
        return default


def _as_float(
    attrs: Mapping[str, str],
    key: str,
    default: float,
    *,
    lo: float = -1e6,
    hi: float = 1e6,
) -> float:
    try:
        return max(lo, min(hi, float(attrs.get(key, default))))
    except (TypeError, ValueError):
        return default


def _as_bool(attrs: Mapping[str, str], key: str, default: bool = False) -> bool:
    raw = attrs.get(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# ---------------------------------------------------------------------------
# Built-in TagRenderers (all 7 V3.0-alpha tags)
# ---------------------------------------------------------------------------


class _IconTagRenderer:
    """Render ``<pl-icon name="..." size="..." color="..." />`` as harmonized inline SVG."""

    def render(
        self,
        attrs: Mapping[str, str],
        inner_html: str,
        style: Style,
        context: TagRenderContext,
    ) -> TagRenderResult:
        del inner_html, context
        name = attrs.get("name", "sparkles")
        size = _as_int(attrs, "size", 24, lo=8, hi=512)
        stroke_width = _as_float(attrs, "stroke-width", 2.0, lo=0.5, hi=12.0)
        color = attrs.get("color") or None
        css_class = attrs.get("class", "")
        from platen.packs.icons import is_known_icon, suggest_icons

        unknown = not is_known_icon(name)
        suggestions = suggest_icons(name, n=3) if unknown else []
        svg = render_icon_svg(
            name,
            color=color,
            size=size,
            stroke_width=stroke_width,
            style=style,
            css_class=css_class,
        )
        meta: dict[str, Any] = {"name": name}
        if unknown:
            safe_name = html_lib.escape(name.strip())
            safe_sugg = html_lib.escape(",".join(suggestions))
            svg = svg.replace(
                "<svg ",
                f'<svg data-pl-unknown-icon="{safe_name}" data-pl-icon-suggestions="{safe_sugg}" ',
                1,
            )
            meta["warning"] = {
                "code": "PL-W206",
                "slug": "UnknownIcon",
                "requested": name,
                "suggestions": suggestions,
                "message": (
                    f"PL-W206 [UnknownIcon]: unknown icon {name!r}; "
                    f"did you mean {', '.join(repr(s) for s in suggestions)}?"
                ),
            }
        return TagRenderResult(html=svg, width=size, height=size, kind="svg", metadata=meta)


class _MotifTagRenderer:
    """Render ``<pl-motif kind="voronoi|lsystem|contour|orbital|halftone" ... />``."""

    def render(
        self,
        attrs: Mapping[str, str],
        inner_html: str,
        style: Style,
        context: TagRenderContext,
    ) -> TagRenderResult:
        del inner_html
        kind = attrs.get("kind", "orbital").strip().lower()
        w = _as_int(attrs, "width", min(context.width, 480), lo=32, hi=2400)
        h = _as_int(attrs, "height", min(context.height, 480), lo=32, hi=2400)
        seed = _as_int(attrs, "seed", 42, lo=0, hi=999999)
        opacity = _as_float(attrs, "opacity", 0.35, lo=0.0, hi=1.0)
        blend = attrs.get("blend", "normal").strip().lower()
        color = attrs.get("color") or style.palette.accent_bright
        css_class = attrs.get("class", "")
        extra_style = attrs.get("style", "")
        explicit_role = attrs.get("role", "").strip().lower()
        if explicit_role in {"backdrop", "foreground", "frame"}:
            motif_role = explicit_role
        elif (
            kind in {"registration_marks", "crop_brackets"}
            and w >= context.width * 0.85
            and h >= context.height * 0.85
        ):
            motif_role = "frame"
        elif opacity <= 0.30 or blend in {"multiply", "screen", "overlay", "soft-light"}:
            motif_role = "backdrop"
        else:
            motif_role = "foreground"
        data_os_id = attrs.get("data-pl-id", "")
        id_attr = f' data-pl-id="{html_lib.escape(data_os_id)}"' if data_os_id else ""
        role_attrs = (
            f' data-pl-motif-role="{motif_role}" data-pl-motif-kind="{html_lib.escape(kind)}"'
            f"{id_attr}"
        )

        if kind == "orbital":
            svg = self._render_orbital_svg(w, h, color, style.palette.border_subtle, seed)
            wrap = (
                f'<div class="os-motif {html_lib.escape(css_class)}"{role_attrs} '
                f'style="display:inline-block;width:{w}px;height:{h}px;'
                f"opacity:{opacity:.3f};mix-blend-mode:{html_lib.escape(blend)};"
                f'{extra_style}">{svg}</div>'
            )
            return TagRenderResult(
                html=wrap,
                width=w,
                height=h,
                kind="svg",
                metadata={"kind": kind, "role": motif_role},
            )

        from platen.motifs.library import render_parametric_motif

        parametric_svg = render_parametric_motif(
            kind, width=w, height=h, style=style, color=color, seed=seed
        )
        if parametric_svg is not None:
            wrap = (
                f'<div class="os-motif {html_lib.escape(css_class)}"{role_attrs} '
                f'style="display:inline-block;width:{w}px;height:{h}px;'
                f"opacity:{opacity:.3f};mix-blend-mode:{html_lib.escape(blend)};"
                f'{extra_style}">{parametric_svg}</div>'
            )
            return TagRenderResult(
                html=wrap,
                width=w,
                height=h,
                kind="svg",
                metadata={"kind": kind, "role": motif_role},
            )

        from platen.canvas.project import Canvas

        canvas = Canvas(w, h, background="#00000000", id=f"motif_{kind}")
        with canvas.transaction(f"motif_{kind}", validate_bounds=False):
            if kind == "voronoi":
                pal = [
                    style.palette.surface,
                    style.palette.bg_elevated,
                    style.palette.border_subtle,
                    style.palette.accent,
                ]
                canvas.add_voronoi(
                    18,
                    palette=pal,
                    bounds=Rect(0.0, 0.0, float(w), float(h)),
                    seed=seed,
                    stroke=color,
                    stroke_width=1.5,
                    id="voronoi_motif",
                )
            elif kind == "lsystem":
                canvas.add_lsystem(
                    axiom="F",
                    rules={"F": "F[+F]F[-F][F]"},
                    iterations=4,
                    angle_deg=23.0 + (seed % 7),
                    step=max(6.0, min(w, h) / 28.0),
                    start=(w * 0.5, h * 0.94),
                    initial_angle_deg=-90.0,
                    stroke=color,
                    stroke_width=max(1.5, min(w, h) / 220.0),
                    id="lsystem_motif",
                )
            elif kind == "contour":
                canvas.add_implicit_contour(
                    "sin(x*2.2) * cos(y*2.2) + 0.35 * sin(x*y)",
                    x_bounds=(-2.5, 2.5),
                    y_bounds=(-2.5, 2.5),
                    resolution=72,
                    levels=[-0.5, 0.0, 0.5],
                    bounds=Rect(0.0, 0.0, float(w), float(h)),
                    stroke=color,
                    stroke_width=1.8,
                    id="contour_motif",
                )
            else:
                # Default / halftone procedural pattern
                shader = SurfaceShader(
                    kind="halftone", intensity=0.85, color=color, scale=10.0, seed=seed
                )
                canvas.add_surface_shader(shader, id="halftone_motif")

        import difflib

        from platen.motifs.library import list_motifs

        valid_all = sorted(
            set(list_motifs()) | {"voronoi", "lsystem", "contour", "orbital", "halftone"}
        )
        unknown_motif = kind not in valid_all
        suggestions = (
            (
                difflib.get_close_matches(kind, valid_all, n=3, cutoff=0.3)
                or ["orbital_rings", "swiss_grid", "voronoi"]
            )
            if unknown_motif
            else []
        )
        warn_attr = (
            f' data-pl-unknown-motif="{html_lib.escape(kind)}" '
            f'data-pl-motif-suggestions="{html_lib.escape(",".join(suggestions))}"'
            if unknown_motif
            else ""
        )

        uri = _img_to_data_uri(canvas.render_image())
        img_html = (
            f'<img src="{uri}" width="{w}" height="{h}" alt="{html_lib.escape(kind)} motif" '
            f'class="os-motif {html_lib.escape(css_class)}"{role_attrs}{warn_attr} '
            f'style="display:block;width:{w}px;height:{h}px;opacity:{opacity:.3f};'
            f'mix-blend-mode:{html_lib.escape(blend)};{extra_style}" />'
        )
        meta_out: dict[str, Any] = {"kind": kind, "role": motif_role}
        if unknown_motif:
            meta_out["warning"] = {
                "code": "PL-W214",
                "slug": "UnknownMotif",
                "requested": kind,
                "suggestions": suggestions,
                "message": (
                    f"PL-W214 [UnknownMotif]: unknown motif {kind!r}; "
                    f"did you mean {', '.join(repr(s) for s in suggestions)}?"
                ),
            }
        return TagRenderResult(
            html=img_html, width=w, height=h, kind="png_data_uri", metadata=meta_out
        )

    @staticmethod
    def _render_orbital_svg(w: int, h: int, accent: str, subtle: str, seed: int) -> str:
        cx, cy = w / 2.0, h / 2.0
        r_max = min(w, h) * 0.44
        rng = np.random.default_rng(seed)
        elems: list[str] = [
            f'<line x1="0" y1="{cy:.1f}" x2="{w}" y2="{cy:.1f}" '
            f'stroke="{subtle}" stroke-width="1" stroke-dasharray="4 6" opacity="0.6"/>',
            f'<line x1="{cx:.1f}" y1="0" x2="{cx:.1f}" y2="{h}" '
            f'stroke="{subtle}" stroke-width="1" stroke-dasharray="4 6" opacity="0.6"/>',
        ]
        for idx, frac in enumerate((0.35, 0.62, 0.88, 1.0)):
            r = r_max * frac
            dash = ' stroke-dasharray="8 6"' if idx % 2 == 1 else ""
            col = accent if idx in (1, 3) else subtle
            elems.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" '
                f'stroke="{col}" stroke-width="1.4"{dash}/>'
            )
            ang = float(rng.uniform(0.0, math.tau))
            px = cx + r * math.cos(ang)
            py = cy + r * math.sin(ang)
            elems.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.2" fill="{accent}"/>')
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}">{"".join(elems)}</svg>'
        )


class _BooleanTagRenderer:
    """Render ``<pl-boolean op="subtract|intersect|union|xor" shapes="..." />`` as crisp SVG."""

    def render(
        self,
        attrs: Mapping[str, str],
        inner_html: str,
        style: Style,
        context: TagRenderContext,
    ) -> TagRenderResult:
        del inner_html, context
        op = attrs.get("op", "subtract").strip().lower()
        w = _as_int(attrs, "width", 240, lo=24, hi=2048)
        h = _as_int(attrs, "height", 240, lo=24, hi=2048)
        fill = attrs.get("fill") or style.palette.accent
        stroke = attrs.get("stroke") or style.palette.text_primary
        stroke_w = _as_float(
            attrs, "stroke-width", style.stroke_finish.border_width, lo=0.0, hi=24.0
        )
        opacity = _as_float(attrs, "opacity", 1.0, lo=0.0, hi=1.0)
        shapes_spec = attrs.get("shapes", "crescent").strip()
        css_class = attrs.get("class", "")
        extra_style = attrs.get("style", "")

        paths = self._parse_shapes(shapes_spec, float(w), float(h))
        result_path = paths[0]
        for other in paths[1:]:
            if op == "union":
                result_path = result_path.union(other)
            elif op == "intersect":
                result_path = result_path.intersect(other)
            elif op == "xor":
                result_path = result_path.xor(other)
            else:
                result_path = result_path.subtract(other)

        d_attr = result_path.to_svg_d()
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" class="os-boolean {html_lib.escape(css_class)}" '
            f'style="display:block;opacity:{opacity:.3f};{extra_style}">'
            f'<path d="{d_attr}" fill="{html_lib.escape(fill)}" '
            f'stroke="{html_lib.escape(stroke)}" stroke-width="{stroke_w:.2f}" '
            f'fill-rule="evenodd"/></svg>'
        )
        return TagRenderResult(html=svg, width=w, height=h, kind="svg", metadata={"op": op})

    @staticmethod
    def _parse_shapes(spec: str, w: float, h: float) -> list[VectorPath]:
        low = spec.lower()
        cx, cy, r = w * 0.5, h * 0.5, min(w, h) * 0.38
        if low in {"crescent", "eclipse"}:
            return [
                VectorPath.circle(cx, cy, r),
                VectorPath.circle(cx + r * 0.42, cy - r * 0.18, r * 0.78),
            ]
        if low in {"monolith", "arch", "swiss"}:
            return [
                VectorPath.rect(w * 0.12, h * 0.10, w * 0.76, h * 0.80),
                VectorPath.circle(w * 0.68, h * 0.34, min(w, h) * 0.24),
            ]
        if low == "ring":
            return [VectorPath.circle(cx, cy, r), VectorPath.circle(cx, cy, r * 0.56)]
        if low == "lens":
            return [
                VectorPath.circle(cx - r * 0.35, cy, r * 0.78),
                VectorPath.circle(cx + r * 0.35, cy, r * 0.78),
            ]

        parsed: list[VectorPath] = []
        for token in spec.split(";"):
            tok = token.strip()
            m = re.match(r"^(circle|rect)\(([^)]+)\)$", tok, flags=re.IGNORECASE)
            if not m:
                continue
            nums = [float(x.strip()) for x in m.group(2).split(",") if x.strip()]
            if m.group(1).lower() == "circle" and len(nums) == 3:
                parsed.append(VectorPath.circle(nums[0], nums[1], nums[2]))
            elif m.group(1).lower() == "rect" and len(nums) == 4:
                parsed.append(VectorPath.rect(nums[0], nums[1], nums[2], nums[3]))
        return parsed or [
            VectorPath.rect(w * 0.14, h * 0.14, w * 0.72, h * 0.72),
            VectorPath.circle(w * 0.62, h * 0.42, min(w, h) * 0.22),
        ]


class _ShaderTagRenderer:
    """Render ``<pl-shader kind="grain|scanlines|risograph|halftone" ... />`` CSS overlay."""

    def render(
        self,
        attrs: Mapping[str, str],
        inner_html: str,
        style: Style,
        context: TagRenderContext,
    ) -> TagRenderResult:
        del inner_html
        raw_kind = attrs.get("kind", "grain").strip().lower()
        opacity = _as_float(attrs, "opacity", 0.28, lo=0.0, hi=1.0)
        intensity = _as_float(attrs, "intensity", 0.35, lo=0.0, hi=1.0)
        blend = attrs.get("blend", "multiply").strip().lower()
        scale = _as_float(attrs, "scale", 6.0, lo=2.0, hi=64.0)
        seed = _as_int(attrs, "seed", 42, lo=0, hi=999999)
        color = attrs.get("color") or style.palette.border_subtle

        # Render compact tileable texture (max 512px) for fast deterministic HTML compositing.
        tw = min(context.width, 512)
        th = min(context.height, 512)
        if raw_kind == "risograph":
            base = render_surface_shader(
                tw,
                th,
                SurfaceShader("grain", intensity=intensity, color=color, scale=4.0, seed=seed),
            )
            dots = render_surface_shader(
                tw,
                th,
                SurfaceShader(
                    "halftone",
                    intensity=intensity * 0.7,
                    color=style.palette.accent,
                    scale=8.0,
                    seed=seed,
                ),
            )
            base.alpha_composite(dots)
            tex = base
        else:
            shader_kind = (
                raw_kind
                if raw_kind in {"grain", "scanlines", "halftone", "ascii_grid"}
                else "grain"
            )
            tex = render_surface_shader(
                tw,
                th,
                SurfaceShader(
                    kind=shader_kind, intensity=intensity, color=color, scale=scale, seed=seed
                ),
            )

        uri = _img_to_data_uri(tex)
        overlay_html = (
            f'<div class="os-shader-overlay" data-shader="{html_lib.escape(raw_kind)}" '
            f'style="position:absolute;inset:0;border-radius:inherit;pointer-events:none;z-index:20;'
            f"opacity:{opacity:.3f};mix-blend-mode:{html_lib.escape(blend)};"
            f'background-image:url({uri});background-size:cover;"></div>'
        )
        return TagRenderResult(
            html=overlay_html, width=tw, height=th, kind="png_data_uri", metadata={"kind": raw_kind}
        )


class _ChartTagRenderer:
    """Render ``<pl-chart type="line|bar|area|donut|confusion" ... />`` inline."""

    def render(
        self,
        attrs: Mapping[str, str],
        inner_html: str,
        style: Style,
        context: TagRenderContext,
    ) -> TagRenderResult:
        from platen.charts.core import AreaChart, BarChart, DonutChart, LineChart
        from platen.charts.ml import ConfusionMatrix

        chart_type = attrs.get("type", "line").strip().lower()
        w = _as_int(attrs, "width", 640, lo=160, hi=2400)
        h = _as_int(attrs, "height", 320, lo=120, hi=1800)
        title = attrs.get("title") or None
        transparent = _as_bool(attrs, "transparent", True)
        y_auto = _as_bool(attrs, "y-auto", True)
        show_legend = _as_bool(attrs, "legend", True)
        direct_labels = _as_bool(attrs, "direct-labels", False)
        css_class = attrs.get("class", "")
        extra_style = attrs.get("style", "")

        raw_data = attrs.get("data") or inner_html.strip()
        ds_key = attrs.get("dataset")
        if title:
            title = html_lib.unescape(title)
        clamp_zero = _as_bool(attrs, "clamp-zero", True)
        payload: Any = None
        if ds_key and ds_key in context.datasets:
            payload = context.datasets[ds_key]
        elif raw_data:
            cleaned = html_lib.unescape(raw_data).strip()
            try:
                payload = json.loads(cleaned)
            except json.JSONDecodeError as exc:
                # Tolerate trailing commas in hand-authored JSON before raising a clean diagnostic.
                relaxed = re.sub(r",\s*([}\]])", r"\1", cleaned)
                try:
                    payload = json.loads(relaxed)
                except json.JSONDecodeError:
                    raise ValueError(
                        f"Invalid JSON in <pl-chart> (line {exc.lineno}, col {exc.colno}): "
                        f"{exc.msg}. Ensure double-quoted JSON keys/strings or pass dataset='key'."
                    ) from exc

        if chart_type == "confusion":
            if isinstance(payload, Mapping) and "y_true" in payload and "y_pred" in payload:
                y_true = [int(x) for x in payload["y_true"]]
                y_pred = [int(x) for x in payload["y_pred"]]
                cnames = (
                    [str(x) for x in payload["class_names"]] if "class_names" in payload else None
                )
            else:
                y_true = [0, 0, 0, 0, 1, 1, 1, 1]
                y_pred = [0, 0, 0, 1, 0, 1, 1, 1]
                cnames = ["Neg", "Pos"]
            cm = ConfusionMatrix(
                y_true=y_true,
                y_pred=y_pred,
                class_names=cnames,
                title=title or "Confusion Matrix",
                width=w,
                height=h,
                style=style,
            )
            svg_str = cm.to_svg()
        elif chart_type == "slope":
            from platen.charts.editorial import SlopeChart

            if isinstance(payload, Mapping) and "labels" in payload:
                s_labels = [str(x) for x in payload["labels"]]
                s_left = [float(x) for x in payload.get("left", [])]
                s_right = [float(x) for x in payload.get("right", [])]
            else:
                s_labels = ["Alpha", "Beta", "Gamma"]
                s_left = [42.0, 68.0, 55.0]
                s_right = [84.0, 72.0, 91.0]
            svg_str = SlopeChart(
                labels=s_labels,
                left_values=s_left,
                right_values=s_right,
                left_title=attrs.get("left-title", "Before"),
                right_title=attrs.get("right-title", "After"),
                title=title,
                value_format=attrs.get("value-format") or None,
                width=w,
                height=h,
                style=style,
                transparent_bg=transparent,
            ).to_svg()
        elif chart_type == "heatmap":
            from platen.charts.editorial import Heatmap

            if isinstance(payload, Mapping) and "matrix" in payload:
                mat = [[float(v) for v in row] for row in payload["matrix"]]
                xl = [str(x) for x in payload.get("x_labels", [])]
                yl = [str(y) for y in payload.get("y_labels", [])]
            else:
                mat = [[0.9, 0.4, 0.2], [0.3, 0.8, 0.5], [0.1, 0.6, 0.95]]
                xl = ["Q1", "Q2", "Q3"]
                yl = ["R1", "R2", "R3"]
            svg_str = Heatmap(
                matrix=mat,
                x_labels=xl,
                y_labels=yl,
                title=title,
                value_format=attrs.get("value-format", "{v:.1f}"),
                width=w,
                height=h,
                style=style,
                transparent_bg=transparent,
            ).to_svg()
        elif chart_type == "donut":
            if isinstance(payload, Mapping) and "labels" in payload and "values" in payload:
                labels = [str(x) for x in payload["labels"]]
                values = [float(x) for x in payload["values"]]
            else:
                labels = ["Core", "Edge", "Cloud"]
                values = [54.0, 28.0, 18.0]
            svg_str = DonutChart(
                labels=labels, values=values, title=title, width=w, height=h, style=style
            ).to_svg()
        else:
            if isinstance(payload, Mapping):
                df_like = payload
            else:
                df_like = {
                    "x": ["T1", "T2", "T3", "T4", "T5"],
                    "Series A": [72.0, 79.0, 85.0, 91.0, 95.0],
                }
            ann_raw = attrs.get("annotations")
            anns = json.loads(ann_raw) if ann_raw else None
            y_min = float(attrs["y-min"]) if "y-min" in attrs else None
            y_max = float(attrs["y-max"]) if "y-max" in attrs else None
            if chart_type == "bar":
                chart_obj: Any = BarChart.from_df(
                    df_like,
                    title=title,
                    width=w,
                    height=h,
                    style=style,
                    y_min=y_min,
                    y_max=y_max,
                    y_auto_domain=y_auto,
                    clamp_zero=clamp_zero,
                    show_legend=show_legend,
                    annotations=anns,
                    direct_labels=direct_labels,
                    transparent_bg=transparent,
                )
            elif chart_type == "area":
                chart_obj = AreaChart.from_df(
                    df_like,
                    title=title,
                    width=w,
                    height=h,
                    style=style,
                    y_min=y_min,
                    y_max=y_max,
                    y_auto_domain=y_auto,
                    clamp_zero=clamp_zero,
                    show_legend=show_legend,
                    annotations=anns,
                    direct_labels=direct_labels,
                    transparent_bg=transparent,
                )
            else:
                chart_obj = LineChart.from_df(
                    df_like,
                    title=title,
                    width=w,
                    height=h,
                    style=style,
                    y_min=y_min,
                    y_max=y_max,
                    y_auto_domain=y_auto,
                    clamp_zero=clamp_zero,
                    show_legend=show_legend,
                    annotations=anns,
                    direct_labels=direct_labels,
                    transparent_bg=transparent,
                )
            svg_str = chart_obj.to_svg()

        html_out = (
            f'<div class="os-chart {html_lib.escape(css_class)}" '
            f'data-chart-type="{html_lib.escape(chart_type)}" '
            f'style="display:block;max-width:100%;{extra_style}">{svg_str}</div>'
        )
        return TagRenderResult(
            html=html_out, width=w, height=h, kind="svg", metadata={"type": chart_type}
        )


class _MathTagRenderer:
    """Render ``<pl-math>`` via offline ``typst-py`` + vendored ``mitex`` SVG."""

    def render(
        self,
        attrs: Mapping[str, str],
        inner_html: str,
        style: Style,
        context: TagRenderContext,
    ) -> TagRenderResult:
        del context
        tex = html_lib.unescape(inner_html).strip() or attrs.get("tex", "E = mc^2")
        display = attrs.get("display", "block").strip().lower()
        font_size = _as_int(attrs, "font-size", 32 if display == "block" else 20, lo=10, hi=120)
        color = attrs.get("color") or style.palette.text_primary
        css_class = attrs.get("class", "")

        try:
            from platen.document.typst_backend import compile_math_svg

            svg_raw = compile_math_svg(
                tex,
                font_size_pt=float(font_size) * 0.75,
                color=color,
                display=(display != "inline"),
            )
            wrap_style = (
                "display:inline-flex;vertical-align:middle;align-items:center;"
                if display == "inline"
                else "display:flex;justify-content:center;margin:8px auto;max-width:100%;"
            )
            html_out = (
                f'<span class="os-math {html_lib.escape(css_class)}" '
                f'data-math-backend="typst-mitex" style="{wrap_style}">{svg_raw}</span>'
            )
            return TagRenderResult(
                html=html_out,
                kind="svg",
                metadata={"display": display, "backend": "typst-mitex"},
            )
        except Exception:  # noqa: BLE001
            block = LatexBlock(tex=tex, font_size=font_size, color=color, style=style)
            img = block.render_image()
            uri = _img_to_data_uri(img)
            style_css = (
                "display:inline-block;vertical-align:middle;height:1.25em;width:auto;"
                if display == "inline"
                else "display:block;margin:8px auto;max-width:100%;height:auto;"
            )
            html_out = (
                f'<img src="{uri}" width="{img.width}" height="{img.height}" alt="math equation" '
                f'class="os-math {html_lib.escape(css_class)}" style="{style_css}" />'
            )
            return TagRenderResult(
                html=html_out,
                width=img.width,
                height=img.height,
                kind="png_data_uri",
                metadata={"display": display, "backend": block.last_render_backend},
            )


class _ImageTagRenderer:
    """Render jailed ``<pl-image src="workspace/..." scrim="..." grade="..." />`` tags."""

    def render(
        self,
        attrs: Mapping[str, str],
        inner_html: str,
        style: Style,
        context: TagRenderContext,
    ) -> TagRenderResult:
        del inner_html
        raw_src = attrs.get("src", "").strip()
        if not raw_src:
            raise SandboxSecurityError(
                "<pl-image> requires a local jailed 'src' attribute.",
                remediation="Pass src='workspace/your_image.png' inside the workspace directory.",
                details={"violation": "missing_src"},
            )
        low = raw_src.lower()
        if low.startswith(("http://", "https://", "file://", "ftp://", "ws://", "wss://")):
            raise SandboxSecurityError(
                f"Blocked external or unjailed URL {raw_src!r} in <pl-image>.",
                remediation="Reference a local image inside workspace/ or ~/.openstudio/packs/.",
                details={"src": raw_src, "violation": "disallowed_url"},
            )
        candidate = Path(raw_src)
        resolved = (
            candidate.resolve() if candidate.is_absolute() else (Path.cwd() / candidate).resolve()
        )
        allowed = (context.workspace_root.resolve(), context.packs_root.resolve())
        if not any(resolved == root or root in resolved.parents for root in allowed):
            raise SandboxSecurityError(
                f"Blocked path traversal outside jailed roots in <pl-image>: {raw_src!r}.",
                remediation="Place image assets inside workspace/ or ~/.openstudio/packs/.",
                details={"src": raw_src, "violation": "path_traversal"},
            )
        if not resolved.is_file():
            raise SandboxSecurityError(
                f"<pl-image> file not found inside jailed workspace: {raw_src!r}.",
                remediation="Verify the image path exists under workspace/ before rendering.",
                details={"src": raw_src, "violation": "missing_file"},
            )

        with Image.open(resolved) as loaded:
            img = loaded.convert("RGBA")

        w = _as_int(attrs, "width", img.width, lo=16, hi=2400)
        h = _as_int(attrs, "height", img.height, lo=16, hi=2400)
        if (w, h) != img.size:
            img = img.resize((w, h), Image.Resampling.LANCZOS)

        grade = attrs.get("grade", "none").strip().lower()
        if grade == "style":
            img = harmonize_image(img, style, tint_strength=0.22)
        elif grade == "duotone":
            arr = np.asarray(img, dtype=np.float32)
            lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0
            sr, sg, sb, _ = parse_hex_color(style.palette.bg_primary)
            hr, hg, hb, _ = parse_hex_color(style.palette.accent_bright)
            out = np.zeros_like(arr)
            out[:, :, 0] = sr + (hr - sr) * lum
            out[:, :, 1] = sg + (hg - sg) * lum
            out[:, :, 2] = sb + (hb - sb) * lum
            out[:, :, 3] = arr[:, :, 3]
            img = Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8), mode="RGBA")

        scrim = attrs.get("scrim", "none").strip().lower()
        if scrim in {"bottom", "full"}:
            overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            br, bg_c, bb, _ = parse_hex_color(style.palette.bg_primary)
            if scrim == "full":
                draw.rectangle([(0, 0), (img.width, img.height)], fill=(br, bg_c, bb, 128))
            else:
                start_y = int(img.height * 0.45)
                span = max(1, img.height - start_y)
                for y in range(start_y, img.height):
                    alpha = int(round(205.0 * ((y - start_y) / span)))
                    draw.line([(0, y), (img.width, y)], fill=(br, bg_c, bb, alpha))
            img.alpha_composite(overlay)

        fit = attrs.get("fit", "cover").strip().lower()
        css_class = attrs.get("class", "")
        extra_style = attrs.get("style", "")
        uri = _img_to_data_uri(img)
        html_out = (
            f'<img src="{uri}" width="{img.width}" height="{img.height}" alt="graded image" '
            f'class="os-image {html_lib.escape(css_class)}" '
            f'style="display:block;width:100%;height:100%;object-fit:{html_lib.escape(fit)};'
            f'{extra_style}" />'
        )
        return TagRenderResult(
            html=html_out,
            width=img.width,
            height=img.height,
            kind="png_data_uri",
            metadata={"grade": grade, "scrim": scrim},
        )


# ---------------------------------------------------------------------------
# Central Registry & Expansion Pipeline
# ---------------------------------------------------------------------------


class _IllustrationTagRenderer:
    """Render ``<pl-illustration kind="..." seed="42" detail="medium" ... />`` as SVG."""

    def render(
        self,
        attrs: Mapping[str, str],
        inner_html: str,
        style: Style,
        context: TagRenderContext,
    ) -> TagRenderResult:
        del inner_html
        from platen.illustrations.library import (
            DetailLevel,
            FrameMode,
            is_known_illustration,
            render_illustration_svg,
            suggest_illustrations,
        )

        kind = attrs.get("kind", "orbital_trajectory").strip().lower().replace("-", "_")
        w = _as_int(attrs, "width", min(context.width, 520), lo=64, hi=2400)
        h = _as_int(attrs, "height", min(context.height, 420), lo=64, hi=2400)
        seed = _as_int(attrs, "seed", 42, lo=0, hi=999999)
        variant = _as_int(attrs, "variant", 0, lo=0, hi=99)
        raw_detail = attrs.get("detail", "medium").strip().lower()
        detail: DetailLevel = (
            raw_detail if raw_detail in ("low", "medium", "high") else "medium"  # type: ignore[assignment]
        )
        raw_frame = attrs.get("frame", "none").strip().lower()
        frame: FrameMode = "card" if raw_frame == "card" else "none"
        accent = attrs.get("accent") or attrs.get("color") or None
        css_class = attrs.get("class", "")
        extra_style = attrs.get("style", "")

        unknown = not is_known_illustration(kind)
        suggestions = suggest_illustrations(kind, n=3) if unknown else []
        eff_kind = "orbital_trajectory" if unknown else kind
        svg = render_illustration_svg(
            eff_kind,
            width=w,
            height=h,
            style=style,
            seed=seed,
            detail=detail,
            variant=variant,
            accent=accent,
            frame=frame,
        )
        assert svg is not None
        meta: dict[str, Any] = {"kind": eff_kind, "detail": detail, "seed": seed, "frame": frame}
        warn_attr = ""
        if unknown:
            warn_attr = (
                f' data-pl-unknown-illustration="{html_lib.escape(kind)}" '
                f'data-pl-illustration-suggestions="{html_lib.escape(",".join(suggestions))}"'
            )
            meta["warning"] = {
                "code": "PL-W207",
                "slug": "UnknownIllustration",
                "requested": kind,
                "suggestions": suggestions,
                "message": (
                    f"PL-W207 [UnknownIllustration]: unknown illustration {kind!r}; "
                    f"did you mean {', '.join(repr(s) for s in suggestions)}?"
                ),
            }
        wrap = (
            f'<div class="os-illustration {html_lib.escape(css_class)}"'
            f' data-pl-illustration-kind="{html_lib.escape(eff_kind)}"{warn_attr} '
            f'style="display:inline-block;width:{w}px;height:{h}px;{extra_style}">{svg}</div>'
        )
        return TagRenderResult(html=wrap, width=w, height=h, kind="svg", metadata=meta)


_TAG_REGISTRY: dict[str, TagRenderer] = {
    "icon": _IconTagRenderer(),
    "motif": _MotifTagRenderer(),
    "illustration": _IllustrationTagRenderer(),
    "boolean": _BooleanTagRenderer(),
    "shader": _ShaderTagRenderer(),
    "chart": _ChartTagRenderer(),
    "math": _MathTagRenderer(),
    "image": _ImageTagRenderer(),
}


def register_tag(name: str, renderer: TagRenderer) -> None:
    """Register or override a custom ``<pl-{name}>`` (or ``<os-{name}>``) ``TagRenderer``."""
    slug = name.strip().lower().removeprefix("pl-").removeprefix("os-")
    if not slug:
        raise ValueError("Tag name must be non-empty.")
    _TAG_REGISTRY[slug] = renderer


def get_tag_renderer(name: str) -> TagRenderer | None:
    """Return the registered ``TagRenderer`` for ``name`` (or ``None`` if unknown)."""
    return _TAG_REGISTRY.get(name.strip().lower().removeprefix("pl-").removeprefix("os-"))


def list_registered_tags() -> list[str]:
    """Return sorted names of all registered ``<pl-*>`` custom tags."""
    return sorted(_TAG_REGISTRY)


def expand_os_tags(
    markup: str,
    *,
    style: Style | str | None = None,
    width: int = 800,
    height: int = 450,
    datasets: Mapping[str, Any] | None = None,
    cache: RenderCache | None = GLOBAL_RENDER_CACHE,
) -> str:
    """Expand all registered ``<pl-*>`` (and legacy ``<os-*>``) tags inside ``markup``."""
    low = markup.lower()
    if "<pl-" not in low and "<os-" not in low:
        return markup
    st = style if isinstance(style, Style) else Style.get(style or "MidnightPro")
    ctx = TagRenderContext(
        style=st,
        width=max(1, int(width)),
        height=max(1, int(height)),
        datasets=dict(datasets) if datasets else {},
    )

    def _replace(match: re.Match[str]) -> str:
        tag_name = match.group(2).strip().lower()
        renderer = _TAG_REGISTRY.get(tag_name)
        if renderer is None:
            return match.group(0)
        attrs = _parse_attrs(match.group(3) or "")
        inner = match.group(4) or ""
        cache_key: str | None = None
        if cache is not None and tag_name != "image" and not ctx.datasets:
            cache_key = compute_content_key(
                {
                    "kind": "pl_tag",
                    "tag": tag_name,
                    "attrs": dict(sorted(attrs.items())),
                    "inner": inner,
                    "style_hash": st.style_hash(),
                    "w": ctx.width,
                    "h": ctx.height,
                }
            )
            cached = cache.get(cache_key)
            if isinstance(cached, str):
                return cached

        result = renderer.render(attrs, inner, st, ctx)
        if cache is not None and cache_key is not None:
            cache.put(cache_key, result.html)
        return result.html

    return _PL_TAG_RE.sub(_replace, markup)


expand_pl_tags = expand_os_tags


def collect_unknown_icon_warnings(markup: str) -> list[dict[str, Any]]:
    """Scan ``markup`` for unmapped ``<pl-icon>`` names and return ``PL-W206`` warning dicts."""
    from platen.packs.icons import is_known_icon, suggest_icons

    warnings: list[dict[str, Any]] = []
    seen: set[str] = set()
    for m in _PL_TAG_RE.finditer(markup):
        if m.group(2).strip().lower() != "icon":
            continue
        attrs = _parse_attrs(m.group(3) or "")
        name = attrs.get("name", "sparkles").strip()
        if not name or name in seen:
            continue
        if not is_known_icon(name):
            seen.add(name)
            sugg = suggest_icons(name, n=3)
            warnings.append(
                {
                    "code": "PL-W206",
                    "slug": "UnknownIcon",
                    "requested": name,
                    "suggestions": sugg,
                    "message": (
                        f"PL-W206 [UnknownIcon]: unknown icon {name!r}; "
                        f"did you mean {', '.join(repr(s) for s in sugg)}?"
                    ),
                }
            )
    return warnings


def collect_unknown_motif_warnings(markup: str) -> list[dict[str, Any]]:
    """Scan ``markup`` for unmapped ``<pl-motif>`` names and return ``PL-W214`` warning dicts."""
    import difflib

    from platen.motifs.library import list_motifs

    valid_all = sorted(
        set(list_motifs()) | {"voronoi", "lsystem", "contour", "orbital", "halftone"}
    )
    warnings: list[dict[str, Any]] = []
    seen: set[str] = set()
    for m in _PL_TAG_RE.finditer(markup):
        if m.group(2).strip().lower() != "motif":
            continue
        attrs = _parse_attrs(m.group(3) or "")
        kind = attrs.get("kind", "orbital").strip().lower().replace("-", "_")
        if not kind or kind in seen:
            continue
        if kind not in valid_all:
            seen.add(kind)
            sugg = difflib.get_close_matches(kind, valid_all, n=3, cutoff=0.3) or [
                "orbital_rings",
                "swiss_grid",
                "voronoi",
            ]
            warnings.append(
                {
                    "code": "PL-W214",
                    "slug": "UnknownMotif",
                    "requested": kind,
                    "suggestions": sugg,
                    "message": (
                        f"PL-W214 [UnknownMotif]: unknown motif {kind!r}; "
                        f"did you mean {', '.join(repr(s) for s in sugg)}?"
                    ),
                }
            )
    return warnings


def tag_schema_summary() -> dict[str, Any]:
    """Return an auto-generated schema manifest of all ``<os-*>`` tags, motifs, and icons."""
    from platen.illustrations.library import list_illustrations
    from platen.motifs.library import list_motifs
    from platen.packs.icons import list_builtin_icons

    tag_specs: dict[str, dict[str, Any]] = {
        "pl-icon": {
            "attributes": {
                "name": "str (built-in Lucide slug, default 'sparkles')",
                "size": "int px (default 24)",
                "color": "hex color (inherits style.palette.accent_bright)",
                "stroke-width": "float (default 2.0)",
                "class": "str CSS classes",
            },
            "example": '<pl-icon name="trending-down" size="20" />',
        },
        "pl-motif": {
            "attributes": {
                "kind": (
                    "str (one of 36 parametric motifs or voronoi|lsystem|contour|orbital|halftone)"
                ),
                "width": "int px (default <= 480)",
                "height": "int px (default <= 480)",
                "seed": "int (default 42)",
                "opacity": "float 0..1 (default 0.35)",
                "blend": "str CSS mix-blend-mode (default 'normal')",
                "role": "'backdrop' | 'foreground' | 'frame' (auto-inferred if omitted)",
                "color": "hex color (inherits style.palette.accent_bright)",
            },
            "example": (
                '<pl-motif kind="orbital_rings" width="360" height="360" '
                'opacity="0.24" role="backdrop" />'
            ),
        },
        "pl-illustration": {
            "attributes": {
                "kind": "str (one of 22 multi-layered SVG hero illustrations)",
                "width": "int px (default <= 520)",
                "height": "int px (default <= 420)",
                "seed": "int (default 42)",
                "detail": "'low' | 'medium' | 'high' (default 'medium')",
                "variant": "int (default 0)",
                "frame": "'none' | 'card' (default 'none'; frameless transparent compositing)",
                "accent": "optional hex color override",
            },
            "example": (
                '<pl-illustration kind="black_hole_lensing" width="480" '
                'height="360" detail="medium" />'
            ),
        },
        "pl-boolean": {
            "attributes": {
                "op": "'subtract' | 'intersect' | 'union' | 'xor' (default 'subtract')",
                "shapes": "str (e.g. 'circle+circle', 'rect+circle')",
                "width": "int px (default 180)",
                "height": "int px (default 180)",
                "fill": "hex color",
                "stroke": "hex color",
            },
            "example": (
                '<pl-boolean op="subtract" shapes="circle+circle" width="120" height="120" />'
            ),
        },
        "pl-shader": {
            "attributes": {
                "kind": "'grain' | 'scanlines' | 'risograph' | 'halftone' (default 'grain')",
                "opacity": "float 0..1 (default 0.25)",
                "blend": "str CSS mix-blend-mode (default 'multiply')",
                "seed": "int (default 42)",
            },
            "example": '<pl-shader kind="grain" opacity="0.18" blend="multiply" />',
        },
        "pl-chart": {
            "attributes": {
                "type": "'line' | 'bar' | 'area' | 'donut' | 'confusion' (default 'line')",
                "title": "str chart title (HTML entities auto-unescaped)",
                "width": "int px (default 560)",
                "height": "int px (default 300)",
                "data": "JSON string OR pass JSON inside <pl-chart>...</pl-chart> OR dataset='key'",
                "y-auto": "bool (default true)",
                "clamp-zero": "bool (default true; clamps non-negative Y-axis >= 0.0)",
                "transparent": "bool (default true)",
                "direct-labels": "bool (default false)",
            },
            "example": (
                '<pl-chart type="line" title="Latency" y-auto="true">'
                '{"x":["Q1","Q2"],"ms":[120,74]}</pl-chart>'
            ),
        },
        "pl-math": {
            "attributes": {
                "display": "'block' | 'inline' (default 'block')",
                "font-size": "int pt (default 32 block / 20 inline)",
                "color": "hex color",
                "tex": "LaTeX string (or place LaTeX inside <pl-math>...</pl-math>)",
            },
            "example": "<pl-math>E = mc^2</pl-math>",
        },
        "pl-image": {
            "attributes": {
                "src": "jailed workspace/ or packs/ file path",
                "width": "int px",
                "height": "int px",
                "fit": "'cover' | 'contain' (default 'cover')",
                "radius": "int px (default 12)",
            },
            "example": (
                '<pl-image src="workspace/photo.png" width="420" height="280" fit="cover" />'
            ),
        },
    }

    registered = [f"pl-{t}" for t in list_registered_tags()]
    for tag in registered:
        tag_specs.setdefault(tag, {"attributes": {}, "example": f"<{tag} />"})

    return {
        "registered_tags": registered,
        "tags": tag_specs,
        "valid_motifs": list(list_motifs()),
        "valid_illustrations": list(list_illustrations()),
        "valid_icons": list(list_builtin_icons()),
    }


def format_tag_schema_markdown() -> str:
    """Format :func:`tag_schema_summary` as a concise Markdown quick-reference."""
    summary = tag_schema_summary()
    lines = ["| Tag | Key Attributes | Example |", "| :--- | :--- | :--- |"]
    for tag, spec in summary["tags"].items():
        attrs = ", ".join(f"`{k}`" for k in spec.get("attributes", {}))
        ex = str(spec.get("example", "")).replace("|", "\\|")
        lines.append(f"| `<{tag}>` | {attrs} | `{ex}` |")
    lines.append("")
    lines.append(
        f"**Valid Motifs ({len(summary['valid_motifs'])}):** "
        + ", ".join(f"`{m}`" for m in summary["valid_motifs"])
    )
    lines.append(
        f"**Built-in Icons ({len(summary['valid_icons'])}):** "
        + ", ".join(f"`{i}`" for i in summary["valid_icons"])
    )
    return "\n".join(lines)


__all__ = [
    "TagRenderContext",
    "TagRenderResult",
    "TagRenderer",
    "collect_unknown_icon_warnings",
    "expand_os_tags",
    "expand_pl_tags",
    "format_tag_schema_markdown",
    "get_tag_renderer",
    "list_registered_tags",
    "register_tag",
    "tag_schema_summary",
]
