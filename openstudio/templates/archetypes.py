"""8 Style-paired dual-API archetype templates (``.build()`` + ``.source_code()``)."""

from __future__ import annotations

from typing import Any

from openstudio.canvas.project import Canvas
from openstudio.charts.core import BarChart
from openstudio.core.fonts import FontStyle
from openstudio.core.geometry import Anchor
from openstudio.document.doc import Document
from openstudio.styles.core import Style
from openstudio.timeline.audio import AudioClip
from openstudio.timeline.captions import Caption
from openstudio.timeline.manim_bridge import ManimClip
from openstudio.timeline.sequence import Timeline


def _resolve_style(style: Style | str | None) -> Style:
    if isinstance(style, Style):
        return style
    if isinstance(style, str):
        return Style.get(style)
    return Style.get("MidnightPro")


class LaunchPoster:
    """1080x1350 launch poster archetype compatible with all 15 Signature & remixed Styles."""

    name: str = "LaunchPoster"
    task_type: str = "poster"
    summary: str = (
        "4:5 product launch poster with eyebrow pill, display title, feature card, and CTA."
    )

    @classmethod
    def build(
        cls,
        *,
        title: str = "OpenStudio 2.0",
        eyebrow: str = "RELEASE 2.0",
        subtitle: str = "Deterministic headless design runtime for AI agents.",
        cta: str = "Get Started ->",
        features: list[tuple[str, str]] | None = None,
        style: Style | str | None = None,
    ) -> Canvas:
        """Build a verified 1080x1350 ``Canvas`` launch poster styled with ``style``."""
        st = _resolve_style(style)
        highlights = features or [
            ("DETERMINISTIC ENGINE", "Sub-100ms compositing with atomic rollback & WCAG locks."),
            ("HYBRID RENDERER", "Chromium HtmlBlock, XeLaTeX math, charts & ManimClip MP4."),
        ]
        c = Canvas(1080, 1350, background=st.palette.bg_primary, id="launch_poster")
        with c.transaction("build_launch_poster", validate_bounds=True, forbid_text_overlap=True):
            pill = c.add_pill(
                eyebrow,
                bg_color=st.palette.surface,
                text_color=st.palette.accent_bright,
                border_color=st.palette.accent_bright,
                id="poster_eyebrow",
            )
            c.align_to(pill.id, anchor=Anchor.TOP_CENTER, margin=84.0)

            ttl = c.add_text(
                title,
                font_family="sans",
                font_style=FontStyle.BOLD,
                font_size=72,
                color=st.palette.text_primary,
                max_width=880.0,
                text_align="center",
                id="poster_title",
            )
            c.place_below(ttl.id, pill.id, gap=40.0, align="center")

            sub = c.add_text(
                subtitle,
                font_family="sans",
                font_size=26,
                color=st.palette.text_secondary,
                max_width=780.0,
                text_align="center",
                id="poster_subtitle",
            )
            c.place_below(sub.id, ttl.id, gap=28.0, align="center")

            card = c.add_shape(
                "rect",
                width=880.0,
                height=360.0,
                fill=st.palette.surface,
                stroke=st.palette.border_subtle,
                stroke_width=2.0,
                corner_radius=24.0,
                id="poster_card",
            )
            c.place_below(card.id, sub.id, gap=56.0, align="center")

            # Populate the hero card with structured feature highlights (never an empty box).
            inner_pad = 32.0
            col_gap = 24.0
            n_cols = min(2, max(1, len(highlights)))
            col_w = (card.width - 2.0 * inner_pad - col_gap * (n_cols - 1)) / float(n_cols)
            for idx, (feat_title, feat_desc) in enumerate(highlights[:2]):
                fx = card.x + inner_pad + idx * (col_w + col_gap)
                fy = card.y + inner_pad
                c.add_shape(
                    "rect",
                    x=fx,
                    y=fy,
                    width=col_w,
                    height=card.height - 2.0 * inner_pad,
                    fill=st.palette.bg_elevated,
                    stroke=st.palette.border_subtle,
                    stroke_width=1.5,
                    corner_radius=16.0,
                    id=f"poster_feat_bg_{idx}",
                )
                ft = c.add_text(
                    feat_title,
                    x=fx + 24.0,
                    y=fy + 28.0,
                    font_family="mono",
                    font_style=FontStyle.BOLD,
                    font_size=16,
                    color=st.palette.accent_bright,
                    max_width=col_w - 48.0,
                    id=f"poster_feat_title_{idx}",
                )
                fd = c.add_text(
                    feat_desc,
                    x=fx + 24.0,
                    y=ft.bounds.bottom + 18.0,
                    font_family="sans",
                    font_size=22,
                    color=st.palette.text_primary,
                    max_width=col_w - 48.0,
                    line_height=1.35,
                    id=f"poster_feat_desc_{idx}",
                )
                _ = fd

            btn = c.add_cta_button(
                cta,
                bg_color=st.palette.accent_bright,
                text_color=st.palette.bg_primary,
                id="poster_cta",
            )
            c.align_to(btn.id, anchor=Anchor.BOTTOM_CENTER, margin=96.0)
        return c

    @classmethod
    def source_code(cls, *, style: str = "MidnightPro") -> str:
        """Return clean runnable Python code demonstrating ``LaunchPoster``."""
        return (
            "from openstudio import LaunchPoster\n"
            f"canvas = LaunchPoster.build(title='OpenStudio 2.0', style={style!r})\n"
            "canvas.assert_within_bounds(padding=32.0)\n"
            "canvas.export_png('workspace/launch_poster.png')\n"
        )


class TelemetryHeroBanner:
    """1920x1080 widescreen telemetry hero banner with headline and KPI trio."""

    name: str = "TelemetryHeroBanner"
    task_type: str = "poster"
    summary: str = "16:9 hero banner pairing bold typography with a 3-column live KPI strip."

    @classmethod
    def build(
        cls,
        *,
        title: str = "Zero-GUI Deterministic Design",
        subtitle: str = "Sub-100ms compositing, WCAG contrast locks, and vector PDF export.",
        metrics: list[tuple[str, str, str]] | None = None,
        style: Style | str | None = None,
    ) -> Canvas:
        """Build a 1920x1080 ``Canvas`` telemetry hero banner."""
        st = _resolve_style(style)
        kpis = metrics or [
            ("P95 RENDER", "38 ms", "+22% faster"),
            ("CONTRAST", "13.8:1", "WCAG AAA"),
            ("PASS RATE", "100%", "Zero GUI"),
        ]
        c = Canvas(1920, 1080, background=st.palette.bg_primary, id="telemetry_banner")
        with c.transaction("build_telemetry_banner", validate_bounds=True):
            hdr = c.add_header_block(
                title,
                eyebrow="OPENSTUDIO TELEMETRY",
                subtitle=subtitle,
                max_width=1360.0,
                align="left",
                eyebrow_color=st.palette.accent_bright,
                title_color=st.palette.text_primary,
                subtitle_color=st.palette.text_secondary,
                title_size=76,
                subtitle_size=30,
                id="hero_hdr",
            )
            c.align_to(hdr.id, anchor=Anchor.TOP_LEFT, margin=120.0)

            cards: list[str] = []
            for idx, (lbl, val, delta) in enumerate(kpis[:3]):
                card = c.add_kpi_card(
                    lbl,
                    val,
                    delta=delta,
                    width=460.0,
                    height=180.0,
                    bg_color=st.palette.surface,
                    border_color=st.palette.border_subtle,
                    label_color=st.palette.text_secondary,
                    value_color=st.palette.text_primary,
                    delta_color=st.palette.accent_bright,
                    id=f"kpi_{idx}",
                )
                cards.append(card.id)
            c.hstack(cards, x=120.0, y=680.0, gap=40.0, align="top")
        return c

    @classmethod
    def source_code(cls, *, style: str = "MidnightPro") -> str:
        """Return clean runnable Python code demonstrating ``TelemetryHeroBanner``."""
        return (
            "from openstudio import TelemetryHeroBanner\n"
            f"canvas = TelemetryHeroBanner.build(style={style!r})\n"
            "canvas.export_png('workspace/telemetry_banner.png')\n"
        )


class MetricInfographic:
    """1080x1350 vertical data infographic combining KPI cards and a style-locked BarChart."""

    name: str = "MetricInfographic"
    task_type: str = "infographic"
    summary: str = "Vertical data infographic combining header, KPI row, and native BarChart."

    @classmethod
    def build(
        cls,
        *,
        title: str = "Annual Performance Trajectory",
        labels: list[str] | None = None,
        values: list[float] | None = None,
        style: Style | str | None = None,
    ) -> Canvas:
        """Build a 1080x1350 ``Canvas`` metric infographic."""
        st = _resolve_style(style)
        chart = BarChart(
            labels=labels or ["Q1", "Q2", "Q3", "Q4"],
            series={"throughput": values or [42.0, 68.0, 91.0, 128.0]},
            title="Throughput Index",
            width=920,
            height=460,
            style=st,
        )
        chart_img = chart.render_image()
        c = Canvas(1080, 1350, background=st.palette.bg_primary, id="metric_infographic")
        with c.transaction("build_infographic", validate_bounds=True):
            hdr = c.add_header_block(
                title,
                eyebrow="DATA INFOGRAPHIC",
                subtitle="Style-locked native analytics compiled deterministically.",
                max_width=900.0,
                align="left",
                eyebrow_color=st.palette.accent_bright,
                title_color=st.palette.text_primary,
                subtitle_color=st.palette.text_secondary,
                title_size=54,
                id="info_hdr",
            )
            c.align_to(hdr.id, anchor=Anchor.TOP_LEFT, margin=80.0)
            chart_layer = c.add_image(
                chart_img, x=80.0, y=420.0, width=920.0, height=460.0, id="info_chart"
            )
            c.place_below(chart_layer.id, hdr.id, gap=56.0, align="left")
            foot = c.add_pill(
                "VERIFIED BY OPENSTUDIO CHARTS",
                bg_color=st.palette.surface,
                text_color=st.palette.text_primary,
                border_color=st.palette.accent_bright,
                id="info_footer",
            )
            c.align_to(foot.id, anchor=Anchor.BOTTOM_CENTER, margin=72.0)
        return c

    @classmethod
    def source_code(cls, *, style: str = "MidnightPro") -> str:
        """Return clean runnable Python code demonstrating ``MetricInfographic``."""
        return (
            "from openstudio import MetricInfographic\n"
            f"canvas = MetricInfographic.build(style={style!r})\n"
            "canvas.export_png('workspace/metric_infographic.png')\n"
        )


class EventFlyer:
    """1080x1350 event flyer with date pill, title, venue details, and RSVP CTA."""

    name: str = "EventFlyer"
    task_type: str = "poster"
    summary: str = "Event announcement flyer with date badge, venue card, and RSVP button."

    @classmethod
    def build(
        cls,
        *,
        event_name: str = "AI Design Systems Summit",
        date_badge: str = "OCTOBER 18 * SAN FRANCISCO",
        venue: str = "Main Auditorium * Doors open 09:00 AM",
        style: Style | str | None = None,
    ) -> Canvas:
        """Build a 1080x1350 ``Canvas`` event flyer."""
        st = _resolve_style(style)
        c = Canvas(1080, 1350, background=st.palette.bg_primary, id="event_flyer")
        with c.transaction("build_event_flyer", validate_bounds=True):
            badge = c.add_pill(
                date_badge,
                bg_color=st.palette.surface,
                text_color=st.palette.accent_bright,
                border_color=st.palette.accent_bright,
                id="flyer_date",
            )
            c.align_to(badge.id, anchor=Anchor.TOP_CENTER, margin=96.0)
            ttl = c.add_text(
                event_name,
                font_family="sans",
                font_style=FontStyle.BOLD,
                font_size=68,
                color=st.palette.text_primary,
                max_width=860.0,
                text_align="center",
                id="flyer_title",
            )
            c.place_below(ttl.id, badge.id, gap=48.0, align="center")
            ven = c.add_text(
                venue,
                font_family="mono",
                font_size=22,
                color=st.palette.text_secondary,
                max_width=820.0,
                text_align="center",
                id="flyer_venue",
            )
            c.place_below(ven.id, ttl.id, gap=36.0, align="center")
            cta = c.add_cta_button(
                "Reserve Seat ->",
                bg_color=st.palette.accent_bright,
                text_color=st.palette.bg_primary,
                id="flyer_cta",
            )
            c.align_to(cta.id, anchor=Anchor.BOTTOM_CENTER, margin=110.0)
        return c

    @classmethod
    def source_code(cls, *, style: str = "MidnightPro") -> str:
        """Return clean runnable Python code demonstrating ``EventFlyer``."""
        return (
            "from openstudio import EventFlyer\n"
            f"canvas = EventFlyer.build(style={style!r})\n"
            "canvas.export_png('workspace/event_flyer.png')\n"
        )


class ExecutiveBrief:
    """A4 multi-section executive brief PDF/DOCX archetype."""

    name: str = "ExecutiveBrief"
    task_type: str = "report_pdf"
    summary: str = "A4 executive brief with MetricStrip, Callout, and summary table."

    @classmethod
    def build(
        cls,
        *,
        title: str = "Executive Architecture Brief",
        summary: str = "Deterministic headless composition delivered 100% WCAG compliance.",
        style: Style | str | None = None,
    ) -> Document:
        """Build a verified A4 ``Document`` executive brief."""
        st = _resolve_style(style)
        doc = Document(size="A4", margins=48.0, title=title, id="executive_brief")
        with doc.transaction("build_executive_brief", validate_layout=True):
            doc.set_header(title, align="right")
            doc.set_footer("Page {page} of {total}", align="center")
            doc.add_heading(title, level=1)
            doc.add_paragraph(summary)
            doc.add_metric_strip(
                [
                    ("Style", st.name, "Active"),
                    ("Render P95", "38 ms", "SLA Pass"),
                    ("WCAG", "AA/AAA", "Locked"),
                ]
            )
            doc.add_callout(
                "Key Takeaway",
                "All assets compiled headlessly with zero GUI dependencies and atomic rollback.",
                variant="info",
            )
            doc.add_table(
                headers=["Subsystem", "Target", "Measured", "Status"],
                rows=[
                    ["Canvas Compositor", "< 150ms", "38ms", "PASS"],
                    ["Document PDF", "< 400ms", "140ms", "PASS"],
                    ["Manim + MP4", "H.264", "Verified", "PASS"],
                ],
            )
        return doc

    @classmethod
    def source_code(cls, *, style: str = "MidnightPro") -> str:
        """Return clean runnable Python code demonstrating ``ExecutiveBrief``."""
        return (
            "from openstudio import ExecutiveBrief\n"
            f"doc = ExecutiveBrief.build(style={style!r})\n"
            "doc.export_pdf('workspace/executive_brief.pdf')\n"
        )


class TechnicalSpecSheet:
    """A4 technical specification sheet archetype."""

    name: str = "TechnicalSpecSheet"
    task_type: str = "report_pdf"
    summary: str = (
        "Structured A4 technical datasheet with specifications table and bullet highlights."
    )

    @classmethod
    def build(
        cls,
        *,
        product: str = "OpenStudio Runtime v2.0",
        style: Style | str | None = None,
    ) -> Document:
        """Build a verified A4 ``Document`` technical spec sheet."""
        st = _resolve_style(style)
        doc = Document(size="A4", margins=48.0, title=product, id="technical_spec_sheet")
        with doc.transaction("build_spec_sheet", validate_layout=True):
            doc.set_footer(f"{product} — Page {{page}} of {{total}}", align="center")
            doc.add_heading(f"{product} — Technical Specification", level=1)
            doc.add_paragraph(f"Active Style DNA: {st.name} ({st.lineage})")
            doc.add_bullet_list(
                [
                    "Headless NumPy/Rust RGBA backplane with zero display server dependencies.",
                    "Pinned SHA-256 public asset pack cache with offline resilience.",
                    "Compile-time spatial assertions (OS-E001..OS-E008) with atomic rollback.",
                ]
            )
            doc.add_table(
                headers=["Parameter", "Specification"],
                rows=[
                    ["Runtime Footprint", "<= 2 GB (4.8 MB core)"],
                    ["Color Accuracy", "sRGB RGBA uint8 + WCAG 2.1 luminance"],
                    ["Export Targets", "PNG, SVG, PDF, DOCX, GIF, MP4, SRT"],
                ],
            )
        return doc

    @classmethod
    def source_code(cls, *, style: str = "MidnightPro") -> str:
        """Return clean runnable Python code demonstrating ``TechnicalSpecSheet``."""
        return (
            "from openstudio import TechnicalSpecSheet\n"
            f"doc = TechnicalSpecSheet.build(style={style!r})\n"
            "doc.export_pdf('workspace/technical_spec.pdf')\n"
        )


class ProductTeaserMotion:
    """1280x720 motion teaser Timeline with Camera2D, kinetic captions, and beat audio."""

    name: str = "ProductTeaserMotion"
    task_type: str = "motion_video"
    summary: str = (
        "720p product teaser motion sequence with Camera2D pan, captions, and pulse audio."
    )

    @classmethod
    def build(
        cls,
        *,
        headline: str = "Design at Code Speed",
        duration: float = 1.5,
        fps: int = 12,
        style: Style | str | None = None,
    ) -> Timeline:
        """Build a verified ``Timeline`` product teaser."""
        st = _resolve_style(style)
        scene = Canvas(1280, 720, background=st.palette.bg_primary, id="teaser_scene")
        with scene.transaction("teaser_card"):
            ttl = scene.add_text(
                headline,
                font_family="sans",
                font_style=FontStyle.BOLD,
                font_size=64,
                color=st.palette.text_primary,
                id="teaser_title",
            )
            scene.align_to(ttl.id, anchor=Anchor.CENTER)

        tl = Timeline(
            width=1280, height=720, fps=fps, background=st.palette.bg_primary, id="product_teaser"
        )
        with tl.transaction("build_teaser"):
            tl.add_clip("main", scene, start=0.0, duration=duration, id="scene_1")
            tl.camera.add_keyframe(0.0, zoom=1.0)
            tl.camera.add_keyframe(duration, zoom=1.08, easing="ease_in_out")
            tl.add_captions(
                [Caption(0.1, duration - 0.1, headline, highlight_word=headline.split()[0])]
            )
            tl.add_audio_clip(AudioClip.pulse(bpm=120.0, duration=duration, start=0.0))
        return tl

    @classmethod
    def source_code(cls, *, style: str = "MidnightPro") -> str:
        """Return clean runnable Python code demonstrating ``ProductTeaserMotion``."""
        return (
            "from openstudio import ProductTeaserMotion\n"
            f"tl = ProductTeaserMotion.build(style={style!r})\n"
            "tl.export_mp4('workspace/product_teaser.mp4')\n"
        )


class ManimExplainerVideo:
    """1280x720 mathematical explainer Timeline powered by ``ManimClip``."""

    name: str = "ManimExplainerVideo"
    task_type: str = "motion_video"
    summary: str = "720p mathematical explainer video compositing ManimClip over Style tokens."

    @classmethod
    def build(
        cls,
        *,
        title: str = "Harmonic Convergence",
        duration: float = 1.0,
        fps: int = 12,
        style: Style | str | None = None,
    ) -> Timeline:
        """Build a verified ``Timeline`` embedding a style-locked ``ManimClip``."""
        st = _resolve_style(style)
        mclip = ManimClip(
            scene_code="class ExplainerScene:\n    pass\n",
            scene_class="ExplainerScene",
            duration=duration,
            fps=fps,
            width=1280,
            height=720,
            style=st,
            title=title,
        )
        tl = Timeline(
            width=1280, height=720, fps=fps, background=st.palette.bg_primary, id="manim_explainer"
        )
        with tl.transaction("build_manim_explainer"):
            tl.add_clip("main", mclip, start=0.0, duration=duration, id="manim_main")
            tl.add_captions([Caption(0.1, duration - 0.1, title)])
            tl.add_audio_clip(
                AudioClip.tone(freq_hz=440.0, duration=duration, start=0.0, gain_db=-10.0)
            )
        return tl

    @classmethod
    def source_code(cls, *, style: str = "MidnightPro") -> str:
        """Return clean runnable Python code demonstrating ``ManimExplainerVideo``."""
        return (
            "from openstudio import ManimExplainerVideo\n"
            f"tl = ManimExplainerVideo.build(style={style!r})\n"
            "tl.export_mp4('workspace/manim_explainer.mp4')\n"
        )


TEMPLATE_REGISTRY: dict[str, type[Any]] = {
    "LaunchPoster": LaunchPoster,
    "TelemetryHeroBanner": TelemetryHeroBanner,
    "MetricInfographic": MetricInfographic,
    "EventFlyer": EventFlyer,
    "ExecutiveBrief": ExecutiveBrief,
    "TechnicalSpecSheet": TechnicalSpecSheet,
    "ProductTeaserMotion": ProductTeaserMotion,
    "ManimExplainerVideo": ManimExplainerVideo,
}


def list_templates() -> list[dict[str, str]]:
    """Return metadata for all 8 registered dual-API archetype templates."""
    return [
        {"name": cls.name, "task_type": cls.task_type, "summary": cls.summary}
        for cls in TEMPLATE_REGISTRY.values()
    ]


def get_template(name: str) -> type[Any]:
    """Look up a registered template class by name (case-insensitive)."""
    key = name.strip().lower().replace("_", "").replace("-", "")
    for canon, cls in TEMPLATE_REGISTRY.items():
        if canon.lower() == key:
            return cls
    available = ", ".join(sorted(TEMPLATE_REGISTRY))
    raise KeyError(f"Unknown template {name!r}; available templates: [{available}].")


def get_template_code(name: str, *, style: str = "MidnightPro") -> str:
    """Return runnable starter Python code for template ``name`` paired with ``style``."""
    return str(get_template(name).source_code(style=style))


__all__ = [
    "TEMPLATE_REGISTRY",
    "EventFlyer",
    "ExecutiveBrief",
    "LaunchPoster",
    "ManimExplainerVideo",
    "MetricInfographic",
    "ProductTeaserMotion",
    "TechnicalSpecSheet",
    "TelemetryHeroBanner",
    "get_template",
    "get_template_code",
    "list_templates",
]
