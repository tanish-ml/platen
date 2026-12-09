"""Live Python SDK code emitter turning OpenStudio state into runnable Python scripts."""

from __future__ import annotations

from typing import Any

from openstudio.canvas.project import Canvas
from openstudio.document.doc import Document
from openstudio.timeline.sequence import Timeline


def _emit_canvas_code(state: dict[str, Any]) -> str:
    """Emit clean, runnable ``openstudio.Canvas`` Python code from a state snapshot."""
    cid = str(state.get("id", "canvas_1"))
    w = int(state.get("width", 1280))
    h = int(state.get("height", 720))
    bg = state.get("background", "#0F172A")
    bg_expr = repr(bg) if isinstance(bg, str) else '"#0F172A"'

    lines: list[str] = [
        "from openstudio import Canvas, FontStyle, TextSpan",
        "",
        f"canvas = Canvas(width={w}, height={h}, background={bg_expr}, id={cid!r})",
        'with canvas.transaction("studio_sync", validate_bounds=True):',
    ]

    layers = state.get("layers", [])
    if not layers:
        lines.append("    pass")
    for layer in layers:
        ltype = layer.get("type")
        lid = str(layer.get("id", "layer"))
        x = round(float(layer.get("x", 0.0)), 2)
        y = round(float(layer.get("y", 0.0)), 2)
        lw = round(float(layer.get("width", 100.0)), 2)
        lh = round(float(layer.get("height", 100.0)), 2)
        op = round(float(layer.get("opacity", 1.0)), 3)

        if ltype == "ShapeLayer":
            kind = str(layer.get("shape_kind", "rect"))
            fill = layer.get("fill", "#38BDF8")
            fill_expr = repr(fill) if isinstance(fill, str) else '"#38BDF8"'
            cr = round(float(layer.get("corner_radius", 0.0)), 2)
            lines.append(
                f"    canvas.add_shape({kind!r}, x={x}, y={y}, width={lw}, height={lh}, "
                f"fill={fill_expr}, corner_radius={cr}, opacity={op}, id={lid!r})"
            )
        elif ltype == "TextLayer":
            txt = str(layer.get("text", ""))
            fs = int(layer.get("font_size", 32))
            col = str(layer.get("color", "#F8FAFC"))
            lines.append(
                f"    canvas.add_text({txt!r}, x={x}, y={y}, font_size={fs}, "
                f"color={col!r}, opacity={op}, id={lid!r})"
            )
        elif ltype == "RichTextLayer":
            spans = layer.get("spans", [])
            span_exprs = [
                f"TextSpan({sp.get('text', '')!r}, color={sp.get('color')!r})" for sp in spans
            ]
            fs = int(layer.get("font_size", 32))
            lines.append(
                f"    canvas.add_rich_text([{', '.join(span_exprs)}], x={x}, y={y}, "
                f"font_size={fs}, opacity={op}, id={lid!r})"
            )
        elif ltype == "PathLayer":
            pts = [tuple(p) for p in layer.get("points", [])]
            stroke = layer.get("stroke", "#38BDF8")
            sw = round(float(layer.get("stroke_width", 3.0)), 2)
            lines.append(
                f"    canvas.add_path(points={pts!r}, stroke={stroke!r}, "
                f"stroke_width={sw}, opacity={op}, id={lid!r})"
            )

    lines.append("")
    lines.append(f'canvas.export_png("workspace/{cid}.png")')
    return "\n".join(lines) + "\n"


def _emit_document_code(state: dict[str, Any]) -> str:
    """Emit clean, runnable ``openstudio.Document`` Python code from a state snapshot."""
    did = str(state.get("id", "doc_1"))
    title = str(state.get("title", "Untitled Document"))
    size_name = str((state.get("size") or {}).get("name", "A4"))
    lines: list[str] = [
        "from openstudio import Document",
        "",
        f"doc = Document(size={size_name!r}, title={title!r}, id={did!r})",
        'with doc.transaction("studio_sync", validate_layout=True):',
    ]
    block_count = 0
    for p_idx, page in enumerate(state.get("pages", [])):
        if p_idx > 0:
            lines.append(f"    doc.add_page(background={page.get('background', '#FFFFFF')!r})")
        for blk in page.get("blocks", []):
            btype = blk.get("type")
            bid = str(blk.get("id", "blk"))
            if btype == "Heading":
                lines.append(
                    f"    doc.add_heading({blk.get('text', '')!r}, "
                    f"level={int(blk.get('level', 1))}, id={bid!r})"
                )
                block_count += 1
            elif btype == "Paragraph":
                link = blk.get("link_url")
                extra = f", link_url={link!r}" if link else ""
                lines.append(f"    doc.add_paragraph({blk.get('text', '')!r}{extra}, id={bid!r})")
                block_count += 1
            elif btype == "BulletList":
                lines.append(f"    doc.add_bullet_list({list(blk.get('items', []))!r}, id={bid!r})")
                block_count += 1
            elif btype == "Table":
                lines.append(
                    f"    doc.add_table(headers={list(blk.get('headers', []))!r}, "
                    f"rows={list(blk.get('rows', []))!r}, id={bid!r})"
                )
                block_count += 1
            elif btype == "MetricStrip":
                metrics = [tuple(m) for m in blk.get("metrics", [])]
                lines.append(f"    doc.add_metric_strip({metrics!r}, id={bid!r})")
                block_count += 1
            elif btype == "Footnote":
                lines.append(
                    f"    doc.add_footnote({blk.get('ref_id', '1')!r}, "
                    f"{blk.get('text', '')!r}, id={bid!r})"
                )
                block_count += 1
    if block_count == 0:
        lines.append("    pass")
    lines.append("")
    lines.append(f'doc.export_pdf("workspace/{did}.pdf")')
    return "\n".join(lines) + "\n"


def _emit_timeline_code(state: dict[str, Any]) -> str:
    """Emit clean, runnable ``openstudio.Timeline`` Python code from a state snapshot."""
    tid = str(state.get("id", "timeline_1"))
    w = int(state.get("width", 1280))
    h = int(state.get("height", 720))
    fps = int(state.get("fps", 30))
    lines: list[str] = [
        "from openstudio import Timeline",
        "",
        f"timeline = Timeline(width={w}, height={h}, fps={fps}, id={tid!r})",
        'with timeline.transaction("studio_sync"):',
    ]
    emitted = 0
    for track in state.get("tracks", []):
        tr_id = str(track.get("id", "main"))
        lines.append(f"    tr = timeline.add_track({tr_id!r})")
        for clip in track.get("clips", []):
            cid = str(clip.get("id", "clip"))
            dur = round(float(clip.get("duration", 1.0)), 3)
            lines.append(f'    tr.append_clip("#38BDF8", duration={dur}, id={cid!r})')
            emitted += 1
    if emitted == 0:
        lines.append("    pass")
    lines.append("")
    lines.append(f'timeline.export_mp4("workspace/{tid}.mp4")')
    return "\n".join(lines) + "\n"


def emit_python_code(target: Canvas | Document | Timeline | dict[str, Any]) -> str:
    """Serialize an OpenStudio artifact or ``inspect_state()`` dict into runnable Python code.

    Parameters
    ----------
    target : Canvas or Document or Timeline or dict[str, Any]
        Live OpenStudio artifact or serialized state snapshot dictionary.

    Returns
    -------
    str
        Clean, self-contained Python SDK script reproducing the artifact state.
    """
    state: dict[str, Any] = (
        target.inspect_state() if isinstance(target, (Canvas, Document, Timeline)) else target
    )
    kind = str(state.get("kind", "canvas"))
    if kind == "document":
        return _emit_document_code(state)
    if kind == "timeline":
        return _emit_timeline_code(state)
    return _emit_canvas_code(state)


__all__ = ["emit_python_code"]
