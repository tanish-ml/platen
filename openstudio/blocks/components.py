"""Twelve token-locked, responsive semantic layout blocks for ``Scene.from_spec()``."""

from __future__ import annotations

import html as html_lib
from dataclasses import dataclass
from typing import Any


def _esc(val: Any) -> str:
    return html_lib.escape(str(val))


@dataclass(frozen=True, slots=True)
class EditorialMasthead:
    """Top publication masthead with eyebrow, icon, display title, and right metadata."""

    title: str
    eyebrow: str = ""
    subtitle: str = ""
    meta_right: str = ""
    icon_name: str = "sparkles"

    def to_html(self, *, landscape: bool = False) -> str:
        """Render token-locked masthead HTML adapting headline size to orientation."""
        h_size = 54 if landscape else 72
        sub_html = (
            f'<p style="font-size:{18 if landscape else 22}px;line-height:1.45;'
            f'color:var(--os-text-secondary);max-width:740px;margin-top:12px;">'
            f"{_esc(self.subtitle)}</p>"
            if self.subtitle
            else ""
        )
        return (
            '<header style="border-bottom:1.5px solid var(--os-border-subtle);'
            'padding-bottom:18px;">'
            '<div class="flex items-center justify-between mb-3">'
            '<div class="flex items-center gap-2 font-mono text-xs uppercase tracking-widest '
            f'text-accent"><os-icon name="{_esc(self.icon_name)}" size="16" />'
            f"<span>{_esc(self.eyebrow)}</span></div>"
            f'<div class="font-mono text-xs text-secondary">{_esc(self.meta_right)}</div>'
            "</div>"
            f'<h1 style="font-family:var(--os-font-heading);font-size:{h_size}px;'
            f'line-height:1.04;color:var(--os-text-primary);">{_esc(self.title)}</h1>'
            f"{sub_html}</header>"
        )


@dataclass(frozen=True, slots=True)
class SplitHero:
    """Two-column hero pairing editorial copy on the left with a motif or boolean on the right."""

    title: str
    subtitle: str = ""
    eyebrow: str = ""
    cta: str = ""
    motif_kind: str = "orbital_arcs"
    boolean_shapes: str | None = None

    def to_html(self, *, landscape: bool = False) -> str:
        """Render responsive two-column hero HTML."""
        sz = 220 if landscape else 260
        visual = (
            f'<os-boolean op="subtract" shapes="{_esc(self.boolean_shapes)}" '
            f'width="{sz}" height="{sz}" />'
            if self.boolean_shapes
            else f'<os-motif kind="{_esc(self.motif_kind)}" '
            f'width="{sz}" height="{sz}" opacity="0.85" />'
        )
        cta_html = (
            '<div style="display:inline-block;margin-top:18px;padding:10px 20px;'
            "border-radius:var(--os-radius);background:var(--os-accent);"
            "color:var(--os-on-accent);font-family:var(--os-font-mono);font-size:13px;"
            f'font-weight:700;">{_esc(self.cta)}</div>'
            if self.cta
            else ""
        )
        return (
            '<section class="grid items-center gap-6" '
            'style="grid-template-columns:1.35fr 1fr;">'
            "<div>"
            f'<div class="font-mono text-xs uppercase tracking-widest text-accent mb-2">'
            f"{_esc(self.eyebrow)}</div>"
            f'<h2 style="font-family:var(--os-font-heading);font-size:{42 if landscape else 52}px;'
            f'line-height:1.06;color:var(--os-text-primary);margin-bottom:12px;">'
            f"{_esc(self.title)}</h2>"
            f'<p style="font-size:18px;line-height:1.45;color:var(--os-text-secondary);">'
            f"{_esc(self.subtitle)}</p>{cta_html}</div>"
            '<div class="flex items-center justify-center p-4 rounded-card bg-surface '
            f'border-subtle">{visual}</div></section>'
        )


@dataclass(frozen=True, slots=True)
class BentoGrid:
    """Multi-card bento grid with icon headers and contrast-locked surface cards."""

    cards: tuple[dict[str, str], ...] = ()
    columns: int = 2

    def to_html(self, *, landscape: bool = False) -> str:
        """Render responsive bento card grid HTML."""
        cols = max(1, min(4, 3 if (landscape and len(self.cards) >= 3) else self.columns))
        items_html: list[str] = []
        for card in self.cards:
            ic = card.get("icon", "")
            ic_html = f'<os-icon name="{_esc(ic)}" size="18" />' if ic else ""
            items_html.append(
                '<div class="p-5 rounded-card bg-surface border-subtle">'
                f'<div class="flex items-center gap-2 font-mono text-xs uppercase '
                f'tracking-wider text-accent mb-2">{ic_html}'
                f"<span>{_esc(card.get('kicker', ''))}</span></div>"
                f'<div class="font-heading text-lg text-primary mb-1">'
                f"{_esc(card.get('title', ''))}</div>"
                f'<div class="text-sm text-secondary leading-snug">'
                f"{_esc(card.get('body', ''))}</div></div>"
            )
        return (
            f'<section class="grid gap-4" '
            f'style="grid-template-columns:repeat({cols},minmax(0,1fr));">'
            f"{''.join(items_html)}</section>"
        )


@dataclass(frozen=True, slots=True)
class MetricRow:
    """Horizontal KPI strip displaying ``(label, value, delta)`` tuples."""

    metrics: tuple[tuple[str, str, str], ...] = ()

    def to_html(self, *, landscape: bool = False) -> str:
        """Render responsive KPI metric row HTML."""
        del landscape
        cols = max(1, len(self.metrics))
        cards = [
            '<div class="p-4 rounded-card bg-elevated border-subtle">'
            f'<div class="font-mono text-xs uppercase tracking-wider text-secondary mb-1">'
            f"{_esc(lbl)}</div>"
            f'<div class="font-heading text-2xl text-primary">{_esc(val)}</div>'
            f'<div class="font-mono text-xs text-accent mt-1">{_esc(delta)}</div></div>'
            for lbl, val, delta in self.metrics
        ]
        return (
            f'<section class="grid gap-4" '
            f'style="grid-template-columns:repeat({cols},minmax(0,1fr));">'
            f"{''.join(cards)}</section>"
        )


@dataclass(frozen=True, slots=True)
class ComparisonTable:
    """Structured data comparison table harmonized to ``Style`` palette tokens."""

    headers: tuple[str, ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    title: str = ""

    def to_html(self, *, landscape: bool = False) -> str:
        """Render clean HTML comparison table."""
        del landscape
        th = "".join(
            f'<th style="text-align:left;padding:10px 12px;font-family:var(--os-font-mono);'
            f"font-size:12px;color:var(--os-accent-bright);border-bottom:1.5px solid "
            f'var(--os-border-subtle);">{_esc(h)}</th>'
            for h in self.headers
        )
        tr_list = [
            "<tr>"
            + "".join(
                f'<td style="padding:9px 12px;font-size:14px;color:var(--os-text-primary);'
                f'border-bottom:1px solid var(--os-border-subtle);">{_esc(cell)}</td>'
                for cell in row
            )
            + "</tr>"
            for row in self.rows
        ]
        title_html = (
            f'<div class="font-mono text-xs uppercase tracking-widest text-accent mb-2">'
            f"{_esc(self.title)}</div>"
            if self.title
            else ""
        )
        return (
            f'<section class="p-4 rounded-card bg-surface border-subtle">{title_html}'
            f'<table style="width:100%;border-collapse:collapse;"><thead><tr>{th}</tr></thead>'
            f"<tbody>{''.join(tr_list)}</tbody></table></section>"
        )


@dataclass(frozen=True, slots=True)
class EquationCard:
    """Highlighted mathematical formula panel powered by offline ``<os-math>``."""

    tex: str
    label: str = "EQUATION"
    caption: str = ""

    def to_html(self, *, landscape: bool = False) -> str:
        """Render equation card HTML."""
        cap = (
            f'<div class="text-xs text-secondary mt-2" style="text-align:center;">'
            f"{_esc(self.caption)}</div>"
            if self.caption
            else ""
        )
        return (
            '<section class="p-5 rounded-card bg-surface border-subtle">'
            f'<div class="font-mono text-xs uppercase tracking-widest text-accent mb-2">'
            f"{_esc(self.label)}</div>"
            f'<os-math display="block" font-size="{26 if landscape else 32}">'
            f"{self.tex}</os-math>{cap}</section>"
        )


@dataclass(frozen=True, slots=True)
class TimelineStrip:
    """Horizontal milestone strip rendering ``(step_label, detail)`` pairs."""

    steps: tuple[tuple[str, str], ...] = ()

    def to_html(self, *, landscape: bool = False) -> str:
        """Render timeline strip HTML."""
        del landscape
        cols = max(1, len(self.steps))
        items = [
            '<div class="p-3 rounded-lg bg-elevated border-subtle">'
            f'<div class="font-mono text-xs font-bold text-accent mb-1">{_esc(lbl)}</div>'
            f'<div class="text-xs text-secondary">{_esc(desc)}</div></div>'
            for lbl, desc in self.steps
        ]
        return (
            f'<section class="grid gap-3" '
            f'style="grid-template-columns:repeat({cols},minmax(0,1fr));">'
            f"{''.join(items)}</section>"
        )


@dataclass(frozen=True, slots=True)
class CalloutBanner:
    """Accent-bordered callout banner with icon and concise message."""

    title: str
    body: str
    icon_name: str = "zap"

    def to_html(self, *, landscape: bool = False) -> str:
        """Render callout banner HTML."""
        del landscape
        return (
            '<section class="p-4 rounded-card bg-elevated flex items-start gap-3" '
            'style="border-left:4px solid var(--os-accent-bright);">'
            f'<os-icon name="{_esc(self.icon_name)}" size="20" />'
            f'<div><div class="font-heading text-base text-primary">{_esc(self.title)}</div>'
            f'<div class="text-sm text-secondary mt-1">{_esc(self.body)}</div></div></section>'
        )


@dataclass(frozen=True, slots=True)
class SpecGrid:
    """Technical key-value specification grid in monospace typography."""

    specs: tuple[tuple[str, str], ...] = ()
    columns: int = 2

    def to_html(self, *, landscape: bool = False) -> str:
        """Render technical specification grid HTML."""
        cols = max(1, 3 if (landscape and len(self.specs) >= 3) else self.columns)
        items = [
            '<div class="p-3 rounded bg-surface border-subtle">'
            f'<div class="font-mono text-xs uppercase text-secondary">{_esc(k)}</div>'
            f'<div class="font-mono text-sm font-bold text-primary mt-1">{_esc(v)}</div></div>'
            for k, v in self.specs
        ]
        return (
            f'<section class="grid gap-3" '
            f'style="grid-template-columns:repeat({cols},minmax(0,1fr));">'
            f"{''.join(items)}</section>"
        )


@dataclass(frozen=True, slots=True)
class GalleryStrip:
    """Multi-tile motif/visual showcase strip."""

    items: tuple[dict[str, str], ...] = ()

    def to_html(self, *, landscape: bool = False) -> str:
        """Render gallery strip HTML."""
        del landscape
        cols = max(1, len(self.items))
        tiles = [
            '<div class="p-3 rounded-card bg-surface border-subtle '
            'flex flex-col items-center gap-2">'
            f'<os-motif kind="{_esc(it.get("motif", "orbital_arcs"))}" '
            'width="96" height="96" opacity="0.9" />'
            f'<div class="font-mono text-xs text-primary">{_esc(it.get("label", ""))}</div></div>'
            for it in self.items
        ]
        return (
            f'<section class="grid gap-3" '
            f'style="grid-template-columns:repeat({cols},minmax(0,1fr));">'
            f"{''.join(tiles)}</section>"
        )


@dataclass(frozen=True, slots=True)
class QuotePanel:
    """Editorial pull-quote panel with serif emphasis and attribution."""

    quote: str
    attribution: str = ""

    def to_html(self, *, landscape: bool = False) -> str:
        """Render pull-quote panel HTML."""
        del landscape
        attr = (
            f'<div class="font-mono text-xs uppercase tracking-widest text-accent mt-3">'
            f"— {_esc(self.attribution)}</div>"
            if self.attribution
            else ""
        )
        return (
            '<section class="p-5 rounded-card bg-surface border-subtle">'
            '<blockquote style="font-family:var(--os-font-heading);font-size:22px;'
            f'line-height:1.4;color:var(--os-text-primary);">“{_esc(self.quote)}”</blockquote>'
            f"{attr}</section>"
        )


@dataclass(frozen=True, slots=True)
class FooterBar:
    """Bottom editorial footer bar with left, center, and right metadata slots."""

    left: str
    center: str = ""
    right: str = ""

    def to_html(self, *, landscape: bool = False) -> str:
        """Render footer bar HTML."""
        del landscape
        return (
            '<footer class="flex items-center justify-between font-mono text-xs text-secondary" '
            'style="border-top:1.5px solid var(--os-border-subtle);padding-top:16px;">'
            f"<span>{_esc(self.left)}</span><span>{_esc(self.center)}</span>"
            f"<span>{_esc(self.right)}</span></footer>"
        )


@dataclass(frozen=True, slots=True)
class AsymmetricGrid:
    """Swiss 2-column / golden-ratio asymmetric split container."""

    left_html: str
    right_html: str
    ratio: str = "1.618fr 1fr"
    gap: int = 24

    def to_html(self, *, landscape: bool = False) -> str:
        """Render asymmetric 2-column grid HTML."""
        cols = self.ratio if landscape or self.ratio else "1.618fr 1fr"
        return (
            f'<section class="grid" style="grid-template-columns:{_esc(cols)};'
            f'gap:{int(self.gap)}px;align-items:start;">'
            f"<div>{self.left_html}</div><div>{self.right_html}</div></section>"
        )


@dataclass(frozen=True, slots=True)
class HeroIllustrationBlock:
    """Wraps ``<os-illustration>`` with optional caption, scale bar, and coordinate tag."""

    kind: str = "orbital_trajectory"
    caption: str = ""
    scale_bar: str = ""
    coord_tag: str = ""
    width: int = 480
    height: int = 340
    seed: int = 42
    detail: str = "medium"

    def to_html(self, *, landscape: bool = False) -> str:
        """Render hero illustration showcase card HTML."""
        del landscape
        tag = (
            f'<div class="font-mono text-xs text-accent uppercase">{_esc(self.coord_tag)}</div>'
            if self.coord_tag
            else ""
        )
        scale = (
            f'<span class="font-mono text-xs text-secondary">{_esc(self.scale_bar)}</span>'
            if self.scale_bar
            else ""
        )
        cap = (
            f'<div class="text-sm text-secondary mt-2">{_esc(self.caption)}</div>'
            if self.caption
            else ""
        )
        return (
            '<section class="p-4 rounded-card bg-surface border-subtle flex flex-col items-center">'
            f'<div class="w-full flex justify-between items-center mb-2">{tag}{scale}</div>'
            f'<os-illustration kind="{_esc(self.kind)}" width="{int(self.width)}" '
            f'height="{int(self.height)}" seed="{int(self.seed)}" detail="{_esc(self.detail)}" />'
            f"{cap}</section>"
        )


@dataclass(frozen=True, slots=True)
class ChartPanel:
    """Wraps vector ``<os-chart>`` with eyebrow, key-finding callout, and source footnote."""

    chart_type: str = "line"
    data: dict[str, Any] | None = None
    eyebrow: str = ""
    title: str = ""
    finding: str = ""
    source: str = ""
    width: int = 680
    height: int = 300

    def to_html(self, *, landscape: bool = False) -> str:
        """Render editorial chart panel HTML."""
        import json

        del landscape
        payload_json = json.dumps(self.data) if self.data is not None else ""
        eyebrow_html = (
            f'<div class="font-mono text-xs uppercase text-accent mb-1">{_esc(self.eyebrow)}</div>'
            if self.eyebrow
            else ""
        )
        finding_html = (
            f'<div class="text-sm text-primary font-semibold mb-2">{_esc(self.finding)}</div>'
            if self.finding
            else ""
        )
        source_html = (
            f'<div class="font-mono text-xs text-secondary mt-2">{_esc(self.source)}</div>'
            if self.source
            else ""
        )
        return (
            '<section class="p-4 rounded-card bg-surface border-subtle">'
            f"{eyebrow_html}{finding_html}"
            f'<os-chart type="{_esc(self.chart_type)}" title="{_esc(self.title)}" '
            f'width="{int(self.width)}" height="{int(self.height)}" y-auto="true">'
            f"{payload_json}</os-chart>{source_html}</section>"
        )


@dataclass(frozen=True, slots=True)
class DraftingFrame:
    """ISO blueprint border overlay with ``A1-F6`` grid coordinates and title block.

    Reserves explicit safe-area clearance below the top coordinate rail and above
    the bottom-right title block so child blocks never collide with frame chrome.
    """

    title_block: str = "OPENSTUDIO ISO-A4"
    code: str = "DWG-01"
    scale: str = "1:1"
    inset: int = 14

    def safe_area_insets(self) -> tuple[int, int, int, int]:
        """Return ``(top, right, bottom, left)`` pixel clearance for inner content."""
        base = int(self.inset)
        return (base + 50, base + 34, base + 58, base + 34)

    def to_html(self, *, landscape: bool = False, children_html: str = "") -> str:
        """Render ISO drafting frame overlay HTML with safe-area chrome."""
        del landscape
        ins = int(self.inset)
        top_pad, right_pad, bottom_pad, left_pad = self.safe_area_insets()
        inner_html = (
            f'<div style="position:relative;z-index:10;width:100%;height:100%;'
            f"padding:{top_pad - ins}px {right_pad - ins}px {bottom_pad - ins}px "
            f'{left_pad - ins}px;box-sizing:border-box;">{children_html}</div>'
            if children_html
            else ""
        )
        return (
            f'<div data-os-role="frame" style="position:absolute;inset:{ins}px;'
            'border:1.5px solid var(--os-border-subtle);pointer-events:none;z-index:20;">'
            '<div data-os-id="drafting_frame_coords" style="position:absolute;top:5px;'
            "left:14px;right:14px;height:18px;display:flex;align-items:center;"
            "justify-content:space-between;font-family:var(--os-font-mono);font-size:10px;"
            'line-height:1;color:var(--os-text-secondary);opacity:0.78;">'
            "<span>A1</span><span>B2</span><span>C3</span><span>D4</span><span>E5</span>"
            "<span>F6</span></div>"
            '<div data-os-id="drafting_frame_title_block" style="position:absolute;'
            "bottom:0px;right:0px;border-top:1.5px solid var(--os-border-subtle);"
            "border-left:1.5px solid var(--os-border-subtle);padding:5px 12px;"
            "font-family:var(--os-font-mono);font-size:10px;line-height:1.2;"
            'color:var(--os-text-secondary);background:var(--os-bg-primary);">'
            f"{_esc(self.title_block)} // {_esc(self.code)} // SCALE {_esc(self.scale)}</div>"
            f"{inner_html}</div>"
        )


@dataclass(frozen=True, slots=True)
class DoubleBorderFrame:
    """Stepped Art Deco / archival print double-rule frame overlay."""

    label: str = ""
    inset: int = 16

    def safe_area_insets(self) -> tuple[int, int, int, int]:
        """Return ``(top, right, bottom, left)`` pixel clearance for inner content."""
        outer = int(self.inset)
        return (outer + 38, outer + 34, outer + 34, outer + 34)

    def to_html(self, *, landscape: bool = False) -> str:
        """Render double-rule archival frame overlay HTML."""
        del landscape
        outer = int(self.inset)
        inner = outer + 6
        lbl = (
            f'<span data-os-id="double_border_label" style="position:absolute;top:-9px;'
            f"left:50%;transform:translateX(-50%);padding:0 10px;"
            f"background:var(--os-bg-primary);font-family:var(--os-font-mono);"
            f'font-size:10px;letter-spacing:2px;color:var(--os-accent);">{_esc(self.label)}</span>'
            if self.label
            else ""
        )
        return (
            f'<div data-os-role="frame" style="position:absolute;inset:{outer}px;'
            f'border:2px solid var(--os-accent);pointer-events:none;z-index:20;">{lbl}</div>'
            f'<div data-os-role="frame" style="position:absolute;inset:{inner}px;'
            f'border:1px solid var(--os-border-subtle);pointer-events:none;z-index:20;"></div>'
        )


BLOCK_REGISTRY: dict[str, type[Any]] = {
    "EditorialMasthead": EditorialMasthead,
    "SplitHero": SplitHero,
    "BentoGrid": BentoGrid,
    "MetricRow": MetricRow,
    "ComparisonTable": ComparisonTable,
    "EquationCard": EquationCard,
    "TimelineStrip": TimelineStrip,
    "CalloutBanner": CalloutBanner,
    "SpecGrid": SpecGrid,
    "GalleryStrip": GalleryStrip,
    "QuotePanel": QuotePanel,
    "FooterBar": FooterBar,
    "AsymmetricGrid": AsymmetricGrid,
    "HeroIllustrationBlock": HeroIllustrationBlock,
    "ChartPanel": ChartPanel,
    "DraftingFrame": DraftingFrame,
    "DoubleBorderFrame": DoubleBorderFrame,
}

__all__ = [
    "BLOCK_REGISTRY",
    "AsymmetricGrid",
    "BentoGrid",
    "CalloutBanner",
    "ChartPanel",
    "ComparisonTable",
    "DoubleBorderFrame",
    "DraftingFrame",
    "EditorialMasthead",
    "EquationCard",
    "FooterBar",
    "GalleryStrip",
    "HeroIllustrationBlock",
    "MetricRow",
    "QuotePanel",
    "SpecGrid",
    "SplitHero",
    "TimelineStrip",
]
