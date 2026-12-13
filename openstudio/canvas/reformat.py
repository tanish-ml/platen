"""Single-source multi-aspect export (``reformat()``) for 1:1, 16:9, 9:16, and A4 PDF."""

from __future__ import annotations

from collections.abc import Sequence

from openstudio.canvas.html_block import HtmlBlock
from openstudio.canvas.project import Canvas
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

    # Pre-render Canvas once for lossless proportional placement across aspect ratios.
    source_img = source.render_image() if isinstance(source, Canvas) else None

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
