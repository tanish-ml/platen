"""Single-source multi-aspect export (``reformat()``) with orientation-aware reflow."""

from __future__ import annotations

from collections.abc import Sequence

from openstudio.canvas.html_block import HtmlBlock
from openstudio.canvas.layers import GroupLayer, ShapeLayer, TextLayer
from openstudio.canvas.project import Canvas
from openstudio.core.fonts import FontStyle
from openstudio.core.geometry import Anchor
from openstudio.document.doc import Document
from openstudio.styles.core import Style

ASPECT_PRESETS: dict[str, tuple[int, int]] = {
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "4:5": (1080, 1350),
}


def _resolve_bg(source: Canvas | HtmlBlock, style: Style | str | None) -> object:
    if isinstance(source, Canvas):
        return source.background
    if isinstance(style, Style):
        return style.palette.bg_primary
    if isinstance(style, str):
        return Style.get(style).palette.bg_primary
    return source._resolved_style().palette.bg_primary


def _extract_poster_semantics(source: Canvas) -> dict[str, object] | None:
    """Extract structured poster content (eyebrow, title, subtitle, features, CTA) when present."""
    by_id = {layer.id: layer for layer in source.layers}
    title_layer = by_id.get("poster_title")
    if not isinstance(title_layer, TextLayer):
        return None

    eyebrow_txt = by_id.get("poster_eyebrow_text")
    eyebrow_bg = by_id.get("poster_eyebrow_bg")
    sub_layer = by_id.get("poster_subtitle")
    card_layer = by_id.get("poster_card")
    cta_lbl = by_id.get("poster_cta_label")
    cta_bg = by_id.get("poster_cta_bg")

    features: list[tuple[str, str]] = []
    idx = 0
    while f"poster_feat_title_{idx}" in by_id:
        ft = by_id[f"poster_feat_title_{idx}"]
        fd = by_id.get(f"poster_feat_desc_{idx}")
        if isinstance(ft, TextLayer):
            features.append((ft.text, fd.text if isinstance(fd, TextLayer) else ""))
        idx += 1

    surface_col = (
        card_layer.fill
        if isinstance(card_layer, ShapeLayer) and isinstance(card_layer.fill, str)
        else "#1E293B"
    )
    border_col = (
        card_layer.stroke
        if isinstance(card_layer, ShapeLayer) and isinstance(card_layer.stroke, str)
        else "#334155"
    )
    feat_bg_layer = by_id.get("poster_feat_bg_0")
    elevated_col = (
        feat_bg_layer.fill
        if isinstance(feat_bg_layer, ShapeLayer) and isinstance(feat_bg_layer.fill, str)
        else "#111C33"
    )
    accent_col = (
        eyebrow_txt.color
        if isinstance(eyebrow_txt, TextLayer)
        else (
            cta_bg.fill
            if isinstance(cta_bg, ShapeLayer) and isinstance(cta_bg.fill, str)
            else "#38BDF8"
        )
    )
    return {
        "eyebrow": eyebrow_txt.text if isinstance(eyebrow_txt, TextLayer) else None,
        "eyebrow_bg": (
            eyebrow_bg.fill
            if isinstance(eyebrow_bg, ShapeLayer) and isinstance(eyebrow_bg.fill, str)
            else surface_col
        ),
        "title": title_layer.text,
        "title_color": title_layer.color,
        "subtitle": sub_layer.text if isinstance(sub_layer, TextLayer) else None,
        "subtitle_color": sub_layer.color if isinstance(sub_layer, TextLayer) else "#CBD5E1",
        "cta": cta_lbl.text if isinstance(cta_lbl, TextLayer) else None,
        "cta_bg": (
            cta_bg.fill
            if isinstance(cta_bg, ShapeLayer) and isinstance(cta_bg.fill, str)
            else accent_col
        ),
        "cta_fg": cta_lbl.color if isinstance(cta_lbl, TextLayer) else "#0B1120",
        "surface": surface_col,
        "elevated": elevated_col,
        "border": border_col,
        "accent": accent_col,
        "features": features,
    }


def _reflow_semantic_canvas(
    sem: dict[str, object],
    tw: int,
    th: int,
    bg: object,
    cid: str,
) -> Canvas:
    """Reflow a semantic poster into landscape 2-column split or adaptive vertical layout."""
    out = Canvas(tw, th, background=bg, id=cid)  # type: ignore[arg-type]
    is_landscape = tw > th
    eyebrow = sem["eyebrow"]
    title = str(sem["title"])
    title_col = str(sem["title_color"])
    subtitle = sem["subtitle"]
    sub_col = str(sem["subtitle_color"])
    cta = sem["cta"]
    cta_bg = str(sem["cta_bg"])
    cta_fg = str(sem["cta_fg"])
    surface = str(sem["surface"])
    elevated = str(sem["elevated"])
    border = str(sem["border"])
    accent = str(sem["accent"])
    eyebrow_bg = str(sem["eyebrow_bg"])
    features = sem["features"]
    feat_list: list[tuple[str, str]] = features if isinstance(features, list) else []

    with out.transaction(f"reflow_{cid}", validate_bounds=True):
        if is_landscape:
            # True 2-column landscape split: left narrative + CTA, right feature stack.
            margin_x = 112.0
            left_w = tw * 0.45
            right_x = margin_x + left_w + 72.0
            right_w = tw - right_x - margin_x
            cursor_y = 190.0

            if isinstance(eyebrow, str) and eyebrow:
                pill = out.add_pill(
                    eyebrow,
                    x=margin_x,
                    y=cursor_y,
                    bg_color=eyebrow_bg,
                    text_color=accent,
                    border_color=accent,
                    font_size=18,
                    padding_x=24.0,
                    padding_y=11.0,
                    id="poster_eyebrow",
                )
                cursor_y = pill.bounds.bottom + 36.0

            ttl = out.add_text(
                title,
                x=margin_x,
                y=cursor_y,
                font_family="sans",
                font_style=FontStyle.BOLD,
                font_size=82,
                color=title_col,
                max_width=left_w,
                line_height=1.12,
                text_align="left",
                id="poster_title",
            )
            cursor_y = ttl.bounds.bottom + 28.0

            if isinstance(subtitle, str) and subtitle:
                sub = out.add_text(
                    subtitle,
                    x=margin_x,
                    y=cursor_y,
                    font_family="sans",
                    font_size=30,
                    color=sub_col,
                    max_width=left_w,
                    line_height=1.35,
                    text_align="left",
                    id="poster_subtitle",
                )
                cursor_y = sub.bounds.bottom + 48.0

            if isinstance(cta, str) and cta:
                out.add_cta_button(
                    cta,
                    x=margin_x,
                    y=min(th - 160.0, cursor_y),
                    bg_color=cta_bg,
                    text_color=cta_fg,
                    font_size=26,
                    padding_x=38.0,
                    padding_y=18.0,
                    id="poster_cta",
                )

            # Right column hero surface with stacked feature cards.
            card_h = th - 260.0
            card = out.add_shape(
                "rect",
                x=right_x,
                y=130.0,
                width=right_w,
                height=card_h,
                fill=surface,
                stroke=border,
                stroke_width=2.0,
                corner_radius=28.0,
                id="poster_card",
            )
            if feat_list:
                pad = 36.0
                gap = 24.0
                n_f = len(feat_list)
                item_h = (card.height - 2.0 * pad - gap * (n_f - 1)) / float(n_f)
                for idx, (ft_str, fd_str) in enumerate(feat_list):
                    fy = card.y + pad + idx * (item_h + gap)
                    out.add_shape(
                        "rect",
                        x=card.x + pad,
                        y=fy,
                        width=card.width - 2.0 * pad,
                        height=item_h,
                        fill=elevated,
                        stroke=border,
                        stroke_width=1.5,
                        corner_radius=18.0,
                        id=f"poster_feat_bg_{idx}",
                    )
                    ft = out.add_text(
                        ft_str,
                        x=card.x + pad + 28.0,
                        y=fy + 28.0,
                        font_family="mono",
                        font_style=FontStyle.BOLD,
                        font_size=18,
                        color=accent,
                        max_width=card.width - 2.0 * pad - 56.0,
                        id=f"poster_feat_title_{idx}",
                    )
                    if fd_str:
                        out.add_text(
                            fd_str,
                            x=card.x + pad + 28.0,
                            y=ft.bounds.bottom + 18.0,
                            font_family="sans",
                            font_size=26,
                            color=title_col,
                            max_width=card.width - 2.0 * pad - 56.0,
                            line_height=1.35,
                            id=f"poster_feat_desc_{idx}",
                        )
            return out

        # Square (1:1), Portrait (4:5), and Vertical Reel (9:16) adaptive vertical layout.
        is_square = tw == th
        is_tall = th >= int(tw * 1.6)
        top_margin = 56.0 if is_square else (150.0 if is_tall else 84.0)
        bottom_margin = 56.0 if is_square else (150.0 if is_tall else 96.0)
        title_size = 64 if is_square else (80 if is_tall else 72)
        sub_size = 24 if is_square else (30 if is_tall else 26)
        gap_md = 24.0 if is_square else (52.0 if is_tall else 36.0)
        card_w = tw - 160.0

        anchor_prev: GroupLayer | TextLayer | ShapeLayer | None = None
        if isinstance(eyebrow, str) and eyebrow:
            pill = out.add_pill(
                eyebrow,
                bg_color=eyebrow_bg,
                text_color=accent,
                border_color=accent,
                font_size=16 if is_square else 18,
                padding_x=22.0,
                padding_y=10.0,
                id="poster_eyebrow",
            )
            out.align_to(pill.id, anchor=Anchor.TOP_CENTER, margin=top_margin)
            anchor_prev = pill

        ttl = out.add_text(
            title,
            font_family="sans",
            font_style=FontStyle.BOLD,
            font_size=title_size,
            color=title_col,
            max_width=card_w,
            text_align="center",
            id="poster_title",
        )
        if anchor_prev is not None:
            out.place_below(ttl.id, anchor_prev.id, gap=gap_md, align="center")
        else:
            out.align_to(ttl.id, anchor=Anchor.TOP_CENTER, margin=top_margin)
        anchor_prev = ttl

        if isinstance(subtitle, str) and subtitle:
            sub = out.add_text(
                subtitle,
                font_family="sans",
                font_size=sub_size,
                color=sub_col,
                max_width=card_w - 60.0,
                text_align="center",
                id="poster_subtitle",
            )
            out.place_below(sub.id, anchor_prev.id, gap=gap_md * 0.75, align="center")
            anchor_prev = sub

        btn: GroupLayer | None = None
        if isinstance(cta, str) and cta:
            btn = out.add_cta_button(
                cta,
                bg_color=cta_bg,
                text_color=cta_fg,
                font_size=22 if is_square else 26,
                padding_x=34.0,
                padding_y=16.0,
                id="poster_cta",
            )
            out.align_to(btn.id, anchor=Anchor.BOTTOM_CENTER, margin=bottom_margin)

        if feat_list:
            top_y = anchor_prev.bounds.bottom + gap_md
            bot_limit = (btn.bounds.top - gap_md) if btn is not None else (th - bottom_margin)
            card_h = max(220.0, min(640.0 if is_tall else 380.0, bot_limit - top_y))
            card = out.add_shape(
                "rect",
                x=(tw - card_w) / 2.0,
                y=top_y + max(0.0, (bot_limit - top_y - card_h) / 2.0),
                width=card_w,
                height=card_h,
                fill=surface,
                stroke=border,
                stroke_width=2.0,
                corner_radius=24.0,
                id="poster_card",
            )
            pad = 28.0
            gap = 20.0
            if is_tall:
                # Stack vertically inside tall 9:16 card for comfortable readable line lengths.
                n_f = len(feat_list)
                item_h = (card.height - 2.0 * pad - gap * (n_f - 1)) / float(n_f)
                for idx, (ft_str, fd_str) in enumerate(feat_list):
                    fy = card.y + pad + idx * (item_h + gap)
                    out.add_shape(
                        "rect",
                        x=card.x + pad,
                        y=fy,
                        width=card.width - 2.0 * pad,
                        height=item_h,
                        fill=elevated,
                        stroke=border,
                        stroke_width=1.5,
                        corner_radius=16.0,
                        id=f"poster_feat_bg_{idx}",
                    )
                    ft = out.add_text(
                        ft_str,
                        x=card.x + pad + 24.0,
                        y=fy + 26.0,
                        font_family="mono",
                        font_style=FontStyle.BOLD,
                        font_size=18,
                        color=accent,
                        max_width=card.width - 2.0 * pad - 48.0,
                        id=f"poster_feat_title_{idx}",
                    )
                    if fd_str:
                        out.add_text(
                            fd_str,
                            x=card.x + pad + 24.0,
                            y=ft.bounds.bottom + 16.0,
                            font_family="sans",
                            font_size=26,
                            color=title_col,
                            max_width=card.width - 2.0 * pad - 48.0,
                            line_height=1.35,
                            id=f"poster_feat_desc_{idx}",
                        )
            else:
                n_cols = min(2, len(feat_list))
                col_w = (card.width - 2.0 * pad - gap * (n_cols - 1)) / float(n_cols)
                for idx, (ft_str, fd_str) in enumerate(feat_list[:2]):
                    fx = card.x + pad + idx * (col_w + gap)
                    fy = card.y + pad
                    out.add_shape(
                        "rect",
                        x=fx,
                        y=fy,
                        width=col_w,
                        height=card.height - 2.0 * pad,
                        fill=elevated,
                        stroke=border,
                        stroke_width=1.5,
                        corner_radius=16.0,
                        id=f"poster_feat_bg_{idx}",
                    )
                    ft = out.add_text(
                        ft_str,
                        x=fx + 22.0,
                        y=fy + 24.0,
                        font_family="mono",
                        font_style=FontStyle.BOLD,
                        font_size=15 if is_square else 16,
                        color=accent,
                        max_width=col_w - 44.0,
                        id=f"poster_feat_title_{idx}",
                    )
                    if fd_str:
                        out.add_text(
                            fd_str,
                            x=fx + 22.0,
                            y=ft.bounds.bottom + 14.0,
                            font_family="sans",
                            font_size=20 if is_square else 22,
                            color=title_col,
                            max_width=col_w - 44.0,
                            line_height=1.32,
                            id=f"poster_feat_desc_{idx}",
                        )
    return out


def reformat(
    source: Canvas | HtmlBlock,
    *,
    targets: Sequence[str] = ("1:1", "16:9", "9:16", "A4"),
    style: Style | str | None = None,
    title: str | None = None,
) -> dict[str, Canvas | Document]:
    """Compile a single ``Canvas`` or ``HtmlBlock`` into multiple aspect ratios and A4 PDF.

    Parameters
    ----------
    source : Canvas or HtmlBlock
        Single-source scene definition to adapt across formats.
    targets : Sequence[str], default=("1:1", "16:9", "9:16", "A4")
        Target aspect ratios (``"1:1"``, ``"16:9"``, ``"9:16"``, ``"4:5"``) and/or ``"A4"``.
    style : Style or str or None, default=None
        Optional ``Style`` override applied when re-compiling ``HtmlBlock`` or ``A4`` wrappers.
    title : str or None, default=None
        Optional document title used when generating an ``"A4"`` PDF output.

    Returns
    -------
    dict[str, Canvas | Document]
        Mapping from each requested target key to its deterministically compiled artifact.
    """
    outputs: dict[str, Canvas | Document] = {}
    base_bg = _resolve_bg(source, style)
    semantics = _extract_poster_semantics(source) if isinstance(source, Canvas) else None
    source_img = (
        source.render_image() if (isinstance(source, Canvas) and semantics is None) else None
    )

    for raw_target in targets:
        key = (
            raw_target.strip().upper() if raw_target.strip().upper() == "A4" else raw_target.strip()
        )
        if key == "A4":
            doc_title = title or (source.id if isinstance(source, Canvas) else "OpenStudio Export")
            doc = Document(size="A4", margins=48.0, title=doc_title, id=f"reformat_a4_{doc_title}")
            embed_canvas = (
                source
                if isinstance(source, Canvas)
                else _html_to_canvas(source, 1080, 1080, base_bg, style=style, cid="a4_embed")
            )
            with doc.transaction("reformat_a4", validate_layout=True):
                doc.set_footer("Page {page} of {total}", align="center")
                doc.add_heading(doc_title, level=1)
                doc.add_canvas_embed(embed_canvas, width=480.0, align="center")
            outputs[key] = doc
            continue

        if key not in ASPECT_PRESETS:
            valid = ", ".join([*ASPECT_PRESETS.keys(), "A4"])
            raise ValueError(
                f"Unsupported reformat target {raw_target!r}; expected one of [{valid}]."
            )

        tw, th = ASPECT_PRESETS[key]
        slug = key.replace(":", "x")
        if isinstance(source, HtmlBlock):
            outputs[key] = _html_to_canvas(
                source, tw, th, base_bg, style=style, cid=f"reformat_{slug}"
            )
        elif semantics is not None:
            outputs[key] = _reflow_semantic_canvas(
                semantics, tw, th, base_bg, cid=f"{source.id}_{slug}"
            )
        else:
            assert source_img is not None
            out_canvas = Canvas(
                tw,
                th,
                background=base_bg,  # type: ignore[arg-type]
                id=f"{source.id}_{slug}",
            )
            pad = max(32.0, min(tw, th) * 0.05)
            avail_w = tw - 2.0 * pad
            avail_h = th - 2.0 * pad
            scale = min(avail_w / max(1, source_img.width), avail_h / max(1, source_img.height))
            fit_w = max(1.0, source_img.width * scale)
            fit_h = max(1.0, source_img.height * scale)
            with out_canvas.transaction(f"reformat_{slug}", validate_bounds=True):
                layer = out_canvas.add_image(
                    source_img,
                    x=0.0,
                    y=0.0,
                    width=fit_w,
                    height=fit_h,
                    fit="contain",
                    id="reformatted_scene",
                )
                out_canvas.align_to(layer.id, anchor=Anchor.CENTER)
            outputs[key] = out_canvas

    return outputs


def _html_to_canvas(
    block: HtmlBlock,
    width: int,
    height: int,
    bg: object,
    *,
    style: Style | str | None,
    cid: str,
) -> Canvas:
    """Re-compile an ``HtmlBlock`` natively at target ``(width, height)`` viewport."""
    pad = max(24, min(width, height) // 16)
    inner_w = max(64, width - 2 * pad)
    inner_h = max(64, height - 2 * pad)
    recompiled = HtmlBlock(
        markup=block.markup,
        width=inner_w,
        height=inner_h,
        style=style if style is not None else block.style,
        css_vars=dict(block.css_vars),
        audit_dom=block.audit_dom,
        use_cache=block.use_cache,
    )
    img = recompiled.render_image()
    canvas = Canvas(width, height, background=bg, id=cid)  # type: ignore[arg-type]
    with canvas.transaction(f"mount_{cid}", validate_bounds=True):
        layer = canvas.add_image(
            img, x=float(pad), y=float(pad), width=float(inner_w), height=float(inner_h), id="html"
        )
        canvas.align_to(layer.id, anchor=Anchor.CENTER)
    return canvas


__all__ = ["ASPECT_PRESETS", "reformat"]
