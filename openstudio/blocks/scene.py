"""Declarative ``Scene`` and ``Scene.from_spec()`` compiler for low-token agent authoring."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openstudio.blocks.components import (
    AsymmetricGrid,
    BentoGrid,
    CalloutBanner,
    ChartPanel,
    ComparisonTable,
    DoubleBorderFrame,
    DraftingFrame,
    EditorialMasthead,
    EquationCard,
    FooterBar,
    GalleryStrip,
    HeroIllustrationBlock,
    MetricRow,
    QuotePanel,
    SpecGrid,
    SplitHero,
    TimelineStrip,
)
from openstudio.canvas.html_block import HtmlBlock
from openstudio.canvas.project import Canvas
from openstudio.canvas.reformat import ASPECT_PRESETS
from openstudio.cookbook.planner import plan_design
from openstudio.styles.core import Style


def _build_block_from_dict(raw: Mapping[str, Any]) -> Any:
    """Instantiate one of the 12 semantic blocks from a declarative spec dictionary."""
    btype = str(raw.get("type", "")).strip()
    if btype == "EditorialMasthead":
        return EditorialMasthead(
            title=str(raw.get("title", "Untitled")),
            eyebrow=str(raw.get("eyebrow", "")),
            subtitle=str(raw.get("subtitle", "")),
            meta_right=str(raw.get("meta_right", "")),
            icon_name=str(raw.get("icon_name", "sparkles")),
        )
    if btype == "SplitHero":
        return SplitHero(
            title=str(raw.get("title", "")),
            subtitle=str(raw.get("subtitle", "")),
            eyebrow=str(raw.get("eyebrow", "")),
            cta=str(raw.get("cta", "")),
            motif_kind=str(raw.get("motif_kind", "orbital_arcs")),
            boolean_shapes=str(raw["boolean_shapes"]) if raw.get("boolean_shapes") else None,
        )
    if btype == "BentoGrid":
        cards = tuple(dict(c) for c in raw.get("cards", []))
        return BentoGrid(cards=cards, columns=int(raw.get("columns", 2)))
    if btype == "MetricRow":
        metrics = tuple(
            (str(m[0]), str(m[1]), str(m[2]) if len(m) > 2 else "") for m in raw.get("metrics", [])
        )
        return MetricRow(metrics=metrics)
    if btype == "ComparisonTable":
        return ComparisonTable(
            headers=tuple(str(h) for h in raw.get("headers", [])),
            rows=tuple(tuple(str(c) for c in r) for r in raw.get("rows", [])),
            title=str(raw.get("title", "")),
        )
    if btype == "EquationCard":
        return EquationCard(
            tex=str(raw.get("tex", "E = mc^2")),
            label=str(raw.get("label", "EQUATION")),
            caption=str(raw.get("caption", "")),
        )
    if btype == "TimelineStrip":
        steps = tuple((str(s[0]), str(s[1])) for s in raw.get("steps", []))
        return TimelineStrip(steps=steps)
    if btype == "CalloutBanner":
        return CalloutBanner(
            title=str(raw.get("title", "")),
            body=str(raw.get("body", "")),
            icon_name=str(raw.get("icon_name", "zap")),
        )
    if btype == "SpecGrid":
        specs = tuple((str(s[0]), str(s[1])) for s in raw.get("specs", []))
        return SpecGrid(specs=specs, columns=int(raw.get("columns", 2)))
    if btype == "GalleryStrip":
        items = tuple(dict(it) for it in raw.get("items", []))
        return GalleryStrip(items=items)
    if btype == "QuotePanel":
        return QuotePanel(
            quote=str(raw.get("quote", "")),
            attribution=str(raw.get("attribution", "")),
        )
    if btype == "FooterBar":
        return FooterBar(
            left=str(raw.get("left", "")),
            center=str(raw.get("center", "")),
            right=str(raw.get("right", "")),
        )
    if btype == "AsymmetricGrid":
        return AsymmetricGrid(
            left_html=str(raw.get("left_html", "")),
            right_html=str(raw.get("right_html", "")),
            ratio=str(raw.get("ratio", "1.618fr 1fr")),
            gap=int(raw.get("gap", 24)),
        )
    if btype == "HeroIllustrationBlock":
        return HeroIllustrationBlock(
            kind=str(raw.get("kind", "orbital_trajectory")),
            caption=str(raw.get("caption", "")),
            scale_bar=str(raw.get("scale_bar", "")),
            coord_tag=str(raw.get("coord_tag", "")),
            width=int(raw.get("width", 480)),
            height=int(raw.get("height", 340)),
            seed=int(raw.get("seed", 42)),
            detail=str(raw.get("detail", "medium")),
        )
    if btype == "ChartPanel":
        raw_data = raw.get("data")
        return ChartPanel(
            chart_type=str(raw.get("chart_type", "line")),
            data=dict(raw_data) if isinstance(raw_data, Mapping) else None,
            eyebrow=str(raw.get("eyebrow", "")),
            title=str(raw.get("title", "")),
            finding=str(raw.get("finding", "")),
            source=str(raw.get("source", "")),
            width=int(raw.get("width", 680)),
            height=int(raw.get("height", 300)),
        )
    if btype == "DraftingFrame":
        return DraftingFrame(
            title_block=str(raw.get("title_block", "OPENSTUDIO ISO-A4")),
            code=str(raw.get("code", "DWG-01")),
            scale=str(raw.get("scale", "1:1")),
        )
    if btype == "DoubleBorderFrame":
        return DoubleBorderFrame(
            label=str(raw.get("label", "")),
            inset=int(raw.get("inset", 16)),
        )
    raise ValueError(f"Unknown block type {btype!r} in Scene.from_spec().")


@dataclass(slots=True)
class Scene:
    """Declarative multi-block design scene compilable from JSON/dict specs.

    Enables both compact local models and frontier agents to assemble museum-grade
    posters, infographics, and briefs in ~30-60 tokens of structured intent without
    hand-writing raw HTML/CSS.
    """

    blocks: list[Any]
    style: Style = field(default_factory=lambda: Style.get("MidnightPro"))
    width: int = 1080
    height: int = 1350
    motif: dict[str, Any] | None = None
    shader: dict[str, Any] | None = None
    auto_fix: bool = False
    id: str = "scene"

    @classmethod
    def from_spec(cls, spec: Mapping[str, Any] | str | Path) -> Scene:
        """Build a ``Scene`` from a Python ``dict``, JSON string, or ``.json`` file path."""
        data: Mapping[str, Any]
        if isinstance(spec, Path):
            data = json.loads(spec.read_text(encoding="utf-8"))
        elif isinstance(spec, str):
            stripped = spec.strip()
            if stripped.startswith("{"):
                data = json.loads(stripped)
            else:
                data = json.loads(Path(stripped).read_text(encoding="utf-8"))
        else:
            data = spec

        raw_style = data.get("style")
        if isinstance(raw_style, Style):
            resolved_style = raw_style
        elif isinstance(raw_style, str):
            resolved_style = Style.get(raw_style)
        elif data.get("intent"):
            resolved_style = plan_design(
                str(data["intent"]), medium=str(data.get("medium", "poster"))
            ).style
        else:
            resolved_style = Style.get("MidnightPro")

        aspect = str(data.get("aspect", "")).strip()
        if aspect in ASPECT_PRESETS:
            default_w, default_h = ASPECT_PRESETS[aspect]
        else:
            default_w, default_h = 1080, 1350

        w = int(data.get("width", default_w))
        h = int(data.get("height", default_h))
        blocks = [_build_block_from_dict(b) for b in data.get("blocks", [])]
        return cls(
            blocks=blocks,
            style=resolved_style,
            width=w,
            height=h,
            motif=dict(data["motif"]) if isinstance(data.get("motif"), Mapping) else None,
            shader=dict(data["shader"]) if isinstance(data.get("shader"), Mapping) else None,
            auto_fix=bool(data.get("auto_fix", False)),
            id=str(data.get("id", "scene")),
        )

    def to_html_block(self, *, width: int | None = None, height: int | None = None) -> HtmlBlock:
        """Compile this ``Scene`` into an orientation-aware ``HtmlBlock``."""
        w = width if width is not None else self.width
        h = height if height is not None else self.height
        landscape = w > h
        pad = 44 if landscape else 56

        frame_blocks = [
            blk for blk in self.blocks if isinstance(blk, (DraftingFrame, DoubleBorderFrame))
        ]
        flow_blocks = [
            blk for blk in self.blocks if not isinstance(blk, (DraftingFrame, DoubleBorderFrame))
        ]
        pad_top = pad
        pad_right = pad
        pad_bottom = pad
        pad_left = pad
        for fblk in frame_blocks:
            ft, fr, fb, fl = fblk.safe_area_insets()
            pad_top = max(pad_top, ft)
            pad_right = max(pad_right, fr)
            pad_bottom = max(pad_bottom, fb)
            pad_left = max(pad_left, fl)

        motif_html = ""
        if self.motif:
            mk = self.motif.get("kind", "orbital_arcs")
            mw = int(self.motif.get("width", int(min(w, h) * 0.45)))
            mh = int(self.motif.get("height", mw))
            mop = float(self.motif.get("opacity", 0.22))
            mblend = str(self.motif.get("blend", "screen"))
            m_top = pad_top if frame_blocks else -24
            m_right = pad_right if frame_blocks else -32
            motif_html = (
                f'<div style="position:absolute;right:{m_right}px;top:{m_top}px;'
                'pointer-events:none;z-index:1;">'
                f'<os-motif kind="{mk}" width="{mw}" height="{mh}" '
                f'opacity="{mop:.2f}" blend="{mblend}" /></div>'
            )

        shader_html = ""
        if self.shader:
            sk = self.shader.get("kind", "grain")
            sop = float(self.shader.get("opacity", 0.18))
            sblend = str(self.shader.get("blend", "multiply"))
            shader_html = f'<os-shader kind="{sk}" opacity="{sop:.2f}" blend="{sblend}" />'

        frame_html = "".join(blk.to_html(landscape=landscape) for blk in frame_blocks)
        rendered_blocks = [blk.to_html(landscape=landscape) for blk in flow_blocks]
        if landscape and len(rendered_blocks) >= 3:
            # True 2-column responsive reflow for landscape (16:9) targets.
            top_html = rendered_blocks[0]
            mid_blocks = rendered_blocks[1:-1]
            bot_html = rendered_blocks[-1]
            mid_cols = 2 if len(mid_blocks) >= 2 else 1
            body_html = (
                f"{top_html}"
                f'<div class="grid gap-4" style="grid-template-columns:repeat({mid_cols},'
                f'minmax(0,1fr));align-items:start;">{"".join(mid_blocks)}</div>'
                f"{bot_html}"
            )
        else:
            body_html = "".join(rendered_blocks)

        markup = (
            '<div class="relative w-full h-full overflow-hidden flex flex-col '
            'justify-between bg-primary" '
            f'style="padding:{pad_top}px {pad_right}px {pad_bottom}px {pad_left}px;'
            f'gap:{18 if landscape else 24}px;box-sizing:border-box;">'
            f"{motif_html}"
            f"{frame_html}"
            f'<div class="flex flex-col justify-between h-full" '
            f'style="position:relative;z-index:10;gap:{16 if landscape else 22}px;">'
            f"{body_html}</div>"
            f"{shader_html}</div>"
        )
        block = HtmlBlock(
            markup=markup,
            width=w,
            height=h,
            style=self.style,
            audit_dom=False,
        )
        if self.auto_fix:
            from openstudio.compiler.autofix import auto_fix_html_block

            block, _ = auto_fix_html_block(block)
        return block

    def render_canvas(self, *, width: int | None = None, height: int | None = None) -> Canvas:
        """Render this ``Scene`` onto a deterministic ``Canvas``."""
        w = width if width is not None else self.width
        h = height if height is not None else self.height
        hb = self.to_html_block(width=w, height=h)
        canvas = Canvas(w, h, background=self.style.palette.bg_primary, id=self.id)
        with canvas.transaction(f"render_{self.id}", validate_bounds=False):
            canvas.add_image(
                hb.render_image(),
                x=0.0,
                y=0.0,
                width=float(w),
                height=float(h),
                id=f"{self.id}_html",
            )
        return canvas

    def export_png(self, path: str | Path) -> Path:
        """Compile and export this ``Scene`` directly to a lossless PNG file."""
        return self.render_canvas().export_png(path)

    def reformat(
        self,
        *,
        targets: Sequence[str] = ("1:1", "16:9", "9:16", "4:5"),
    ) -> dict[str, Canvas]:
        """Reflow this ``Scene`` natively across multiple aspect ratios without letterboxing."""
        out: dict[str, Canvas] = {}
        for target in targets:
            w, h = ASPECT_PRESETS.get(target, (self.width, self.height))
            out[target] = self.render_canvas(width=w, height=h)
        return out

    def to_document(self, *, size: str = "A4", title: str | None = None) -> Any:
        """Compile this ``Scene`` into a multi-page ``Document`` for Typst PDF export."""
        from openstudio.charts.core import BarChart, LineChart
        from openstudio.document.doc import Document

        doc_title = title or self.id.replace("_", " ").title()
        doc = Document(size=size, title=doc_title)
        with doc.transaction(f"scene_to_doc_{self.id}"):
            for blk in self.blocks:
                if isinstance(blk, (EditorialMasthead, SplitHero)):
                    doc.add_heading(blk.title, level=1)
                    if blk.subtitle:
                        doc.add_paragraph(blk.subtitle)
                elif isinstance(blk, MetricRow):
                    doc.add_metric_strip(list(blk.metrics))
                elif isinstance(blk, ComparisonTable):
                    doc.add_table(list(blk.headers), [list(r) for r in blk.rows])
                elif isinstance(blk, BentoGrid):
                    for card in blk.cards:
                        doc.add_callout(
                            title=str(card.get("title", "")),
                            body=str(card.get("body", "")),
                        )
                elif isinstance(blk, QuotePanel):
                    doc.add_callout(title=blk.attribution or "Quote", body=blk.quote)
                elif isinstance(blk, CalloutBanner):
                    doc.add_callout(title=blk.title, body=blk.body)
                elif isinstance(blk, EquationCard):
                    doc.add_paragraph(f"$${blk.tex}$$")
                elif isinstance(blk, SpecGrid):
                    doc.add_table(["Specification", "Value"], [[k, v] for k, v in blk.specs])
                elif isinstance(blk, ChartPanel) and blk.data:
                    if blk.chart_type == "bar":
                        ch: Any = BarChart.from_df(
                            blk.data,
                            title=blk.title or None,
                            y_auto_domain=True,
                            style=self.style,
                            width=640,
                            height=300,
                        )
                    else:
                        ch = LineChart.from_df(
                            blk.data,
                            title=blk.title or None,
                            y_auto_domain=True,
                            style=self.style,
                            width=640,
                            height=300,
                        )
                    doc.add_canvas_embed(ch, width=440.0, caption=blk.finding or blk.title or None)
                elif isinstance(blk, HeroIllustrationBlock):
                    hb_c = Canvas(
                        blk.width,
                        blk.height,
                        background=self.style.palette.bg_primary,
                        id=f"ill_{blk.kind}",
                    )
                    with hb_c.transaction("ill", validate_bounds=False):
                        hb_c.add_html_block(
                            f'<os-illustration kind="{blk.kind}" width="{blk.width}" '
                            f'height="{blk.height}" seed="{blk.seed}" detail="{blk.detail}" />',
                            x=0,
                            y=0,
                            width=blk.width,
                            height=blk.height,
                            style=self.style,
                            audit_dom=False,
                            id="ill_html",
                        )
                    doc.add_canvas_embed(hb_c, width=380.0, caption=blk.caption or None)
        return doc


__all__ = ["Scene"]
