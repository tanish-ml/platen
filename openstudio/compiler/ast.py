"""Unified cross-engine Spatial AST normalizing Canvas, HtmlBlock DOM, and Document blocks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import TYPE_CHECKING, Any

import numpy as np
from PIL import Image

from openstudio.canvas.effects import parse_hex_color
from openstudio.core.geometry import Rect

if TYPE_CHECKING:
    from openstudio.canvas.html_block import HtmlBlock
    from openstudio.canvas.project import Canvas
    from openstudio.document.doc import Document

_OPEN_TAG_RE = re.compile(
    r"<(h[1-6]|p|div|span|section|header|footer|button|a|li|img|svg|table|os-motif)\b([^>]*)>",
    flags=re.IGNORECASE,
)
_HEX_RE = re.compile(r"#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})\b")
_RGB_RE = re.compile(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)")
_ELEM_BLOCK_RE = re.compile(
    r"<(h[1-6]|p|div|span|button|a|footer|header)\b([^>]*)>(.*?)</\1>",
    flags=re.IGNORECASE | re.DOTALL,
)


@dataclass(frozen=True, slots=True)
class SpatialNode:
    """Normalized geometric and typographic node across Canvas, HTML DOM, and PDF engines."""

    node_id: str
    engine: str
    role: str
    bounds: Rect
    z_index: int = 0
    optical_baseline_y: float | None = None
    alpha_coverage: float = 1.0
    text: str | None = None
    font_size: float | None = None
    fg_color: str | None = None
    bg_color: str | None = None
    is_text: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize this ``SpatialNode`` into a JSON-compatible dictionary."""
        return {
            "node_id": self.node_id,
            "engine": self.engine,
            "role": self.role,
            "bounds": self.bounds.to_dict(),
            "z_index": self.z_index,
            "optical_baseline_y": self.optical_baseline_y,
            "alpha_coverage": round(self.alpha_coverage, 3),
            "text": self.text,
            "font_size": self.font_size,
            "fg_color": self.fg_color,
            "bg_color": self.bg_color,
            "is_text": self.is_text,
            "metadata": dict(self.metadata),
        }


def _infer_role(
    tag_or_id: str,
    *,
    font_size: float | None = None,
    text: str | None = None,
    y_frac: float = 0.5,
) -> str:
    low = tag_or_id.lower()
    if any(k in low for k in ("eyebrow", "kicker", "badge", "pill", "tag")):
        return "eyebrow"
    if any(k in low for k in ("h2", "subtitle", "subhead", "lead")):
        return "subtitle"
    if any(k in low for k in ("h1", "headline", "hero_title", "title")):
        return "headline"
    if any(k in low for k in ("cta", "button", "action")):
        return "cta"
    if any(k in low for k in ("footer", "caption", "meta")):
        return "footer"
    if any(k in low for k in ("motif", "shader", "grain", "orbital", "voronoi", "lsystem")):
        return "motif"
    if any(k in low for k in ("xtick", "ytick", "leg_", "chart")):
        return "chart_label"
    if any(k in low for k in ("card", "panel", "box", "bg")):
        return "card"
    if font_size is not None:
        if font_size >= 40.0:
            return "headline"
        if font_size <= 16.0 and y_frac < 0.28 and text and len(text) <= 48:
            return "eyebrow"
        if font_size >= 22.0:
            return "subtitle"
    return "body" if text else "shape"


def _normalize_css_color(raw: str | None, fallback: str | None = None) -> str | None:
    if not raw:
        return fallback
    m_hex = _HEX_RE.search(raw)
    if m_hex:
        h = m_hex.group(1)
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        return f"#{h.upper()}"
    m_rgb = _RGB_RE.search(raw)
    if m_rgb:
        r, g, b = (max(0, min(255, int(m_rgb.group(i)))) for i in (1, 2, 3))
        return f"#{r:02X}{g:02X}{b:02X}"
    named = {
        "white": "#FFFFFF",
        "black": "#000000",
        "yellow": "#FFFF00",
        "orange": "#FFA500",
        "red": "#EF4444",
        "blue": "#3B82F6",
        "gray": "#6B7280",
        "grey": "#6B7280",
    }
    low = raw.strip().lower()
    if low in named:
        return named[low]
    return fallback


def inject_data_os_ids(markup: str) -> str:
    """Deterministically inject ``data-os-id`` attributes onto semantic HTML elements."""
    counters: dict[str, int] = {}

    def _add_id(match: re.Match[str]) -> str:
        tag = match.group(1)
        attrs = match.group(2) or ""
        if re.search(r"\bdata-os-id\s*=", attrs, flags=re.IGNORECASE):
            return match.group(0)
        id_m = re.search(r"""\bid\s*=\s*['"]([^'"]+)['"]""", attrs, flags=re.IGNORECASE)
        if id_m:
            os_id = id_m.group(1).strip()
        else:
            cls_m = re.search(r"""\bclass\s*=\s*['"]([^'"]+)['"]""", attrs, flags=re.IGNORECASE)
            cls_str = cls_m.group(1) if cls_m else ""
            role = _infer_role(f"{tag} {cls_str}")
            counters[role] = counters.get(role, 0) + 1
            os_id = f"{role}-{counters[role]}"
        if attrs.rstrip().endswith("/"):
            trimmed = attrs.rstrip()[:-1].rstrip()
            return f'<{tag} {trimmed} data-os-id="{os_id}" />'
        return f'<{tag}{attrs} data-os-id="{os_id}">'

    return _OPEN_TAG_RE.sub(_add_id, markup)


def _sample_patch_bg_hex(img: Image.Image, rect: Rect, fallback: str) -> str:
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    h, w = arr.shape[:2]
    x0 = max(0, min(w - 1, int(rect.left)))
    y0 = max(0, min(h - 1, int(rect.top)))
    x1 = max(x0 + 1, min(w, int(rect.right)))
    y1 = max(y0 + 1, min(h, int(rect.bottom)))
    patch = arr[y0:y1, x0:x1]
    if patch.size == 0:
        return fallback
    med = np.median(patch[:, :, :3].reshape(-1, 3), axis=0)
    return f"#{int(round(med[0])):02X}{int(round(med[1])):02X}{int(round(med[2])):02X}"


@dataclass(frozen=True, slots=True)
class SpatialAST:
    """Unified spatial scene graph spanning Canvas, HtmlBlock DOM, and Document engines."""

    width: float
    height: float
    engine: str
    nodes: tuple[SpatialNode, ...]
    background: str = "#0B1120"
    style_name: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the complete ``SpatialAST`` to a JSON-compatible dictionary."""
        return {
            "width": self.width,
            "height": self.height,
            "engine": self.engine,
            "background": self.background,
            "style_name": self.style_name,
            "node_count": len(self.nodes),
            "nodes": [n.to_dict() for n in self.nodes],
        }

    @classmethod
    def from_canvas(cls, canvas: Canvas) -> SpatialAST:
        """Build a normalized ``SpatialAST`` from a live ``Canvas`` and its rendered pixels."""
        from openstudio.canvas.layers import (
            AdjustmentLayer,
            GroupLayer,
            ImageLayer,
            RichTextLayer,
            ShapeLayer,
            TextLayer,
        )
        from openstudio.canvas.renderer import _load_source_image

        rendered = canvas.render_image()
        bg_hex = canvas.background if isinstance(canvas.background, str) else "#0B1120"
        nodes: list[SpatialNode] = []

        for layer in canvas.layers:
            if not layer.visible or isinstance(layer, (GroupLayer, AdjustmentLayer)):
                continue
            b = layer.bounds
            y_frac = b.top / max(1.0, float(canvas.height))
            if isinstance(layer, TextLayer):
                bg_sample = _sample_patch_bg_hex(rendered, b, bg_hex)
                # Prefer underlying solid shape/background color beneath text when available.
                if isinstance(canvas.background, str):
                    bg_sample = _sample_under_text(canvas, layer, rendered, bg_hex)
                role = _infer_role(
                    layer.id, font_size=float(layer.font_size), text=layer.text, y_frac=y_frac
                )
                nodes.append(
                    SpatialNode(
                        node_id=layer.id,
                        engine="canvas",
                        role=role,
                        bounds=b,
                        z_index=layer.z_index,
                        optical_baseline_y=b.top + float(layer.font_size) * 0.82,
                        alpha_coverage=float(layer.opacity),
                        text=layer.text,
                        font_size=float(layer.font_size),
                        fg_color=layer.color,
                        bg_color=bg_sample,
                        is_text=True,
                        metadata={"font_family": layer.font_family},
                    )
                )
            elif isinstance(layer, RichTextLayer):
                joined = "".join(s.text for s in layer.spans)
                fg = layer.spans[0].color if layer.spans and layer.spans[0].color else layer.color
                nodes.append(
                    SpatialNode(
                        node_id=layer.id,
                        engine="canvas",
                        role=_infer_role(
                            layer.id, font_size=float(layer.font_size), text=joined, y_frac=y_frac
                        ),
                        bounds=b,
                        z_index=layer.z_index,
                        optical_baseline_y=b.top + float(layer.font_size) * 0.82,
                        alpha_coverage=float(layer.opacity),
                        text=joined,
                        font_size=float(layer.font_size),
                        fg_color=fg,
                        bg_color=bg_hex,
                        is_text=True,
                    )
                )
            elif isinstance(layer, ImageLayer):
                src_img = _load_source_image(layer.source).convert("RGBA")
                alpha_arr = np.asarray(src_img.getchannel("A"), dtype=np.float32) * float(
                    layer.opacity
                )
                alpha_cov = float(np.mean(alpha_arr >= 128.0))
                role_img = _infer_role(layer.id, y_frac=y_frac)
                img_meta: dict[str, Any] = {}
                if role_img == "motif":
                    img_meta["motif_role"] = "backdrop" if layer.opacity <= 0.30 else "foreground"
                is_full_bleed = (
                    abs(b.left) <= 2.0
                    and abs(b.top) <= 2.0
                    and abs(b.right - float(canvas.width)) <= 2.0
                    and abs(b.bottom - float(canvas.height)) <= 2.0
                )
                html_blocks_map = getattr(canvas, "_html_blocks", None)
                is_html_wrapper = isinstance(html_blocks_map, dict) and layer.id in html_blocks_map
                if is_full_bleed:
                    img_meta["full_bleed"] = True
                if is_html_wrapper:
                    img_meta["html_block"] = True
                nodes.append(
                    SpatialNode(
                        node_id=layer.id,
                        engine="canvas",
                        role=role_img,
                        bounds=b,
                        z_index=layer.z_index,
                        alpha_coverage=alpha_cov,
                        is_text=False,
                        metadata=img_meta,
                    )
                )
            elif isinstance(layer, ShapeLayer):
                fill_hex = layer.fill if isinstance(layer.fill, str) else None
                role_shp = _infer_role(layer.id, y_frac=y_frac)
                shp_meta: dict[str, Any] = {"shape_kind": layer.shape_kind}
                if role_shp == "motif":
                    shp_meta["motif_role"] = "backdrop" if layer.opacity <= 0.30 else "foreground"
                nodes.append(
                    SpatialNode(
                        node_id=layer.id,
                        engine="canvas",
                        role=role_shp,
                        bounds=b,
                        z_index=layer.z_index,
                        alpha_coverage=float(layer.opacity) if layer.fill is not None else 0.0,
                        fg_color=fill_hex,
                        bg_color=bg_hex,
                        is_text=False,
                        metadata=shp_meta,
                    )
                )
        return cls(
            width=float(canvas.width),
            height=float(canvas.height),
            engine="canvas",
            nodes=tuple(nodes),
            background=bg_hex,
        )

    @classmethod
    def from_html_block(cls, block: HtmlBlock) -> SpatialAST:
        """Extract a ``SpatialAST`` with ``data-os-id`` nodes from an ``HtmlBlock``."""
        st = block._resolved_style()
        tagged = inject_data_os_ids(block.markup)
        root_bg = st.palette.bg_primary
        w = float(block.width)
        h = float(block.height)

        class _DOMCollector(HTMLParser):
            def __init__(self) -> None:
                super().__init__(convert_charrefs=True)
                self.stack: list[dict[str, Any]] = []
                self.items: list[dict[str, Any]] = []
                self.bg_stack: list[str] = [root_bg]

            def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
                attr_map = {k.lower(): (v or "") for k, v in attrs}
                style_str = attr_map.get("style", "")
                cls_str = attr_map.get("class", "")
                bg_raw = _extract_css_prop(style_str, "background") or _extract_css_prop(
                    style_str, "background-color"
                )
                cur_bg = self.bg_stack[-1]
                if bg_raw:
                    cur_bg = _normalize_css_color(bg_raw, cur_bg) or cur_bg
                elif "bg-surface" in cls_str:
                    cur_bg = st.palette.surface
                elif "bg-elevated" in cls_str:
                    cur_bg = st.palette.bg_elevated
                elif "bg-primary" in cls_str:
                    cur_bg = st.palette.bg_primary
                self.bg_stack.append(cur_bg)
                self.stack.append(
                    {"tag": tag.lower(), "attrs": attr_map, "bg": cur_bg, "text_parts": []}
                )

            def handle_data(self, data: str) -> None:
                if self.stack and data.strip():
                    self.stack[-1]["text_parts"].append(data.strip())

            def handle_endtag(self, tag: str) -> None:
                del tag
                if not self.stack:
                    return
                entry = self.stack.pop()
                if len(self.bg_stack) > 1:
                    self.bg_stack.pop()
                txt = " ".join(entry["text_parts"]).strip()
                if txt and entry["tag"] not in {"style", "script"}:
                    entry["text"] = txt
                    self.items.append(entry)

        collector = _DOMCollector()
        collector.feed(tagged)

        nodes: list[SpatialNode] = []
        cursor_y = 24.0
        for idx, item in enumerate(collector.items):
            tag = str(item["tag"])
            attr_map: dict[str, str] = item["attrs"]
            plain = str(item["text"])
            node_id = attr_map.get("data-os-id") or f"{tag}-{idx + 1}"
            style_str = attr_map.get("style", "")
            cls_str = attr_map.get("class", "")
            bg_hex = str(item["bg"])

            fsize = _parse_font_size(tag, style_str, cls_str, float(st.typography.base_size))
            fg_raw = _extract_css_prop(style_str, "color")
            if fg_raw and "var(--os-text-secondary)" in fg_raw:
                fg_hex = st.palette.text_secondary
            elif fg_raw and "var(--os-accent" in fg_raw:
                fg_hex = st.palette.accent_bright
            elif fg_raw and "var(--os-text-primary)" in fg_raw:
                fg_hex = st.palette.text_primary
            else:
                fg_hex = (
                    _normalize_css_color(fg_raw, st.palette.text_primary) or st.palette.text_primary
                )
                if not fg_raw:
                    if "text-secondary" in cls_str:
                        fg_hex = st.palette.text_secondary
                    elif "text-accent" in cls_str:
                        fg_hex = st.palette.accent_bright

            top_override = _extract_px(style_str, "top")
            bottom_override = _extract_px(style_str, "bottom")
            left_override = _extract_px(style_str, "left")
            right_override = _extract_px(style_str, "right")
            margin_top = _extract_px(style_str, "margin-top") or 0.0
            est_w = min(w - 48.0, max(40.0, len(plain) * fsize * 0.56))
            est_lines = max(1, int(np.ceil((len(plain) * fsize * 0.56) / max(80.0, w - 96.0))))
            est_h = max(fsize * 1.3, est_lines * fsize * 1.28)
            if top_override is not None:
                ny = top_override
            elif bottom_override is not None:
                ny = max(0.0, h - bottom_override - est_h)
            else:
                ny = cursor_y + margin_top
            if left_override is not None:
                nx = left_override
            elif right_override is not None:
                nx = max(0.0, w - right_override - est_w)
            else:
                nx = 48.0
            role = _infer_role(
                f"{tag} {node_id} {cls_str}", font_size=fsize, text=plain, y_frac=ny / max(1.0, h)
            )
            nodes.append(
                SpatialNode(
                    node_id=node_id,
                    engine="html",
                    role=role,
                    bounds=Rect(nx, ny, est_w, est_h),
                    z_index=idx + 1,
                    optical_baseline_y=ny + fsize * 0.82,
                    alpha_coverage=1.0,
                    text=plain,
                    font_size=fsize,
                    fg_color=fg_hex,
                    bg_color=bg_hex,
                    is_text=True,
                    metadata={"tag": tag, "class": cls_str},
                )
            )
            if top_override is None and bottom_override is None:
                cursor_y = ny + est_h + 12.0

        # Collect <os-motif> elements so foreground motifs can be checked for text collisions.
        from openstudio.canvas.html_tags import collect_unknown_icon_warnings

        motif_re = re.compile(r"<os-motif\b([^>]*)/?>", flags=re.IGNORECASE)
        attr_kv_re = re.compile(r"""([a-zA-Z_-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
        for m_idx, m in enumerate(motif_re.finditer(tagged)):
            m_attrs = {
                kv.group(1).lower(): (
                    kv.group(2) if kv.group(2) is not None else (kv.group(3) or "")
                )
                for kv in attr_kv_re.finditer(m.group(1) or "")
            }
            m_style = m_attrs.get("style", "")
            m_kind = m_attrs.get("kind", "orbital").strip().lower()
            m_w = float(m_attrs.get("width", min(w, 480.0)))
            m_h = float(m_attrs.get("height", min(h, 480.0)))
            m_op = float(m_attrs.get("opacity", 0.35))
            m_blend = m_attrs.get("blend", "normal").strip().lower()
            exp_role = m_attrs.get("role", "").strip().lower()
            if exp_role in {"backdrop", "foreground", "frame"}:
                m_role = exp_role
            elif (
                m_kind in {"registration_marks", "crop_brackets"}
                and m_w >= w * 0.85
                and m_h >= h * 0.85
            ):
                m_role = "frame"
            elif m_op <= 0.30 or m_blend in {"multiply", "screen", "overlay", "soft-light"}:
                m_role = "backdrop"
            else:
                m_role = "foreground"
            mx = _extract_px(m_style, "left")
            my = _extract_px(m_style, "top")
            nodes.append(
                SpatialNode(
                    node_id=m_attrs.get("data-os-id") or f"motif-{m_idx + 1}",
                    engine="html",
                    role="motif",
                    bounds=Rect(
                        mx if mx is not None else 0.0,
                        my if my is not None else 0.0,
                        m_w,
                        m_h,
                    ),
                    z_index=len(nodes) + 1,
                    alpha_coverage=m_op,
                    is_text=False,
                    metadata={"motif_role": m_role, "motif_kind": m_kind},
                )
            )

        tag_warnings = collect_unknown_icon_warnings(block.markup)
        return cls(
            width=w,
            height=h,
            engine="html",
            nodes=tuple(nodes),
            background=collector.items[0]["bg"] if collector.items else root_bg,
            style_name=st.name,
            metadata={"tag_warnings": tag_warnings} if tag_warnings else {},
        )

    @classmethod
    def from_document(cls, doc: Document) -> SpatialAST:
        """Build a normalized ``SpatialAST`` from a ``Document`` layout solution."""
        from openstudio.document.blocks import Heading, Paragraph
        from openstudio.document.layout import DocumentLayoutSolver

        solved = DocumentLayoutSolver.solve(
            doc.pages,
            doc.size,
            doc.margins,
            auto_paginate=doc.auto_paginate,
        )
        nodes: list[SpatialNode] = []
        for p_idx, page_boxes in enumerate(solved):
            page_bg = doc.pages[p_idx].background if p_idx < len(doc.pages) else "#FFFFFF"
            for b_idx, box in enumerate(page_boxes):
                blk = box.block
                is_txt = isinstance(blk, (Heading, Paragraph))
                txt = getattr(blk, "text", None)
                fsize = float(getattr(blk, "font_size", 18.0 if isinstance(blk, Heading) else 11.0))
                fg = getattr(blk, "color", "#0F172A")
                role = "headline" if isinstance(blk, Heading) else ("body" if is_txt else "card")
                nodes.append(
                    SpatialNode(
                        node_id=f"p{p_idx + 1}_{blk.id}",
                        engine="document",
                        role=role,
                        bounds=box.rect,
                        z_index=b_idx,
                        optical_baseline_y=box.rect.top + fsize * 0.82 if is_txt else None,
                        alpha_coverage=1.0,
                        text=txt,
                        font_size=fsize if is_txt else None,
                        fg_color=fg if is_txt else None,
                        bg_color=page_bg,
                        is_text=is_txt,
                        metadata={"page": p_idx + 1, "block_type": type(blk).__name__},
                    )
                )
        return cls(
            width=doc.size.width,
            height=doc.size.height,
            engine="document",
            nodes=tuple(nodes),
            background="#FFFFFF",
        )


def _sample_under_text(
    canvas: Canvas,
    layer: Any,
    full_rendered: Image.Image,
    fallback_bg: str,
) -> str:
    """Estimate background color immediately behind ``layer`` using underlying shapes/background."""
    from openstudio.canvas.layers import ShapeLayer

    b = layer.bounds
    for other in reversed(canvas.layers):
        if other.z_index >= layer.z_index or not other.visible:
            continue
        if (
            isinstance(other, ShapeLayer)
            and isinstance(other.fill, str)
            and other.bounds.contains(b)
        ):
            return other.fill
    # Fallback to median border pixels around the text box from the composited frame.
    arr = np.asarray(full_rendered.convert("RGBA"), dtype=np.float32)
    h, w = arr.shape[:2]
    x0 = max(0, min(w - 1, int(b.left)))
    y0 = max(0, min(h - 1, int(b.top)))
    if 0 <= x0 < w and 0 <= y0 < h:
        r, g, bl = arr[y0, x0, :3]
        return f"#{int(round(r)):02X}{int(round(g)):02X}{int(round(bl)):02X}"
    r0, g0, b0, _ = parse_hex_color(fallback_bg)
    return f"#{r0:02X}{g0:02X}{b0:02X}"


def _extract_css_prop(style_str: str, prop: str) -> str | None:
    m = re.search(rf"(?:^|;)\s*{re.escape(prop)}\s*:\s*([^;]+)", style_str, flags=re.IGNORECASE)
    return m.group(1).strip() if m else None


def _extract_px(style_str: str, prop: str) -> float | None:
    val = _extract_css_prop(style_str, prop)
    if not val:
        return None
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*px", val, flags=re.IGNORECASE)
    return float(m.group(1)) if m else None


def _parse_font_size(tag: str, style_str: str, cls_str: str, base_size: float) -> float:
    px = _extract_px(style_str, "font-size")
    if px is not None:
        return px
    cls_sizes = {
        "text-xs": 12.0,
        "text-sm": 14.0,
        "text-base": 16.0,
        "text-lg": 20.0,
        "text-xl": 24.0,
        "text-2xl": 30.0,
    }
    for tok in cls_str.split():
        if tok in cls_sizes:
            return cls_sizes[tok]
    tag_sizes = {"h1": 48.0, "h2": 32.0, "h3": 24.0, "h4": 20.0}
    return tag_sizes.get(tag, base_size)


__all__ = ["SpatialAST", "SpatialNode", "inject_data_os_ids"]
